"""Price validation service — validates provider responses before storage."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.core.config import get_settings
from app.services.market_data.providers.base import MarketDataQuote


class PriceValidationService:
    """Validate market data quotes for reasonableness and freshness."""

    def __init__(self) -> None:
        settings = get_settings()
        self.stale_threshold = timedelta(minutes=settings.market_data_stale_threshold_minutes)

    def validate_quote(
        self, quote: MarketDataQuote, *, check_staleness: bool = True
    ) -> tuple[bool, str | None, str | None]:
        """Validate a quote.

        Returns (is_valid, data_status, rejection_reason).
        If valid, data_status is 'live' and rejection_reason is None.
        If invalid, data_status indicates why and rejection_reason explains.

        ``check_staleness`` should be disabled when validating historical
        observations, which are expected to be older than the live staleness
        threshold.
        """
        # Check for missing or zero price
        if quote.price is None:
            return False, "unavailable", "Price is missing from provider response"
        if quote.price <= 0:
            return False, "error", "Price must be positive"

        # Check for stale data (only meaningful for live/intraday quotes)
        if check_staleness:
            age = datetime.now(UTC) - quote.market_timestamp
            if age > self.stale_threshold:
                return (
                    False,
                    "stale",
                    f"Price data is {age} old (threshold: {self.stale_threshold})",
                )

        # Check timestamp consistency
        if quote.retrieved_at < quote.market_timestamp:
            return False, "error", "Retrieved timestamp is before market timestamp"

        return True, "live", None

    def should_replace_existing(
        self, existing_price: Decimal | None, new_quote: MarketDataQuote
    ) -> bool:
        """Determine whether a new quote should replace an existing stored price.

        Never replaces a valid price with an invalid or incomplete response.
        """
        if existing_price is None:
            return True

        is_valid, _, _ = self.validate_quote(new_quote)
        return is_valid  # Never replace a valid price with an invalid one