"""Repository for exchange_rates table."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ExchangeRate


class ExchangeRateRepository:
    """CRUD operations for exchange rates."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_rate(
        self,
        *,
        base_currency: str,
        quote_currency: str,
        rate: Decimal,
        provider: str,
        rate_timestamp: datetime,
    ) -> ExchangeRate:
        """Insert or update an exchange rate (idempotent by unique constraint)."""
        stmt = select(ExchangeRate).where(
            ExchangeRate.base_currency == base_currency,
            ExchangeRate.quote_currency == quote_currency,
            ExchangeRate.rate_timestamp == rate_timestamp,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.exchange_rate = rate
            existing.provider = provider
            existing.retrieved_at = datetime.now(UTC)
            await self.session.flush()
            await self.session.refresh(existing)
            return existing

        rate_record = ExchangeRate(
            base_currency=base_currency,
            quote_currency=quote_currency,
            exchange_rate=rate,
            provider=provider,
            rate_timestamp=rate_timestamp,
        )
        self.session.add(rate_record)
        await self.session.flush()
        await self.session.refresh(rate_record)
        return rate_record

    async def get_latest_rate(
        self,
        base_currency: str,
        quote_currency: str,
    ) -> ExchangeRate | None:
        """Get the most recent exchange rate for a currency pair."""
        stmt = (
            select(ExchangeRate)
            .where(
                ExchangeRate.base_currency == base_currency,
                ExchangeRate.quote_currency == quote_currency,
            )
            .order_by(ExchangeRate.rate_timestamp.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()