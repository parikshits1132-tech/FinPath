"""Integration tests for investment holdings, valuation, and rebalancing."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.db.models import ExchangeRate, HistoricalMarketPrice, MarketPrice
from app.jobs.market_data_updater import MarketDataUpdater
from app.services import investments as investment_service
from app.services.market_data.providers.base import MarketDataQuote
from app.services.market_data.repositories.economic_indicator_repository import (
    EconomicIndicatorRepository,
    IndicatorObservation,
)
from app.services.market_data.services.market_data_service import MarketDataService
from tests.conftest import open_rls_session, register_and_login

INTEGRATION_PATH = "/api/v1/investments"


async def _create_equity_holding(
    client: AsyncClient, headers: dict[str, str], **overrides: object
) -> dict:
    payload = {
        "instrument": {
            "symbol": "AAPL",
            "name": "Apple Inc.",
            "asset_type": "equity",
            "provider": "alpha_vantage",
            "quote_currency": "USD",
        },
        "quantity": "10",
        "average_cost_per_unit": "100",
        "cost_currency": "USD",
    }
    payload.update(overrides)
    resp = await client.post(
        f"{INTEGRATION_PATH}/holdings", json=payload, headers=headers
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _insert_price(
    symbol: str,
    asset_type: str,
    provider: str,
    price: str,
    *,
    quote_currency: str = "USD",
    ts: datetime | None = None,
) -> None:
    moment = ts or datetime.now(UTC)
    async with open_rls_session(None) as session:
        session.add(
            MarketPrice(
                asset_symbol=symbol,
                asset_type=asset_type,
                provider=provider,
                price=Decimal(price),
                quote_currency=quote_currency,
                market_timestamp=moment,
                retrieved_at=moment,
                data_status="live",
            )
        )
        await session.flush()


async def _insert_fx(base: str, quote: str, rate: str, *, ts: datetime | None = None) -> None:
    moment = ts or datetime.now(UTC)
    async with open_rls_session(None) as session:
        session.add(
            ExchangeRate(
                base_currency=base,
                quote_currency=quote,
                exchange_rate=Decimal(rate),
                provider="frankfurter",
                rate_timestamp=moment,
                retrieved_at=moment,
            )
        )
        await session.flush()


async def test_crypto_requires_explicit_provider_asset_id(
    client: AsyncClient,
) -> None:
    _, headers = await register_and_login(client, "inv-crypto@example.com")
    resp = await client.post(
        f"{INTEGRATION_PATH}/holdings",
        json={
            "instrument": {
                "symbol": "BTC",
                "name": "Bitcoin",
                "asset_type": "crypto",
                "provider": "coingecko",
                "quote_currency": "INR",
            },
            "quantity": "0.5",
            "average_cost_per_unit": "1000000",
        },
        headers=headers,
    )
    assert resp.status_code == 422


async def test_duplicate_holding_rejected(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "inv-dup@example.com")
    await _create_equity_holding(client, headers)
    duplicate = await client.post(
        f"{INTEGRATION_PATH}/holdings",
        json={
            "instrument": {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "asset_type": "equity",
                "provider": "alpha_vantage",
                "quote_currency": "USD",
            },
            "quantity": "2",
            "average_cost_per_unit": "120",
        },
        headers=headers,
    )
    assert duplicate.status_code == 409


async def test_portfolio_valuation_uses_stored_price_and_fx(
    client: AsyncClient,
) -> None:
    _, headers = await register_and_login(client, "inv-valuation@example.com")
    await _create_equity_holding(client, headers)
    await _insert_price("AAPL", "equity", "alpha_vantage", "150")
    await _insert_fx("USD", "INR", "80")

    resp = await client.get(f"{INTEGRATION_PATH}/portfolio", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["market_value_inr"] == "120000.0000"
    assert body["cost_basis_inr"] == "80000.0000"
    assert body["unrealised_gain_inr"] == "40000.0000"
    assert body["holdings"][0]["price_status"] == "live"
    assert body["coverage"]["priced_holdings"] == 1
    assert body["is_estimate"] is True


async def test_unpriced_holding_is_not_treated_as_zero(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "inv-unpriced@example.com")
    await _create_equity_holding(client, headers)
    await _insert_price("AAPL", "equity", "alpha_vantage", "150")
    await _insert_fx("USD", "INR", "80")

    # A second, deliberately unpriced holding.
    resp = await client.post(
        f"{INTEGRATION_PATH}/holdings",
        json={
            "instrument": {
                "symbol": "NOQUOTE",
                "name": "No Quote Ltd.",
                "asset_type": "equity",
                "provider": "alpha_vantage",
                "quote_currency": "USD",
            },
            "quantity": "5",
            "average_cost_per_unit": "10",
            "cost_currency": "USD",
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text

    body = (await client.get(f"{INTEGRATION_PATH}/portfolio", headers=headers)).json()
    assert body["market_value_inr"] == "120000.0000"
    assert body["coverage"]["unpriced_holdings"] == 1
    missing = next(row for row in body["holdings"] if row["symbol"] == "NOQUOTE")
    assert missing["market_price"] is None
    assert missing["market_value_inr"] is None
    assert any("not treated as zero" in warning for warning in body["warnings"])


async def test_missing_fx_reports_unavailable_not_zero(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "inv-fx@example.com")
    resp = await client.post(
        f"{INTEGRATION_PATH}/holdings",
        json={
            "instrument": {
                "symbol": "SAP",
                "name": "SAP SE",
                "asset_type": "equity",
                "provider": "alpha_vantage",
                "quote_currency": "EUR",
            },
            "quantity": "2",
            "average_cost_per_unit": "100",
            "cost_currency": "EUR",
        },
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    await _insert_price(
        "SAP", "equity", "alpha_vantage", "120", quote_currency="EUR"
    )

    body = (await client.get(f"{INTEGRATION_PATH}/portfolio", headers=headers)).json()
    row = body["holdings"][0]
    assert row["price_status"] == "fx_unavailable"
    assert row["market_value_inr"] is None
    assert row["market_value"] == "240.00000000"
    assert body["coverage"]["fx_unavailable_holdings"] == 1


async def test_allocation_groups_by_asset_type(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "inv-alloc@example.com")
    await _create_equity_holding(client, headers)
    await _insert_price("AAPL", "equity", "alpha_vantage", "150")
    await _insert_fx("USD", "INR", "80")

    resp = await client.get(f"{INTEGRATION_PATH}/allocation", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_market_value_inr"] == "120000.0000"
    assert body["by_asset_type"][0]["key"] == "equity"
    assert body["by_asset_type"][0]["percent"] == 100.0


async def test_performance_is_labelled_holdings_based_estimate(
    client: AsyncClient,
) -> None:
    _, headers = await register_and_login(client, "inv-perf@example.com")
    await _create_equity_holding(client, headers)

    now = datetime.now(UTC)
    async with open_rls_session(None) as session:
        for days in (400, 200, 1):
            session.add(
                HistoricalMarketPrice(
                    asset_symbol="AAPL",
                    asset_type="equity",
                    provider="alpha_vantage",
                    price=Decimal("100") + Decimal(days) / 100,
                    quote_currency="USD",
                    observation_timestamp=now - timedelta(days=days),
                )
            )
        session.add(
            ExchangeRate(
                base_currency="USD",
                quote_currency="INR",
                exchange_rate=Decimal("80"),
                provider="frankfurter",
                rate_timestamp=now - timedelta(days=500),
            )
        )
        await session.flush()

    resp = await client.get(
        f"{INTEGRATION_PATH}/performance?months=3", headers=headers
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["is_estimate"] is True
    assert "holdings-based" in body["methodology"]
    assert len(body["points"]) >= 1
    assert body["coverage"]["total_holdings"] == 1


async def test_rebalancing_is_a_simulation(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "inv-rebalance@example.com")
    await _create_equity_holding(client, headers)
    await _insert_price("AAPL", "equity", "alpha_vantage", "150")
    await _insert_fx("USD", "INR", "80")

    target_resp = await client.put(
        f"{INTEGRATION_PATH}/rebalance/targets",
        json={"targets": [{"asset_type": "equity", "target_weight": "50"}]},
        headers=headers,
    )
    assert target_resp.status_code == 200, target_resp.text

    simulate = await client.post(
        f"{INTEGRATION_PATH}/rebalance/simulate", json={}, headers=headers
    )
    assert simulate.status_code == 200, simulate.text
    body = simulate.json()
    assert body["is_simulation"] is True
    assert any(row["asset_type"] == "equity" for row in body["rows"])
    # No orders and no quantity changes.
    holdings = (
        await client.get(f"{INTEGRATION_PATH}/holdings", headers=headers)
    ).json()
    assert holdings[0]["quantity"] == "10.00000000"


async def test_rebalancing_without_targets_returns_422(client: AsyncClient) -> None:
    _, headers = await register_and_login(client, "inv-notargets@example.com")
    await _create_equity_holding(client, headers)
    resp = await client.post(
        f"{INTEGRATION_PATH}/rebalance/simulate", json={}, headers=headers
    )
    assert resp.status_code == 422


async def test_holdings_are_row_level_security_scoped(client: AsyncClient) -> None:
    owner_id, owner_headers = await register_and_login(client, "inv-owner@example.com")
    intruder_id, _ = await register_and_login(client, "inv-intruder@example.com")
    await _create_equity_holding(client, owner_headers)

    async with open_rls_session(owner_id) as session:
        assert len(await investment_service.list_holdings(session, owner_id)) == 1
    async with open_rls_session(intruder_id) as session:
        assert await investment_service.list_holdings(session, intruder_id) == []


async def test_economic_indicators_expose_dataset_provenance(
    client: AsyncClient,
) -> None:
    async with open_rls_session(None) as session:
        await EconomicIndicatorRepository(session).upsert(
            IndicatorObservation(
                dataset_id="RBI_DBIE_CPI",
                indicator_code="CPI_GENERAL",
                indicator_name="Consumer price index (general)",
                unit="index",
                frequency="monthly",
                observation_date=date(2026, 10, 1),
                value=Decimal("187.4"),
                retrieved_at=datetime.now(UTC),
            )
        )

    _, headers = await register_and_login(client, "inv-indicators@example.com")
    resp = await client.get(
        "/api/v1/market-data/economic-indicators?indicator_code=CPI_GENERAL",
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["dataset_id"] == "RBI_DBIE_CPI"
    assert rows[0]["unit"] == "index"
    assert rows[0]["frequency"] == "monthly"
    assert rows[0]["value"] == "187.400000"


async def test_manual_refresh_records_run_and_price(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_id, headers = await register_and_login(client, "inv-refresh@example.com")
    created = await client.post(
        f"{INTEGRATION_PATH}/holdings",
        json={
            "instrument": {
                "symbol": "INFY",
                "name": "Infosys Ltd.",
                "asset_type": "equity",
                "provider": "alpha_vantage",
                "quote_currency": "INR",
            },
            "quantity": "10",
            "average_cost_per_unit": "1400",
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text

    async def fake_get_latest_price(
        self,
        symbol,
        asset_type,
        provider_name=None,
        quote_currency="INR",
        *,
        provider_asset_id=None,
    ):
        now = datetime.now(UTC)
        return MarketDataQuote(
            asset_symbol=symbol,
            asset_name="Apple Inc.",
            asset_type="equity",
            provider="alpha_vantage",
            provider_asset_id=provider_asset_id,
            price=Decimal("151"),
            quote_currency="INR",
            market_timestamp=now - timedelta(minutes=1),
            retrieved_at=now,
        )

    monkeypatch.setattr(
        MarketDataService, "get_latest_price", fake_get_latest_price
    )

    resp = await client.post(f"{INTEGRATION_PATH}/refresh", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "success"
    assert body["total"] == 1
    assert body["success"] == 1

    runs = await client.get(f"{INTEGRATION_PATH}/refresh-runs", headers=headers)
    assert runs.status_code == 200, runs.text
    rows = runs.json()
    assert len(rows) == 1
    assert rows[0]["status"] == "success"
    assert rows[0]["scope"] == "manual"

    async with open_rls_session(user_id) as session:
        assert len(await MarketDataUpdater(session).list_runs(user_id)) == 1
        price = (
            await session.execute(
                MarketPrice.__table__.select().where(MarketPrice.asset_symbol == "INFY")
            )
        ).first()
        assert price is not None
        assert Decimal(price.price) == Decimal("151")
