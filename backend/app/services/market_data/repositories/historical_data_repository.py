"""Repository for historical_market_prices table."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import HistoricalMarketPrice

AssetType = Literal["equity", "etf", "crypto", "forex"]


class HistoricalDataRepository:
    """CRUD operations for historical market prices."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def insert_price(
        self,
        *,
        asset_symbol: str,
        asset_type: AssetType,
        provider: str,
        price: Decimal,
        quote_currency: str,
        observation_timestamp: datetime,
        data_frequency: str = "daily",
    ) -> HistoricalMarketPrice:
        """Insert a historical price observation (append-only)."""
        record = HistoricalMarketPrice(
            asset_symbol=asset_symbol,
            asset_type=asset_type,
            provider=provider,
            price=price,
            quote_currency=quote_currency,
            observation_timestamp=observation_timestamp,
            data_frequency=data_frequency,
        )
        self.session.add(record)
        await self.session.flush()
        await self.session.refresh(record)
        return record

    async def get_historical_prices(
        self,
        asset_symbol: str,
        asset_type: AssetType,
        provider: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        limit: int | None = None,
    ) -> list[HistoricalMarketPrice]:
        """Get historical prices for a symbol within a date range."""
        stmt = select(HistoricalMarketPrice).where(
            HistoricalMarketPrice.asset_symbol == asset_symbol,
            HistoricalMarketPrice.asset_type == asset_type,
        )
        if provider:
            stmt = stmt.where(HistoricalMarketPrice.provider == provider)
        if from_date:
            stmt = stmt.where(HistoricalMarketPrice.observation_timestamp >= from_date)
        if to_date:
            stmt = stmt.where(HistoricalMarketPrice.observation_timestamp <= to_date)
        stmt = stmt.order_by(HistoricalMarketPrice.observation_timestamp.asc())
        if limit:
            stmt = stmt.limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())