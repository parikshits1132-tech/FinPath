"""Integration tests for transfer source/destination linkage."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import add_transaction, create_account, fetch_transactions


async def _two_accounts(
    client: AsyncClient, headers: dict[str, str]
) -> tuple[UUID, UUID]:
    source = await create_account(client, headers, name="Source Savings")
    target = await create_account(client, headers, name="Target Wallet", account_type="wallet")
    return UUID(str(source["id"])), UUID(str(target["id"]))


async def test_link_transfer_via_api(client: AsyncClient) -> None:
    """A manual link pairs a debit and credit leg under one transfer group id."""
    user_id, headers = await register_and_login(client, "transfer-link@example.com")
    source_id, target_id = await _two_accounts(client, headers)

    debit_id = await add_transaction(
        user_id,
        source_id,
        direction="debit",
        amount="25000.0000",
        transaction_date=date(2026, 11, 5),
        description="SELF TRANSFER OUT",
        is_transfer=True,
    )
    credit_id = await add_transaction(
        user_id,
        target_id,
        direction="credit",
        amount="25000.0000",
        transaction_date=date(2026, 11, 5),
        description="SELF TRANSFER IN",
        is_transfer=True,
    )

    response = await client.post(
        "/api/v1/transactions/transfers/link",
        headers=headers,
        json={
            "transaction_id": str(debit_id),
            "counterpart_transaction_id": str(credit_id),
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["amount"] == "25000.0000"
    assert body["debit_transaction_id"] == str(debit_id)
    assert body["credit_transaction_id"] == str(credit_id)

    group_id = body["transfer_group_id"]
    assert group_id

    debit = await client.get(f"/api/v1/transactions/{debit_id}", headers=headers)
    credit = await client.get(f"/api/v1/transactions/{credit_id}", headers=headers)
    assert debit.json()["transfer_group_id"] == group_id
    assert credit.json()["transfer_group_id"] == group_id

    # Linking must not change transfer-aware money totals.
    listing = await fetch_transactions(client, headers, limit=10)
    assert listing["transfers"] == "50000.0000"
    assert listing["credits"] == "0.0000"
    assert listing["debits"] == "0.0000"


async def test_link_transfer_rejects_invalid_pairs(client: AsyncClient) -> None:
    """Only an equal-amount debit/credit pair on different accounts links."""
    user_id, headers = await register_and_login(client, "transfer-invalid@example.com")
    source_id, target_id = await _two_accounts(client, headers)

    debit_id = await add_transaction(
        user_id, source_id, direction="debit", amount="1000.0000", is_transfer=True
    )
    credit_id = await add_transaction(
        user_id, target_id, direction="credit", amount="1000.0000", is_transfer=True
    )
    other_debit_id = await add_transaction(
        user_id, target_id, direction="debit", amount="1000.0000", is_transfer=True
    )
    unequal_credit_id = await add_transaction(
        user_id, target_id, direction="credit", amount="999.0000", is_transfer=True
    )
    same_account_id = await add_transaction(
        user_id, source_id, direction="credit", amount="1000.0000", is_transfer=True
    )

    async def link(a: UUID, b: UUID) -> int:
        resp = await client.post(
            "/api/v1/transactions/transfers/link",
            headers=headers,
            json={"transaction_id": str(a), "counterpart_transaction_id": str(b)},
        )
        return resp.status_code

    assert await link(debit_id, debit_id) == 409  # self-link
    assert await link(debit_id, other_debit_id) == 409  # same direction
    assert await link(debit_id, unequal_credit_id) == 409  # unequal amounts
    assert await link(debit_id, same_account_id) == 409  # same account

    assert await link(debit_id, credit_id) == 200
    # Linking again (either leg already grouped) is rejected.
    assert await link(debit_id, credit_id) == 409


async def test_link_transfer_unknown_and_cross_user(client: AsyncClient) -> None:
    """Unknown ids and another user's transactions are 404."""
    user_a, headers_a = await register_and_login(client, "link-owner@example.com")
    _, headers_b = await register_and_login(client, "link-intruder@example.com")
    source_id, target_id = await _two_accounts(client, headers_a)
    debit_id = await add_transaction(
        user_a, source_id, direction="debit", amount="500.0000", is_transfer=True
    )
    credit_id = await add_transaction(
        user_a, target_id, direction="credit", amount="500.0000", is_transfer=True
    )

    missing = await client.post(
        "/api/v1/transactions/transfers/link",
        headers=headers_a,
        json={
            "transaction_id": "00000000-0000-0000-0000-000000000001",
            "counterpart_transaction_id": str(credit_id),
        },
    )
    assert missing.status_code == 404

    cross_user = await client.post(
        "/api/v1/transactions/transfers/link",
        headers=headers_b,
        json={"transaction_id": str(debit_id), "counterpart_transaction_id": str(credit_id)},
    )
    assert cross_user.status_code == 404


async def test_reconcile_pairs_unlinked_legs(client: AsyncClient) -> None:
    """Reconcile pairs equal-amount legs on different accounts; re-running is safe."""
    user_id, headers = await register_and_login(client, "transfer-reconcile@example.com")
    source_id, target_id = await _two_accounts(client, headers)

    await add_transaction(
        user_id,
        source_id,
        direction="debit",
        amount="7000.0000",
        transaction_date=date(2026, 11, 5),
        is_transfer=True,
    )
    await add_transaction(
        user_id,
        target_id,
        direction="credit",
        amount="7000.0000",
        transaction_date=date(2026, 11, 6),
        is_transfer=True,
    )
    # No counterpart -> stays unpaired.
    await add_transaction(
        user_id,
        source_id,
        direction="debit",
        amount="1234.0000",
        transaction_date=date(2026, 11, 7),
        is_transfer=True,
    )
    # Equal amounts but not flagged as transfers -> never paired.
    await add_transaction(
        user_id, source_id, direction="debit", amount="999.0000", is_transfer=False
    )
    await add_transaction(
        user_id, target_id, direction="credit", amount="999.0000", is_transfer=False
    )

    first = await client.post("/api/v1/transactions/transfers/reconcile", headers=headers)
    assert first.status_code == 200, first.text
    body = first.json()
    assert body["pairs_created"] == 1
    assert body["transactions_linked"] == 2
    assert body["unpaired_transfer_legs"] == 1
    assert body["pairs"][0]["amount"] == "7000.0000"

    second = await client.post("/api/v1/transactions/transfers/reconcile", headers=headers)
    assert second.status_code == 200, second.text
    assert second.json()["pairs_created"] == 0
    assert second.json()["unpaired_transfer_legs"] == 1


async def test_reconcile_respects_date_window(client: AsyncClient) -> None:
    """Legs outside the window are only paired when the window is widened."""
    user_id, headers = await register_and_login(client, "transfer-window@example.com")
    source_id, target_id = await _two_accounts(client, headers)

    await add_transaction(
        user_id,
        source_id,
        direction="debit",
        amount="3000.0000",
        transaction_date=date(2026, 11, 1),
        is_transfer=True,
    )
    await add_transaction(
        user_id,
        target_id,
        direction="credit",
        amount="3000.0000",
        transaction_date=date(2026, 11, 20),
        is_transfer=True,
    )

    narrow = await client.post(
        "/api/v1/transactions/transfers/reconcile", headers=headers, params={"window_days": 3}
    )
    assert narrow.status_code == 200, narrow.text
    assert narrow.json()["pairs_created"] == 0
    assert narrow.json()["unpaired_transfer_legs"] == 2

    wide = await client.post(
        "/api/v1/transactions/transfers/reconcile", headers=headers, params={"window_days": 30}
    )
    assert wide.status_code == 200, wide.text
    assert wide.json()["pairs_created"] == 1
    assert wide.json()["unpaired_transfer_legs"] == 0
