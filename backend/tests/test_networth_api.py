"""Integration tests for the forward-only net worth snapshot builder."""

from __future__ import annotations

from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import add_transaction, create_account


async def test_build_snapshot_counts_components_once(client: AsyncClient) -> None:
    """Account debt, assets, and liabilities compose without credit-card double counting."""
    user_id, headers = await register_and_login(client, "networth@example.com")

    await create_account(
        client,
        headers,
        name="Salary Account",
        account_type="savings",
        opening_balance="100000.0000",
    )
    card = await create_account(
        client, headers, name="Rewards Card", account_type="credit_card", opening_balance="0.0000"
    )
    # A card spend makes the card balance negative, i.e. owed debt.
    await add_transaction(
        UUID(str(user_id)),
        UUID(str(card["id"])),
        direction="debit",
        amount="20000.0000",
        description="CARD SPEND",
    )

    asset = await client.post(
        "/api/v1/assets",
        headers=headers,
        json={
            "name": "Emergency Fixed Deposit",
            "asset_class": "fixed_deposit",
            "current_value": "500000.0000",
            "valuation_date": "2026-11-01",
        },
    )
    assert asset.status_code == 201, asset.text

    liability = await client.post(
        "/api/v1/liabilities",
        headers=headers,
        json={
            "name": "Home Loan",
            "liability_type": "home_loan",
            "principal_outstanding": "100000.0000",
            "as_of_date": "2026-11-01",
        },
    )
    assert liability.status_code == 201, liability.text

    built = await client.post(
        "/api/v1/net-worth/build",
        headers=headers,
        json={"backfill_estimated": False, "months": 12},
    )
    assert built.status_code == 200, built.text
    body = built.json()

    assert len(body["snapshots"]) == 1
    latest = body["latest"]
    assert latest["accounts_cash_total"] == "100000.0000"
    # Credit-card debt appears exactly once, in account debt (never in liabilities).
    assert latest["accounts_debt_total"] == "20000.0000"
    assert latest["assets_total"] == "500000.0000"
    assert latest["liabilities_total"] == "100000.0000"
    assert latest["total_assets"] == "600000.0000"
    assert latest["total_liabilities"] == "120000.0000"
    assert latest["net_worth"] == "480000.0000"
    assert latest["is_estimated"] is False

    # A single snapshot has no month-over-month movement yet.
    assert body["trend"]["months"] == 1
    assert body["trend"]["change_amount"] is None


async def test_backfill_estimated_history(client: AsyncClient) -> None:
    """Backfill fills earlier months and flags them as estimated."""
    _, headers = await register_and_login(client, "networth-backfill@example.com")
    await create_account(client, headers, opening_balance="50000.0000")

    response = await client.post(
        "/api/v1/net-worth/build",
        headers=headers,
        json={"backfill_estimated": True, "months": 4},
    )
    assert response.status_code == 200, response.text
    snapshots = response.json()["snapshots"]

    assert len(snapshots) == 4
    months = [snapshot["snapshot_month"] for snapshot in snapshots]
    assert months == sorted(months)
    # The current month is truthful; earlier months are flagged estimated.
    assert snapshots[-1]["is_estimated"] is False
    assert all(snapshot["is_estimated"] for snapshot in snapshots[:-1])


async def test_build_is_idempotent_and_isolated(client: AsyncClient) -> None:
    """Rebuilding refreshes one row per month and never leaks across users."""
    _, headers = await register_and_login(client, "networth-idem@example.com")
    await create_account(client, headers, opening_balance="100000.0000")

    first = await client.post("/api/v1/net-worth/build", headers=headers, json={})
    second = await client.post("/api/v1/net-worth/build", headers=headers, json={})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert len(second.json()["snapshots"]) == 1
    assert second.json()["latest"]["net_worth"] == first.json()["latest"]["net_worth"]

    listed = await client.get("/api/v1/net-worth", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["latest"]["net_worth"] == first.json()["latest"]["net_worth"]

    _, other_headers = await register_and_login(client, "networth-other@example.com")
    other = await client.get("/api/v1/net-worth", headers=other_headers)
    assert other.json()["snapshots"] == []
    assert other.json()["latest"] is None
