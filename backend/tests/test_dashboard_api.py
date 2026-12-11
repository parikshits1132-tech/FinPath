"""Phase 4: dashboard aggregate endpoints compose existing domain services."""

from __future__ import annotations

from decimal import Decimal

import pytest
from httpx import AsyncClient

from app.services.demo_environment import seed_demo_dataset
from tests.test_phase7_demo import batch_session


@pytest.mark.asyncio
async def test_dashboard_endpoints_for_seeded_user(client: AsyncClient) -> None:
    """Overview/cash-flow/net-worth/investments/budgets/goals agree with services."""
    async with batch_session() as session:
        summary = await seed_demo_dataset(session, num_users=2, months=3, seed=42)
    login = summary["logins"][0]
    assert summary["users"] == 2

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": login["email"], "password": login["password"]},
    )
    assert resp.status_code == 200, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    # Cash-flow series first, to learn the dataset's final month robustly.
    series = await client.get("/api/v1/dashboard/cash-flow", headers=headers, params={"months": 3})
    assert series.status_code == 200, series.text
    points = series.json()["points"]
    assert points, "expected monthly cash-flow points"
    last_month = points[-1]["month"]
    assert Decimal(str(points[-1]["income"])) > 0

    overview = await client.get(
        "/api/v1/dashboard/overview", headers=headers, params={"month": last_month}
    )
    assert overview.status_code == 200, overview.text
    body = overview.json()
    assert body["month"] == last_month
    assert Decimal(str(body["income"])) == Decimal(str(points[-1]["income"]))
    assert Decimal(str(body["expenses"])) == Decimal(str(points[-1]["expenses"]))
    assert body["accounts"]["account_count"] == 3
    assert Decimal(str(body["accounts"]["bank_balances"])) > 0
    # Net worth trio is either all-present (snapshots seeded) or all-null.
    assert (body["net_worth"] is None) == (body["total_assets"] is None)

    net_worth = await client.get(
        "/api/v1/dashboard/net-worth", headers=headers, params={"months": 3}
    )
    assert net_worth.status_code == 200, net_worth.text
    assert net_worth.json()["snapshots"], "seeded user should have snapshots"

    investments = await client.get("/api/v1/dashboard/investments", headers=headers)
    assert investments.status_code == 200, investments.text
    assert investments.json()["holdings_count"] == 4

    budgets = await client.get(
        "/api/v1/dashboard/budgets", headers=headers, params={"month": last_month}
    )
    assert budgets.status_code == 200, budgets.text
    bbody = budgets.json()
    assert bbody["budgets"], "expected budgets for the final month"
    assert Decimal(str(bbody["total_limit"])) >= Decimal(str(bbody["total_spent"]))

    goals = await client.get("/api/v1/dashboard/goals", headers=headers)
    assert goals.status_code == 200, goals.text
    assert goals.json()["active_goals"] == 2


@pytest.mark.asyncio
async def test_currency_exposure_and_networth_include_investments(
    client: AsyncClient,
) -> None:
    """Investor's USD holding: FX-missing is flagged, then converts at stored rate."""
    async with batch_session() as session:
        summary = await seed_demo_dataset(session, num_users=4, months=3, seed=42)
    investor = [entry for entry in summary["logins"] if entry["email"].startswith("diya.")][0]

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": investor["email"], "password": investor["password"]},
    )
    assert resp.status_code == 200, resp.text
    headers = {"Authorization": f"Bearer {resp.json()['access_token']}"}

    # Without stored prices: USD holdings are counted, never valued at zero, and
    # no FX-missing flag is raised because there is no price to convert yet.
    before = await client.get("/api/v1/dashboard/currency-exposure", headers=headers)
    assert before.status_code == 200, before.text
    usd_before = next(b for b in before.json()["exposures"] if b["currency"] == "USD")
    assert usd_before["reporting_value_inr"] is None
    assert usd_before["original_value"] is None
    assert usd_before["unpriced_count"] >= 1
    assert usd_before["fx_unavailable_count"] == 0

    # Store provider-shaped prices for every held instrument, then a known rate;
    # conversion must be original * rate, direction-checked.
    from datetime import UTC, datetime

    from sqlalchemy import select

    from app.db.models import (
        ExchangeRate,
        InvestmentHolding,
        InvestmentInstrument,
        MarketPrice,
        User,
    )
    from app.services.networth import build_snapshots

    async with batch_session() as session:
        user_id = (
            await session.execute(select(User.id).where(User.email == investor["email"]))
        ).scalar_one()
        held = (
            await session.execute(
                select(InvestmentHolding, InvestmentInstrument)
                .join(
                    InvestmentInstrument,
                    InvestmentInstrument.id == InvestmentHolding.instrument_id,
                )
                .where(InvestmentHolding.user_id == user_id)
            )
        ).all()
        now = datetime.now(UTC)
        for _holding, instrument in held:
            session.add(
                MarketPrice(
                    asset_symbol=instrument.symbol,
                    asset_type=instrument.asset_type,
                    provider=instrument.provider,
                    provider_asset_id=instrument.provider_asset_id,
                    price=Decimal("100"),
                    quote_currency=instrument.quote_currency,
                    market_timestamp=now,
                    retrieved_at=now,
                    data_status="live",
                )
            )
        session.add(
            ExchangeRate(
                base_currency="USD",
                quote_currency="INR",
                exchange_rate=Decimal("88.5"),
                provider="frankfurter",
                rate_timestamp=now,
            )
        )
        await session.flush()
        await build_snapshots(session, user_id, backfill_estimated=True, months=3)

    after = await client.get("/api/v1/dashboard/currency-exposure", headers=headers)
    assert after.status_code == 200, after.text
    usd = next(b for b in after.json()["exposures"] if b["currency"] == "USD")
    assert Decimal(str(usd["exchange_rate"])) == Decimal("88.5")
    assert usd["rate_provider"] == "frankfurter"
    assert usd["original_value"] is not None
    expected = Decimal(str(usd["original_value"])) * Decimal("88.5")
    # Engine quantizes per-holding before summing; allow sub-paise rounding.
    assert abs(Decimal(str(usd["reporting_value_inr"])) - expected) <= Decimal("0.05")
    assert usd["percent_of_financial_assets"] is None or usd["percent_of_financial_assets"] > 0

    # Net-worth snapshots include priced investments in total assets.
    net_worth = await client.get(
        "/api/v1/dashboard/net-worth", headers=headers, params={"months": 1}
    )
    assert net_worth.status_code == 200, net_worth.text
    latest = net_worth.json()["snapshots"][-1]
    assert Decimal(str(latest["breakdown"]["investments_total"])) > 0
    assert Decimal(str(latest["total_assets"])) >= Decimal(str(latest["assets_total"]))


@pytest.mark.asyncio
async def test_dashboard_requires_auth(client: AsyncClient) -> None:
    """Unauthenticated dashboard access is rejected."""
    resp = await client.get("/api/v1/dashboard/overview")
    assert resp.status_code == 401
