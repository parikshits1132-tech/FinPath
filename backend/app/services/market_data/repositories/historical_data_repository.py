"""Repository for historical_market_prices table."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import HistoricalMarketPrice

AssetType = Literal["equity", "etf", "crypto", "forex", "mutual_fund"]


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
        open_price: Decimal | None = None,
        high_price: Decimal | None = None,
        low_price: Decimal | None = None,
        volume: Decimal | None = None,
    ) -> HistoricalMarketPrice | None:
        """Insert a historical observation idempotently.

        Re-running an ingestion for the same symbol/provider/timestamp does not
        create a duplicate row; ``None`` is returned when the observation was
        already present.
        """
        asset_symbol = asset_symbol.strip().upper()
        stmt = (
            insert(HistoricalMarketPrice)
            .values(
                asset_symbol=asset_symbol,
                asset_type=asset_type,
                provider=provider,
                price=price,
                quote_currency=quote_currency,
                observation_timestamp=observation_timestamp,
                data_frequency=data_frequency,
                open_price=open_price,
                high_price=high_price,
                low_price=low_price,
                volume=volume,
            )
            .on_conflict_do_nothing(
                constraint="uq_historical_market_prices_observation"
            )
            .returning(HistoricalMarketPrice.id)
        )
        inserted_id = (await self.session.execute(stmt)).scalar_one_or_none()
        await self.session.flush()
        if inserted_id is None:
            return None
        record = (
            await self.session.execute(
                select(HistoricalMarketPrice).where(
                    HistoricalMarketPrice.id == inserted_id
                )
            )
        ).scalar_one()
        return record

    async def get_historical_prices(
        self,
        asset_symbol: str,
        asset_type: AssetType,
        provider: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        limit: int | None = None,
        offset: int = 0,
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
        if offset:
            stmt = stmt.offset(offset)
        if limit:
            stmt = stmt.limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())