"""Finnhub market data provider.

REST client for https://finnhub.io/api/v1 (quote + candles + symbol search).
Enabled only when ``FINNHUB_API_KEY`` is set. Finnhub quotes are denominated
in the instrument's trading currency; FinPath labels them with the caller's
requested quote currency like the other adapters, so only request the
currency the symbol actually trades in.
"""

from __future__ import annotations

import logging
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

logger = logging.getLogger("finpath.market_data.finnhub")


def _parse_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


class FinnhubProvider(MarketDataProvider):
    """Finnhub REST client (equities and ETFs)."""

    provider_name = "finnhub"
    supported_asset_types = {"equity", "etf"}

    def __init__(self, api_key: str | None = None) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.finnhub_api_key
        self._base_url = "https://finnhub.io/api/v1"
        self._timeout = settings.market_data_request_timeout_seconds
        self._client: httpx.AsyncClient | None = None

    def _require_key(self) -> str:
        if not self._api_key:
            raise ProviderError(
                self.provider_name,
                "FINNHUB_API_KEY is not configured",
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

    async def _request(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        return await with_retry(
            lambda: self._request_once(path, params), provider=self.provider_name
        )

    async def _request_once(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        token = self._require_key()
        client = await self._get_client()
        try:
            response = await client.get(
                f"{self._base_url}{path}", params={**params, "token": token}
            )
            response.raise_for_status()
            return cast(dict[str, Any], response.json())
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
                f"Finnhub does not support asset type {asset_type} in this adapter",
                retryable=False,
            )
        request_symbol = provider_asset_id or symbol
        data = await self._request("/quote", {"symbol": request_symbol})
        price = _parse_decimal(data.get("c"))
        if price is None:
            raise ProviderError(self.provider_name, f"No quote data for {symbol}", retryable=False)
        ts = data.get("t")
        market_ts = (
            datetime.fromtimestamp(int(ts), tz=UTC)
            if isinstance(ts, (int, float))
            else datetime.now(UTC)
        )
        return MarketDataQuote(
            asset_symbol=symbol,
            asset_name=None,
            asset_type=asset_type,
            provider=self.provider_name,
            provider_asset_id=request_symbol,
            price=price,
            quote_currency=quote_currency,
            market_timestamp=market_ts,
            retrieved_at=datetime.now(UTC),
            data_frequency="intraday",
            data_status="live",
            open_price=_parse_decimal(data.get("o")),
            high_price=_parse_decimal(data.get("h")),
            low_price=_parse_decimal(data.get("l")),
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
                logger.warning("Finnhub failed for %s: %s", symbol, exc.message)
        return results

    async def get_historical_prices(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> list[MarketDataQuote]:
        end = to_date or datetime.now(UTC)
        start = from_date or datetime.fromtimestamp(end.timestamp() - 365 * 86400, tz=UTC)
        data = await self._request(
            "/stock/candle",
            {
                "symbol": symbol,
                "resolution": "D",
                "from": int(start.timestamp()),
                "to": int(end.timestamp()),
            },
        )
        if data.get("s") != "ok":
            return []
        closes = data.get("c") or []
        opens = data.get("o") or []
        highs = data.get("h") or []
        lows = data.get("l") or []
        volumes = data.get("v") or []
        stamps = data.get("t") or []
        results: list[MarketDataQuote] = []
        for i, ts in enumerate(stamps):
            price = _parse_decimal(closes[i]) if i < len(closes) else None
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
                    market_timestamp=datetime.fromtimestamp(int(ts), tz=UTC),
                    retrieved_at=datetime.now(UTC),
                    data_frequency="daily",
                    data_status="live",
                    open_price=_parse_decimal(opens[i]) if i < len(opens) else None,
                    high_price=_parse_decimal(highs[i]) if i < len(highs) else None,
                    low_price=_parse_decimal(lows[i]) if i < len(lows) else None,
                    volume=_parse_decimal(volumes[i]) if i < len(volumes) else None,
                )
            )
        return results

    async def get_exchange_rate(self, base_currency: str, quote_currency: str) -> ExchangeRateQuote:
        raise ProviderError(
            self.provider_name,
            "Finnhub FX is not enabled in this adapter; use frankfurter",
            retryable=False,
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
        data = await self._request("/search", {"q": symbol})
        results = data.get("result") or []
        if results:
            resolved = results[0].get("symbol")
            return str(resolved) if resolved else None
        return None
