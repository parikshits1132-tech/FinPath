"""Integration tests for cash-flow series and allocation analytics."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import add_transaction, category_id_by_name, create_account


async def test_cash_flow_series_is_ordered_and_transfer_aware(client: AsyncClient) -> None:
    """Monthly points are chronological and exclude transfers from income/expense."""
    user_id, headers = await register_and_login(client, "series@example.com")
    account = await create_account(client, headers)
    account_id = UUID(str(account["id"]))
    salary_id = await category_id_by_name(client, headers, "Salary")
    groceries_id = await category_id_by_name(client, headers, "Groceries")

    await add_transaction(
        user_id,
        account_id,
        direction="credit",
        amount="90000.0000",
        transaction_date=date(2026, 9, 2),
        description="SALARY SEPTEMBER",
        category_id=salary_id,
    )
    await add_transaction(
        user_id,
        account_id,
        amount="12000.0000",
        transaction_date=date(2026, 9, 6),
        description="SEPTEMBER GROCERIES",
        category_id=groceries_id,
    )
    await add_transaction(
        user_id,
        account_id,
        direction="credit",
        amount="95000.0000",
        transaction_date=date(2026, 10, 2),
        description="SALARY OCTOBER",
        category_id=salary_id,
    )
    # A transfer leg must never appear as income or expense.
    await add_transaction(
        user_id,
        account_id,
        amount="5000.0000",
        transaction_date=date(2026, 10, 10),
        description="MOVE TO SAVINGS",
        is_transfer=True,
    )

    response = await client.get(
        "/api/v1/analytics/cash-flow",
        headers=headers,
        params={"months": 3, "end_month": "2026-10-01"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["start_month"] == "2026-08-01"
    assert body["end_month"] == "2026-10-01"
    points = body["points"]
    assert [point["month"] for point in points] == ["2026-08-01", "2026-09-01", "2026-10-01"]

    september = points[1]
    assert september["income"] == "90000.0000"
    assert september["expenses"] == "12000.0000"
    assert september["net"] == "78000.0000"

    october = points[2]
    assert october["income"] == "95000.0000"
    assert october["expenses"] == "0.0000"
    assert october["transfers_excluded"] == "5000.0000"


async def test_allocation_splits_assets_and_liabilities_without_card_double_count(
    client: AsyncClient,
) -> None:
    """Cash, card debt, assets, and term liabilities are composed once each."""
    user_id, headers = await register_and_login(client, "allocation@example.com")

    await create_account(
        client,
        headers,
        name="Salary Account",
        account_type="savings",
        opening_balance="100000.0000",
    )
    card = await create_account(
        client,
        headers,
        name="Rewards Card",
        account_type="credit_card",
        opening_balance="0.0000",
    )
    await add_transaction(
        user_id,
        UUID(str(card["id"])),
        amount="20000.0000",
        transaction_date=date(2026, 11, 10),
        description="CARD SPEND",
    )

    asset = await client.post(
        "/api/v1/assets",
        headers=headers,
        json={
            "name": "Emergency Fixed Deposit",
            "asset_class": "fixed_deposit",
            "current_value": "300000.0000",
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
            "principal_outstanding": "80000.0000",
            "as_of_date": "2026-11-01",
        },
    )
    assert liability.status_code == 201, liability.text

    response = await client.get(
        "/api/v1/analytics/allocation",
        headers=headers,
        params={"month": "2026-11-01"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["accounts_cash_total"] == "100000.0000"
    assert body["accounts_debt_total"] == "20000.0000"
    assert body["assets_total"] == "300000.0000"
    assert body["liabilities_total"] == "80000.0000"
    assert body["investments_total"] == "0.0000"
    assert body["total_assets"] == "400000.0000"
    assert body["total_liabilities"] == "100000.0000"
    assert body["net_worth"] == "300000.0000"

    asset_labels = {item["label"]: item["amount"] for item in body["asset_allocation"]}
    assert asset_labels == {"Bank & cash": "100000.0000", "Fixed deposits": "300000.0000"}
    liability_labels = {
        item["label"]: item["amount"] for item in body["liability_allocation"]
    }
    assert liability_labels == {
        "Card & overdraft debt": "20000.0000",
        "Home loans": "80000.0000",
    }


async def test_analytics_rejects_mid_month_and_isolates_users(client: AsyncClient) -> None:
    """Month params must be first-of-month and other users see empty data."""
    user_a, headers_a = await register_and_login(client, "analytics-owner@example.com")
    _, headers_b = await register_and_login(client, "analytics-intruder@example.com")
    account = await create_account(client, headers_a)
    await add_transaction(
        user_a,
        UUID(str(account["id"])),
        amount="4000.0000",
        transaction_date=date(2026, 11, 5),
        description="PRIVATE SPEND",
    )

    invalid = await client.get(
        "/api/v1/analytics/cash-flow", headers=headers_a, params={"end_month": "2026-11-15"}
    )
    assert invalid.status_code == 422
    invalid_allocation = await client.get(
        "/api/v1/analytics/allocation", headers=headers_a, params={"month": "2026-11-15"}
    )
    assert invalid_allocation.status_code == 422

    intruder = await client.get(
        "/api/v1/analytics/allocation", headers=headers_b, params={"month": "2026-11-01"}
    )
    assert intruder.status_code == 200
    assert intruder.json()["total_assets"] == "0.0000"
    assert intruder.json()["net_worth"] == "0.0000"


async def test_cash_flow_series_yearly_granularity_and_totals(client: AsyncClient) -> None:
    """Yearly points are aggregated server-side with roll-up totals."""
    user_id, headers = await register_and_login(client, "yearly@example.com")
    account = await create_account(client, headers)
    account_id = UUID(str(account["id"]))
    salary_id = await category_id_by_name(client, headers, "Salary")

    await add_transaction(
        user_id,
        account_id,
        direction="credit",
        amount="90000.0000",
        transaction_date=date(2026, 2, 2),
        description="SALARY FEBRUARY",
        category_id=salary_id,
    )
    await add_transaction(
        user_id,
        account_id,
        direction="credit",
        amount="95000.0000",
        transaction_date=date(2026, 11, 2),
        description="SALARY NOVEMBER",
        category_id=salary_id,
    )

    response = await client.get(
        "/api/v1/dashboard/cash-flow",
        headers=headers,
        params={"months": 12, "end_month": "2026-12-01", "granularity": "year"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    points = body["points"]
    assert [point["month"] for point in points] == ["2026-01-01"]
    year = points[0]
    assert year["income"] == "185000.0000"
    assert year["expenses"] == "0.0000"
    assert body["total_income"] == "185000.0000"
    assert body["total_expenses"] == "0.0000"
    assert body["total_net"] == "185000.0000"
    assert body["savings_rate"] == 100.0


async def test_dashboard_budgets_and_goals_include_totals(client: AsyncClient) -> None:
    """Dashboard budget and goal endpoints expose pre-computed totals."""
    user_id, headers = await register_and_login(client, "totals@example.com")
    account = await create_account(client, headers)
    account_id = UUID(str(account["id"]))
    groceries_id = await category_id_by_name(client, headers, "Groceries")

    await add_transaction(
        user_id,
        account_id,
        direction="debit",
        amount="4000.0000",
        transaction_date=date(2026, 11, 10),
        description="GROCERIES NOVEMBER",
        category_id=groceries_id,
    )

    # Budget for November.
    await client.post(
        "/api/v1/budgets",
        headers=headers,
        json={
            "category_id": str(groceries_id),
            "period_month": "2026-11-01",
            "limit_amount": "5000.0000",
        },
    )

    resp = await client.get(
        "/api/v1/dashboard/budgets?month=2026-11-01", headers=headers
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total_limit"] == "5000.0000"
    assert body["total_spent"] == "4000.0000"
    assert body["total_remaining"] == "1000.0000"
    assert body["utilisation_percent"] == 80.0
    assert body["over_budget_count"] == 0

    goal = await client.post(
        "/api/v1/goals",
        headers=headers,
        json={
            "name": "Vacation",
            "goal_type": "savings",
            "target_amount": "100000.0000",
            "current_amount": "25000.0000",
            "monthly_contribution": "5000.0000",
            "target_date": "2027-12-01",
        },
    )
    assert goal.status_code == 201, goal.text

    resp = await client.get("/api/v1/dashboard/goals", headers=headers)
    assert resp.status_code == 200, resp.text
    gbody = resp.json()
    assert gbody["active_goals"] == 1
    assert gbody["total_target"] == "100000.0000"
    assert gbody["total_current"] == "25000.0000"
    assert gbody["overall_progress_percent"] == 25.0
    assert len(gbody["goals"]) == 1
