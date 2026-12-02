"""Integration tests for grounded, deterministic insights."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import add_transaction, category_id_by_name, create_account


async def _seed(client: AsyncClient, headers: dict[str, str], user_id: UUID) -> None:
    account = await create_account(client, headers)
    account_id = UUID(str(account["id"]))
    salary_id = await category_id_by_name(client, headers, "Salary")
    groceries_id = await category_id_by_name(client, headers, "Groceries")

    await add_transaction(
        user_id,
        account_id,
        direction="credit",
        amount="100000.0000",
        transaction_date=date(2026, 11, 2),
        description="SALARY NOVEMBER",
        category_id=salary_id,
    )
    await add_transaction(
        user_id,
        account_id,
        amount="50000.0000",
        transaction_date=date(2026, 11, 5),
        description="BIGBASKET GROCERIES",
        category_id=groceries_id,
    )
    await add_transaction(
        user_id,
        account_id,
        amount="5000.0000",
        transaction_date=date(2026, 11, 7),
        description="GROCERY TOP UP",
        category_id=groceries_id,
    )

    budget = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json={
            "category_id": str(groceries_id),
            "period_month": "2026-11-01",
            "limit_amount": "40000.0000",
        },
    )
    assert budget.status_code == 201, budget.text


async def test_insights_include_evidence_and_budget_warning(client: AsyncClient) -> None:
    """Insights are computed from the ledger and carry their supporting numbers."""
    user_id, headers = await register_and_login(client, "insights@example.com")
    await _seed(client, headers, user_id)

    response = await client.get(
        "/api/v1/insights", headers=headers, params={"month": "2026-11-01"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["period_month"] == "2026-11-01"
    assert body["provider"] == "finpath-deterministic"
    assert "financial_transactions" in body["data_sources"]

    by_key = {item["key"]: item for item in body["insights"]}
    assert by_key["savings.strong"]["severity"] == "positive"
    assert by_key["savings.strong"]["evidence"]["income"] == "100000.0000"
    assert by_key["savings.strong"]["evidence"]["expenses"] == "55000.0000"
    assert by_key["budget.over.Groceries"]["severity"] == "warning"
    assert by_key["budget.over.Groceries"]["evidence"]["percent_used"] == "137.50"
    assert "spending.concentration.Groceries" in by_key


async def test_insights_isolated_and_month_validated(client: AsyncClient) -> None:
    """Other users get empty metrics, and mid-month queries are rejected."""
    user_a, headers_a = await register_and_login(client, "insight-owner@example.com")
    _, headers_b = await register_and_login(client, "insight-intruder@example.com")
    await _seed(client, headers_a, user_a)

    intruder = await client.get(
        "/api/v1/insights", headers=headers_b, params={"month": "2026-11-01"}
    )
    assert intruder.status_code == 200
    assert intruder.json()["insights"][0]["key"] == "savings.no-income"

    invalid = await client.get(
        "/api/v1/insights", headers=headers_a, params={"month": "2026-11-15"}
    )
    assert invalid.status_code == 422
