"""Common provider interface for market data sources.

All providers must implement this interface so business logic can depend on
the abstraction rather than a specific vendor.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal


AssetType = Literal["equity", "etf", "crypto", "forex"]


@dataclass(frozen=True)
class MarketDataQuote:
    """Normalised market data quote returned by any provider."""

    asset_symbol: str
    asset_name: str | None
    asset_type: AssetType
    provider: str
    provider_asset_id: str | None
    price: Decimal
    quote_currency: str
    market_timestamp: datetime
    retrieved_at: datetime
    data_frequency: str = "intraday"
    data_status: str = "live"


@dataclass(frozen=True)
class ExchangeRateQuote:
    """Normalised exchange rate quote."""

    base_currency: str
    quote_currency: str
    rate: Decimal
    provider: str
    rate_timestamp: datetime
    retrieved_at: datetime


class ProviderError(Exception):
    """Raised when a provider request fails."""

    def __init__(self, provider: str, message: str, retryable: bool = False):
        self.provider = provider
        self.message = message
        self.retryable = retryable
        super().__init__(f"{provider}: {message}")


class MarketDataProvider(ABC):
    """Abstract base class for all market data providers."""

    provider_name: str
    supported_asset_types: set[AssetType]

    @abstractmethod
    async def get_latest_price(
        self, symbol: str, asset_type: AssetType, quote_currency: str = "INR"
    ) -> MarketDataQuote:
        """Fetch the latest price for a single symbol."""

    @abstractmethod
    async def get_multiple_prices(
        self, symbols: list[tuple[str, AssetType]], quote_currency: str = "INR"
    ) -> list[MarketDataQuote]:
        """Fetch latest prices for multiple symbols (batched where supported)."""

    @abstractmethod
    async def get_historical_prices(
        self,
        symbol: str,
        asset_type: AssetType,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> list[MarketDataQuote]:
        """Fetch historical price observations."""

    @abstractmethod
    async def get_exchange_rate(
        self, base_currency: str, quote_currency: str
    ) -> ExchangeRateQuote:
        """Fetch a currency conversion rate."""

    @abstractmethod
    async def check_availability(self) -> bool:
        """Return True if the provider is reachable and responding."""

    @abstractmethod
    async def resolve_symbol(
        self, symbol: str, asset_type: AssetType
    ) -> str | None:
        """Resolve a FinPath symbol to a provider-specific asset ID.

        Returns the provider's canonical identifier for the asset, or None
        if the symbol cannot be resolved.
        """