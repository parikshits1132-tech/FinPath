"""Currency conversion service — converts amounts between currencies using stored rates."""

from __future__ import annotations

from datetime import datetime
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
        *,
        as_of: datetime | None = None,
    ) -> Decimal | None:
        """Convert an amount from base_currency to quote_currency.

        When ``as_of`` is supplied, only rates observed on or before that
        moment are eligible (historical valuation). Returns None if no stored
        rate is available — FinPath never invents a rate.
        """
        if base_currency == quote_currency:
            return amount

        rate = await self.get_rate(base_currency, quote_currency, as_of=as_of)
        if rate is None:
            return None

        converted = amount * rate
        # Quantize to 4 decimal places for consistency with FinPath money format
        return converted.quantize(Decimal("0.0001"))

    async def get_rate(
        self,
        base_currency: str,
        quote_currency: str,
        *,
        as_of: datetime | None = None,
    ) -> Decimal | None:
        """Get the most recent exchange rate for a currency pair.

        Direct rates are preferred. If only the inverse pair is stored, the
        inverse is derived from it (still a stored observation, never a
        hardcoded value).
        """
        base = base_currency.upper()
        quote = quote_currency.upper()
        if base == quote:
            return Decimal("1")

        direct = await self._latest_rate(base, quote, as_of)
        if direct is not None:
            return direct

        inverse = await self._latest_rate(quote, base, as_of)
        if inverse is not None and inverse > 0:
            return Decimal("1") / inverse
        return None

    async def _latest_rate(
        self, base: str, quote: str, as_of: datetime | None
    ) -> Decimal | None:
        stmt = select(ExchangeRate).where(
            ExchangeRate.base_currency == base,
            ExchangeRate.quote_currency == quote,
        )
        if as_of is not None:
            stmt = stmt.where(ExchangeRate.rate_timestamp <= as_of)
        stmt = stmt.order_by(ExchangeRate.rate_timestamp.desc()).limit(1)
        rate_record = (await self.session.execute(stmt)).scalar_one_or_none()
        return rate_record.exchange_rate if rate_record else None

    async def get_rate_record(
        self,
        base_currency: str,
        quote_currency: str,
        *,
        as_of: datetime | None = None,
    ) -> ExchangeRate | None:
        """Return the rate row used for a conversion, including provenance."""
        base = base_currency.upper()
        quote = quote_currency.upper()
        if base == quote:
            return None
        stmt = select(ExchangeRate).where(
            ExchangeRate.base_currency == base,
            ExchangeRate.quote_currency == quote,
        )
        if as_of is not None:
            stmt = stmt.where(ExchangeRate.rate_timestamp <= as_of)
        stmt = stmt.order_by(ExchangeRate.rate_timestamp.desc()).limit(1)
        return (await self.session.execute(stmt)).scalar_one_or_none()