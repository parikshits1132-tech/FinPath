"""Integration tests for transaction filters, manual edits, and cash flow."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import (
    add_transaction,
    category_id_by_name,
    create_account,
    fetch_transactions,
)


async def _seed_month(
    client: AsyncClient, headers: dict[str, str], user_id: UUID
) -> dict[str, UUID]:
    account = await create_account(client, headers, name="Cash Flow Account")
    account_id = UUID(str(account["id"]))
    salary_id = await category_id_by_name(client, headers, "Salary")
    groceries_id = await category_id_by_name(client, headers, "Groceries")
    transfer_id = await category_id_by_name(client, headers, "Self Transfer & Card Payment")

    await add_transaction(
        user_id,
        account_id,
        direction="credit",
        amount="100000.0000",
        transaction_date=date(2026, 11, 2),
        description="SALARY NOVEMBER",
        category_id=salary_id,
    )
    groceries_tx = await add_transaction(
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
        description="SELF TRANSFER TO SAVINGS",
        category_id=transfer_id,
        is_transfer=True,
    )
    return {
        "account_id": account_id,
        "salary_id": salary_id,
        "groceries_id": groceries_id,
        "groceries_tx": groceries_tx,
    }


async def test_transaction_filters_and_transfer_aware_totals(client: AsyncClient) -> None:
    """List totals exclude transfers and every filter narrows the page."""
    user_id, headers = await register_and_login(client, "transactions@example.com")
    seeded = await _seed_month(client, headers, user_id)

    listing = await fetch_transactions(client, headers, limit=10)
    assert listing["total"] == 3
    assert listing["credits"] == "100000.0000"
    assert listing["debits"] == "3000.0000"
    assert listing["net"] == "97000.0000"
    assert listing["transfers"] == "50000.0000"

    credit_only = await fetch_transactions(client, headers, direction="credit")
    assert credit_only["total"] == 1
    assert credit_only["items"][0]["description_clean"] == "SALARY NOVEMBER"

    searched = await fetch_transactions(client, headers, search="grocer")
    assert searched["total"] == 1
    assert searched["items"][0]["account_name"] == "Cash Flow Account"

    by_category = await fetch_transactions(
        client, headers, category_id=str(seeded["groceries_id"])
    )
    assert by_category["total"] == 1

    non_transfers = await fetch_transactions(client, headers, is_transfer=False)
    assert non_transfers["total"] == 2

    by_date = await fetch_transactions(
        client, headers, date_from="2026-11-03", date_to="2026-11-03"
    )
    assert by_date["total"] == 1
    assert by_date["items"][0]["id"] == str(seeded["groceries_tx"])

    by_account = await fetch_transactions(
        client, headers, account_id=str(seeded["account_id"])
    )
    assert by_account["total"] == 3

    paged = await fetch_transactions(client, headers, limit=1, offset=1)
    assert len(paged["items"]) == 1
    assert paged["total"] == 3


async def test_manual_categorisation_and_transfer_override(client: AsyncClient) -> None:
    """Manual category choices win over rules and can flag a row as transfer."""
    user_id, headers = await register_and_login(client, "manual-tx@example.com")
    seeded = await _seed_month(client, headers, user_id)
    dining_id = await category_id_by_name(client, headers, "Dining & Food Delivery")

    updated = await client.patch(
        f"/api/v1/transactions/{seeded['groceries_tx']}",
        headers=headers,
        json={"category_id": str(dining_id), "is_transfer": True},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["category_name"] == "Dining & Food Delivery"
    assert body["categorisation_source"] == "manual"
    assert body["is_transfer"] is True

    listing = await fetch_transactions(client, headers, limit=10)
    assert listing["debits"] == "0.0000"
    assert listing["transfers"] == "53000.0000"

    cleared = await client.patch(
        f"/api/v1/transactions/{seeded['groceries_tx']}",
        headers=headers,
        json={"category_id": None, "is_transfer": False},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["category_id"] is None
    assert cleared.json()["categorisation_source"] == "uncategorised"
    assert cleared.json()["is_transfer"] is False

    missing_category = await client.patch(
        f"/api/v1/transactions/{seeded['groceries_tx']}",
        headers=headers,
        json={"category_id": "00000000-0000-0000-0000-000000000001"},
    )
    assert missing_category.status_code == 404


async def test_cash_flow_excludes_transfers_and_groups_categories(
    client: AsyncClient,
) -> None:
    """Monthly cash flow reports income, expenses, and savings rate in Decimal."""
    user_id, headers = await register_and_login(client, "cashflow@example.com")
    await _seed_month(client, headers, user_id)

    response = await client.get(
        "/api/v1/cash-flow", headers=headers, params={"month": "2026-11-01"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["period_month"] == "2026-11-01"
    assert body["income"] == "100000.0000"
    assert body["expenses"] == "3000.0000"
    assert body["net"] == "97000.0000"
    assert body["savings_rate"] == 97.0
    assert body["transfers_excluded"] == "50000.0000"

    by_name = {item["category_name"]: item for item in body["by_category"]}
    assert by_name["Salary"]["kind"] == "income"
    assert by_name["Salary"]["amount"] == "100000.0000"
    assert by_name["Groceries"]["kind"] == "expense"
    assert by_name["Groceries"]["amount"] == "3000.0000"
    assert "Self Transfer & Card Payment" not in by_name

    invalid = await client.get(
        "/api/v1/cash-flow", headers=headers, params={"month": "2026-11-02"}
    )
    assert invalid.status_code == 422


async def test_transactions_and_cash_flow_are_isolated_between_users(
    client: AsyncClient,
) -> None:
    """User B cannot see User A's transactions or cash flow."""
    user_a, headers_a = await register_and_login(client, "tx-owner@example.com")
    _, headers_b = await register_and_login(client, "tx-intruder@example.com")
    seeded = await _seed_month(client, headers_a, user_a)

    assert (await fetch_transactions(client, headers_b))["total"] == 0
    assert (
        await client.get(
            f"/api/v1/transactions/{seeded['groceries_tx']}", headers=headers_b
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/transactions/{seeded['groceries_tx']}",
            headers=headers_b,
            json={"is_transfer": True},
        )
    ).status_code == 404

    flow = await client.get(
        "/api/v1/cash-flow", headers=headers_b, params={"month": "2026-11-01"}
    )
    assert flow.json()["income"] == "0.0000"
    assert flow.json()["expenses"] == "0.0000"


async def test_create_and_delete_transaction_manually(client: AsyncClient) -> None:
    """A manually entered row is persisted, listed, then deleted."""
    _, headers = await register_and_login(client, "manual-entry@example.com")
    account = await create_account(client, headers, name="Manual Entry Account")
    groceries_id = await category_id_by_name(client, headers, "Groceries")

    created = await client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "account_id": str(account["id"]),
            "transaction_date": "2026-11-10",
            "direction": "debit",
            "amount": "1234.5000",
            "description": "  MANUAL  COFFEE  ",
            "category_id": str(groceries_id),
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["amount"] == "1234.5000"
    assert body["description_raw"] == "MANUAL  COFFEE"
    assert body["description_clean"] == "MANUAL COFFEE"
    assert body["categorisation_source"] == "manual"
    assert body["is_transfer"] is False
    assert body["import_batch_id"] is None
    transaction_id = body["id"]

    listing = await fetch_transactions(client, headers, limit=10)
    assert listing["total"] == 1
    assert listing["debits"] == "1234.5000"

    deleted = await client.delete(f"/api/v1/transactions/{transaction_id}", headers=headers)
    assert deleted.status_code == 204
    gone = await client.get(f"/api/v1/transactions/{transaction_id}", headers=headers)
    assert gone.status_code == 404
    assert (await fetch_transactions(client, headers))["total"] == 0


async def test_manual_transfer_category_flags_row(client: AsyncClient) -> None:
    """Choosing a transfer category flags the row and excludes it from totals."""
    _, headers = await register_and_login(client, "manual-transfer@example.com")
    account = await create_account(client, headers, name="Transfer Account")
    transfer_id = await category_id_by_name(client, headers, "Self Transfer & Card Payment")

    created = await client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "account_id": str(account["id"]),
            "transaction_date": "2026-11-11",
            "direction": "debit",
            "amount": "5000.0000",
            "description": "MOVE TO SAVINGS",
            "category_id": str(transfer_id),
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["is_transfer"] is True

    listing = await fetch_transactions(client, headers, limit=10)
    assert listing["debits"] == "0.0000"
    assert listing["transfers"] == "5000.0000"


async def test_manual_entry_without_category_is_uncategorised(client: AsyncClient) -> None:
    """Omitting the category stores an uncategorised, non-transfer row."""
    _, headers = await register_and_login(client, "manual-uncategorised@example.com")
    account = await create_account(client, headers, name="Uncategorised Account")

    created = await client.post(
        "/api/v1/transactions",
        headers=headers,
        json={
            "account_id": str(account["id"]),
            "transaction_date": "2026-11-12",
            "direction": "credit",
            "amount": "900.0000",
            "description": "CASH BACK",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["category_id"] is None
    assert body["category_name"] is None
    assert body["categorisation_source"] == "uncategorised"
    assert body["is_transfer"] is False


async def test_manual_entry_rejects_invalid_payloads(client: AsyncClient) -> None:
    """Unknown accounts/categories are 404 and non-positive amounts are 422."""
    _, headers = await register_and_login(client, "manual-invalid@example.com")
    account = await create_account(client, headers, name="Validation Account")

    payload = {
        "account_id": str(account["id"]),
        "transaction_date": "2026-11-13",
        "direction": "debit",
        "amount": "100.0000",
        "description": "VALID",
    }

    missing_account = await client.post(
        "/api/v1/transactions",
        headers=headers,
        json={**payload, "account_id": "00000000-0000-0000-0000-000000000009"},
    )
    assert missing_account.status_code == 404

    missing_category = await client.post(
        "/api/v1/transactions",
        headers=headers,
        json={**payload, "category_id": "00000000-0000-0000-0000-000000000009"},
    )
    assert missing_category.status_code == 404

    zero_amount = await client.post(
        "/api/v1/transactions", headers=headers, json={**payload, "amount": "0"}
    )
    assert zero_amount.status_code == 422


async def test_manual_entry_is_isolated_between_users(client: AsyncClient) -> None:
    """Another user cannot see or delete a manually entered row."""
    _, headers_a = await register_and_login(client, "manual-owner@example.com")
    _, headers_b = await register_and_login(client, "manual-intruder@example.com")
    account = await create_account(client, headers_a, name="Owned Account")

    created = await client.post(
        "/api/v1/transactions",
        headers=headers_a,
        json={
            "account_id": str(account["id"]),
            "transaction_date": "2026-11-14",
            "direction": "debit",
            "amount": "250.0000",
            "description": "PRIVATE",
        },
    )
    assert created.status_code == 201, created.text
    transaction_id = created.json()["id"]

    assert (await fetch_transactions(client, headers_b))["total"] == 0
    intruder_delete = await client.delete(
        f"/api/v1/transactions/{transaction_id}", headers=headers_b
    )
    assert intruder_delete.status_code == 404


async def test_deleting_transfer_leg_unlinks_counterpart(client: AsyncClient) -> None:
    """Deleting one leg clears the transfer group id on the surviving leg."""
    user_id, headers = await register_and_login(client, "manual-transfer-delete@example.com")
    source = await create_account(client, headers, name="Leg Source")
    target = await create_account(client, headers, name="Leg Target", account_type="wallet")

    debit_id = await add_transaction(
        user_id,
        UUID(str(source["id"])),
        direction="debit",
        amount="4000.0000",
        transaction_date=date(2026, 11, 15),
        description="TRANSFER OUT",
        is_transfer=True,
    )
    credit_id = await add_transaction(
        user_id,
        UUID(str(target["id"])),
        direction="credit",
        amount="4000.0000",
        transaction_date=date(2026, 11, 15),
        description="TRANSFER IN",
        is_transfer=True,
    )
    link = await client.post(
        "/api/v1/transactions/transfers/link",
        headers=headers,
        json={"transaction_id": str(debit_id), "counterpart_transaction_id": str(credit_id)},
    )
    assert link.status_code == 200, link.text

    deleted = await client.delete(f"/api/v1/transactions/{debit_id}", headers=headers)
    assert deleted.status_code == 204

    surviving = await client.get(f"/api/v1/transactions/{credit_id}", headers=headers)
    assert surviving.status_code == 200
    assert surviving.json()["transfer_group_id"] is None
