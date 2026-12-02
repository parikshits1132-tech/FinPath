"""Price normalization service — converts provider quotes to internal format."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from app.db.models import AssetType
from app.services.market_data.providers.base import (
    ExchangeRateQuote,
    MarketDataQuote,
)


class PriceNormalizationService:
    """Normalise provider-specific responses into a common internal format."""

    def normalize_quote(self, quote: MarketDataQuote) -> dict:
        """Convert a MarketDataQuote to a plain dict for storage/API."""
        return {
            "asset_symbol": quote.asset_symbol,
            "asset_name": quote.asset_name,
            "asset_type": quote.asset_type,
            "provider": quote.provider,
            "provider_asset_id": quote.provider_asset_id,
            "price": quote.price,
            "quote_currency": quote.quote_currency,
            "market_timestamp": quote.market_timestamp,
            "retrieved_at": quote.retrieved_at,
            "data_frequency": quote.data_frequency,
            "data_status": quote.data_status,
        }

    def normalize_exchange_rate(self, rate: ExchangeRateQuote) -> dict:
        """Convert an ExchangeRateQuote to a plain dict for storage/API."""
        return {
            "base_currency": rate.base_currency,
            "quote_currency": rate.quote_currency,
            "exchange_rate": rate.rate,
            "provider": rate.provider,
            "rate_timestamp": rate.rate_timestamp,
            "retrieved_at": rate.retrieved_at,
        }

    def validate_quote(self, quote: MarketDataQuote) -> list[str]:
        """Return list of validation issues (empty if valid)."""
        issues: list[str] = []
        if quote.price is None or quote.price <= 0:
            issues.append("price must be positive")
        if not quote.asset_symbol:
            issues.append("asset_symbol is required")
        if not quote.provider:
            issues.append("provider is required")
        if not quote.quote_currency:
            issues.append("quote_currency is required")
        if quote.market_timestamp.tzinfo is None:
            issues.append("market_timestamp must be timezone-aware (UTC)")
        if quote.retrieved_at.tzinfo is None:
            issues.append("retrieved_at must be timezone-aware (UTC)")
        return issues