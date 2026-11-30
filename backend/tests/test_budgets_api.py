"""Integration tests for monthly budgets, spend, and Decimal variance."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import (
    add_transaction,
    category_id_by_name,
    create_account,
)


async def _budget_payload(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    category_name: str,
    limit_amount: str = "5000.0000",
    month: str = "2026-11-01",
) -> dict[str, str]:
    return {
        "category_id": str(await category_id_by_name(client, headers, category_name)),
        "period_month": month,
        "limit_amount": limit_amount,
    }


async def test_budget_crud_with_spend_and_variance(client: AsyncClient) -> None:
    """Spend is net of refunds and excludes transfers; variance is Decimal-exact."""
    user_id, headers = await register_and_login(client, "budgets@example.com")
    account = await create_account(client, headers)
    account_id = UUID(str(account["id"]))
    groceries_id = await category_id_by_name(client, headers, "Groceries")
    dining_id = await category_id_by_name(client, headers, "Dining & Food Delivery")

    await add_transaction(
        user_id,
        account_id,
        amount="1500.0000",
        transaction_date=date(2026, 11, 4),
        description="BIGBASKET",
        category_id=groceries_id,
    )
    await add_transaction(
        user_id,
        account_id,
        direction="credit",
        amount="500.0000",
        transaction_date=date(2026, 11, 6),
        description="BIGBASKET REFUND",
        category_id=groceries_id,
    )
    await add_transaction(
        user_id,
        account_id,
        amount="200.0000",
        transaction_date=date(2026, 11, 7),
        description="TRANSFER TO WALLET",
        category_id=groceries_id,
        is_transfer=True,
    )
    await add_transaction(
        user_id,
        account_id,
        amount="100.0000",
        transaction_date=date(2026, 11, 8),
        description="CAFE",
        category_id=dining_id,
    )

    groceries_budget = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json=await _budget_payload(client, headers, category_name="Groceries"),
    )
    assert groceries_budget.status_code == 201, groceries_budget.text
    body = groceries_budget.json()
    assert body["spent_amount"] == "1000.0000"
    assert body["remaining_amount"] == "4000.0000"
    assert body["variance_amount"] == "-4000.0000"
    assert body["percent_used"] == 20.0
    assert body["is_over_budget"] is False
    assert body["currency"] == "INR"

    dining_budget = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json=await _budget_payload(
            client, headers, category_name="Dining & Food Delivery", limit_amount="2000"
        ),
    )
    assert dining_budget.status_code == 201, dining_budget.text
    assert dining_budget.json()["spent_amount"] == "100.0000"

    listing = await client.get(
        "/api/v1/budgets", headers=headers, params={"month": "2026-11-01"}
    )
    assert listing.status_code == 200, listing.text
    assert [item["category_name"] for item in listing.json()] == [
        "Dining & Food Delivery",
        "Groceries",
    ]

    patched = await client.patch(
        f"/api/v1/budgets/{groceries_budget.json()['id']}",
        headers=headers,
        json={"limit_amount": "800.0000"},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["remaining_amount"] == "-200.0000"
    assert patched.json()["percent_used"] == 125.0
    assert patched.json()["is_over_budget"] is True

    assert (
        await client.delete(
            f"/api/v1/budgets/{dining_budget.json()['id']}", headers=headers
        )
    ).status_code == 204
    remaining = await client.get(
        "/api/v1/budgets", headers=headers, params={"month": "2026-11-01"}
    )
    assert len(remaining.json()) == 1

    other_month = await client.get(
        "/api/v1/budgets", headers=headers, params={"month": "2026-12-01"}
    )
    assert other_month.json() == []


async def test_budget_validation_rules(client: AsyncClient) -> None:
    """Budgets must be monthly, unique per category, and target expenses only."""
    _, headers = await register_and_login(client, "budget-validation@example.com")

    duplicate_payload = await _budget_payload(client, headers, category_name="Groceries")
    first = await client.post("/api/v1/budgets", headers=headers, json=duplicate_payload)
    assert first.status_code == 201, first.text
    duplicate = await client.post("/api/v1/budgets", headers=headers, json=duplicate_payload)
    assert duplicate.status_code == 409

    income = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json=await _budget_payload(client, headers, category_name="Salary"),
    )
    assert income.status_code == 422

    mid_month = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json=await _budget_payload(
            client, headers, category_name="Shopping", month="2026-11-15"
        ),
    )
    assert mid_month.status_code == 422

    negative = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json=await _budget_payload(
            client, headers, category_name="Shopping", limit_amount="-1"
        ),
    )
    assert negative.status_code == 422

    missing_category = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json={
            "category_id": "00000000-0000-0000-0000-000000000001",
            "period_month": "2026-11-01",
            "limit_amount": "100.0000",
        },
    )
    assert missing_category.status_code == 404

    invalid_month_query = await client.get(
        "/api/v1/budgets", headers=headers, params={"month": "2026-11-15"}
    )
    assert invalid_month_query.status_code == 422


async def test_budgets_are_isolated_between_users(client: AsyncClient) -> None:
    """Budgets are invisible and immutable to other users."""
    _, headers_a = await register_and_login(client, "budget-owner@example.com")
    _, headers_b = await register_and_login(client, "budget-intruder@example.com")

    created = await client.post(
        "/api/v1/budgets",
        headers=headers_a,
        json=await _budget_payload(client, headers_a, category_name="Groceries"),
    )
    assert created.status_code == 201, created.text

    assert (
        await client.get(
            "/api/v1/budgets", headers=headers_b, params={"month": "2026-11-01"}
        )
    ).json() == []
    assert (
        await client.patch(
            f"/api/v1/budgets/{created.json()['id']}",
            headers=headers_b,
            json={"limit_amount": "1.0000"},
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/budgets/{created.json()['id']}", headers=headers_b)
    ).status_code == 404
