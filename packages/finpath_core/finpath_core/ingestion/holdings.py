"""Broker and mutual-fund holdings statement ingestion.

Holdings exports are not ledgers: they describe positions at a point in time.
This module produces :class:`~finpath_core.ingestion.schema.HoldingRecord` values
and deliberately does not write balances, because valuation and cost-basis rules
belong to the investment domain rather than the cash-flow ledger.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from finpath_core.ingestion.bank_csv import RowError, UnsupportedStatementError
from finpath_core.ingestion.schema import (
    HoldingParseResult,
    HoldingRecord,
    normalise_header,
)
from finpath_core.types import INR, quantize_inr

HOLDING_ALIASES: dict[str, tuple[str, ...]] = {
    "symbol": ("symbol", "ticker", "trading symbol", "scrip", "scrip code", "instrument"),
    "isin": ("isin", "isin code"),
    "name": (
        "name",
        "company name",
        "company",
        "scheme name",
        "scheme",
        "fund name",
        "stock name",
        "instrument name",
        "security name",
    ),
    "quantity": ("quantity", "qty", "units", "unit balance", "holdings", "closing units"),
    "average_cost": (
        "average cost",
        "avg cost",
        "avg. cost",
        "average price",
        "buy average",
        "purchase price",
        "average nav",
        "nav",
    ),
    "market_value": (
        "market value",
        "current value",
        "value",
        "valuation",
        "amount",
        "current value inr",
    ),
    "as_of_date": ("as of", "as on", "date", "valuation date", "statement date", "nav date"),
    "folio": ("folio", "folio no", "folio number"),
    "scheme_code": ("scheme code", "amfi code", "fund code"),
}

_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d-%b-%Y", "%d %b %Y", "%m/%d/%Y")
_AMOUNT_CLEAN_RE = re.compile(r"[^0-9.\-]")


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnsupportedStatementError("Could not decode holdings file as text")


def _detect_delimiter(sample: str) -> str:
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def _detect_columns(headers: list[str]) -> dict[str, str | None]:
    normalised = {normalise_header(header): header for header in headers if header.strip()}
    detected: dict[str, str | None] = {}
    for canonical, aliases in HOLDING_ALIASES.items():
        detected[canonical] = next(
            (normalised[alias] for alias in aliases if alias in normalised), None
        )
    return detected


def _looks_like_header(row: list[str]) -> bool:
    detected = _detect_columns([cell for cell in row if cell])
    return detected["name"] is not None and detected["quantity"] is not None


def _find_header_line(lines: list[str], delimiter: str, max_scan: int = 25) -> int | None:
    for index, row in enumerate(csv.reader(lines, delimiter=delimiter)):
        if index >= max_scan:
            break
        if _looks_like_header(row):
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


def _cell(row: dict[str, str], detected: dict[str, str | None], key: str) -> str:
    header = detected.get(key)
    return (row.get(header) or "").strip() if header else ""


def parse_holdings_csv(data: bytes, *, kind: str = "broker") -> HoldingParseResult:
    """Parse a broker or mutual-fund holdings CSV into canonical positions."""
    if kind not in ("broker", "mutual_fund"):
        raise ValueError("kind must be 'broker' or 'mutual_fund'")
    if not data:
        raise UnsupportedStatementError("The uploaded holdings file is empty")

    text = _decode(data)
    lines = text.splitlines()
    delimiter = _detect_delimiter("\n".join(lines[:5]))
    header_index = _find_header_line(lines, delimiter)
    if header_index is None:
        raise UnsupportedStatementError(
            "Could not find a holdings header containing an instrument name and quantity column"
        )

    reader = csv.DictReader(io.StringIO("\n".join(lines[header_index:])), delimiter=delimiter)
    headers = [header for header in (reader.fieldnames or []) if header]
    detected = _detect_columns(headers)
    if detected["name"] is None or detected["quantity"] is None:
        raise UnsupportedStatementError(
            "Holdings file must contain an instrument name and a quantity/units column"
        )

    holdings: list[HoldingRecord] = []
    errors: list[RowError] = []
    total_rows = 0
    warnings: list[str] = []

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

        name = _cell(row, detected, "name")
        if not name:
            errors.append(
                RowError(
                    row_number=row_number,
                    error_code="MISSING_INSTRUMENT_NAME",
                    error_message="Instrument or scheme name is empty",
                    raw_row=raw_row,
                )
            )
            continue

        quantity = _parse_decimal(_cell(row, detected, "quantity"))
        if quantity is None:
            errors.append(
                RowError(
                    row_number=row_number,
                    error_code="INVALID_QUANTITY",
                    error_message="Quantity/units is missing or not numeric",
                    raw_row=raw_row,
                )
            )
            continue
        if quantity < 0:
            errors.append(
                RowError(
                    row_number=row_number,
                    error_code="NEGATIVE_QUANTITY",
                    error_message="Quantity/units must not be negative",
                    raw_row=raw_row,
                )
            )
            continue

        average_cost = _parse_decimal(_cell(row, detected, "average_cost"))
        market_value = _parse_decimal(_cell(row, detected, "market_value"))
        as_of_date = _parse_date(_cell(row, detected, "as_of_date"))
        if as_of_date is None and _cell(row, detected, "as_of_date"):
            warnings.append(f"Row {row_number}: unrecognised holdings date; stored without as_of_date.")

        if kind == "mutual_fund" and average_cost is None:
            warnings.append(f"Row {row_number}: mutual-fund row has no NAV/average cost.")

        holdings.append(
            HoldingRecord(
                row_number=row_number,
                symbol=_cell(row, detected, "symbol") or None,
                isin=_cell(row, detected, "isin") or None,
                name=name,
                quantity=quantity,
                average_cost=average_cost,
                market_value=market_value,
                as_of_date=as_of_date,
                currency=INR,
                folio=_cell(row, detected, "folio") or None,
                scheme_code=_cell(row, detected, "scheme_code") or None,
            )
        )

    if not holdings and not errors:
        warnings.append("The holdings file contains no data rows.")

    return HoldingParseResult(
        total_rows=total_rows,
        holdings=holdings,
        errors=list(errors),
        detected_columns=detected,
        warnings=warnings,
    )


def parse_broker_csv(data: bytes) -> HoldingParseResult:
    """Parse a broker holdings/trade export."""
    return parse_holdings_csv(data, kind="broker")


def parse_mutual_fund_csv(data: bytes) -> HoldingParseResult:
    """Parse a mutual-fund holdings statement export."""
    return parse_holdings_csv(data, kind="mutual_fund")


__all__ = ["parse_broker_csv", "parse_holdings_csv", "parse_mutual_fund_csv"]
