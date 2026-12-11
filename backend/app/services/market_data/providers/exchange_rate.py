"""Exchange rate provider using open-source forex APIs.

Supports Frankfurter (no API key required) and ExchangeRate.host as fallbacks.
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

logger = logging.getLogger("finpath.market_data.exchange_rate")


class ExchangeRateProvider(MarketDataProvider):
    """Forex exchange rate provider using Frankfurter API (free, no key required)."""

    provider_name = "frankfurter"
    supported_asset_types = {"forex"}

    def __init__(self, api_key: str | None = None) -> None:
        settings = get_settings()
        self._api_key = api_key or settings.exchange_rate_api_key
        self._base_url = "https://api.frankfurter.dev/v1"
        self._timeout = settings.market_data_request_timeout_seconds
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=self._timeout, follow_redirects=True)
        return self._client

    async def _close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _parse_rate(self, value: float | str | None) -> Decimal | None:
        if value is None:
            return None
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError):
            return None

    async def _request(
        self, path: str, params: dict[str, str] | None = None
    ) -> dict[str, Any]:
        return await with_retry(
            lambda: self._request_once(path, params), provider=self.provider_name
        )

    async def _request_once(
        self, path: str, params: dict[str, str] | None = None
    ) -> dict[str, Any]:
        client = await self._get_client()
        try:
            response = await client.get(f"{self._base_url}{path}", params=params)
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
                retryable=True,
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderError(
                self.provider_name,
                f"Network error: {exc!s}",
                retryable=True,
            ) from exc

    async def get_latest_price(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        *,
        provider_asset_id: str | None = None,
    ) -> MarketDataQuote:
        """ExchangeRateProvider does not support get_latest_price directly."""
        raise ProviderError(
            self.provider_name,
            "Use get_exchange_rate instead of get_latest_price",
            retryable=False,
        )

    async def get_multiple_prices(
        self,
        symbols: list[tuple[str, AssetType]],
        quote_currency: str = "INR",
        *,
        provider_asset_ids: dict[str, str] | None = None,
    ) -> list[MarketDataQuote]:
        raise ProviderError(
            self.provider_name,
            "Use get_exchange_rate instead of get_multiple_prices",
            retryable=False,
        )

    async def get_historical_prices(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> list[MarketDataQuote]:
        raise ProviderError(
            self.provider_name,
            "Use get_exchange_rate for historical rates",
            retryable=False,
        )

    async def get_exchange_rate(
        self, base_currency: str, quote_currency: str
    ) -> ExchangeRateQuote:
        data = await self._request("/latest", params={"from": base_currency, "to": quote_currency})
        rates = data.get("rates", {})
        rate_raw = rates.get(quote_currency)
        if rate_raw is None:
            raise ProviderError(
                self.provider_name,
                f"No rate for {base_currency}/{quote_currency}",
                retryable=False,
            )
        rate = self._parse_rate(rate_raw)
        if rate is None:
            raise ProviderError(
                self.provider_name,
                f"Invalid rate for {base_currency}/{quote_currency}",
                retryable=False,
            )
        date_str = data.get("date")
        rate_timestamp = datetime.now(UTC)
        if date_str:
            try:
                from datetime import date as _date
                rate_timestamp = datetime.combine(
                    _date.fromisoformat(date_str), datetime.min.time()
                ).replace(tzinfo=UTC)
            except ValueError:
                pass
        return ExchangeRateQuote(
            base_currency=base_currency.upper(),
            quote_currency=quote_currency.upper(),
            rate=rate,
            provider=self.provider_name,
            rate_timestamp=rate_timestamp,
            retrieved_at=datetime.now(UTC),
        )

    async def check_availability(self) -> bool:
        try:
            await self.get_exchange_rate("USD", "INR")
            return True
        except ProviderError:
            return False

    async def resolve_symbol(
        self, symbol: str, asset_type: str
    ) -> str | None:
        return symbol

    async def __aenter__(self) -> ExchangeRateProvider:
        return self

    async def __aexit__(self, *args: object) -> None:
        await self._close()