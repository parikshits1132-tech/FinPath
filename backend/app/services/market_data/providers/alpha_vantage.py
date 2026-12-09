"""Alpha Vantage market data provider.

Implements the MarketDataProvider interface using Alpha Vantage API.
API key is read from environment variable ALPHA_VANTAGE_API_KEY via settings.
Never logs or exposes the API key.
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

logger = logging.getLogger("finpath.market_data.alpha_vantage")

_FUNCTION_GLOBAL_QUOTE = "GLOBAL_QUOTE"
_FUNCTION_CRYPTO = "DIGITAL_CURRENCY_DAILY"
_FUNCTION_FX = "FX_DAILY"
_FUNCTION_TIME_SERIES = "TIME_SERIES_DAILY_ADJUSTED"


class AlphaVantageProvider(MarketDataProvider):
    """Alpha Vantage REST client for stocks, ETFs, forex, and crypto prices."""

    provider_name = "alpha_vantage"
    supported_asset_types = {"equity", "etf", "crypto", "forex"}

    def __init__(self, api_key: str | None = None) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.alpha_vantage_api_key
        self._base_url = "https://www.alphavantage.co/query"
        self._timeout = settings.market_data_request_timeout_seconds
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout)
        return self._client

    async def _request(self, params: dict[str, str]) -> dict[str, Any]:
        return await with_retry(
            lambda: self._request_once(params), provider=self.provider_name
        )

    async def _request_once(self, params: dict[str, str]) -> dict[str, Any]:
        if not self._api_key:
            raise ProviderError(
                self.provider_name,
                "Alpha Vantage API key not configured",
                retryable=False,
            )
        client = await self._get_client()
        try:
            response = await client.get(self._base_url, params={**params, "apikey": self._api_key})
            response.raise_for_status()
            data = cast(dict[str, Any], response.json())
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise ProviderError(
                    self.provider_name,
                    "Rate limit exceeded",
                    retryable=True,
                ) from exc
            raise ProviderError(
                self.provider_name,
                f"HTTP error {exc.response.status_code}",
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                self.provider_name,
                f"Network error: {exc!s}",
                retryable=True,
            ) from exc

        if "Error Message" in data:
            raise ProviderError(
                self.provider_name,
                data["Error Message"],
                retryable=False,
            )
        if "Note" in data:
            raise ProviderError(
                self.provider_name,
                data["Note"],
                retryable=True,
            )
        if "Information" in data:
            raise ProviderError(
                self.provider_name,
                data["Information"],
                retryable=True,
            )
        return data

    async def _close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _parse_price(self, value: str | None) -> Decimal | None:
        if value is None:
            return None
        try:
            return Decimal(str(value).strip())
        except (InvalidOperation, ValueError):
            return None

    async def get_latest_price(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        *,
        provider_asset_id: str | None = None,
    ) -> MarketDataQuote:
        request_symbol = provider_asset_id or symbol
        if asset_type == "crypto":
            data = await self._request({
                "function": _FUNCTION_CRYPTO,
                "symbol": request_symbol,
                "market": quote_currency,
            })
            time_series_key = "Time Series (Digital Currency Daily)"
            if time_series_key not in data:
                raise ProviderError(
                    self.provider_name,
                    f"No time series data for {symbol}",
                    retryable=False,
                )
            series = data[time_series_key]
            latest_date = max(series.keys())
            latest = series[latest_date]
            price_key = f"4a. close ({quote_currency})"
            price_raw = latest.get(price_key) or latest.get("4. close")
            price = self._parse_price(price_raw)
            if price is None:
                raise ProviderError(
                    self.provider_name,
                    f"Invalid price for {symbol}",
                    retryable=False,
                )
            name = data.get("Meta Data", {}).get("2. Digital Currency Name", symbol)
            return MarketDataQuote(
                asset_symbol=symbol,
                asset_name=name,
                asset_type=asset_type,
                provider=self.provider_name,
                provider_asset_id=symbol,
                price=price,
                quote_currency=quote_currency,
                market_timestamp=datetime.fromisoformat(latest_date).replace(tzinfo=UTC),
                retrieved_at=datetime.now(UTC),
                data_frequency="daily",
                data_status="live",
            )

        if asset_type == "forex":
            pair = request_symbol.replace("-", "").replace("/", "").upper()
            if len(pair) != 6 or not pair.isalpha():
                raise ProviderError(
                    self.provider_name,
                    f"Invalid forex pair '{symbol}'; expected a 6-letter pair such as USDINR",
                    retryable=False,
                )
            data = await self._request({
                "function": _FUNCTION_FX,
                "from_symbol": pair[:3],
                "to_symbol": pair[3:],
            })
            ts_key = "Time Series (FX Daily)"
            if ts_key not in data:
                raise ProviderError(
                    self.provider_name,
                    f"No FX data for {symbol}",
                    retryable=False,
                )
            series = data[ts_key]
            latest_date = max(series.keys())
            latest = series[latest_date]
            price = self._parse_price(latest.get("4. close"))
            if price is None:
                raise ProviderError(
                    self.provider_name,
                    f"Invalid FX rate for {symbol}",
                    retryable=False,
                )
            return MarketDataQuote(
                asset_symbol=symbol,
                asset_name=None,
                asset_type=asset_type,
                provider=self.provider_name,
                provider_asset_id=pair,
                price=price,
                quote_currency=pair[3:],
                market_timestamp=datetime.fromisoformat(latest_date).replace(tzinfo=UTC),
                retrieved_at=datetime.now(UTC),
                data_frequency="daily",
                data_status="live",
            )

        data = await self._request({
            "function": _FUNCTION_GLOBAL_QUOTE,
            "symbol": request_symbol,
        })
        quote = data.get("Global Quote")
        if not quote:
            raise ProviderError(
                self.provider_name,
                f"No quote data for {symbol}",
                retryable=False,
            )
        price = self._parse_price(quote.get("05. price"))
        if price is None:
            raise ProviderError(
                self.provider_name,
                f"Invalid price for {symbol}",
                retryable=False,
            )
        market_ts = quote.get("07. latest trading day")
        market_timestamp = datetime.now(UTC)
        if market_ts:
            with suppress(ValueError):
                market_timestamp = datetime.strptime(market_ts, "%Y-%m-%d").replace(
                    tzinfo=UTC
                )

        return MarketDataQuote(
            asset_symbol=symbol,
            asset_name=symbol,
            asset_type=asset_type,
            provider=self.provider_name,
            provider_asset_id=symbol,
            price=price,
            quote_currency=quote_currency,
            market_timestamp=market_timestamp,
            retrieved_at=datetime.now(UTC),
            data_frequency="intraday",
            data_status="live",
            open_price=self._parse_price(quote.get("02. open")),
            high_price=self._parse_price(quote.get("03. high")),
            low_price=self._parse_price(quote.get("04. low")),
            volume=self._parse_price(quote.get("06. volume")),
        )

    async def get_multiple_prices(
        self,
        symbols: list[tuple[str, AssetType]],
        quote_currency: str = "INR",
        *,
        provider_asset_ids: dict[str, str] | None = None,
    ) -> list[MarketDataQuote]:
        import asyncio

        ids = provider_asset_ids or {}
        results: list[MarketDataQuote] = []
        for sym, atype in symbols:
            try:
                quote = await self.get_latest_price(
                    sym,
                    atype,
                    quote_currency,
                    provider_asset_id=ids.get(sym),
                )
                results.append(quote)
            except ProviderError:
                logger.warning("Alpha Vantage failed for %s (%s)", sym, atype)
                continue
            await asyncio.sleep(0.2)
        return results

    async def get_historical_prices(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> list[MarketDataQuote]:
        if asset_type == "crypto":
            data = await self._request({
                "function": _FUNCTION_CRYPTO,
                "symbol": symbol,
                "market": quote_currency,
            })
            ts_key = "Time Series (Digital Currency Daily)"
        else:
            data = await self._request({
                "function": _FUNCTION_TIME_SERIES,
                "symbol": symbol,
                "outputsize": "full",
            })
            ts_key = "Time Series (Daily)"

        if ts_key not in data:
            raise ProviderError(
                self.provider_name,
                f"No historical data for {symbol}",
                retryable=False,
            )

        series = data[ts_key]
        results: list[MarketDataQuote] = []
        for date_str, values in series.items():
            try:
                obs_dt = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=UTC)
            except ValueError:
                continue
            if from_date and obs_dt < from_date:
                continue
            if to_date and obs_dt > to_date:
                continue

            if asset_type == "crypto":
                price_key = f"4a. close ({quote_currency})"
                price_raw = values.get(price_key) or values.get("4. close")
            else:
                price_raw = values.get("4. close") or values.get("5. adjusted close")
            price = self._parse_price(price_raw)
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
                    market_timestamp=obs_dt,
                    retrieved_at=datetime.now(UTC),
                    data_frequency="daily",
                    data_status="live",
                    open_price=self._parse_price(values.get("1. open")),
                    high_price=self._parse_price(values.get("2. high")),
                    low_price=self._parse_price(values.get("3. low")),
                    volume=self._parse_price(values.get("5. volume")),
                )
            )
        return sorted(results, key=lambda q: q.market_timestamp)

    async def get_exchange_rate(
        self, base_currency: str, quote_currency: str
    ) -> ExchangeRateQuote:
        data = await self._request({
            "function": _FUNCTION_FX,
            "from_symbol": base_currency,
            "to_symbol": quote_currency,
        })
        ts_key = "Time Series (FX Daily)"
        if ts_key not in data:
            raise ProviderError(
                self.provider_name,
                f"No FX data for {base_currency}/{quote_currency}",
                retryable=False,
            )
        series = data[ts_key]
        latest_date = max(series.keys())
        latest = series[latest_date]
        rate = self._parse_price(latest.get("4. close"))
        if rate is None:
            raise ProviderError(
                self.provider_name,
                f"Invalid rate for {base_currency}/{quote_currency}",
                retryable=False,
            )
        return ExchangeRateQuote(
            base_currency=base_currency,
            quote_currency=quote_currency,
            rate=rate,
            provider=self.provider_name,
            rate_timestamp=datetime.fromisoformat(latest_date).replace(tzinfo=UTC),
            retrieved_at=datetime.now(UTC),
        )

    async def check_availability(self) -> bool:
        settings = get_settings()
        if not settings.market_data_provider_health_check_enabled:
            # Do not burn a quota unit on a health check.
            return bool(self._api_key)
        try:
            await self.get_latest_price("IBM", "equity", "USD")
            return True
        except ProviderError:
            return False

    async def resolve_symbol(
        self, symbol: str, asset_type: AssetType
    ) -> str | None:
        try:
            await self.get_latest_price(symbol, asset_type)
            return symbol
        except ProviderError:
            return None

    async def __aenter__(self) -> AlphaVantageProvider:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self._close()
