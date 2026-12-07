"""RBI Database on Indian Economy provider (placeholder/investigation).

RBI DBIE provides historical economic statistics but does not offer a general
purpose real-time market price API. This module documents the integration
contract and provides a stub for future dataset ingestion.
"""

from __future__ import annotations

from datetime import datetime

from app.services.market_data.providers.base import (
    AssetType,
    ExchangeRateQuote,
    MarketDataProvider,
    MarketDataQuote,
    ProviderError,
)

#: Datasets published through RBI's Database on Indian Economy (DBIE).
#: DBIE is a historical statistics portal, not a real-time price API. Ingestion
#: is file/CSV based and records dataset, unit, frequency, observation date and
#: retrieval date with every observation.
RBI_DATASETS: dict[str, dict[str, str]] = {
    "RBI_DBIE_FOREX": {
        "name": "Reference rate / foreign exchange rates",
        "unit": "INR per unit of foreign currency",
        "frequency": "daily",
        "access": "DBIE downloadable dataset; no public real-time REST API",
    },
    "RBI_DBIE_CPI": {
        "name": "Consumer price index",
        "unit": "index",
        "frequency": "monthly",
        "access": "DBIE downloadable dataset",
    },
    "RBI_DBIE_POLICY_RATE": {
        "name": "Policy repo rate",
        "unit": "percent per annum",
        "frequency": "event-based",
        "access": "DBIE downloadable dataset",
    },
}


class RBIProvider(MarketDataProvider):
    """Documented RBI DBIE integration boundary.

    No real-time market price API is assumed. The provider exposes dataset
    metadata so the ingestion job can persist historical observations with
    dataset ID, units, frequency, observation date and retrieval timestamp.
    """

    provider_name = "rbi_dbief"
    supported_asset_types = set()

    @staticmethod
    def available_datasets() -> dict[str, dict[str, str]]:
        """Return documented DBIE dataset metadata (no network call)."""
        return {key: dict(value) for key, value in RBI_DATASETS.items()}

    async def get_latest_price(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        *,
        provider_asset_id: str | None = None,
    ) -> MarketDataQuote:
        raise ProviderError(
            self.provider_name,
            "RBI does not provide real-time market prices",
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