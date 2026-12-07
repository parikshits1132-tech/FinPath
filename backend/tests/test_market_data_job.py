"""Tests for MarketDataUpdater error isolation and per-user refresh."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from app.db.models import Asset
from app.jobs.market_data_updater import MarketDataUpdater
from app.services.market_data.providers.base import MarketDataQuote, ProviderError
from app.services.market_data.services.market_data_service import MarketDataService
from tests.conftest import open_rls_session, register_and_login


def _quote(symbol: str) -> MarketDataQuote:
    now = datetime.now(UTC)
    return MarketDataQuote(
        asset_symbol=symbol,
        asset_name=None,
        asset_type="equity",
        provider="alpha_vantage",
        provider_asset_id=symbol,
        price=Decimal("100.00"),
        quote_currency="INR",
        market_timestamp=now - timedelta(minutes=1),
        retrieved_at=now,
    )


async def test_refresh_user_portfolio_isolates_failures(
    client, monkeypatch
) -> None:
    user_id, _ = await register_and_login(client, "mdjob@example.com")

    async with open_rls_session(user_id) as session:
        for sym in ("GOOD", "BAD"):
            session.add(
                Asset(
                    user_id=user_id,
                    name=sym,
                    asset_class="other",
                    current_value=Decimal("0"),
                    currency="INR",
                    valuation_date=date.today(),
                    asset_symbol=sym,
                    asset_type="equity",
                )
            )
        await session.flush()

    async def fake_get_latest_price(
        self,
        symbol,
        asset_type,
        provider_name=None,
        quote_currency="INR",
        *,
        provider_asset_id=None,
    ):
        if symbol == "GOOD":
            return _quote("GOOD")
        raise ProviderError("alpha_vantage", "boom", retryable=True)

    monkeypatch.setattr(
        MarketDataService, "get_latest_price", fake_get_latest_price
    )

    async with open_rls_session(user_id) as session:
        updater = MarketDataUpdater(session)
        result = await updater.refresh_user_portfolio(str(user_id))

    assert result["total"] == 2
    assert result["success"] == 1
    assert result["failed"] == 1
    assert "timestamp" in result