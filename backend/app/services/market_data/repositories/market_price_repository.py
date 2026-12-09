"""Repository for market_prices table."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import MarketPrice

AssetType = Literal["equity", "etf", "crypto", "forex", "mutual_fund"]


class MarketPriceRepository:
    """CRUD operations for latest market prices."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert_price(
        self,
        *,
        asset_symbol: str,
        asset_type: AssetType,
        provider: str,
        price: Decimal,
        quote_currency: str,
        market_timestamp: datetime,
        provider_asset_id: str | None = None,
        data_status: str = "live",
        open_price: Decimal | None = None,
        high_price: Decimal | None = None,
        low_price: Decimal | None = None,
        volume: Decimal | None = None,
    ) -> MarketPrice:
        """Insert or update a market price (idempotent by unique constraint)."""
        asset_symbol = asset_symbol.strip().upper()
        stmt = select(MarketPrice).where(
            MarketPrice.asset_symbol == asset_symbol,
            MarketPrice.asset_type == asset_type,
            MarketPrice.provider == provider,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing:
            existing.price = price
            existing.quote_currency = quote_currency
            existing.market_timestamp = market_timestamp
            existing.data_status = data_status
            existing.open_price = open_price
            existing.high_price = high_price
            existing.low_price = low_price
            existing.volume = volume
            existing.retrieved_at = datetime.now(UTC)
            if provider_asset_id is not None:
                existing.provider_asset_id = provider_asset_id
            await self.session.flush()
            await self.session.refresh(existing)
            return existing

        price_record = MarketPrice(
            asset_symbol=asset_symbol,
            asset_type=asset_type,
            provider=provider,
            provider_asset_id=provider_asset_id,
            price=price,
            quote_currency=quote_currency,
            market_timestamp=market_timestamp,
            data_status=data_status,
            open_price=open_price,
            high_price=high_price,
            low_price=low_price,
            volume=volume,
        )
        self.session.add(price_record)
        await self.session.flush()
        await self.session.refresh(price_record)
        return price_record

    async def get_latest_price(
        self,
        asset_symbol: str,
        asset_type: AssetType,
        provider: str | None = None,
    ) -> MarketPrice | None:
        """Get the latest market price for a symbol (case-insensitive)."""
        stmt = select(MarketPrice).where(
            func.upper(MarketPrice.asset_symbol) == asset_symbol.strip().upper(),
            MarketPrice.asset_type == asset_type,
        )
        if provider:
            stmt = stmt.where(MarketPrice.provider == provider)
        stmt = stmt.order_by(MarketPrice.retrieved_at.desc())
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_prices_for_symbols(
        self,
        symbols: list[tuple[str, AssetType]],
        provider: str | None = None,
    ) -> list[MarketPrice]:
        """Get latest prices for multiple symbols."""
        if not symbols:
            return []
        conditions = []
        for sym, atype in symbols:
            conditions.append(
                (MarketPrice.asset_symbol == sym) & (MarketPrice.asset_type == atype)
            )
        stmt = select(MarketPrice).where(or_(*conditions))
        if provider:
            stmt = stmt.where(MarketPrice.provider == provider)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())