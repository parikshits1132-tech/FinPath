"""Tests for reusable column-mapping profiles and their pipeline integration."""

from __future__ import annotations

from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import create_engine, text

from app.core.config import get_settings
from tests.conftest import register_and_login

SAMPLE_CSV = (
    "Date,Description,Debit,Credit,Reference\n"
    "01/04/2026,SWIGGY ORDER,450.50,,TXN1\n"
    "02/04/2026,SALARY CREDIT,,120000.00,SAL1\n"
)

PROFILE_MAPPING = {
    "date": "Date",
    "description": "Description",
    "debit": "Debit",
    "credit": "Credit",
    "reference": "Reference",
}


async def _create_account(client: AsyncClient, headers: dict[str, str]) -> UUID:
    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "name": "HDFC Savings",
            "account_type": "savings",
            "institution_name": "HDFC Bank",
            "opening_balance": "10000.0000",
            "opening_balance_date": "2026-04-01",
        },
    )
    assert response.status_code == 201, response.text
    return UUID(response.json()["id"])


async def test_mapping_profile_crud_lifecycle(client: AsyncClient) -> None:
    """A user can create, list, update, and delete a private mapping profile."""
    _, headers = await register_and_login(client, "map-crud@example.com")

    created = await client.post(
        "/api/v1/mapping-profiles",
        headers=headers,
        json={
            "source_code": "bank_csv",
            "dataset_type": "transactions",
            "name": "HDFC savings",
            "mapping": PROFILE_MAPPING,
            "is_default": True,
        },
    )
    assert created.status_code == 201, created.text
    profile = created.json()
    assert profile["name"] == "HDFC savings"
    assert profile["is_default"] is True
    assert profile["mapping"]["date"] == "Date"
    assert profile["user_id"] is not None

    listed = await client.get("/api/v1/mapping-profiles", headers=headers)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [profile["id"]]

    updated = await client.put(
        f"/api/v1/mapping-profiles/{profile['id']}",
        headers=headers,
        json={"name": "HDFC savings v2", "is_default": False},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "HDFC savings v2"
    assert updated.json()["is_default"] is False

    deleted = await client.delete(
        f"/api/v1/mapping-profiles/{profile['id']}", headers=headers
    )
    assert deleted.status_code == 204
    missing = await client.get(
        f"/api/v1/mapping-profiles/{profile['id']}", headers=headers
    )
    assert missing.status_code == 404


async def test_mapping_profile_rejects_duplicate_name(client: AsyncClient) -> None:
    """Two profiles cannot share a name for the same source and dataset."""
    _, headers = await register_and_login(client, "map-dupe@example.com")
    payload = {
        "source_code": "bank_csv",
        "dataset_type": "transactions",
        "name": "HDFC savings",
        "mapping": PROFILE_MAPPING,
    }
    first = await client.post("/api/v1/mapping-profiles", headers=headers, json=payload)
    assert first.status_code == 201, first.text

    second = await client.post("/api/v1/mapping-profiles", headers=headers, json=payload)
    assert second.status_code == 409


async def test_mapping_profiles_are_user_isolated(client: AsyncClient) -> None:
    """One user's profiles are not visible to another user."""
    _, headers_a = await register_and_login(client, "map-iso-a@example.com")
    _, headers_b = await register_and_login(client, "map-iso-b@example.com")

    created = await client.post(
        "/api/v1/mapping-profiles",
        headers=headers_a,
        json={
            "source_code": "bank_csv",
            "dataset_type": "transactions",
            "name": "Private profile",
            "mapping": PROFILE_MAPPING,
        },
    )
    assert created.status_code == 201, created.text

    listed_b = await client.get("/api/v1/mapping-profiles", headers=headers_b)
    assert listed_b.status_code == 200
    assert listed_b.json() == []

    fetched_b = await client.get(
        f"/api/v1/mapping-profiles/{created.json()['id']}", headers=headers_b
    )
    assert fetched_b.status_code == 404


async def test_system_mapping_template_is_read_only(client: AsyncClient) -> None:
    """System templates (user_id NULL) are readable but cannot be modified."""
    _, headers = await register_and_login(client, "map-system@example.com")

    settings = get_settings()
    sync_engine = create_engine(settings.migration_database_url)
    try:
        with sync_engine.begin() as conn:
            source_id = conn.execute(
                text("SELECT id FROM data_sources WHERE code = 'bank_csv'")
            ).scalar_one()
            template_id = conn.execute(
                text(
                    """
                    INSERT INTO ingestion_mapping_profiles
                        (user_id, source_id, dataset_type, name, mapping, version, is_default)
                    VALUES
                        (NULL, :source_id, 'transactions', 'System bank CSV',
                         '{"date": "Date"}'::jsonb, 1, false)
                    RETURNING id
                    """
                ),
                {"source_id": source_id},
            ).scalar_one()
    finally:
        sync_engine.dispose()

    listed = await client.get("/api/v1/mapping-profiles", headers=headers)
    assert listed.status_code == 200
    assert str(template_id) in {item["id"] for item in listed.json()}

    update = await client.put(
        f"/api/v1/mapping-profiles/{template_id}",
        headers=headers,
        json={"name": "Renamed"},
    )
    assert update.status_code == 403

    delete = await client.delete(
        f"/api/v1/mapping-profiles/{template_id}", headers=headers
    )
    assert delete.status_code == 403


async def test_upload_uses_mapping_profile(client: AsyncClient) -> None:
    """A saved profile supplies the column mapping for a statement upload."""
    _, headers = await register_and_login(client, "map-upload@example.com")
    account_id = await _create_account(client, headers)

    created = await client.post(
        "/api/v1/mapping-profiles",
        headers=headers,
        json={
            "source_code": "bank_csv",
            "dataset_type": "transactions",
            "name": "HDFC savings",
            "mapping": PROFILE_MAPPING,
        },
    )
    assert created.status_code == 201, created.text
    profile_id = created.json()["id"]

    upload = await client.post(
        "/api/v1/imports",
        headers=headers,
        files={"file": ("statement.csv", SAMPLE_CSV.encode("utf-8"), "text/csv")},
        data={
            "account_id": str(account_id),
            "parser_name": "bank_csv",
            "mapping_profile_id": profile_id,
        },
    )
    assert upload.status_code == 201, upload.text
    batch = upload.json()
    assert batch["status"] == "completed"
    assert batch["inserted_rows"] == 2
    assert batch["error_rows"] == 0


async def test_preview_uses_mapping_profile(client: AsyncClient) -> None:
    """Preview resolves the profile without persisting a batch."""
    _, headers = await register_and_login(client, "map-preview@example.com")
    account_id = await _create_account(client, headers)

    created = await client.post(
        "/api/v1/mapping-profiles",
        headers=headers,
        json={
            "source_code": "bank_csv",
            "dataset_type": "transactions",
            "name": "HDFC savings",
            "mapping": PROFILE_MAPPING,
        },
    )
    assert created.status_code == 201, created.text
    profile_id = created.json()["id"]

    preview = await client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("statement.csv", SAMPLE_CSV.encode("utf-8"), "text/csv")},
        data={
            "account_id": str(account_id),
            "parser_name": "bank_csv",
            "mapping_profile_id": profile_id,
        },
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["ready_rows"] == 2
    assert body["error_rows"] == 0
    assert body["mapping"]["date"] == "Date"

    batches = await client.get("/api/v1/imports", headers=headers)
    assert batches.json() == []
