"""Currency conversion service — converts amounts between currencies using stored rates."""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ExchangeRate


class CurrencyConversionService:
    """Convert amounts between currencies using stored exchange rates.

    Never hardcodes exchange rates — always looks up the most recent
    stored rate from the database.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def convert(
        self,
        amount: Decimal,
        base_currency: str,
        quote_currency: str,
    ) -> Decimal | None:
        """Convert an amount from base_currency to quote_currency.

        Returns None if no exchange rate is available.
        """
        if base_currency == quote_currency:
            return amount

        stmt = (
            select(ExchangeRate)
            .where(
                ExchangeRate.base_currency == base_currency.upper(),
                ExchangeRate.quote_currency == quote_currency.upper(),
            )
            .order_by(ExchangeRate.rate_timestamp.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        rate_record = result.scalar_one_or_none()

        if rate_record is None:
            return None

        converted = amount * rate_record.exchange_rate
        # Quantize to 4 decimal places for consistency with FinPath money format
        return converted.quantize(Decimal("0.0001"))

    async def get_rate(
        self,
        base_currency: str,
        quote_currency: str,
    ) -> Decimal | None:
        """Get the most recent exchange rate for a currency pair."""
        if base_currency == quote_currency:
            return Decimal("1")

        stmt = (
            select(ExchangeRate)
            .where(
                ExchangeRate.base_currency == base_currency.upper(),
                ExchangeRate.quote_currency == quote_currency.upper(),
            )
            .order_by(ExchangeRate.rate_timestamp.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        rate_record = result.scalar_one_or_none()
        return rate_record.exchange_rate if rate_record else None