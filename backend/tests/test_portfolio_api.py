"""Integration tests for non-market assets and term liabilities."""

from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import register_and_login


async def test_asset_crud(client: AsyncClient) -> None:
    """Assets support create, list, update, and delete with Decimal values."""
    _, headers = await register_and_login(client, "assets@example.com")

    created = await client.post(
        "/api/v1/assets",
        headers=headers,
        json={
            "name": "Primary Residence",
            "asset_class": "real_estate",
            "current_value": "5000000.0000",
            "valuation_date": "2026-11-01",
            "notes": "3BHK, Bengaluru",
        },
    )
    assert created.status_code == 201, created.text
    asset = created.json()
    assert asset["current_value"] == "5000000.0000"
    assert asset["currency"] == "INR"

    fixed_deposit = await client.post(
        "/api/v1/assets",
        headers=headers,
        json={
            "name": "HDFC FD",
            "asset_class": "fixed_deposit",
            "current_value": "250000.0000",
            "valuation_date": "2026-11-01",
        },
    )
    assert fixed_deposit.status_code == 201, fixed_deposit.text

    listed = await client.get("/api/v1/assets", headers=headers)
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == [
        "Primary Residence",
        "HDFC FD",
    ]

    patched = await client.patch(
        f"/api/v1/assets/{asset['id']}",
        headers=headers,
        json={"current_value": "5250000.0000", "notes": None},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["current_value"] == "5250000.0000"
    assert patched.json()["notes"] is None

    negative = await client.post(
        "/api/v1/assets",
        headers=headers,
        json={
            "name": "Invalid",
            "asset_class": "other",
            "current_value": "-1",
            "valuation_date": "2026-11-01",
        },
    )
    assert negative.status_code == 422

    deleted = await client.delete(f"/api/v1/assets/{asset['id']}", headers=headers)
    assert deleted.status_code == 204
    remaining = await client.get("/api/v1/assets", headers=headers)
    assert [item["name"] for item in remaining.json()] == ["HDFC FD"]


async def test_liability_crud_and_secured_asset_link(client: AsyncClient) -> None:
    """Liabilities link to owned assets and exclude credit cards by contract."""
    _, headers = await register_and_login(client, "liabilities@example.com")

    asset = await client.post(
        "/api/v1/assets",
        headers=headers,
        json={
            "name": "Primary Residence",
            "asset_class": "real_estate",
            "current_value": "5000000.0000",
            "valuation_date": "2026-11-01",
        },
    )
    asset_id = asset.json()["id"]

    created = await client.post(
        "/api/v1/liabilities",
        headers=headers,
        json={
            "name": "HDFC Home Loan",
            "liability_type": "home_loan",
            "principal_outstanding": "3500000.0000",
            "interest_rate_annual": "8.5000",
            "emi_amount": "32000.0000",
            "as_of_date": "2026-11-01",
            "secured_asset_id": asset_id,
        },
    )
    assert created.status_code == 201, created.text
    liability = created.json()
    assert liability["principal_outstanding"] == "3500000.0000"
    assert liability["interest_rate_annual"] == "8.5000"
    assert liability["secured_asset_id"] == asset_id

    listed = await client.get("/api/v1/liabilities", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    patched = await client.patch(
        f"/api/v1/liabilities/{liability['id']}",
        headers=headers,
        json={"principal_outstanding": "3400000.0000", "emi_amount": None},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["principal_outstanding"] == "3400000.0000"
    assert patched.json()["emi_amount"] is None

    credit_card = await client.post(
        "/api/v1/liabilities",
        headers=headers,
        json={
            "name": "Card Debt",
            "liability_type": "credit_card",
            "principal_outstanding": "10000.0000",
            "as_of_date": "2026-11-01",
        },
    )
    assert credit_card.status_code == 422

    unknown_asset = await client.post(
        "/api/v1/liabilities",
        headers=headers,
        json={
            "name": "Orphan Loan",
            "liability_type": "personal_loan",
            "principal_outstanding": "100000.0000",
            "as_of_date": "2026-11-01",
            "secured_asset_id": "00000000-0000-0000-0000-000000000001",
        },
    )
    assert unknown_asset.status_code == 404

    # Deleting the secured asset keeps the liability but clears the link.
    assert (await client.delete(f"/api/v1/assets/{asset_id}", headers=headers)).status_code == 204
    after_asset_delete = await client.get("/api/v1/liabilities", headers=headers)
    assert after_asset_delete.json()[0]["secured_asset_id"] is None

    assert (
        await client.delete(f"/api/v1/liabilities/{liability['id']}", headers=headers)
    ).status_code == 204
    assert (await client.get("/api/v1/liabilities", headers=headers)).json() == []


async def test_assets_and_liabilities_are_isolated_between_users(
    client: AsyncClient,
) -> None:
    """Other users cannot read, update, or delete portfolio records."""
    _, headers_a = await register_and_login(client, "portfolio-owner@example.com")
    _, headers_b = await register_and_login(client, "portfolio-intruder@example.com")

    asset = await client.post(
        "/api/v1/assets",
        headers=headers_a,
        json={
            "name": "Private Gold",
            "asset_class": "gold",
            "current_value": "100000.0000",
            "valuation_date": "2026-11-01",
        },
    )
    asset_id = asset.json()["id"]
    liability = await client.post(
        "/api/v1/liabilities",
        headers=headers_a,
        json={
            "name": "Private Loan",
            "liability_type": "personal_loan",
            "principal_outstanding": "50000.0000",
            "as_of_date": "2026-11-01",
        },
    )
    liability_id = liability.json()["id"]

    assert (await client.get("/api/v1/assets", headers=headers_b)).json() == []
    assert (await client.get("/api/v1/liabilities", headers=headers_b)).json() == []
    assert (
        await client.patch(
            f"/api/v1/assets/{asset_id}", headers=headers_b, json={"current_value": "1"}
        )
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/liabilities/{liability_id}",
            headers=headers_b,
            json={"principal_outstanding": "1"},
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/assets/{asset_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/liabilities/{liability_id}", headers=headers_b)
    ).status_code == 404

    # User B cannot secure a liability against User A's asset.
    attempted = await client.post(
        "/api/v1/liabilities",
        headers=headers_b,
        json={
            "name": "Attempt",
            "liability_type": "other",
            "principal_outstanding": "1.0000",
            "as_of_date": "2026-11-01",
            "secured_asset_id": asset_id,
        },
    )
    assert attempted.status_code == 404
