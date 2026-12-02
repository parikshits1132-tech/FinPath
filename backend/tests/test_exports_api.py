"""Integration tests for the CSV export endpoints."""

from __future__ import annotations

import csv
import io
from datetime import date
from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import add_transaction, category_id_by_name, create_account


def _rows(payload: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(payload)))


async def test_transactions_export_csv_and_filters(client: AsyncClient) -> None:
    """The ledger export renders a header plus newest-first rows and honours filters."""
    user_id, headers = await register_and_login(client, "export-tx@example.com")
    account = await create_account(client, headers, name="Export Account")
    account_id = UUID(str(account["id"]))
    groceries_id = await category_id_by_name(client, headers, "Groceries")
    transfer_id = await category_id_by_name(client, headers, "Self Transfer & Card Payment")

    await add_transaction(
        user_id,
        account_id,
        direction="credit",
        amount="100000.0000",
        transaction_date=date(2026, 11, 2),
        description="SALARY NOVEMBER",
    )
    await add_transaction(
        user_id,
        account_id,
        direction="debit",
        amount="3000.0000",
        transaction_date=date(2026, 11, 3),
        description="BIGBASKET GROCERIES",
        category_id=groceries_id,
    )
    await add_transaction(
        user_id,
        account_id,
        direction="debit",
        amount="50000.0000",
        transaction_date=date(2026, 11, 4),
        description="SELF TRANSFER",
        category_id=transfer_id,
        is_transfer=True,
    )

    response = await client.get("/api/v1/exports/transactions.csv", headers=headers)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    assert "finpath-transactions.csv" in response.headers["content-disposition"]

    rows = _rows(response.text)
    assert rows[0] == [
        "date",
        "account",
        "description",
        "category",
        "kind",
        "direction",
        "amount",
        "currency",
        "is_transfer",
        "source",
    ]
    assert len(rows) == 4
    assert rows[1][0] == "2026-11-04"
    assert rows[1][2] == "SELF TRANSFER"
    assert rows[1][8] == "yes"
    assert rows[2][6] == "3000.0000"
    assert rows[2][3] == "Groceries"
    assert rows[3][3] == ""
    assert rows[3][2] == "SALARY NOVEMBER"

    filtered = await client.get(
        "/api/v1/exports/transactions.csv",
        headers=headers,
        params={"direction": "debit", "is_transfer": "false"},
    )
    assert filtered.status_code == 200, filtered.text
    filtered_rows = _rows(filtered.text)
    assert len(filtered_rows) == 2
    assert filtered_rows[1][2] == "BIGBASKET GROCERIES"

    searched = await client.get(
        "/api/v1/exports/transactions.csv", headers=headers, params={"search": "grocer"}
    )
    assert len(_rows(searched.text)) == 2


async def test_net_worth_export_csv(client: AsyncClient) -> None:
    """The net worth export mirrors the latest snapshot's Decimal totals."""
    _, headers = await register_and_login(client, "export-nw@example.com")
    await create_account(client, headers, opening_balance="100000.0000")
    built = await client.post("/api/v1/net-worth/build", headers=headers, json={})
    assert built.status_code == 200, built.text

    response = await client.get("/api/v1/exports/net-worth.csv", headers=headers)
    assert response.status_code == 200, response.text
    rows = _rows(response.text)
    assert rows[0][0] == "snapshot_month"
    assert len(rows) == 2
    # The builder always writes the current month, so derive it rather than
    # hard-coding a date that would break the suite as the calendar advances.
    expected_month = date.today().replace(day=1).isoformat()
    assert rows[1][0] == expected_month
    assert rows[1][8] == "100000.0000"
    assert rows[1][9] == "no"


async def test_budgets_export_csv_validates_month(client: AsyncClient) -> None:
    """Budgets export one month and reject a non-month-start query value."""
    user_id, headers = await register_and_login(client, "export-budget@example.com")
    account = await create_account(client, headers)
    groceries_id = await category_id_by_name(client, headers, "Groceries")
    await add_transaction(
        user_id,
        UUID(str(account["id"])),
        amount="1500.0000",
        transaction_date=date(2026, 11, 4),
        description="BIGBASKET",
        category_id=groceries_id,
    )
    created = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json={
            "category_id": str(groceries_id),
            "period_month": "2026-11-01",
            "limit_amount": "5000.0000",
        },
    )
    assert created.status_code == 201, created.text

    response = await client.get(
        "/api/v1/exports/budgets.csv", headers=headers, params={"month": "2026-11-01"}
    )
    assert response.status_code == 200, response.text
    assert "2026-11-01" in response.headers["content-disposition"]
    rows = _rows(response.text)
    assert rows[0][0] == "category"
    assert rows[1][0] == "Groceries"
    assert rows[1][3] == "1500.0000"

    invalid = await client.get(
        "/api/v1/exports/budgets.csv", headers=headers, params={"month": "2026-11-15"}
    )
    assert invalid.status_code == 422


async def test_balance_sheet_exports(client: AsyncClient) -> None:
    """Accounts, assets, and liabilities each export with the expected columns."""
    _, headers = await register_and_login(client, "export-sheet@example.com")
    await create_account(client, headers, name="HDFC Savings", opening_balance="100000.0000")
    assert (
        await client.post(
            "/api/v1/assets",
            headers=headers,
            json={
                "name": "Primary Residence",
                "asset_class": "real_estate",
                "current_value": "5000000.0000",
                "valuation_date": "2026-11-01",
            },
        )
    ).status_code == 201
    assert (
        await client.post(
            "/api/v1/liabilities",
            headers=headers,
            json={
                "name": "Home Loan",
                "liability_type": "home_loan",
                "principal_outstanding": "100000.0000",
                "as_of_date": "2026-11-01",
            },
        )
    ).status_code == 201

    accounts = await client.get("/api/v1/exports/accounts.csv", headers=headers)
    assert accounts.status_code == 200, accounts.text
    account_rows = _rows(accounts.text)
    assert account_rows[0][:3] == ["name", "type", "institution"]
    assert account_rows[1][0] == "HDFC Savings"
    assert account_rows[1][5] == "100000.0000"

    assets = await client.get("/api/v1/exports/assets.csv", headers=headers)
    assert assets.status_code == 200, assets.text
    assert _rows(assets.text)[1][:3] == ["Primary Residence", "real_estate", "5000000.0000"]

    liabilities = await client.get("/api/v1/exports/liabilities.csv", headers=headers)
    assert liabilities.status_code == 200, liabilities.text
    assert _rows(liabilities.text)[1][:3] == ["Home Loan", "home_loan", "100000.0000"]


async def test_exports_require_authentication(client: AsyncClient) -> None:
    """Every export endpoint enforces the bearer token."""
    for path in ("transactions", "net-worth", "accounts", "assets", "liabilities"):
        response = await client.get(f"/api/v1/exports/{path}.csv")
        assert response.status_code == 401, path
