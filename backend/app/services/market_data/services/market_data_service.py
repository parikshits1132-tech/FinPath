"""Market data service — orchestrates the price retrieval and storage pipeline."""

from __future__ import annotations

import logging
from datetime import datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import (
    MarketPrice,
)
from app.services.market_data.providers.alpha_vantage import AlphaVantageProvider
from app.services.market_data.providers.amfi import AmfiProvider
from app.services.market_data.providers.base import (
    ExchangeRateQuote,
    MarketDataProvider,
    MarketDataQuote,
    ProviderError,
)
from app.services.market_data.providers.coingecko import CoinGeckoProvider
from app.services.market_data.providers.exchange_rate import ExchangeRateProvider
from app.services.market_data.providers.finnhub import FinnhubProvider
from app.services.market_data.providers.twelvedata import TwelveDataProvider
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
from app.services.market_data.services.price_normalization_service import (
    PriceNormalizationService,
)
from app.services.market_data.services.price_validation_service import (
    PriceValidationService,
)

logger = logging.getLogger("finpath.market_data.service")
AssetTypeLiteral = Literal["equity", "etf", "crypto", "forex", "mutual_fund"]

#: Providers that can actually return a price for a held instrument. The base
#: set always participates; key-gated providers (Twelve Data, Finnhub) and the
#: opt-in AMFI NAV feed join only when configured, so refresh never reports a
#: failure each run for instruments bound to an unconfigured feed.
def _initial_price_providers() -> frozenset[str]:
    names = {"alpha_vantage", "coingecko", "frankfurter"}
    settings = get_settings()
    if settings.twelve_data_api_key:
        names.add("twelvedata")
    if settings.finnhub_api_key:
        names.add("finnhub")
    if settings.amfi_nav_enabled:
        names.add("amfi")
    return frozenset(names)


PRICE_PROVIDERS: frozenset[str] = _initial_price_providers()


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
        elif provider_name == "twelvedata":
            self._providers[provider_name] = TwelveDataProvider()
        elif provider_name == "finnhub":
            self._providers[provider_name] = FinnhubProvider()
        elif provider_name == "amfi":
            self._providers[provider_name] = AmfiProvider()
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
        *,
        provider_asset_id: str | None = None,
    ) -> MarketDataQuote | None:
        providers_to_try = (
            [provider_name] if provider_name else sorted(PRICE_PROVIDERS)
        )

        for pname in providers_to_try:
            provider = self._get_provider(pname)
            if provider is None:
                continue
            if asset_type not in provider.supported_asset_types:
                continue
            try:
                return await provider.get_latest_price(
                    symbol,
                    asset_type,
                    quote_currency,
                    provider_asset_id=provider_asset_id,
                )
            except ProviderError as exc:
                logger.warning("Provider %s failed for %s: %s", pname, symbol, exc.message)
                continue

        return None

    async def get_multiple_prices(
        self,
        symbols: list[tuple[str, AssetTypeLiteral]],
        provider_name: str | None = None,
        quote_currency: str = "INR",
        *,
        provider_asset_ids: dict[str, str] | None = None,
        fallback: bool = True,
    ) -> list[MarketDataQuote]:
        if not symbols:
            return []

        if provider_name:
            provider = self._get_provider(provider_name)
            supports_batch = bool(
                provider
                and all(at in provider.supported_asset_types for _, at in symbols)
            )
            if provider and supports_batch:
                try:
                    return await provider.get_multiple_prices(
                        symbols,
                        quote_currency,
                        provider_asset_ids=provider_asset_ids,
                    )
                except ProviderError as exc:
                    logger.warning(
                        "Batch fetch failed for %s: %s", provider_name, exc.message
                    )
                    if not fallback:
                        raise

        if not fallback:
            return []

        results: list[MarketDataQuote] = []
        ids = provider_asset_ids or {}
        for symbol, asset_type in symbols:
            quote = await self.get_latest_price(
                symbol,
                asset_type,
                provider_name,
                quote_currency,
                provider_asset_id=ids.get(symbol),
            )
            if quote:
                results.append(quote)

        return results

    async def store_price(self, quote: MarketDataQuote) -> MarketPrice | None:
        is_valid, data_status, rejection_reason = self.validator.validate_quote(quote)

        existing = await self.price_repo.get_latest_price(
            quote.asset_symbol, quote.asset_type, quote.provider
        )

        if existing and not self.validator.should_replace_existing(existing.price, quote):
            logger.info(
                "Keeping existing price for %s (new data rejected)", quote.asset_symbol
            )
            return existing

        # Never persist a missing or non-positive price for a symbol with no
        # stored price. Stale quotes are still stored (marked ``stale``) so
        # holdings show the latest available provider data with a freshness
        # warning instead of "unavailable" — nothing is ever presented as live
        # unless the provider genuinely supplies it fresh.
        if not is_valid and data_status != "stale" and existing is None:
            logger.warning(
                "Rejecting price for %s: %s", quote.asset_symbol, rejection_reason
            )
            return None

        return await self.price_repo.upsert_price(
            asset_symbol=quote.asset_symbol,
            asset_type=quote.asset_type,
            provider=quote.provider,
            price=quote.price,
            quote_currency=quote.quote_currency,
            market_timestamp=quote.market_timestamp,
            provider_asset_id=quote.provider_asset_id,
            data_status=data_status or "live",
            open_price=quote.open_price,
            high_price=quote.high_price,
            low_price=quote.low_price,
            volume=quote.volume,
        )

    async def get_historical_prices(
        self,
        symbol: str,
        asset_type: AssetTypeLiteral,
        provider_name: str,
        *,
        quote_currency: str = "INR",
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        provider_asset_id: str | None = None,
    ) -> list[MarketDataQuote]:
        """Fetch dated observations from one provider without fabricating any."""
        provider = self._get_provider(provider_name)
        if provider is None or asset_type not in provider.supported_asset_types:
            return []
        if isinstance(provider, CoinGeckoProvider):
            return await provider.get_historical_prices(
                symbol,
                asset_type,
                quote_currency,
                from_date=from_date,
                to_date=to_date,
                provider_asset_id=provider_asset_id,
            )
        return await provider.get_historical_prices(
            symbol,
            asset_type,
            quote_currency,
            from_date=from_date,
            to_date=to_date,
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
            open_price=quote.open_price,
            high_price=quote.high_price,
            low_price=quote.low_price,
            volume=quote.volume,
        )

    async def store_exchange_rate(self, rate: ExchangeRateQuote) -> None:
        await self.exchange_repo.upsert_rate(
            base_currency=rate.base_currency,
            quote_currency=rate.quote_currency,
            rate=rate.rate,
            provider=rate.provider,
            rate_timestamp=rate.rate_timestamp,
        )

    async def fetch_exchange_rate(
        self, base_currency: str, quote_currency: str
    ) -> ExchangeRateQuote:
        """Fetch a live FX rate and store it with provider provenance."""
        provider = self._get_provider("frankfurter")
        if not isinstance(provider, ExchangeRateProvider):
            raise ProviderError(
                "frankfurter", "Exchange-rate provider is not configured"
            )
        quote = await provider.get_exchange_rate(base_currency, quote_currency)
        await self.store_exchange_rate(quote)
        return quote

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