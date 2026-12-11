"""Phase 6/7/8: new providers (mocked), OHLCV storage, /market and admin endpoints."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
from httpx import AsyncClient

from app.services.market_data.providers.amfi import AmfiProvider, parse_nav_text
from app.services.market_data.providers.base import ProviderError
from app.services.market_data.providers.finnhub import FinnhubProvider
from app.services.market_data.providers.twelvedata import TwelveDataProvider
from app.services.market_data.repositories.historical_data_repository import (
    HistoricalDataRepository,
)
from app.services.market_data.repositories.market_price_repository import (
    MarketPriceRepository,
)
from tests.conftest import open_rls_session, register_and_login

NAV_SAMPLE = (
    "Scheme Code;ISIN Div Payout/ISIN of IDCW;ISIN Div Reinvestment/ISIN of IDCW;"
    "Scheme Name;NAV;Repurchase Price;Sale Price;Date\n"
    "120503;INF846K01EW9;INF846K01EV1;Synthetic Large Cap Fund - Growth;"
    "46.1234;45.9000;46.1234;05-Dec-2026\n"
    "999999;;;;N.A.;;;05-Dec-2026\n"
)


def _mock_provider(provider, handler):  # type: ignore[no-untyped-def]
    provider._client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return provider


def test_amfi_parse_nav_text_skips_invalid_rows() -> None:
    records = parse_nav_text(NAV_SAMPLE)
    assert set(records) == {"120503"}
    assert records["120503"].nav == Decimal("46.1234")
    assert records["120503"].nav_date.isoformat() == "2026-12-05"


def test_amfi_parse_nav_text_current_layout() -> None:
    """Current portal layout: NAV is the 'Net Asset Value' column (index 6)."""
    text = (
        "Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;"
        "Plan;Option;Net Asset Value;Date\n"
        "Open Ended Schemes(Equity)\n"
        "135762;INF846K01WO1;-;Axis Large Cap Fund;Regular;Growth;212.3456;09-Dec-2026\n"
        "999999;INF1;-;Broken Scheme;Regular;Growth;N.A.;09-Dec-2026\n"
    )
    records = parse_nav_text(text)
    assert set(records) == {"135762"}
    assert records["135762"].nav == Decimal("212.3456")
    assert records["135762"].scheme_name == "Axis Large Cap Fund"


@pytest.mark.asyncio
async def test_amfi_latest_price_is_eod_labelled() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=NAV_SAMPLE)

    provider = _mock_provider(AmfiProvider(), handler)
    try:
        quote = await provider.get_latest_price("120503", "mutual_fund")  # type: ignore[arg-type]
    finally:
        await provider._close()
    assert quote.price == Decimal("46.1234")
    assert quote.provider == "amfi"
    assert quote.data_status == "stale"  # EOD NAV, never presented as live
    assert quote.data_frequency == "daily"


@pytest.mark.asyncio
async def test_twelvedata_quote_with_ohlcv() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "symbol": "AAPL",
                "name": "Apple Inc",
                "close": "190.50",
                "open": "188.00",
                "high": "191.25",
                "low": "187.10",
                "volume": "1234567",
                "currency": "USD",
                "datetime": "2026-12-05 16:00:00",
            },
        )

    provider = _mock_provider(TwelveDataProvider(api_key="test-key"), handler)
    try:
        quote = await provider.get_latest_price("AAPL", "equity", "USD")  # type: ignore[arg-type]
    finally:
        await provider._close()
    assert quote.price == Decimal("190.50")
    assert quote.open_price == Decimal("188.00")
    assert quote.high_price == Decimal("191.25")
    assert quote.volume == Decimal("1234567")


@pytest.mark.asyncio
async def test_twelvedata_without_key_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    # Hermetic even when a real key exists in the developer's .env.
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "twelve_data_api_key", None)
    provider = TwelveDataProvider(api_key="")
    with pytest.raises(ProviderError, match="not configured"):
        await provider.get_latest_price("AAPL", "equity")  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_twelvedata_429_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"code": 429, "message": "too many", "status": "error"})

    provider = _mock_provider(TwelveDataProvider(api_key="k"), handler)
    try:
        with pytest.raises(ProviderError) as exc_info:
            await provider.get_latest_price("AAPL", "equity")  # type: ignore[arg-type]
    finally:
        await provider._close()
    assert exc_info.value.retryable is True


@pytest.mark.asyncio
async def test_finnhub_quote_and_candles() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/quote"):
            return httpx.Response(
                200,
                json={
                    "c": 190.5,
                    "o": 188.0,
                    "h": 191.25,
                    "l": 187.1,
                    "pc": 189.0,
                    "t": 1764806400,
                },
            )
        return httpx.Response(
            200,
            json={
                "s": "ok",
                "c": [100.0, 101.5],
                "o": [99.0, 100.5],
                "h": [101.0, 102.0],
                "l": [98.5, 100.0],
                "v": [1000, 1500],
                "t": [1764720000, 1764806400],
            },
        )

    provider = _mock_provider(FinnhubProvider(api_key="k"), handler)
    try:
        quote = await provider.get_latest_price("AAPL", "equity", "USD")  # type: ignore[arg-type]
        hist = await provider.get_historical_prices("AAPL", "equity", "USD")  # type: ignore[arg-type]
    finally:
        await provider._close()
    assert quote.price == Decimal("190.5")
    assert len(hist) == 2
    assert hist[1].volume == Decimal("1500")


@pytest.mark.asyncio
async def test_ohlcv_round_trip_through_repositories() -> None:
    async with open_rls_session(None) as session:
        repo = MarketPriceRepository(session)
        await repo.upsert_price(
            asset_symbol="OHLCVTEST",
            asset_type="equity",  # type: ignore[arg-type]
            provider="twelvedata",
            price=Decimal("190.50"),
            quote_currency="USD",
            market_timestamp=datetime(2026, 12, 5, tzinfo=UTC),
            open_price=Decimal("188.00"),
            high_price=Decimal("191.25"),
            low_price=Decimal("187.10"),
            volume=Decimal("1234567"),
        )
        stored = await repo.get_latest_price("OHLCVTEST", "equity", "twelvedata")  # type: ignore[arg-type]
        assert stored is not None
        assert stored.open_price == Decimal("188.00")
        assert stored.volume == Decimal("1234567")

        hist_repo = HistoricalDataRepository(session)
        inserted = await hist_repo.insert_price(
            asset_symbol="OHLCVTEST",
            asset_type="equity",  # type: ignore[arg-type]
            provider="twelvedata",
            price=Decimal("190.50"),
            quote_currency="USD",
            observation_timestamp=datetime(2026, 12, 5, tzinfo=UTC),
            open_price=Decimal("188.00"),
            volume=Decimal("42"),
        )
        assert inserted is not None
        assert inserted.open_price == Decimal("188.00")


@pytest.mark.asyncio
async def test_market_namespace_endpoints(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "marketns@example.com")

    overview = await client.get("/api/v1/market/overview", headers=headers)
    assert overview.status_code == 200, overview.text
    names = {p["name"] for p in overview.json()["providers"]}
    assert {"twelvedata", "finnhub", "amfi"} <= names

    for path in (
        "/api/v1/market/instruments",
        "/api/v1/market/quotes",
        "/api/v1/market/indices",
        "/api/v1/market/commodities",
        "/api/v1/market/crypto",
        "/api/v1/market/mutual-funds",
        "/api/v1/market/forex",
        "/api/v1/market/providers",
    ):
        resp = await client.get(path, headers=headers)
        assert resp.status_code == 200, (path, resp.text)
        assert isinstance(resp.json(), list)

    missing = await client.get("/api/v1/market/mutual-funds/424242/nav", headers=headers)
    assert missing.status_code == 404

    unauth = await client.get("/api/v1/market/overview")
    assert unauth.status_code == 401


@pytest.mark.asyncio
async def test_admin_demo_data_generate_and_reset(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "admincaller@example.com")

    started = await client.post(
        "/api/v1/admin/demo-data/generate",
        headers=headers,
        json={"users": 1, "months": 1, "seed": 99, "include_investments": False},
    )
    assert started.status_code == 202, started.text
    job_id = started.json()["job_id"]

    for _ in range(60):
        job = await client.get(f"/api/v1/admin/demo-data/jobs/{job_id}", headers=headers)
        assert job.status_code == 200, job.text
        if job.json()["status"] != "running":
            break
        await asyncio.sleep(0.5)
    assert job.json()["status"] == "completed", job.json()
    login = job.json()["summary"]["logins"][0]

    ok = await client.post(
        "/api/v1/auth/login",
        json={"email": login["email"], "password": login["password"]},
    )
    assert ok.status_code == 200, ok.text

    reset = await client.post("/api/v1/admin/demo-data/reset", headers=headers)
    assert reset.status_code == 200, reset.text
    assert reset.json()["deleted_users"] >= 1

    gone = await client.post(
        "/api/v1/auth/login",
        json={"email": login["email"], "password": login["password"]},
    )
    assert gone.status_code == 401

    unauth = await client.post("/api/v1/admin/demo-data/generate", json={})
    assert unauth.status_code == 401
