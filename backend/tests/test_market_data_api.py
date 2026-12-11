"""API-level tests for market data routes (auth, validation, isolation)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

from httpx import AsyncClient

from app.db.models import ExchangeRate
from app.services.market_data.services.market_data_service import MarketDataService
from tests.conftest import open_rls_session, register_and_login


async def test_price_requires_authentication(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/market-data/prices/RELIANCE")
    assert resp.status_code == 401


async def test_refresh_requires_authentication(client: AsyncClient) -> None:
    resp = await client.post("/api/v1/market-data/prices/refresh", json={})
    assert resp.status_code == 401


async def test_get_price_returns_404_when_no_provider_configured(
    client: AsyncClient,
) -> None:
    _, headers = await register_and_login(client, "mdprice@example.com")
    # No provider API keys configured -> deterministic 404, no network.
    resp = await client.get(
        "/api/v1/market-data/prices/RELIANCE", headers=headers
    )
    assert resp.status_code == 404


async def test_provider_status_no_network(
    client: AsyncClient, monkeypatch
) -> None:
    # Hermetic: ignore any real keys a developer may have in .env.
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "twelve_data_api_key", None)
    monkeypatch.setattr(settings, "finnhub_api_key", None)
    monkeypatch.setattr(settings, "amfi_nav_enabled", False)

    async def fake_availability(self, provider_name: str) -> bool:
        return provider_name == "frankfurter"

    monkeypatch.setattr(
        MarketDataService, "check_provider_availability", fake_availability
    )
    _, headers = await register_and_login(client, "mdstatus@example.com")
    resp = await client.get("/api/v1/market-data/provider-status", headers=headers)
    assert resp.status_code == 200
    body = resp.json()
    names = {p["provider_name"] for p in body}
    assert names == {
        "alpha_vantage",
        "coingecko",
        "frankfurter",
        "twelvedata",
        "finnhub",
        "amfi",
    }
    # Key-gated providers report unavailable (and make no network call) until configured.
    for name in ("twelvedata", "finnhub", "amfi"):
        entry = next(p for p in body if p["provider_name"] == name)
        assert entry["is_available"] is False
        assert entry["is_enabled"] is False
    frankfurter = next(p for p in body if p["provider_name"] == "frankfurter")
    assert frankfurter["is_available"] is True


async def test_asset_mapping_cross_user_isolation(client: AsyncClient) -> None:
    _, headers_a = await register_and_login(client, "mdmapa@example.com")
    _, headers_b = await register_and_login(client, "mdmapb@example.com")

    created = await client.post(
        "/api/v1/market-data/asset-mappings",
        headers=headers_a,
        json={
            "asset_symbol": "TCS",
            "asset_type": "equity",
            "provider": "alpha_vantage",
            "provider_asset_id": "TCS",
        },
    )
    assert created.status_code == 201, created.text

    # User B must not see user A's mapping (RLS + query filter).
    list_b = await client.get(
        "/api/v1/market-data/asset-mappings", headers=headers_b
    )
    assert list_b.status_code == 200
    assert list_b.json() == []

    # User A sees exactly their mapping.
    list_a = await client.get(
        "/api/v1/market-data/asset-mappings", headers=headers_a
    )
    assert len(list_a.json()) == 1


async def test_exchange_rate_route_uses_stored_rate(client: AsyncClient) -> None:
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

    _, headers = await register_and_login(client, "mdforex@example.com")
    resp = await client.get(
        "/api/v1/market-data/exchange-rates/USD/INR", headers=headers
    )
    assert resp.status_code == 200
    body = resp.json()
    assert Decimal(body["exchange_rate"]) == Decimal("88.5")
    # timestamps must be timezone-aware (Z or +00:00 offset present)
    assert body["rate_timestamp"].endswith(("Z", "+00:00"))


async def test_exchange_rate_missing_returns_404(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "mdforex2@example.com")
    resp = await client.get(
        "/api/v1/market-data/exchange-rates/EUR/INR", headers=headers
    )
    assert resp.status_code == 404