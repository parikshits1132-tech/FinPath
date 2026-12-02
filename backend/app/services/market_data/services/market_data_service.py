"""Market data service — orchestrates the price retrieval and storage pipeline."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import (
    Asset,
    AssetProviderMapping,
    ExchangeRate,
    HistoricalMarketPrice,
    MarketPrice,
    ProviderConfig,
    User,
)
from app.services.market_data.providers.base import (
    AssetType,
    ExchangeRateQuote,
    MarketDataProvider,
    MarketDataQuote,
    ProviderError,
)
from app.services.market_data.providers.alpha_vantage import AlphaVantageProvider
from app.services.market_data.providers.coingecko import CoinGeckoProvider
from app.services.market_data.providers.exchange_rate import ExchangeRateProvider
from app.services.market_data.repositories.exchange_rate_repository import (
    ExchangeRateRepository,
)
from app.services.market_data.repositories.historical_data_repository import (
    HistoricalDataRepository,
)
from app.services.market_data.repositories.market_price_repository import (
    MarketPriceRepository,
)
from app.services.market_data.services.currency_conversion_service import (
    CurrencyConversionService,
)
from app.services.market_data.services.historical_data_service import (
    HistoricalDataService,
)
from app.services.market_data.services.price_normalization_service import (
    PriceNormalizationService,
)
from app.services.market_data.services.price_validation_service import (
    PriceValidationService,
)

logger = logging.getLogger("finpath.market_data.service")
AssetTypeLiteral = Literal["equity", "etf", "crypto", "forex"]


class MarketDataService:
    """Orchestrates market data retrieval, validation, storage, and valuation."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.settings = get_settings()
        self.normalizer = PriceNormalizationService()
        self.validator = PriceValidationService()
        self.price_repo = MarketPriceRepository(session)
        self.historical_repo = HistoricalDataRepository(session)
        self.exchange_repo = ExchangeRateRepository(session)
        self.currency_service = CurrencyConversionService(session)

        # Provider registry — lazily initialized
        self._providers: dict[str, MarketDataProvider] = {}

    def _get_provider(self, provider_name: str) -> MarketDataProvider | None:
        if provider_name in self._providers:
            return self._providers[provider_name]

        if provider_name == "alpha_vantage":
            self._providers[provider_name] = AlphaVantageProvider()
        elif provider_name == "coingecko":
            self._providers[provider_name] = CoinGeckoProvider()
        elif provider_name == "frankfurter":
            self._providers[provider_name] = ExchangeRateProvider()
        else:
            logger.warning("Unknown provider: %s", provider_name)
            return None

        return self._providers[provider_name]

    async def get_latest_price(
        self,
        symbol: str,
        asset_type: AssetTypeLiteral,
        provider_name: str | None = None,
        quote_currency: str = "INR",
    ) -> MarketDataQuote | None:
        providers_to_try = [provider_name] if provider_name else ["alpha_vantage", "coingecko", "frankfurter"]

        for pname in providers_to_try:
            provider = self._get_provider(pname)
            if provider is None:
                continue
            if asset_type not in provider.supported_asset_types:
                continue
            try:
                return await provider.get_latest_price(symbol, asset_type, quote_currency)
            except ProviderError as exc:
                logger.warning("Provider %s failed for %s: %s", pname, symbol, exc.message)
                continue

        return None

    async def get_multiple_prices(
        self,
        symbols: list[tuple[str, AssetTypeLiteral]],
        provider_name: str | None = None,
        quote_currency: str = "INR",
    ) -> list[MarketDataQuote]:
        results: list[MarketDataQuote] = []

        if provider_name:
            provider = self._get_provider(provider_name)
            if provider and all(
                at in provider.supported_asset_types for _, at in symbols
            ):
                try:
                    return await provider.get_multiple_prices(symbols, quote_currency)
                except ProviderError as exc:
                    logger.warning("Batch fetch failed for %s: %s", provider_name, exc.message)

        for symbol, asset_type in symbols:
            quote = await self.get_latest_price(symbol, asset_type, provider_name, quote_currency)
            if quote:
                results.append(quote)

        return results

    async def store_price(self, quote: MarketDataQuote) -> MarketPrice | None:
        is_valid, data_status, rejection_reason = self.validator.validate_quote(quote)
        if not is_valid:
            logger.warning(
                "Rejecting price for %s: %s", quote.asset_symbol, rejection_reason
            )
            quote.data_status = data_status

        existing = await self.price_repo.get_latest_price(
            quote.asset_symbol, quote.asset_type, quote.provider
        )

        if existing and not self.validator.should_replace_existing(existing.price, quote):
            logger.info(
                "Keeping existing price for %s (new data rejected)", quote.asset_symbol
            )
            return existing

        return await self.price_repo.upsert_price(
            asset_symbol=quote.asset_symbol,
            asset_type=quote.asset_type,
            provider=quote.provider,
            price=quote.price,
            quote_currency=quote.quote_currency,
            market_timestamp=quote.market_timestamp,
            provider_asset_id=quote.provider_asset_id,
            data_status=quote.data_status,
        )

    async def store_historical_price(self, quote: MarketDataQuote) -> None:
        await self.historical_repo.insert_price(
            asset_symbol=quote.asset_symbol,
            asset_type=quote.asset_type,
            provider=quote.provider,
            price=quote.price,
            quote_currency=quote.quote_currency,
            observation_timestamp=quote.market_timestamp,
            data_frequency=quote.data_frequency,
        )

    async def store_exchange_rate(self, rate: ExchangeRateQuote) -> None:
        await self.exchange_repo.upsert_rate(
            base_currency=rate.base_currency,
            quote_currency=rate.quote_currency,
            rate=rate.rate,
            provider=rate.provider,
            rate_timestamp=rate.rate_timestamp,
        )

    async def refresh_provider_config(self) -> None:
        pass

    async def get_exchange_rate(
        self, base_currency: str, quote_currency: str
    ) -> Decimal | None:
        return await self.currency_service.get_rate(base_currency, quote_currency)

    async def convert_amount(
        self,
        amount: Decimal,
        base_currency: str,
        quote_currency: str,
    ) -> Decimal | None:
        return await self.currency_service.convert(amount, base_currency, quote_currency)

    async def check_provider_availability(self, provider_name: str) -> bool:
        provider = self._get_provider(provider_name)
        if provider is None:
            return False
        try:
            return await provider.check_availability()
        except Exception as exc:
            logger.warning("Provider %s availability check failed: %s", provider_name, exc)
            return False

    async def close_providers(self) -> None:
        for provider in self._providers.values():
            if hasattr(provider, "_close"):
                await provider._close()
        self._providers.clear()