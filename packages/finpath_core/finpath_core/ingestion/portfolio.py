"""Non-market asset, term-liability, and account-balance record ingestion.

These files are manual or spreadsheet entry rather than bank/broker exports.
The parsers here validate shape only: headers, numbers, dates, and required
cells. Domain policy — allowed asset classes, liability types, the credit-card
exclusion, and the INR-only currency rule — is enforced by the backend dataset
handlers so CSV, Excel, and future API entry all obey the same rules.

``.xlsx`` uploads are accepted: the active worksheet is rendered to CSV text
through :func:`finpath_core.ingestion.excel.sheet_as_csv` and then parsed by
the same code path, so row-error codes are identical for both formats.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from finpath_core.ingestion.bank_csv import RowError, UnsupportedStatementError
from finpath_core.ingestion.excel import sheet_as_csv
from finpath_core.ingestion.schema import (
    AssetParseResult,
    AssetRecord,
    BalanceParseResult,
    BalanceRecord,
    LiabilityParseResult,
    LiabilityRecord,
    normalise_header,
)
from finpath_core.types import INR, quantize_inr

ASSET_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "asset name", "asset", "item", "description"),
    "asset_class": ("asset class", "class", "category", "type"),
    "current_value": ("current value", "value", "amount", "valuation", "balance"),
    "valuation_date": ("valuation date", "val date", "as of", "as on", "date"),
    "currency": ("currency", "ccy"),
    "notes": ("notes", "note", "remarks", "comment"),
}

LIABILITY_ALIASES: dict[str, tuple[str, ...]] = {
    "name": ("name", "liability name", "loan name", "account name", "description"),
    "liability_type": ("liability type", "loan type", "type", "category"),
    "principal_outstanding": (
        "principal outstanding",
        "principal",
        "outstanding",
        "loan balance",
        "current balance",
        "balance",
        "amount",
    ),
    "interest_rate_annual": (
        "interest rate",
        "interest rate annual",
        "rate of interest",
        "rate",
        "roi",
    ),
    "emi_amount": ("emi", "emi amount", "monthly emi", "installment"),
    "as_of_date": ("as of", "as on", "date"),
    "currency": ("currency", "ccy"),
}

BALANCE_ALIASES: dict[str, tuple[str, ...]] = {
    "account_name": ("account name", "account", "name"),
    "account_type": ("account type", "type"),
    "institution_name": ("institution", "institution name", "bank name", "bank"),
    "opening_balance": ("opening balance", "current balance", "balance", "amount"),
    "opening_balance_date": ("opening balance date", "date", "as of", "as on"),
}

_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%d %b %Y", "%m/%d/%Y")
_PERCENT_CLEAN_RE = re.compile(r"[%\s]")

#: Pydantic schema ceilings mirrored as row errors so an oversized value is a
#: per-row rejection instead of a validation crash mid-import.
#: ``interest_rate_annual`` is ``max_digits=7, decimal_places=4`` -> 3 whole
#: digits; ``opening_balance`` is ``max_digits=18, decimal_places=4`` -> 14.
_MAX_RATE_WHOLE_DIGITS = 3
_MAX_BALANCE_WHOLE_DIGITS = 14
_MAX_DECIMAL_PLACES = 4


def _whole_digits(value: Decimal) -> int:
    """Number of digits before the decimal point (0 for fractions)."""
    parts = value.as_tuple()
    return len(parts.digits) + min(int(parts.exponent), 0)


def _decimal_places(value: Decimal) -> int:
    parts = value.as_tuple()
    return max(-int(parts.exponent), 0)


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnsupportedStatementError("Could not decode the file as text")


def _detect_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def _detect_columns(headers: list[str], aliases: dict[str, tuple[str, ...]]) -> dict[str, str | None]:
    normalised = {normalise_header(header): header for header in headers if header.strip()}
    return {
        canonical: next(
            (normalised[alias] for alias in field_aliases if alias in normalised), None
        )
        for canonical, field_aliases in aliases.items()
    }


def _find_header_line(
    lines: list[str],
    delimiter: str,
    aliases: dict[str, tuple[str, ...]],
    required: tuple[str, ...],
    max_scan: int = 25,
) -> int | None:
    for index, row in enumerate(csv.reader(lines, delimiter=delimiter)):
        if index >= max_scan:
            break
        detected = _detect_columns([cell for cell in row if cell], aliases)
        if all(detected.get(key) for key in required):
            return index
    return None


def _parse_decimal(raw: str) -> Decimal | None:
    value = raw.strip().replace("\u20b9", "").replace("INR", "").replace(",", "")
    if not value or value in {"-", "--", "NA", "N/A"}:
        return None
    try:
        return quantize_inr(Decimal(value))
    except InvalidOperation:
        return None


def _parse_percent(raw: str) -> Decimal | None:
    """Parse an interest rate, tolerating a trailing percent sign."""
    cleaned = _PERCENT_CLEAN_RE.sub("", raw.strip())
    if not cleaned or cleaned in {"-", "--", "NA", "N/A"}:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _parse_date(raw: str) -> date | None:
    value = raw.strip()
    if not value:
        return None
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _cell(row: dict[str, Any], detected: dict[str, str | None], key: str) -> str:
    header = detected.get(key)
    if not header:
        return ""
    value = row.get(header)
    return value.strip() if isinstance(value, str) else ""


def _raw_row(row: dict[str, Any]) -> dict[str, str]:
    return {
        str(key): value for key, value in row.items() if key is not None and isinstance(value, str)
    }


def _parse_record_file[RecordT](
    data: bytes,
    *,
    aliases: dict[str, tuple[str, ...]],
    required: tuple[str, ...],
    subject: str,
    build: Callable[
        [int, dict[str, str], dict[str, str]],
        tuple[RecordT | None, RowError | None, list[str]],
    ],
) -> tuple[list[RecordT], list[RowError], int, dict[str, str | None], list[str]]:
    """Shared CSV/Excel reader that hands canonical cells to ``build``.

    ``build`` returns ``(record, error, warnings)`` — exactly one of the first
    two is set; warnings are advisory notes that never block the row.
    """
    if not data:
        raise UnsupportedStatementError("The uploaded file is empty")

    text = sheet_as_csv(data) if data[:2] == b"PK" else _decode(data)
    lines = text.splitlines()
    delimiter = _detect_delimiter("\n".join(lines[:5]))
    header_index = _find_header_line(lines, delimiter, aliases, required)
    if header_index is None:
        raise UnsupportedStatementError(
            f"Could not find a {subject} header containing "
            f"{', '.join(required)} columns"
        )

    reader = csv.DictReader(io.StringIO("\n".join(lines[header_index:])), delimiter=delimiter)
    headers = [header for header in (reader.fieldnames or []) if header]
    detected = _detect_columns(headers, aliases)
    missing = [key for key in required if detected.get(key) is None]
    if missing:
        raise UnsupportedStatementError(
            f"{subject} file must contain columns for {', '.join(missing)}"
        )

    records: list[RecordT] = []
    errors: list[RowError] = []
    warnings: list[str] = []
    total_rows = 0

    for offset, row in enumerate(reader):
        row_number = header_index + offset + 2
        if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
            continue
        total_rows += 1
        cells = {key: _cell(row, detected, key) for key in aliases}
        record, error, row_warnings = build(row_number, cells, _raw_row(row))
        warnings.extend(row_warnings)
        if error is not None:
            errors.append(error)
        elif record is not None:
            records.append(record)

    if not records and not errors:
        warnings.append(f"The {subject} file contains no data rows.")

    return records, errors, total_rows, detected, warnings


def _build_asset(
    row_number: int, cells: dict[str, str], raw_row: dict[str, str]
) -> tuple[AssetRecord | None, RowError | None, list[str]]:
    name = cells["name"].strip()
    if not name:
        return None, RowError(row_number, "MISSING_NAME", "Asset name is empty", raw_row), []

    value = _parse_decimal(cells["current_value"])
    if value is None:
        return (
            None,
            RowError(row_number, "INVALID_VALUE", "Current value is missing or not numeric", raw_row),
            [],
        )
    if value < 0:
        return (
            None,
            RowError(row_number, "NEGATIVE_VALUE", "Current value must not be negative", raw_row),
            [],
        )

    raw_date = cells["valuation_date"]
    valuation_date = _parse_date(raw_date)
    if valuation_date is None:
        code = "MISSING_DATE" if not raw_date else "INVALID_DATE"
        message = (
            "Valuation date is empty; add a date column so values are never back-dated for you"
            if not raw_date
            else "Valuation date does not match any accepted format (YYYY-MM-DD, DD/MM/YYYY, ...)"
        )
        return None, RowError(row_number, code, message, raw_row), []

    return (
        AssetRecord(
            row_number=row_number,
            name=name,
            asset_class=cells["asset_class"].strip(),
            current_value=value,
            valuation_date=valuation_date,
            currency=(cells["currency"].strip().upper() or INR),
            notes=cells["notes"].strip() or None,
        ),
        None,
        [],
    )


def _build_liability(
    row_number: int, cells: dict[str, str], raw_row: dict[str, str]
) -> tuple[LiabilityRecord | None, RowError | None, list[str]]:
    warnings: list[str] = []
    name = cells["name"].strip()
    if not name:
        return None, RowError(row_number, "MISSING_NAME", "Liability name is empty", raw_row), []

    principal = _parse_decimal(cells["principal_outstanding"])
    if principal is None:
        return (
            None,
            RowError(
                row_number,
                "INVALID_PRINCIPAL",
                "Principal outstanding is missing or not numeric",
                raw_row,
            ),
            [],
        )
    if principal < 0:
        return (
            None,
            RowError(
                row_number,
                "NEGATIVE_PRINCIPAL",
                "Principal outstanding must not be negative",
                raw_row,
            ),
            [],
        )

    raw_date = cells["as_of_date"]
    as_of_date = _parse_date(raw_date)
    if as_of_date is None:
        code = "MISSING_DATE" if not raw_date else "INVALID_DATE"
        message = (
            "As-of date is empty; add a date column so balances are never dated for you"
            if not raw_date
            else "As-of date does not match any accepted format (YYYY-MM-DD, DD/MM/YYYY, ...)"
        )
        return None, RowError(row_number, code, message, raw_row), []

    rate: Decimal | None = None
    raw_rate = cells["interest_rate_annual"]
    if raw_rate:
        rate = _parse_percent(raw_rate)
        if rate is None or rate < 0:
            return (
                None,
                RowError(
                    row_number,
                    "INVALID_INTEREST_RATE",
                    "Interest rate must be a non-negative number (a trailing % is allowed)",
                    raw_row,
                ),
                [],
            )
        if (
            _decimal_places(rate) > _MAX_DECIMAL_PLACES
            or _whole_digits(rate) > _MAX_RATE_WHOLE_DIGITS
        ):
            return (
                None,
                RowError(
                    row_number,
                    "INVALID_INTEREST_RATE",
                    "Interest rate must be below 1000 with at most 4 decimal "
                    "places (for example 8.5)",
                    raw_row,
                ),
                [],
            )

    emi: Decimal | None = None
    raw_emi = cells["emi_amount"]
    if raw_emi:
        emi = _parse_decimal(raw_emi)
        if emi is None or emi < 0:
            return (
                None,
                RowError(
                    row_number,
                    "INVALID_EMI",
                    "EMI must be a non-negative number",
                    raw_row,
                ),
                [],
            )

    return (
        LiabilityRecord(
            row_number=row_number,
            name=name,
            liability_type=cells["liability_type"].strip(),
            principal_outstanding=principal,
            as_of_date=as_of_date,
            interest_rate_annual=rate,
            emi_amount=emi,
            currency=(cells["currency"].strip().upper() or INR),
        ),
        None,
        warnings,
    )


def _build_balance(
    row_number: int, cells: dict[str, str], raw_row: dict[str, str]
) -> tuple[BalanceRecord | None, RowError | None, list[str]]:
    account_name = cells["account_name"].strip()
    if not account_name:
        return (
            None,
            RowError(row_number, "MISSING_ACCOUNT_NAME", "Account name is empty", raw_row),
            [],
        )

    balance = _parse_decimal(cells["opening_balance"])
    if balance is None:
        return (
            None,
            RowError(
                row_number,
                "INVALID_OPENING_BALANCE",
                "Opening balance is missing or not numeric",
                raw_row,
            ),
            [],
        )
    if _whole_digits(balance) > _MAX_BALANCE_WHOLE_DIGITS:
        return (
            None,
            RowError(
                row_number,
                "INVALID_OPENING_BALANCE",
                "Opening balance is too large (more than 14 digits before the decimal point)",
                raw_row,
            ),
            [],
        )

    raw_date = cells["opening_balance_date"]
    opening_date = _parse_date(raw_date)
    if opening_date is None:
        code = "MISSING_DATE" if not raw_date else "INVALID_DATE"
        message = (
            "Opening balance date is empty; add a date column so balances are never dated for you"
            if not raw_date
            else "Opening balance date does not match any accepted format (YYYY-MM-DD, DD/MM/YYYY, ...)"
        )
        return None, RowError(row_number, code, message, raw_row), []

    return (
        BalanceRecord(
            row_number=row_number,
            account_name=account_name,
            opening_balance=balance,
            opening_balance_date=opening_date,
            account_type=cells["account_type"].strip().lower(),
            institution_name=cells["institution_name"].strip() or None,
        ),
        None,
        [],
    )


def parse_assets_csv(data: bytes) -> AssetParseResult:
    """Parse a non-market assets CSV/XLSX into canonical asset records."""
    records, errors, total, detected, warnings = _parse_record_file(
        data,
        aliases=ASSET_ALIASES,
        required=("name", "current_value", "valuation_date"),
        subject="assets",
        build=_build_asset,
    )
    return AssetParseResult(
        total_rows=total,
        records=records,
        errors=errors,
        detected_columns=detected,
        warnings=warnings,
    )


def parse_liabilities_csv(data: bytes) -> LiabilityParseResult:
    """Parse a term-liabilities CSV/XLSX into canonical liability records."""
    records, errors, total, detected, warnings = _parse_record_file(
        data,
        aliases=LIABILITY_ALIASES,
        required=("name", "principal_outstanding", "as_of_date"),
        subject="liabilities",
        build=_build_liability,
    )
    return LiabilityParseResult(
        total_rows=total,
        records=records,
        errors=errors,
        detected_columns=detected,
        warnings=warnings,
    )


def parse_balances_csv(data: bytes) -> BalanceParseResult:
    """Parse an account opening-balances CSV/XLSX into canonical records."""
    records, errors, total, detected, warnings = _parse_record_file(
        data,
        aliases=BALANCE_ALIASES,
        required=("account_name", "opening_balance", "opening_balance_date"),
        subject="balances",
        build=_build_balance,
    )
    return BalanceParseResult(
        total_rows=total,
        records=records,
        errors=errors,
        detected_columns=detected,
        warnings=warnings,
    )
