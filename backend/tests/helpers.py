"""Shared helpers for Sprint 3 API tests."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from uuid import UUID

from httpx import AsyncClient

from app.db.models import FinancialTransaction
from app.db.session import get_session_factory, set_rls_user_id


async def create_account(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    name: str = "Test Savings",
    account_type: str = "savings",
    opening_balance: str = "0",
) -> dict[str, object]:
    """Create an account through the API and return the response body."""
    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "name": name,
            "account_type": account_type,
            "institution_name": "Test Bank",
            "opening_balance": opening_balance,
            "opening_balance_date": "2026-11-01",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def add_transaction(
    user_id: UUID,
    account_id: UUID,
    *,
    direction: str = "debit",
    amount: str = "100.0000",
    transaction_date: date = date(2026, 11, 5),
    description: str = "TEST TRANSACTION",
    category_id: UUID | None = None,
    is_transfer: bool = False,
    fingerprint: str | None = None,
) -> UUID:
    """Insert a ledger row directly, bypassing the CSV importer."""
    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_user_id(session, user_id)
        transaction = FinancialTransaction(
            user_id=user_id,
            account_id=account_id,
            transaction_date=transaction_date,
            direction=direction,
            amount=Decimal(amount),
            description_raw=description,
            description_clean=description,
            category_id=category_id,
            categorisation_source="manual" if category_id else "uncategorised",
            is_transfer=is_transfer,
            fingerprint=fingerprint or uuid.uuid4().hex + uuid.uuid4().hex,
        )
        session.add(transaction)
        await session.flush()
        return transaction.id


async def categories_by_name(
    client: AsyncClient, headers: dict[str, str]
) -> dict[str, dict[str, object]]:
    """Return the visible categories keyed by name."""
    response = await client.get("/api/v1/categories", headers=headers)
    assert response.status_code == 200, response.text
    return {item["name"]: item for item in response.json()}


async def category_id_by_name(
    client: AsyncClient, headers: dict[str, str], name: str
) -> UUID:
    """Look up a category id by display name."""
    categories = await categories_by_name(client, headers)
    assert name in categories, sorted(categories)
    return UUID(str(categories[name]["id"]))


async def fetch_transactions(
    client: AsyncClient, headers: dict[str, str], **params: object
) -> dict[str, object]:
    """Call the transaction list endpoint and return its body."""
    response = await client.get("/api/v1/transactions", headers=headers, params=params)
    assert response.status_code == 200, response.text
    return response.json()
