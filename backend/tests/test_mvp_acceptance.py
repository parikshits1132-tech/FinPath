"""End-to-end MVP acceptance test for the primary user journey."""

from __future__ import annotations

import csv
import io
from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login

STATEMENT_CSV = (
    "Date,Description,Debit,Credit,Reference\n"
    "01/11/2026,SWIGGY ORDER,450.50,,TXN1\n"
    "02/11/2026,SALARY CREDIT,,120000.00,SAL1\n"
    "05/11/2026,AMAZON PURCHASE,2999.00,,TXN2\n"
)


def _rows(payload: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(payload)))


async def test_mvp_user_journey(client: AsyncClient) -> None:
    """A user can import, categorise, budget, snapshot, and export their finances."""
    _, headers = await register_and_login(client, "acceptance@example.com")

    account = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "name": "HDFC Savings",
            "account_type": "savings",
            "institution_name": "HDFC Bank",
            "opening_balance": "10000.0000",
            "opening_balance_date": "2026-11-01",
        },
    )
    assert account.status_code == 201, account.text
    account_id = UUID(account.json()["id"])

    imported = await client.post(
        "/api/v1/imports",
        headers=headers,
        files={"file": ("statement.csv", STATEMENT_CSV.encode("utf-8"), "text/csv")},
        data={"account_id": str(account_id), "parser_name": "bank_csv"},
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["status"] == "completed"
    assert imported.json()["inserted_rows"] == 3

    detail = await client.get(f"/api/v1/accounts/{account_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["transaction_count"] == 3
    assert detail.json()["derived_balance"] == "126550.5000"

    ledger = await client.get("/api/v1/transactions", headers=headers, params={"limit": 10})
    assert ledger.status_code == 200, ledger.text
    assert ledger.json()["total"] == 3
    assert ledger.json()["credits"] == "120000.0000"
    assert ledger.json()["debits"] == "3449.5000"

    swiggy = next(
        item for item in ledger.json()["items"] if item["description_clean"].startswith("SWIGGY")
    )
    categorised = await client.patch(
        f"/api/v1/transactions/{swiggy['id']}",
        headers=headers,
        json={"category_id": None},
    )
    assert categorised.status_code == 200, categorised.text
    assert categorised.json()["categorisation_source"] == "uncategorised"

    cashflow = await client.get(
        "/api/v1/cash-flow", headers=headers, params={"month": "2026-11-01"}
    )
    assert cashflow.status_code == 200, cashflow.text
    assert cashflow.json()["income"] == "120000.0000"
    assert cashflow.json()["expenses"] == "3449.5000"

    categories = await client.get("/api/v1/categories", headers=headers)
    groceries_id = next(
        item["id"] for item in categories.json() if item["name"] == "Groceries"
    )
    budget = await client.post(
        "/api/v1/budgets",
        headers=headers,
        json={
            "category_id": groceries_id,
            "period_month": "2026-11-01",
            "limit_amount": "10000.0000",
        },
    )
    assert budget.status_code == 201, budget.text
    assert budget.json()["currency"] == "INR"

    snapshot = await client.post(
        "/api/v1/net-worth/build",
        headers=headers,
        json={"backfill_estimated": False, "months": 12},
    )
    assert snapshot.status_code == 200, snapshot.text
    assert snapshot.json()["latest"]["net_worth"] == "126550.5000"

    ledger_csv = await client.get("/api/v1/exports/transactions.csv", headers=headers)
    assert ledger_csv.status_code == 200, ledger_csv.text
    assert len(_rows(ledger_csv.text)) == 4

    networth_csv = await client.get("/api/v1/exports/net-worth.csv", headers=headers)
    assert networth_csv.status_code == 200, networth_csv.text
    assert _rows(networth_csv.text)[1][8] == "126550.5000"

    _, other_headers = await register_and_login(client, "acceptance-intruder@example.com")
    other_ledger = await client.get("/api/v1/transactions", headers=other_headers)
    assert other_ledger.json()["total"] == 0
