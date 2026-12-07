"""Phase 6: Bulk and Historical Market Data Ingestion Handlers and Tests."""

from __future__ import annotations

import pytest
from datetime import datetime, UTC
from decimal import Decimal
from sqlalchemy import select
from app.db.models import HistoricalMarketPrice, ExchangeRate, EconomicIndicator
from tests.conftest import open_rls_session


@pytest.mark.asyncio
async def test_historical_market_prices_repository_idempotency() -> None:
    """Test idempotent insertion of historical market prices."""
    async with open_rls_session(None) as session:
        from app.services.market_data.repositories.historical_data_repository import (
            HistoricalDataRepository,
        )
        repo = HistoricalDataRepository(session)
        ts = datetime(2026, 1, 1, 0, 0, tzinfo=UTC)
        
        res1 = await repo.insert_price(
            asset_symbol="RELIANCE",
            asset_type="equity",
            provider="alpha_vantage",
            price=Decimal("2500.50"),
            quote_currency="INR",
            observation_timestamp=ts,
        )
        assert res1 is not None
        assert res1.price == Decimal("2500.50")

        # Re-running same observation should return None (no duplicate row)
        res2 = await repo.insert_price(
            asset_symbol="RELIANCE",
            asset_type="equity",
            provider="alpha_vantage",
            price=Decimal("2500.50"),
            quote_currency="INR",
            observation_timestamp=ts,
        )
        assert res2 is None
