"""Historical data service — orchestrates historical price retrieval and storage."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.services.market_data.providers.base import MarketDataProvider
from app.services.market_data.repositories.historical_data_repository import (
    HistoricalDataRepository,
)
from app.services.market_data.services.price_validation_service import (
    PriceValidationService,
)

AssetTypeLiteral = Literal["equity", "etf", "crypto", "forex", "mutual_fund"]


class HistoricalDataService:
    """Fetch and store historical price observations from providers."""

    def __init__(
        self,
        provider: MarketDataProvider,
        repository: HistoricalDataRepository,
        validator: PriceValidationService | None = None,
    ) -> None:
        self.provider = provider
        self.repository = repository
        self.validator = validator or PriceValidationService()

    async def fetch_and_store(
        self,
        symbol: str,
        asset_type: AssetTypeLiteral,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> int:
        """Fetch historical prices from provider and store them.

        Returns the number of records stored.
        """
        quotes = await self.provider.get_historical_prices(
            symbol=symbol,
            asset_type=asset_type,
            quote_currency=quote_currency,
            from_date=from_date,
            to_date=to_date,
        )

        stored = 0
        for quote in quotes:
            is_valid, data_status, _ = self.validator.validate_quote(
                quote, check_staleness=False
            )
            if not is_valid:
                continue

            inserted = await self.repository.insert_price(
                asset_symbol=quote.asset_symbol,
                asset_type=quote.asset_type,
                provider=quote.provider,
                price=quote.price,
                quote_currency=quote.quote_currency,
                observation_timestamp=quote.market_timestamp,
                data_frequency=quote.data_frequency,
                open_price=quote.open_price,
                high_price=quote.high_price,
                low_price=quote.low_price,
                volume=quote.volume,
            )
            if inserted is not None:
                stored += 1
        return stored