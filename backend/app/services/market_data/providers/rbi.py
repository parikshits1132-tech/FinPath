"""RBI Database on Indian Economy provider (placeholder/investigation).

RBI DBIE provides historical economic statistics but does not offer a general
purpose real-time market price API. This module documents the integration
contract and provides a stub for future dataset ingestion.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from app.services.market_data.providers.base import (
    AssetType,
    ExchangeRateQuote,
    MarketDataProvider,
    MarketDataQuote,
    ProviderError,
)


class RBIProvider(MarketDataProvider):
    """Stub for RBI Data on Indian Economy integration.

    No real-time market price API is assumed. Historical economic indicators
    can be ingested via downloadable datasets when a documented access
    mechanism is identified.
    """

    provider_name = "rbi_dbief"
    supported_asset_types = set()

    async def get_latest_price(
        self, symbol: str, asset_type: AssetType, quote_currency: str = "INR"
    ) -> MarketDataQuote:
        raise ProviderError(
            self.provider_name,
            "RBI does not provide real-time market prices",
            retryable=False,
        )

    async def get_multiple_prices(
        self, symbols: list[tuple[str, AssetType]], quote_currency: str = "INR"
    ) -> list[MarketDataQuote]:
        raise ProviderError(
            self.provider_name,
            "RBI does not provide real-time market prices",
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
            "Historical dataset ingestion not yet implemented",
            retryable=False,
        )

    async def get_exchange_rate(
        self, base_currency: str, quote_currency: str
    ) -> ExchangeRateQuote:
        raise ProviderError(
            self.provider_name,
            "RBI does not provide forex rates via this integration",
            retryable=False,
        )

    async def check_availability(self) -> bool:
        return False

    async def resolve_symbol(
        self, symbol: str, asset_type: AssetType
    ) -> str | None:
        return None