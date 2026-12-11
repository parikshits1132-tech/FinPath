"""AMFI mutual-fund NAV provider.

AMFI publishes the daily NAV of every Indian mutual-fund scheme as a single
semicolon-delimited text file (``NAVAll.txt``) — there is no per-scheme REST
API and no API key. The file is large, so this adapter downloads it once per
provider instance and indexes it by scheme code in memory.

NAV is an end-of-day value: quotes are labelled ``data_status="stale"`` with
``data_frequency="daily"`` and must never be presented as live prices. The
feed only runs when ``AMFI_NAV_ENABLED=true`` (see MarketDataService).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx

from app.core.config import get_settings
from app.services.market_data.providers.base import (
    AssetType,
    ExchangeRateQuote,
    MarketDataProvider,
    MarketDataQuote,
    ProviderError,
)
from app.services.market_data.retry import with_retry

logger = logging.getLogger("finpath.market_data.amfi")

NAV_URL = "https://portal.amfiindia.com/spages/NAVAll.txt"


@dataclass(frozen=True)
class NavRecord:
    """One scheme's NAV as published in the AMFI daily file."""

    scheme_code: str
    scheme_name: str
    nav: Decimal
    nav_date: date


def _parse_nav_date(value: str) -> date | None:
    for fmt in ("%d-%b-%Y", "%d-%b-%y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def parse_nav_text(text: str) -> dict[str, NavRecord]:
    """Parse NAVAll.txt content into ``scheme_code -> NavRecord``.

    Row shape is read from the header row when present (AMFI changed the
    layout: ``Scheme Code;...;Scheme Name;Plan;Option;Net Asset Value;Date``);
    the legacy layout (NAV at index 4) is the fallback. Rows that don't parse
    (section headers, blank lines, ``N.A.`` NAVs) are skipped — never guessed.
    """
    records: dict[str, NavRecord] = {}
    code_i, name_i, nav_i, date_i = 0, 3, 4, 7
    for line in text.splitlines():
        parts = [p.strip() for p in line.split(";")]
        lowered = [p.casefold() for p in parts]
        if "scheme code" in lowered and ("nav" in lowered or "net asset value" in lowered):
            try:
                code_i = lowered.index("scheme code")
                name_i = lowered.index("scheme name")
                nav_i = (
                    lowered.index("net asset value")
                    if "net asset value" in lowered
                    else lowered.index("nav")
                )
                date_i = lowered.index("date")
            except ValueError:
                pass
            continue
        if len(parts) <= max(code_i, name_i, nav_i, date_i):
            continue
        code, name, nav_raw, date_raw = (
            parts[code_i],
            parts[name_i],
            parts[nav_i],
            parts[date_i],
        )
        if not code.isdigit() or not name:
            continue
        try:
            nav = Decimal(nav_raw)
        except InvalidOperation:
            continue
        nav_date = _parse_nav_date(date_raw)
        if nav_date is None or nav <= 0:
            continue
        records[code] = NavRecord(scheme_code=code, scheme_name=name, nav=nav, nav_date=nav_date)
    return records


class AmfiProvider(MarketDataProvider):
    """AMFI daily NAV file client (mutual funds only)."""

    provider_name = "amfi"
    supported_asset_types = {"mutual_fund"}

    def __init__(self) -> None:
        settings = get_settings()
        self._timeout = settings.market_data_request_timeout_seconds
        self._client: httpx.AsyncClient | None = None
        self._index: dict[str, NavRecord] | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout, follow_redirects=True)
        return self._client

    async def _close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _download_once(self) -> str:
        client = await self._get_client()
        try:
            response = await client.get(NAV_URL)
            response.raise_for_status()
            return response.text
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                self.provider_name,
                f"HTTP error {exc.response.status_code}",
                retryable=exc.response.status_code >= 500,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                self.provider_name, f"Network error: {exc!s}", retryable=True
            ) from exc

    async def _nav_index(self) -> dict[str, NavRecord]:
        if self._index is None:
            text = await with_retry(self._download_once, provider=self.provider_name)
            self._index = parse_nav_text(text)
            if not self._index:
                raise ProviderError(
                    self.provider_name,
                    "AMFI NAV file contained no parseable scheme rows",
                    retryable=True,
                )
        return self._index

    def _quote_for(self, record: NavRecord, symbol: str, quote_currency: str) -> MarketDataQuote:
        return MarketDataQuote(
            asset_symbol=symbol,
            asset_name=record.scheme_name,
            asset_type="mutual_fund",
            provider=self.provider_name,
            provider_asset_id=record.scheme_code,
            price=record.nav,
            quote_currency=quote_currency,
            market_timestamp=datetime(
                record.nav_date.year, record.nav_date.month, record.nav_date.day, tzinfo=UTC
            ),
            retrieved_at=datetime.now(UTC),
            data_frequency="daily",
            data_status="stale",  # end-of-day NAV, never live
        )

    async def get_latest_price(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        *,
        provider_asset_id: str | None = None,
    ) -> MarketDataQuote:
        if asset_type != "mutual_fund":
            raise ProviderError(
                self.provider_name,
                f"AMFI only supports mutual funds, got {asset_type}",
                retryable=False,
            )
        code = provider_asset_id or symbol
        index = await self._nav_index()
        record = index.get(code)
        if record is None:
            raise ProviderError(
                self.provider_name,
                f"No AMFI scheme with code {code}",
                retryable=False,
            )
        return self._quote_for(record, symbol, quote_currency)

    async def get_multiple_prices(
        self,
        symbols: list[tuple[str, AssetType]],
        quote_currency: str = "INR",
        *,
        provider_asset_ids: dict[str, str] | None = None,
    ) -> list[MarketDataQuote]:
        ids = provider_asset_ids or {}
        results: list[MarketDataQuote] = []
        for symbol, asset_type in symbols:
            try:
                results.append(
                    await self.get_latest_price(
                        symbol,
                        asset_type,
                        quote_currency,
                        provider_asset_id=ids.get(symbol),
                    )
                )
            except ProviderError as exc:
                logger.warning("AMFI failed for %s: %s", symbol, exc.message)
        return results

    async def get_historical_prices(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> list[MarketDataQuote]:
        # The daily file carries only the latest NAV per scheme.
        quote = await self.get_latest_price(symbol, asset_type, quote_currency)
        if from_date and quote.market_timestamp < from_date:
            return []
        if to_date and quote.market_timestamp > to_date:
            return []
        return [quote]

    async def get_exchange_rate(self, base_currency: str, quote_currency: str) -> ExchangeRateQuote:
        raise ProviderError(self.provider_name, "AMFI does not provide FX rates", retryable=False)

    async def check_availability(self) -> bool:
        settings = get_settings()
        if not settings.amfi_nav_enabled:
            return False
        if not settings.market_data_provider_health_check_enabled:
            return True
        try:
            await self._nav_index()
            return True
        except ProviderError:
            return False

    async def resolve_symbol(self, symbol: str, asset_type: AssetType) -> str | None:
        index = await self._nav_index()
        if symbol in index:
            return symbol
        needle = symbol.casefold()
        for code, record in index.items():
            if needle in record.scheme_name.casefold():
                return code
        return None
