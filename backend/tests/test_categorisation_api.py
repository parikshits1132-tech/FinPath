"""Integration tests for categories, keyword rules, and retroactive application."""

from __future__ import annotations

from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import (
    add_transaction,
    categories_by_name,
    category_id_by_name,
    create_account,
    fetch_transactions,
)


async def test_category_and_rule_crud(client: AsyncClient) -> None:
    """User categories are editable, system categories are protected."""
    _, headers = await register_and_login(client, "categories@example.com")
    categories = await categories_by_name(client, headers)
    assert categories["Groceries"]["is_system"] is True
    assert categories["Salary"]["kind"] == "income"

    created = await client.post(
        "/api/v1/categories",
        headers=headers,
        json={"name": "Coffee", "kind": "expense"},
    )
    assert created.status_code == 201, created.text
    coffee = created.json()
    assert coffee["is_system"] is False

    duplicate = await client.post(
        "/api/v1/categories",
        headers=headers,
        json={"name": "coffee", "kind": "expense"},
    )
    assert duplicate.status_code == 409

    groceries_id = str(categories["Groceries"]["id"])
    protected = await client.patch(
        f"/api/v1/categories/{groceries_id}", headers=headers, json={"name": "Food"}
    )
    assert protected.status_code == 409
    assert (
        await client.delete(f"/api/v1/categories/{groceries_id}", headers=headers)
    ).status_code == 409

    renamed = await client.patch(
        f"/api/v1/categories/{coffee['id']}", headers=headers, json={"name": "Cafe"}
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Cafe"

    assert (
        await client.delete(f"/api/v1/categories/{coffee['id']}", headers=headers)
    ).status_code == 204
    assert "Cafe" not in await categories_by_name(client, headers)


async def test_rules_apply_retroactively_and_preserve_manual_choices(
    client: AsyncClient,
) -> None:
    """Rule creation reclassifies old rows but never overwrites manual edits."""
    user_id, headers = await register_and_login(client, "rules@example.com")
    account = await create_account(client, headers)
    account_id = UUID(str(account["id"]))
    dining_id = await category_id_by_name(client, headers, "Dining & Food Delivery")
    groceries_id = await category_id_by_name(client, headers, "Groceries")

    transaction_id = await add_transaction(
        user_id,
        account_id,
        description="UPI-BLUE TOKAI COFFEE",
        amount="450.00",
    )

    created = await client.post(
        "/api/v1/categories",
        headers=headers,
        json={"name": "Coffee", "kind": "expense"},
    )
    assert created.status_code == 201, created.text
    coffee_id = UUID(created.json()["id"])

    rule = await client.post(
        "/api/v1/rules",
        headers=headers,
        json={
            "keyword": "blue tokai",
            "category_id": str(coffee_id),
            "priority": 10,
        },
    )
    assert rule.status_code == 201, rule.text
    rule_body = rule.json()
    assert rule_body["category_name"] == "Coffee"

    fetched = await client.get(
        f"/api/v1/transactions/{transaction_id}", headers=headers
    )
    assert fetched.json()["category_id"] == str(coffee_id)
    assert fetched.json()["categorisation_source"] == "rule"

    manual = await client.patch(
        f"/api/v1/transactions/{transaction_id}",
        headers=headers,
        json={"category_id": str(groceries_id)},
    )
    assert manual.status_code == 200, manual.text
    assert manual.json()["categorisation_source"] == "manual"

    applied = await client.post("/api/v1/categorisation/apply", headers=headers)
    assert applied.status_code == 200, applied.text
    assert applied.json()["updated_transactions"] == 0

    fetched = await client.get(
        f"/api/v1/transactions/{transaction_id}", headers=headers
    )
    assert fetched.json()["category_id"] == str(groceries_id)
    assert fetched.json()["categorisation_source"] == "manual"

    # A rule update still re-applies to rows that were categorised by rules.
    second_id = await add_transaction(
        user_id, account_id, description="UPI-BLUE TOKAI ROASTERY", amount="300.00"
    )
    updated = await client.patch(
        f"/api/v1/rules/{rule_body['id']}",
        headers=headers,
        json={"keyword": "roastery", "category_id": str(dining_id)},
    )
    assert updated.status_code == 200, updated.text
    second = await client.get(f"/api/v1/transactions/{second_id}", headers=headers)
    assert second.json()["category_id"] == str(dining_id)
    assert second.json()["categorisation_source"] == "rule"

    assert (
        await client.delete(f"/api/v1/rules/{rule_body['id']}", headers=headers)
    ).status_code == 204
    assert (await client.get("/api/v1/rules", headers=headers)).json() == []


async def test_categories_and_rules_are_isolated_between_users(
    client: AsyncClient,
) -> None:
    """Another user cannot read or mutate categories and rules they do not own."""
    _, headers_a = await register_and_login(client, "cat-owner@example.com")
    _, headers_b = await register_and_login(client, "cat-intruder@example.com")

    created = await client.post(
        "/api/v1/categories",
        headers=headers_a,
        json={"name": "Private Hobby", "kind": "expense"},
    )
    category_id = created.json()["id"]
    rule = await client.post(
        "/api/v1/rules",
        headers=headers_a,
        json={"keyword": "hobby", "category_id": category_id},
    )
    assert rule.status_code == 201, rule.text

    visible_to_b = await categories_by_name(client, headers_b)
    assert "Private Hobby" not in visible_to_b
    assert (await client.get("/api/v1/rules", headers=headers_b)).json() == []
    assert (
        await client.patch(
            f"/api/v1/categories/{category_id}", headers=headers_b, json={"name": "Stolen"}
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/categories/{category_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/rules/{rule.json()['id']}", headers=headers_b, json={"priority": 1}
        )
    ).status_code == 404
    assert (
        await client.post("/api/v1/categorisation/apply", headers=headers_b)
    ).json()["scanned_transactions"] == 0


async def test_import_applies_rules_and_flags_self_transfers(
    client: AsyncClient,
) -> None:
    """Imported rows are categorised at ingest and transfer keywords are flagged."""
    user_id, headers = await register_and_login(client, "import-rules@example.com")
    account = await create_account(client, headers)
    dining_id = await category_id_by_name(client, headers, "Dining & Food Delivery")

    rule = await client.post(
        "/api/v1/rules",
        headers=headers,
        json={"keyword": "swiggy", "category_id": str(dining_id)},
    )
    assert rule.status_code == 201, rule.text

    csv = (
        "Date,Description,Debit,Credit\n"
        "2026-11-05,UPI-SWIGGY-12345,450.00,\n"
        "2026-11-06,SELF TRANSFER TO SAVINGS,10000.00,\n"
        "2026-11-07,UPI-KIRANA-STORE,250.00,\n"
    )
    imported = await client.post(
        "/api/v1/imports",
        headers=headers,
        data={"account_id": account["id"], "parser_name": "bank_csv"},
        files={"file": ("statement.csv", csv.encode(), "text/csv")},
    )
    assert imported.status_code == 201, imported.text
    assert imported.json()["inserted_rows"] == 3

    listing = await fetch_transactions(client, headers, limit=10)
    by_description = {item["description_clean"]: item for item in listing["items"]}
    assert by_description["UPI-SWIGGY-12345"]["category_id"] == str(dining_id)
    assert by_description["UPI-SWIGGY-12345"]["categorisation_source"] == "rule"
    assert by_description["SELF TRANSFER TO SAVINGS"]["is_transfer"] is True
    assert by_description["SELF TRANSFER TO SAVINGS"]["category_id"] is None
    assert by_description["UPI-KIRANA-STORE"]["categorisation_source"] == "uncategorised"

    # Transfers are excluded from the list's income/spend totals.
    assert listing["debits"] == "700.0000"
    assert listing["transfers"] == "10000.0000"
