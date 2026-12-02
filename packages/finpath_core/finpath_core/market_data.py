"""Market-data ingestion with explicit provenance.

No private API is called and no network access happens in this module. Connectors
parse data the caller already obtained and attach the metadata FinPath requires for
external market data: provider, currency, source timestamp, retrieval time and a
licensing note. FinPath never assumes real-time availability or commercial
redistribution rights.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Protocol

from finpath_core.types import INR, quantize_inr

AMFI_SOURCE_URL = "https://www.amfiindia.com/spages/NAVAll.txt"
AMFI_LICENSE_NOTE = (
    "AMFI publishes mutual-fund NAV data for public reference. Confirm the current "
    "terms of use before commercial redistribution or real-time use."
)
AMFI_CURRENCY = "INR"

_AMFI_DATE_FORMATS = ("%d-%b-%Y", "%d-%b-%y", "%Y-%m-%d", "%d/%m/%Y")
_NAV_SEPARATORS = ";"
_PRICE_ALIASES = {
    "symbol": ("symbol", "ticker", "scrip", "instrument", "security"),
    "date": ("date", "price date", "as of", "as on", "timestamp"),
    "price": ("close", "price", "nav", "last", "close price", "value"),
    "currency": ("currency", "ccy"),
}


class MarketDataError(ValueError):
    """Raised when a market-data payload cannot be decoded or lacks a header."""


@dataclass(frozen=True)
class MarketDataMetadata:
    """Provenance recorded alongside every external market-data snapshot."""

    provider: str
    dataset: str
    currency: str
    source_timestamp: date | None
    retrieved_at: datetime
    source_url: str | None
    license_note: str
    record_count: int
    is_realtime: bool = False

    def to_dict(self) -> dict[str, str | int | bool | None]:
        """Return a JSON-friendly metadata payload."""
        return {
            "provider": self.provider,
            "dataset": self.dataset,
            "currency": self.currency,
            "source_timestamp": (
                None if self.source_timestamp is None else self.source_timestamp.isoformat()
            ),
            "retrieved_at": self.retrieved_at.isoformat(),
            "source_url": self.source_url,
            "license_note": self.license_note,
            "record_count": self.record_count,
            "is_realtime": self.is_realtime,
        }


@dataclass(frozen=True)
class MarketDataIssue:
    """A row that could not be converted into a market-data record."""

    row_number: int
    code: str
    message: str
    raw_row: str


@dataclass(frozen=True)
class NavRecord:
    """One mutual-fund net asset value observation."""

    scheme_code: str
    scheme_name: str
    nav: Decimal
    nav_date: date
    isin_growth: str | None = None
    isin_reinvestment: str | None = None
    currency: str = AMFI_CURRENCY
    provider: str = "AMFI"
    source_url: str = AMFI_SOURCE_URL
    retrieved_at: datetime | None = None


@dataclass(frozen=True)
class NavParseResult:
    """Outcome of parsing an AMFI NAV payload."""

    records: list[NavRecord] = field(default_factory=list)
    issues: list[MarketDataIssue] = field(default_factory=list)
    total_rows: int = 0
    metadata: MarketDataMetadata | None = None


@dataclass(frozen=True)
class PriceRecord:
    """One market price observation for an equity, ETF, or index."""

    symbol: str
    price: Decimal
    price_date: date
    currency: str = INR
    provider: str | None = None
    retrieved_at: datetime | None = None


@dataclass(frozen=True)
class PriceParseResult:
    """Outcome of parsing a generic price CSV."""

    records: list[PriceRecord] = field(default_factory=list)
    issues: list[MarketDataIssue] = field(default_factory=list)
    total_rows: int = 0
    metadata: MarketDataMetadata | None = None


class MarketDataProvider(Protocol):
    """Contract for a market-data source with mandatory provenance."""

    provider_name: str
    currency: str
    source_url: str | None
    license_note: str

    def metadata(self, *, record_count: int, source_timestamp: date | None) -> MarketDataMetadata:
        """Return provenance metadata for a snapshot."""


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise MarketDataError("Could not decode the market-data file")


def _parse_nav_date(raw: str) -> date | None:
    value = raw.strip()
    for fmt in _AMFI_DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _parse_nav(raw: str) -> Decimal | None:
    value = raw.strip().replace(",", "")
    if not value or value.upper() in {"N.A.", "NA", "-"}:
        return None
    try:
        return quantize_inr(Decimal(value))
    except InvalidOperation:
        return None


class AmfiNavProvider:
    """Parser for AMFI ``NAVAll.txt`` snapshots (no fetching)."""

    provider_name = "AMFI"
    currency = AMFI_CURRENCY
    source_url = AMFI_SOURCE_URL
    license_note = AMFI_LICENSE_NOTE
    dataset = "mutual_fund_nav"

    def metadata(self, *, record_count: int, source_timestamp: date | None) -> MarketDataMetadata:
        """Return provenance for a parsed AMFI snapshot."""
        return MarketDataMetadata(
            provider=self.provider_name,
            dataset=self.dataset,
            currency=self.currency,
            source_timestamp=source_timestamp,
            retrieved_at=datetime.now(UTC),
            source_url=self.source_url,
            license_note=self.license_note,
            record_count=record_count,
        )

    def parse(self, data: bytes) -> NavParseResult:
        """Parse an AMFI NAV text payload into typed records."""
        if not data:
            raise MarketDataError("The AMFI NAV payload is empty")
        text = _decode(data)
        reader = csv.reader(io.StringIO(text), delimiter=_NAV_SEPARATORS)

        records: list[NavRecord] = []
        issues: list[MarketDataIssue] = []
        total_rows = 0
        saw_header = False

        for row_number, row in enumerate(reader, start=1):
            cells = [cell.strip() for cell in row]
            if not any(cells):
                continue
            if not saw_header:
                if "scheme code" in cells[0].lower():
                    saw_header = True
                continue
            if len(cells) < 6:
                if cells[0] and not cells[0].isdigit():
                    continue  # Section heading such as "Open Ended Schemes(Debt Scheme)"
                issues.append(
                    MarketDataIssue(
                        row_number=row_number,
                        code="MALFORMED_ROW",
                        message="Expected 6 semicolon-separated AMFI columns",
                        raw_row=";".join(cells),
                    )
                )
                continue

            scheme_code, isin_growth, isin_reinvest, scheme_name, nav_raw, date_raw = cells[:6]
            if not scheme_code.isdigit():
                continue
            total_rows += 1
            nav_date = _parse_nav_date(date_raw)
            if nav_date is None:
                issues.append(
                    MarketDataIssue(
                        row_number=row_number,
                        code="INVALID_NAV_DATE",
                        message=f"Unrecognised NAV date: {date_raw!r}",
                        raw_row=";".join(cells),
                    )
                )
                continue
            nav = _parse_nav(nav_raw)
            if nav is None:
                issues.append(
                    MarketDataIssue(
                        row_number=row_number,
                        code="INVALID_NAV",
                        message=f"Unrecognised NAV value: {nav_raw!r}",
                        raw_row=";".join(cells),
                    )
                )
                continue
            if not scheme_name:
                issues.append(
                    MarketDataIssue(
                        row_number=row_number,
                        code="MISSING_SCHEME_NAME",
                        message="Scheme name is empty",
                        raw_row=";".join(cells),
                    )
                )
                continue

            records.append(
                NavRecord(
                    scheme_code=scheme_code,
                    scheme_name=scheme_name,
                    nav=nav,
                    nav_date=nav_date,
                    isin_growth=isin_growth or None,
                    isin_reinvestment=isin_reinvest or None,
                    provider=self.provider_name,
                    source_url=self.source_url,
                )
            )

        if not saw_header and not records:
            raise MarketDataError("The AMFI NAV payload has no Scheme Code header")
        latest = max((record.nav_date for record in records), default=None)
        return NavParseResult(
            records=records,
            issues=issues,
            total_rows=total_rows,
            metadata=self.metadata(record_count=len(records), source_timestamp=latest),
        )


def _normalise(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", value.strip().lower())).strip()


def _detect_price_columns(headers: list[str]) -> dict[str, str | None]:
    normalised = {_normalise(header): header for header in headers if header.strip()}
    return {
        canonical: next(
            (normalised[alias] for alias in aliases if alias in normalised), None
        )
        for canonical, aliases in _PRICE_ALIASES.items()
    }


def parse_price_csv(
    data: bytes,
    *,
    provider: str,
    retrieved_at: datetime,
    currency: str = INR,
    license_note: str = "Provider terms apply; verify commercial-use rights.",
    source_url: str | None = None,
) -> PriceParseResult:
    """Parse a generic ``symbol,date,close`` price CSV with provenance."""
    if not data:
        raise MarketDataError("The price payload is empty")
    text = _decode(data)
    reader = csv.DictReader(io.StringIO(text))
    headers = [header for header in (reader.fieldnames or []) if header]
    detected = _detect_price_columns(headers)
    if detected["symbol"] is None or detected["date"] is None or detected["price"] is None:
        raise MarketDataError("Price CSV must contain symbol, date, and close/price columns")

    records: list[PriceRecord] = []
    issues: list[MarketDataIssue] = []
    total_rows = 0
    for row_number, row in enumerate(reader, start=2):
        if not any((value or "").strip() for value in row.values() if isinstance(value, str)):
            continue
        total_rows += 1
        symbol = (row.get(detected["symbol"] or "") or "").strip()
        price_raw = (row.get(detected["price"] or "") or "").strip().replace(",", "")
        date_raw = (row.get(detected["date"] or "") or "").strip()
        row_currency = (row.get(detected["currency"] or "") or "").strip() or currency
        price_date = _parse_nav_date(date_raw)
        try:
            price = quantize_inr(Decimal(price_raw))
        except InvalidOperation:
            price = None
        if not symbol or price is None or price <= 0 or price_date is None:
            issues.append(
                MarketDataIssue(
                    row_number=row_number,
                    code="INVALID_PRICE_ROW",
                    message="Row requires a symbol, positive price, and valid date",
                    raw_row=str(dict(row)),
                )
            )
            continue
        records.append(
            PriceRecord(
                symbol=symbol.upper(),
                price=price,
                price_date=price_date,
                currency=row_currency.upper(),
                provider=provider,
                retrieved_at=retrieved_at,
            )
        )

    metadata = MarketDataMetadata(
        provider=provider,
        dataset="market_price",
        currency=currency,
        source_timestamp=max((record.price_date for record in records), default=None),
        retrieved_at=retrieved_at,
        source_url=source_url,
        license_note=license_note,
        record_count=len(records),
        is_realtime=False,
    )
    return PriceParseResult(
        records=records, issues=issues, total_rows=total_rows, metadata=metadata
    )


__all__ = [
    "AMFI_LICENSE_NOTE",
    "AMFI_SOURCE_URL",
    "AmfiNavProvider",
    "MarketDataError",
    "MarketDataIssue",
    "MarketDataMetadata",
    "MarketDataProvider",
    "NavParseResult",
    "NavRecord",
    "PriceParseResult",
    "PriceRecord",
    "parse_price_csv",
]
