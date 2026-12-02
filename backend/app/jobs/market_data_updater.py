"""Background job for scheduled market data updates.

Identifies active portfolio holdings, fetches prices from appropriate providers,
validates and stores them, and tracks success/failure. Designed to run as a
periodic task without requiring Kafka, Airflow, or other infrastructure.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import Asset, AssetProviderMapping, User
from app.services.market_data.providers.base import AssetType
from app.services.market_data.services.market_data_service import MarketDataService

logger = logging.getLogger("finpath.market_data.job")
AssetTypeLiteral = Literal["equity", "etf", "crypto", "forex"]


class MarketDataUpdater:
    """Scheduled price update job with idempotent processing and error isolation."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.settings = get_settings()

    async def run_full_refresh(self) -> dict:
        """Run a full price refresh for all users' portfolio holdings.

        Returns a summary of results.
        """
        settings = self.settings
        service = MarketDataService(self.session)

        try:
            # Identify users with assets that have symbols
            stmt = select(Asset).where(Asset.asset_symbol.is_not(None))
            result = await self.session.execute(stmt)
            assets = result.scalars().all()

            total = 0
            success = 0
            failed = 0

            for asset in assets:
                total += 1
                symbol = asset.asset_symbol
                asset_type = asset.asset_type or "equity"

                try:
                    quote = await service.get_latest_price(
                        symbol=symbol,
                        asset_type=asset_type,
                        quote_currency="INR",
                    )
                    if quote:
                        await service.store_price(quote)
                        success += 1
                        logger.info(
                            "Updated price for %s (%s): %s %s",
                            symbol, asset_type, quote.price, quote.quote_currency,
                        )
                    else:
                        failed += 1
                        logger.warning("No price returned for %s (%s)", symbol, asset_type)
                except Exception as exc:
                    failed += 1
                    logger.exception("Failed to update price for %s: %s", symbol, exc)

            await service.close_providers()

            return {
                "total": total,
                "success": success,
                "failed": failed,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        finally:
            await service.close_providers()

    async def refresh_user_portfolio(
        self,
        user_id: str,
    ) -> dict:
        """Refresh prices for a specific user's portfolio holdings."""
        from uuid import UUID

        settings = self.settings
        service = MarketDataService(self.session)

        try:
            uid = UUID(user_id)
            stmt = select(Asset).where(Asset.user_id == uid, Asset.asset_symbol.is_not(None))
            result = await self.session.execute(stmt)
            assets = result.scalars().all()

            total = 0
            success = 0
            failed = 0

            for asset in assets:
                total += 1
                symbol = asset.asset_symbol
                asset_type = asset.asset_type or "equity"

                try:
                    quote = await service.get_latest_price(
                        symbol=symbol,
                        asset_type=asset_type,
                        quote_currency="INR",
                    )
                    if quote:
                        await service.store_price(quote)
                        success += 1
                    else:
                        failed += 1
                except Exception as exc:
                    failed += 1
                    logger.exception("Failed to update price for %s: %s", symbol, exc)

            await service.close_providers()

            return {
                "user_id": user_id,
                "total": total,
                "success": success,
                "failed": failed,
                "timestamp": datetime.now(UTC).isoformat(),
            }
        finally:
            await service.close_providers()