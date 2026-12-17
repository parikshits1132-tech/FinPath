"""Deterministic tests for market data services and financial calculations."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.db.models import ExchangeRate, MarketPrice
from app.services.market_data.providers.base import MarketDataQuote
from app.services.market_data.repositories.historical_data_repository import (
    HistoricalDataRepository,
)
from app.services.market_data.services.currency_conversion_service import (
    CurrencyConversionService,
)
from app.services.market_data.services.historical_data_service import (
    HistoricalDataService,
)
from app.services.market_data.services.market_data_service import MarketDataService
from app.services.market_data.services.price_validation_service import (
    PriceValidationService,
)
from tests.conftest import open_rls_session


def _quote(
    *,
    symbol: str = "TEST",
    price: str = "100.00",
    ts: datetime | None = None,
    retrieved: datetime | None = None,
    provider: str = "alpha_vantage",
    asset_type: str = "equity",
) -> MarketDataQuote:
    now = datetime.now(UTC)
    return MarketDataQuote(
        asset_symbol=symbol,
        asset_name=None,
        asset_type=asset_type,  # type: ignore[arg-type]
        provider=provider,
        provider_asset_id=symbol,
        price=Decimal(price),
        quote_currency="INR",
        market_timestamp=ts or (now - timedelta(minutes=1)),
        retrieved_at=retrieved or now,
    )


# --------------------------- validation service ---------------------------- #
def test_valid_live_quote() -> None:
    ok, status, reason = PriceValidationService().validate_quote(_quote())
    assert ok is True
    assert status == "live"
    assert reason is None


@pytest.mark.parametrize("bad_price", ["0", "-5"])
def test_non_positive_price_rejected(bad_price: str) -> None:
    ok, status, _ = PriceValidationService().validate_quote(_quote(price=bad_price))
    assert ok is False
    assert status == "error"


def test_stale_quote_rejected_by_default() -> None:
    old = datetime.now(UTC) - timedelta(days=2)
    ok, status, _ = PriceValidationService().validate_quote(_quote(ts=old))
    assert ok is False
    assert status == "stale"


def test_stale_check_disabled_accepts_old_quote() -> None:
    old = datetime.now(UTC) - timedelta(days=2)
    ok, status, _ = PriceValidationService().validate_quote(
        _quote(ts=old), check_staleness=False
    )
    assert ok is True
    assert status == "live"


def test_retrieved_before_market_rejected() -> None:
    ts = datetime.now(UTC)
    q = _quote(ts=ts, retrieved=ts - timedelta(minutes=5))
    ok, status, _ = PriceValidationService().validate_quote(q)
    assert ok is False
    assert status == "error"


def test_should_replace_existing_never_replaces_with_invalid() -> None:
    v = PriceValidationService()
    existing = Decimal("100")
    invalid = _quote(price="0")
    assert v.should_replace_existing(existing, invalid) is False
    assert v.should_replace_existing(None, invalid) is True
    assert v.should_replace_existing(existing, _quote(price="120")) is True


# --------------------------- currency conversion --------------------------- #
async def test_currency_conversion_direction_and_precision() -> None:
    async with open_rls_session(None) as session:
        session.add(
            ExchangeRate(
                base_currency="USD",
                quote_currency="INR",
                exchange_rate=Decimal("88.5"),
                provider="frankfurter",
                rate_timestamp=datetime.now(UTC),
            )
        )
        await session.flush()
        svc = CurrencyConversionService(session)

        # 10 USD -> INR at 88.5 = 885.0000
        assert await svc.convert(Decimal("10"), "USD", "INR") == Decimal("885.0000")
        # same currency is identity
        assert await svc.convert(Decimal("10"), "INR", "INR") == Decimal("10")
        # rate lookup
        assert await svc.get_rate("USD", "INR") == Decimal("88.5")
        # missing pair returns None (never hardcoded)
        assert await svc.get_rate("EUR", "INR") is None
        assert await svc.convert(Decimal("10"), "EUR", "INR") is None


# ------------------------------ store_price -------------------------------- #
async def test_store_valid_price_persists() -> None:
    async with open_rls_session(None) as session:
        svc = MarketDataService(session)
        stored = await svc.store_price(_quote(symbol="SAFE1", price="250.00"))
        assert stored is not None
        assert stored.price == Decimal("250.00")
        assert stored.data_status == "live"


async def test_store_invalid_new_symbol_is_skipped() -> None:
    async with open_rls_session(None) as session:
        svc = MarketDataService(session)
        result = await svc.store_price(_quote(symbol="BADNEW", price="0"))
        assert result is None
        # nothing persisted
        assert await svc.price_repo.get_latest_price("BADNEW", "equity") is None


async def test_store_invalid_does_not_replace_valid() -> None:
    async with open_rls_session(None) as session:
        svc = MarketDataService(session)
        await svc.store_price(_quote(symbol="KEEP", price="100.00"))
        result = await svc.store_price(_quote(symbol="KEEP", price="0"))
        assert result is not None
        assert result.price == Decimal("100.00")
        # still a single row
        rows = await session.execute(
            MarketPrice.__table__.select().where(MarketPrice.asset_symbol == "KEEP")
        )
        assert len(rows.fetchall()) == 1


async def test_store_stale_new_symbol_persists_as_stale() -> None:
    """A stale-but-valid quote for a new symbol is stored (not rejected) so
    holdings show latest-available data with a freshness warning."""
    old = datetime.now(UTC) - timedelta(days=2)
    async with open_rls_session(None) as session:
        svc = MarketDataService(session)
        stored = await svc.store_price(_quote(symbol="STALE1", price="250.00", ts=old))
        assert stored is not None
        assert stored.price == Decimal("250.00")
        assert stored.data_status == "stale"
        fetched = await svc.price_repo.get_latest_price("STALE1", "equity")
        assert fetched is not None
        assert fetched.data_status == "stale"


# --------------------------- historical service ---------------------------- #
class _FakeHistoryProvider:
    def __init__(self, quotes: list[MarketDataQuote]) -> None:
        self._quotes = quotes

    async def get_historical_prices(self, **kwargs) -> list[MarketDataQuote]:
        return self._quotes


async def test_historical_ignores_staleness_and_stores() -> None:
    old = datetime.now(UTC) - timedelta(days=365)
    quotes = [
        _quote(symbol="HIST", price="10.00", ts=old + timedelta(days=i))
        for i in range(3)
    ]
    async with open_rls_session(None) as session:
        repo = HistoricalDataRepository(session)
        svc = HistoricalDataService(_FakeHistoryProvider(quotes), repo)
        stored = await svc.fetch_and_store("HIST", "equity")
        assert stored == 3
        rows = await repo.get_historical_prices("HIST", "equity")
        assert len(rows) == 3
        # Replaying the same observations is idempotent.
        replayed = await svc.fetch_and_store("HIST", "equity")
        assert replayed == 0
        assert len(await repo.get_historical_prices("HIST", "equity")) == 3