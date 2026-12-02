"""CoinGecko market data provider for cryptocurrency prices."""

from __future__ import annotations

import httpx
import logging
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation

from app.core.config import get_settings
from app.services.market_data.providers.base import (
    AssetType,
    ExchangeRateQuote,
    MarketDataProvider,
    MarketDataQuote,
    ProviderError,
)

logger = logging.getLogger("finpath.market_data.coingecko")


class CoinGeckoProvider(MarketDataProvider):
    """CoinGecko REST client for cryptocurrency prices and market data."""

    provider_name = "coingecko"
    supported_asset_types = {"crypto"}

    _SYMBOL_TO_ID: dict[str, str] = {
        "btc": "bitcoin",
        "eth": "ethereum",
        "usdt": "tether",
        "bnb": "binancecoin",
        "sol": "solana",
        "xrp": "ripple",
        "ada": "cardano",
        "doge": "dogecoin",
        "dot": "polkadot",
        "matic": "polygon",
        "avax": "avalanche-2",
        "atom": "cosmos",
        "link": "chainlink",
        "ltc": "litecoin",
        "trx": "tron",
    }

    def __init__(self, api_key: str | None = None) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.coingecko_api_key
        self._base_url = "https://api.coingecko.com/api/v3"
        self._timeout = settings.market_data_request_timeout_seconds
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            headers: dict[str, str] = {}
            if self._api_key:
                headers["x-cg-demo-api-key"] = self._api_key
            self._client = httpx.AsyncClient(timeout=self._timeout, headers=headers)
        return self._client

    async def _close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _resolve_coin_id(self, symbol: str) -> str:
        symbol_lower = symbol.lower().strip()
        if symbol_lower in self._SYMBOL_TO_ID:
            return self._SYMBOL_TO_ID[symbol_lower]
        return symbol_lower

    def _parse_price(self, value: float | str | None) -> Decimal | None:
        if value is None:
            return None
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            return None

    async def _request(self, path: str, params: dict | None = None) -> dict:
        client = await self._get_client()
        try:
            response = await client.get(f"{self._base_url}{path}", params=params)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise ProviderError(self.provider_name, "Rate limit exceeded", retryable=True) from exc
            if exc.response.status_code == 404:
                raise ProviderError(self.provider_name, "Resource not found", retryable=False) from exc
            raise ProviderError(self.provider_name, f"HTTP error {exc.response.status_code}", retryable=True) from exc
        except httpx.RequestError as exc:
            raise ProviderError(self.provider_name, f"Network error: {exc!s}", retryable=True) from exc

    async def get_latest_price(
        self, symbol: str, asset_type: AssetType, quote_currency: str = "INR"
    ) -> MarketDataQuote:
        if asset_type != "crypto":
            raise ProviderError(
                self.provider_name,
                f"CoinGecko only supports crypto assets, got {asset_type}",
                retryable=False,
            )

        coin_id = self._resolve_coin_id(symbol)
        vs_currency = quote_currency.lower()

        data = await self._request(
            f"/coins/{coin_id}",
            params={"localization": "false", "tickers": "false", "community_data": "false", "developer_data": "false"},
        )

        market_data = data.get("market_data", {})
        current_price = market_data.get("current_price", {})
        price_raw = current_price.get(vs_currency)

        if price_raw is None:
            raise ProviderError(
                self.provider_name,
                f"No price data for {coin_id} in {vs_currency}",
                retryable=False,
            )

        price = self._parse_price(price_raw)
        if price is None:
            raise ProviderError(
                self.provider_name,
                f"Invalid price for {coin_id}",
                retryable=False,
            )

        name = data.get("name", symbol)
        return MarketDataQuote(
            asset_symbol=symbol.upper(),
            asset_name=name,
            asset_type=asset_type,
            provider=self.provider_name,
            provider_asset_id=coin_id,
            price=price,
            quote_currency=vs_currency.upper(),
            market_timestamp=datetime.now(UTC),
            retrieved_at=datetime.now(UTC),
            data_frequency="intraday",
            data_status="live",
        )

    async def get_multiple_prices(
        self, symbols: list[tuple[str, AssetType]], quote_currency: str = "INR"
    ) -> list[MarketDataQuote]:
        vs_currency = quote_currency.lower()
        coin_ids = []
        symbol_map: dict[str, str] = {}

        for sym, _ in symbols:
            cid = self._resolve_coin_id(sym)
            coin_ids.append(cid)
            symbol_map[cid] = sym

        ids_param = ",".join(coin_ids)
        data = await self._request(
            "/simple/price",
            params={
                "ids": ids_param,
                "vs_currencies": vs_currency,
                "include_last_updated_at": "true",
            },
        )

        results: list[MarketDataQuote] = []
        for cid in coin_ids:
            entry = data.get(cid, {})
            price_raw = entry.get(vs_currency)
            last_updated = entry.get("last_updated_at")

            if price_raw is None:
                logger.warning("CoinGecko: no price for %s (%s)", symbol_map.get(cid, cid), cid)
                continue

            price = self._parse_price(price_raw)
            if price is None:
                continue

            market_ts = datetime.now(UTC)
            if last_updated:
                try:
                    market_ts = datetime.fromtimestamp(int(last_updated), tz=UTC)
                except (ValueError, OSError, TypeError):
                    pass

            results.append(
                MarketDataQuote(
                    asset_symbol=symbol_map.get(cid, cid).upper(),
                    asset_name=None,
                    asset_type="crypto",
                    provider=self.provider_name,
                    provider_asset_id=cid,
                    price=price,
                    quote_currency=vs_currency.upper(),
                    market_timestamp=market_ts,
                    retrieved_at=datetime.now(UTC),
                    data_frequency="intraday",
                    data_status="live",
                )
            )
        return results

    async def get_historical_prices(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> list[MarketDataQuote]:
        if asset_type != "crypto":
            raise ProviderError(
                self.provider_name,
                f"CoinGecko only supports crypto assets, got {asset_type}",
                retryable=False,
            )

        coin_id = self._resolve_coin_id(symbol)
        vs_currency = quote_currency.lower()

        from datetime import timedelta
        params: dict[str, str] = {"vs_currency": vs_currency}
        if from_date:
            params["from"] = str(int(from_date.timestamp()))
        if to_date:
            params["to"] = str(int(to_date.timestamp()))

        if not from_date and not to_date:
            params["from"] = str(int((datetime.now(UTC) - timedelta(days=30)).timestamp()))
            params["to"] = str(int(datetime.now(UTC).timestamp()))

        data = await self._request(f"/coins/{coin_id}/market_chart/range", params=params)

        prices = data.get("prices", [])
        results: list[MarketDataQuote] = []
        for ts_ms, price_raw in prices:
            try:
                obs_dt = datetime.fromtimestamp(ts_ms / 1000, tz=UTC)
            except (ValueError, OSError, TypeError):
                continue
            price = self._parse_price(price_raw)
            if price is None:
                continue
            results.append(
                MarketDataQuote(
                    asset_symbol=symbol.upper(),
                    asset_name=None,
                    asset_type=asset_type,
                    provider=self.provider_name,
                    provider_asset_id=coin_id,
                    price=price,
                    quote_currency=vs_currency.upper(),
                    market_timestamp=obs_dt,
                    retrieved_at=datetime.now(UTC),
                    data_frequency="daily",
                    data_status="live",
                )
            )
        return sorted(results, key=lambda q: q.market_timestamp)

    async def get_exchange_rate(
        self, base_currency: str, quote_currency: str
    ) -> ExchangeRateQuote:
        vs_currency = quote_currency.lower()
        data = await self._request(
            "/simple/price",
            params={"ids": base_currency.lower(), "vs_currencies": vs_currency},
        )

        entry = data.get(base_currency.lower(), {})
        rate_raw = entry.get(vs_currency)
        if rate_raw is None:
            raise ProviderError(
                self.provider_name,
                f"No rate for {base_currency}/{quote_currency}",
                retryable=False,
            )

        rate = self._parse_price(rate_raw)
        if rate is None:
            raise ProviderError(
                self.provider_name,
                f"Invalid rate for {base_currency}/{quote_currency}",
                retryable=False,
            )

        return ExchangeRateQuote(
            base_currency=base_currency.upper(),
            quote_currency=quote_currency.upper(),
            rate=rate,
            provider=self.provider_name,
            rate_timestamp=datetime.now(UTC),
            retrieved_at=datetime.now(UTC),
        )

    async def check_availability(self) -> bool:
        try:
            await self.get_latest_price("bitcoin", "crypto", "usd")
            return True
        except ProviderError:
            return False

    async def resolve_symbol(
        self, symbol: str, asset_type: AssetType
    ) -> str | None:
        if asset_type != "crypto":
            return None
        coin_id = self._resolve_coin_id(symbol)
        try:
            await self._request(f"/coins/{coin_id}", params={"localization": "false"})
            return coin_id
        except ProviderError:
            return None

    async def __aenter__(self) -> "CoinGeckoProvider":
        return self

    async def __aexit__(self, *args) -> None:
        await self._close()