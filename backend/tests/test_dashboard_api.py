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
async def test_dashboard_requires_auth(client: AsyncClient) -> None:
    """Unauthenticated dashboard access is rejected."""
    resp = await client.get("/api/v1/dashboard/overview")
    assert resp.status_code == 401
