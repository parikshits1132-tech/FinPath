"""Deterministic tests for market data repositories."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.services.market_data.repositories.exchange_rate_repository import (
    ExchangeRateRepository,
)
from app.services.market_data.repositories.historical_data_repository import (
    HistoricalDataRepository,
)
from app.services.market_data.repositories.market_price_repository import (
    MarketPriceRepository,
)
from tests.conftest import open_rls_session


async def test_market_price_upsert_is_idempotent() -> None:
    async with open_rls_session(None) as session:
        repo = MarketPriceRepository(session)
        first = await repo.upsert_price(
            asset_symbol="IDEM",
            asset_type="equity",
            provider="alpha_vantage",
            price=Decimal("100.00"),
            quote_currency="INR",
            market_timestamp=datetime.now(UTC),
        )
        second = await repo.upsert_price(
            asset_symbol="IDEM",
            asset_type="equity",
            provider="alpha_vantage",
            price=Decimal("120.00"),
            quote_currency="INR",
            market_timestamp=datetime.now(UTC),
        )
        assert first.id == second.id
        latest = await repo.get_latest_price("IDEM", "equity", "alpha_vantage")
        assert latest is not None
        assert latest.price == Decimal("120.00")


async def test_get_prices_for_multiple_symbols() -> None:
    async with open_rls_session(None) as session:
        repo = MarketPriceRepository(session)
        for sym in ("AAA", "BBB", "CCC"):
            await repo.upsert_price(
                asset_symbol=sym,
                asset_type="equity",
                provider="alpha_vantage",
                price=Decimal("10.00"),
                quote_currency="INR",
                market_timestamp=datetime.now(UTC),
            )
        rows = await repo.get_prices_for_symbols([("AAA", "equity"), ("CCC", "equity")])
        assert {r.asset_symbol for r in rows} == {"AAA", "CCC"}


async def test_exchange_rate_upsert_idempotent_by_timestamp() -> None:
    async with open_rls_session(None) as session:
        repo = ExchangeRateRepository(session)
        ts = datetime.now(UTC)
        a = await repo.upsert_rate(
            base_currency="USD",
            quote_currency="INR",
            rate=Decimal("88.0"),
            provider="frankfurter",
            rate_timestamp=ts,
        )
        b = await repo.upsert_rate(
            base_currency="USD",
            quote_currency="INR",
            rate=Decimal("89.0"),
            provider="frankfurter",
            rate_timestamp=ts,
        )
        assert a.id == b.id
        latest = await repo.get_latest_rate("USD", "INR")
        assert latest is not None
        assert latest.exchange_rate == Decimal("89.0")


async def test_historical_insert_and_range_filter() -> None:
    async with open_rls_session(None) as session:
        repo = HistoricalDataRepository(session)
        base = datetime.now(UTC) - timedelta(days=10)
        for i in range(5):
            await repo.insert_price(
                asset_symbol="RNG",
                asset_type="equity",
                provider="alpha_vantage",
                price=Decimal("1.00"),
                quote_currency="INR",
                observation_timestamp=base + timedelta(days=i),
            )
        window = await repo.get_historical_prices(
            "RNG",
            "equity",
            from_date=base + timedelta(days=1),
            to_date=base + timedelta(days=3),
        )
        assert len(window) == 3