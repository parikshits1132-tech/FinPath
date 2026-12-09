"""Twelve Data market data provider.

REST client for https://api.twelvedata.com (quote + time series + FX).
Enabled only when ``TWELVE_DATA_API_KEY`` is set — without a key every call
fails fast with a clear ProviderError instead of burning quota or returning
fabricated data. Free-plan entitlements are delayed/limited; the returned
quotes keep the provider's own timestamps and are never relabelled.
"""

from __future__ import annotations

import logging
from contextlib import suppress
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, cast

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

logger = logging.getLogger("finpath.market_data.twelvedata")


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _parse_ts(value: Any) -> datetime:
    if isinstance(value, str) and value:
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            with suppress(ValueError):
                return datetime.strptime(value, fmt).replace(tzinfo=UTC)
    return datetime.now(UTC)


class TwelveDataProvider(MarketDataProvider):
    """Twelve Data REST client (equities, ETFs, forex, crypto)."""

    provider_name = "twelvedata"
    supported_asset_types = {"equity", "etf", "crypto", "forex"}

    def __init__(self, api_key: str | None = None) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.twelve_data_api_key
        self._base_url = "https://api.twelvedata.com"
        self._timeout = settings.market_data_request_timeout_seconds
        self._client: httpx.AsyncClient | None = None

    def _require_key(self) -> str:
        if not self._api_key:
            raise ProviderError(
                self.provider_name,
                "TWELVE_DATA_API_KEY is not configured",
                retryable=False,
            )
        return self._api_key

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def _close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def _request(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        return await with_retry(
            lambda: self._request_once(path, params), provider=self.provider_name
        )

    async def _request_once(self, path: str, params: dict[str, str]) -> dict[str, Any]:
        key = self._require_key()
        client = await self._get_client()
        try:
            response = await client.get(f"{self._base_url}{path}", params={**params, "apikey": key})
            response.raise_for_status()
            data = cast(dict[str, Any], response.json())
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise ProviderError(
                    self.provider_name, "Rate limit exceeded", retryable=True
                ) from exc
            raise ProviderError(
                self.provider_name,
                f"HTTP error {exc.response.status_code}",
                retryable=exc.response.status_code >= 500,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                self.provider_name, f"Network error: {exc!s}", retryable=True
            ) from exc
        # Twelve Data reports many failures in-body with HTTP 200.
        if isinstance(data, dict) and data.get("status") == "error":
            code = data.get("code")
            raise ProviderError(
                self.provider_name,
                str(data.get("message") or "Twelve Data error"),
                retryable=code == 429 or (isinstance(code, int) and code >= 500),
            )
        return data

    async def get_latest_price(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        *,
        provider_asset_id: str | None = None,
    ) -> MarketDataQuote:
        if asset_type not in self.supported_asset_types:
            raise ProviderError(
                self.provider_name,
                f"Twelve Data does not support asset type {asset_type}",
                retryable=False,
            )
        request_symbol = provider_asset_id or symbol
        data = await self._request("/quote", {"symbol": request_symbol})
        price = _parse_decimal(data.get("close"))
        if price is None:
            raise ProviderError(self.provider_name, f"No quote data for {symbol}", retryable=False)
        return MarketDataQuote(
            asset_symbol=symbol,
            asset_name=str(data.get("name") or symbol),
            asset_type=asset_type,
            provider=self.provider_name,
            provider_asset_id=request_symbol,
            price=price,
            quote_currency=str(data.get("currency") or quote_currency).upper(),
            market_timestamp=_parse_ts(data.get("datetime")),
            retrieved_at=datetime.now(UTC),
            data_frequency="intraday",
            data_status="live",
            open_price=_parse_decimal(data.get("open")),
            high_price=_parse_decimal(data.get("high")),
            low_price=_parse_decimal(data.get("low")),
            volume=_parse_decimal(data.get("volume")),
        )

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
                logger.warning("Twelve Data failed for %s: %s", symbol, exc.message)
        return results

    async def get_historical_prices(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> list[MarketDataQuote]:
        params: dict[str, str] = {"symbol": symbol, "interval": "1day"}
        if from_date:
            params["start_date"] = from_date.date().isoformat()
        if to_date:
            params["end_date"] = to_date.date().isoformat()
        data = await self._request("/time_series", params)
        values = data.get("values") or []
        results: list[MarketDataQuote] = []
        for row in values:
            price = _parse_decimal(row.get("close"))
            if price is None:
                continue
            results.append(
                MarketDataQuote(
                    asset_symbol=symbol,
                    asset_name=None,
                    asset_type=asset_type,
                    provider=self.provider_name,
                    provider_asset_id=symbol,
                    price=price,
                    quote_currency=quote_currency,
                    market_timestamp=_parse_ts(row.get("datetime")),
                    retrieved_at=datetime.now(UTC),
                    data_frequency="daily",
                    data_status="live",
                    open_price=_parse_decimal(row.get("open")),
                    high_price=_parse_decimal(row.get("high")),
                    low_price=_parse_decimal(row.get("low")),
                    volume=_parse_decimal(row.get("volume")),
                )
            )
        return sorted(results, key=lambda q: q.market_timestamp)

    async def get_exchange_rate(self, base_currency: str, quote_currency: str) -> ExchangeRateQuote:
        data = await self._request("/exchange_rate", {"from": base_currency, "to": quote_currency})
        rate = _parse_decimal(data.get("rate"))
        if rate is None:
            raise ProviderError(
                self.provider_name,
                f"No FX rate for {base_currency}/{quote_currency}",
                retryable=False,
            )
        return ExchangeRateQuote(
            base_currency=base_currency.upper(),
            quote_currency=quote_currency.upper(),
            rate=rate,
            provider=self.provider_name,
            rate_timestamp=_parse_ts(data.get("timestamp")),
            retrieved_at=datetime.now(UTC),
        )

    async def check_availability(self) -> bool:
        settings = get_settings()
        if not settings.market_data_provider_health_check_enabled:
            return bool(self._api_key)
        try:
            await self._request("/quote", {"symbol": "AAPL"})
            return True
        except ProviderError:
            return False

    async def resolve_symbol(self, symbol: str, asset_type: AssetType) -> str | None:
        data = await self._request("/symbol_search", {"symbol": symbol})
        results = data.get("data") or []
        if results:
            resolved = results[0].get("symbol")
            return str(resolved) if resolved else None
        return None
