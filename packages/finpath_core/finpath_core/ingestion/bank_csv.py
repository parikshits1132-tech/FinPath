"""Flexible bank statement CSV parser.

The MVP targets Indian bank exports, which vary wildly in header naming while
sharing the same core shape: a date, a narration, and either a debit/credit column
pair or a signed amount column. Column aliases and date/amount formats are kept in
this module so new bank samples can be supported without touching the API layer.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from finpath_core.fingerprint import clean_description
from finpath_core.ingestion.schema import ColumnMapping, resolve_mapping_headers
from finpath_core.types import INR, quantize_inr


class UnsupportedStatementError(ValueError):
    """Raised when a CSV does not expose the minimum columns we can parse."""


@dataclass(frozen=True)
class ParsedTransaction:
    """A successfully parsed statement row."""

    row_number: int
    transaction_date: date
    direction: str
    amount: Decimal
    description_raw: str
    description_clean: str
    reference_number: str | None
    balance_after: Decimal | None = None
    currency: str = INR


@dataclass(frozen=True)
class RowError:
    """A row that could not be converted into a transaction."""

    row_number: int
    error_code: str
    error_message: str
    raw_row: dict[str, str]


@dataclass(frozen=True)
class ParseResult:
    """Outcome of parsing one CSV file."""

    total_rows: int
    transactions: list[ParsedTransaction]
    errors: list[RowError]
    detected_columns: dict[str, str | None]
    delimiter: str = ","
    header_line_number: int = 1
    warnings: list[str] = field(default_factory=list)
    headers: list[str] = field(default_factory=list)
    currency: str = INR
    statement_opening_balance: Decimal | None = None
    statement_closing_balance: Decimal | None = None


COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "date": (
        "date",
        "txn date",
        "transaction date",
        "value date",
        "post date",
        "posting date",
        "date of transaction",
    ),
    "description": (
        "description",
        "narration",
        "particulars",
        "transaction remarks",
        "remarks",
        "details",
        "transaction details",
        "transaction description",
        "merchant",
        "merchant name",
        "merchant details",
    ),
    "debit": (
        "debit",
        "debits",
        "debit amount",
        "withdrawal",
        "withdrawals",
        "withdrawal amt",
        "withdrawal amount",
        "withdrawal amt inr",
        "dr",
        "paid out",
        "purchase",
        "purchase amount",
        "spend",
    ),
    "credit": (
        "credit",
        "credits",
        "credit amount",
        "deposit",
        "deposits",
        "deposit amt",
        "deposit amount",
        "deposit amt inr",
        "cr",
        "paid in",
        "payment",
        "payment amount",
        "refund",
        "refund amount",
    ),
    "amount": (
        "amount",
        "transaction amount",
        "amt",
        "amount inr",
    ),
    "type": (
        "type",
        "dr cr",
        "dr cr flag",
        "drcr",
        "transaction type",
        "debit credit",
        "cr dr",
    ),
    "reference": (
        "reference",
        "reference number",
        "ref no",
        "ref",
        "cheque no",
        "chq no",
        "chq ref no",
        "cheque ref no",
        "cheque number",
        "transaction id",
        "txn id",
        "utr",
        "utr no",
    ),
    "balance": (
        "balance",
        "closing balance",
        "running balance",
        "available balance",
        "balance after transaction",
        "closing bal",
    ),
}

_DATE_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
    "%d-%m-%y",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d-%b-%Y",
    "%d-%b-%y",
    "%d %b %Y",
    "%d %B %Y",
    "%b %d, %Y",
    "%B %d, %Y",
    "%m/%d/%Y",
    "%m-%d-%Y",
)

_DEBIT_HINTS = frozenset({"d", "dr", "debit", "w", "withdrawal", "paid out"})
_CREDIT_HINTS = frozenset({"c", "cr", "credit", "dep", "deposit", "paid in"})
_AMOUNT_CLEAN_RE = re.compile(r"[^0-9.\-]")
_DIRECTION_SUFFIX_RE = re.compile(r"^(?P<value>.*?)[\s]*(?P<hint>dr|cr)\.?$", re.IGNORECASE)


def _normalise_header(value: str) -> str:
    value = value.strip().lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnsupportedStatementError("Could not decode file as text")


def _detect_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def _detect_columns(headers: list[str]) -> dict[str, str | None]:
    normalised = {_normalise_header(h): h for h in headers if h and h.strip()}
    detected: dict[str, str | None] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        detected[canonical] = None
        for alias in aliases:
            if alias in normalised:
                detected[canonical] = normalised[alias]
                break
    return detected


def _looks_like_header(row: list[str]) -> bool:
    detected = _detect_columns([cell for cell in row if cell])
    has_date = detected["date"] is not None
    has_shape = any(
        detected[column] is not None for column in ("description", "debit", "credit", "amount")
    )
    return has_date and has_shape


def _find_header_line(
    lines: list[str],
    delimiter: str,
    mapping: ColumnMapping | None = None,
    max_scan: int = 25,
) -> int | None:
    reader = csv.reader(lines, delimiter=delimiter)
    requested = set()
    if mapping is not None:
        requested = {_normalise_header(value) for value in mapping.overrides().values()}
    for index, row in enumerate(reader):
        if index >= max_scan:
            break
        if requested and requested.issubset({_normalise_header(cell) for cell in row if cell}):
            return index
        if _looks_like_header(row):
            return index
    return None


def _parse_date(raw: str, date_format: str | None = None) -> date | None:
    value = raw.strip()
    if not value:
        return None
    formats = (date_format,) if date_format else _DATE_FORMATS
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(raw: str) -> Decimal | None:
    """Parse Indian-formatted amounts, returning ``None`` when the cell is empty."""
    value = raw.strip().replace("\u20b9", "").replace("INR", "").replace("Rs.", "")
    if not value or value in {"-", "--", "NA", "N/A"}:
        return None
    negative = value.startswith("(") and value.endswith(")")
    if negative:
        value = value[1:-1]
    value = _AMOUNT_CLEAN_RE.sub("", value)
    if not value or value in {"-", "."}:
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        return None
    if negative:
        amount = -amount
    return quantize_inr(amount)


def _extract_direction_suffix(raw: str) -> tuple[str, str | None]:
    match = _DIRECTION_SUFFIX_RE.match(raw.strip())
    if match and match.group("hint"):
        return match.group("value"), match.group("hint").lower()
    return raw, None


def _direction_from_hint(hint: str | None) -> str | None:
    if not hint:
        return None
    normalised = _normalise_header(hint)
    if normalised in _DEBIT_HINTS:
        return "debit"
    if normalised in _CREDIT_HINTS:
        return "credit"
    return None


def _cell(row: dict[str, str], detected: dict[str, str | None], key: str) -> str:
    header = detected.get(key)
    if header is None:
        return ""
    return (row.get(header) or "").strip()


def parse_bank_csv(
    data: bytes,
    *,
    mapping: ColumnMapping | Mapping[str, Any] | None = None,
    currency: str = INR,
    signed_amount_direction: str = "auto",
) -> ParseResult:
    """Parse a bank statement CSV into canonical transactions and row errors.

    ``mapping`` optionally overrides column detection with explicit
    ``canonical field -> source header`` pairs. A mapping that supplies an
    invalid directive or references a missing header raises a descriptive error
    before any row is parsed.
    """
    if not data:
        raise UnsupportedStatementError("The uploaded file is empty")

    if mapping is not None and not isinstance(mapping, ColumnMapping):
        mapping = ColumnMapping.from_dict(mapping)
    mapping = mapping or ColumnMapping()
    currency = currency.strip().upper()
    if len(currency) != 3:
        raise UnsupportedStatementError("currency must be a three-letter ISO code")
    if signed_amount_direction not in ("auto", "positive_debit"):
        raise UnsupportedStatementError(
            "signed_amount_direction must be 'auto' or 'positive_debit'"
        )

    text = _decode(data)
    lines = text.splitlines()
    delimiter = _detect_delimiter("\n".join(lines[:5]))
    header_index = _find_header_line(lines, delimiter, mapping)
    if header_index is None:
        raise UnsupportedStatementError(
            "Could not find a CSV header containing a date and description/debit/credit columns"
        )

    reader = csv.DictReader(io.StringIO("\n".join(lines[header_index:])), delimiter=delimiter)
    headers = [header for header in (reader.fieldnames or []) if header]
    detected = _detect_columns(headers)
    if not mapping.is_empty:
        resolved = resolve_mapping_headers(headers, mapping)
        detected.update(resolved)
        # An explicit single-amount mapping must not be overridden by a stray
        # auto-detected debit/credit pair (and vice versa).
        if mapping.amount is not None:
            detected["debit"] = resolved.get("debit")
            detected["credit"] = resolved.get("credit")
        if mapping.debit is not None or mapping.credit is not None:
            detected["amount"] = resolved.get("amount")

    if detected["date"] is None:
        raise UnsupportedStatementError("No transaction date column was detected")
    has_split_amounts = detected["debit"] is not None or detected["credit"] is not None
    if detected["description"] is None or (not has_split_amounts and detected["amount"] is None):
        raise UnsupportedStatementError(
            "CSV must contain a description column and either debit/credit or amount columns"
        )

    transactions: list[ParsedTransaction] = []
    errors: list[RowError] = []
    total_rows = 0
    warnings: list[str] = []
    opening_balance: Decimal | None = None
    first_balance: Decimal | None = None
    first_amount: Decimal | None = None
    first_direction: str | None = None
    closing_balance: Decimal | None = None

    if detected["debit"] and detected["credit"]:
        warnings.append("Both debit and credit columns detected; preview both for balance.")
    if detected["balance"] is not None:
        warnings.append(
            f"Balance column {detected['balance']!r} detected; statement balances will be reconciled."
        )
    if mapping.overrides():
        warnings.append(
            "Explicit column mapping applied: "
            + ", ".join(f"{key}={value!r}" for key, value in mapping.overrides().items())
        )
    if mapping.invert_direction:
        warnings.append("Debit/credit direction was inverted by the import mapping.")

    for offset, row in enumerate(reader):
        row_number = header_index + offset + 2
        if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
            continue
        total_rows += 1

        raw_row = {
            str(key): (value if isinstance(value, str) else "")
            for key, value in row.items()
            if key is not None
        }

        raw_date = _cell(row, detected, "date")
        transaction_date = _parse_date(raw_date, mapping.date_format)
        if transaction_date is None:
            errors.append(
                RowError(
                    row_number=row_number,
                    error_code="INVALID_DATE",
                    error_message=f"Unrecognised transaction date: {raw_date!r}",
                    raw_row=raw_row,
                )
            )
            continue

        description_raw = _cell(row, detected, "description")
        if not description_raw:
            errors.append(
                RowError(
                    row_number=row_number,
                    error_code="MISSING_DESCRIPTION",
                    error_message="Transaction description is empty",
                    raw_row=raw_row,
                )
            )
            continue

        reference = _cell(row, detected, "reference") or None
        type_hint = _direction_from_hint(_cell(row, detected, "type"))

        direction: str | None = None
        amount: Decimal | None = None

        if has_split_amounts:
            debit_raw, debit_hint = _extract_direction_suffix(_cell(row, detected, "debit"))
            credit_raw, credit_hint = _extract_direction_suffix(_cell(row, detected, "credit"))
            debit = _parse_amount(debit_raw)
            credit = _parse_amount(credit_raw)
            debit_value = abs(debit) if debit is not None else Decimal("0")
            credit_value = abs(credit) if credit is not None else Decimal("0")

            if debit_value > 0 and credit_value > 0:
                errors.append(
                    RowError(
                        row_number=row_number,
                        error_code="AMBIGUOUS_AMOUNT",
                        error_message="Both debit and credit columns contain a value",
                        raw_row=raw_row,
                    )
                )
                continue
            if debit_value > 0:
                direction, amount = "debit", debit_value
            elif credit_value > 0:
                direction, amount = "credit", credit_value

            # Some exports put "Dr"/"Cr" in the amount cell instead of a type column.
            if direction is None:
                direction = _direction_from_hint(debit_hint) or _direction_from_hint(credit_hint)
                if direction == "debit" or direction == "credit":
                    amount = debit_value or credit_value
        else:
            amount_raw, amount_hint = _extract_direction_suffix(_cell(row, detected, "amount"))
            parsed_amount = _parse_amount(amount_raw)
            if parsed_amount is not None:
                if parsed_amount < 0:
                    if signed_amount_direction == "positive_debit" and type_hint is None:
                        # Credit-card exports commonly show spend as positive and
                        # payments/refunds as negative.
                        direction, amount = "credit", abs(parsed_amount)
                    else:
                        direction, amount = "debit", abs(parsed_amount)
                elif parsed_amount > 0:
                    amount = parsed_amount
                    if type_hint is not None:
                        direction = type_hint
                    elif signed_amount_direction == "positive_debit":
                        direction = "debit"
                    else:
                        direction = _direction_from_hint(amount_hint)

        if direction is None and amount is None:
            errors.append(
                RowError(
                    row_number=row_number,
                    error_code="MISSING_AMOUNT",
                    error_message="Row has no debit, credit, or amount value",
                    raw_row=raw_row,
                )
            )
            continue
        if direction is None:
            errors.append(
                RowError(
                    row_number=row_number,
                    error_code="MISSING_DIRECTION",
                    error_message="Could not determine whether the row is a debit or credit",
                    raw_row=raw_row,
                )
            )
            continue
        if amount is None or amount <= 0:
            errors.append(
                RowError(
                    row_number=row_number,
                    error_code="INVALID_AMOUNT",
                    error_message=f"Amount must be positive, got {amount!r}",
                    raw_row=raw_row,
                )
            )
            continue

        if mapping.invert_direction:
            direction = "credit" if direction == "debit" else "debit"

        balance_after = _parse_amount(_cell(row, detected, "balance"))
        if balance_after is not None:
            if first_balance is None:
                first_balance = balance_after
                first_amount = amount
                first_direction = direction
            closing_balance = balance_after

        transactions.append(
            ParsedTransaction(
                row_number=row_number,
                transaction_date=transaction_date,
                direction=direction,
                amount=quantize_inr(amount),
                description_raw=description_raw,
                description_clean=clean_description(description_raw),
                reference_number=reference,
                balance_after=balance_after,
                currency=currency,
            )
        )

    # Infer the statement's opening balance only when the first data row carried a
    # running balance. Credit-card statements use the opposite sign convention, so
    # callers compare against the closing balance with an explicit sign instead.
    if (
        first_balance is not None
        and first_amount is not None
        and first_direction is not None
        and not mapping.invert_direction
    ):
        signed_first = first_amount if first_direction == "credit" else -first_amount
        opening_balance = first_balance - signed_first

    return ParseResult(
        total_rows=total_rows,
        transactions=transactions,
        errors=errors,
        detected_columns=detected,
        delimiter=delimiter,
        header_line_number=header_index + 1,
        warnings=warnings,
        headers=headers,
        currency=currency,
        statement_opening_balance=opening_balance,
        statement_closing_balance=closing_balance,
    )
