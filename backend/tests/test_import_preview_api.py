"""Integration tests for import preview, column mapping, reconciliation, and retry."""

from __future__ import annotations

import json
from uuid import UUID

from httpx import AsyncClient

from tests.conftest import register_and_login

SAMPLE_CSV = (
    "Date,Description,Debit,Credit,Balance\n"
    '01/04/2026,SALARY CREDIT,,5000.00,"15,000.00"\n'
    '02/04/2026,GROCERY PURCHASE,1000.00,,"14,000.00"\n'
)

CUSTOM_HEADERS_CSV = (
    "When,What,Out,In\n"
    "01/04/2026,UPI CHAI,100.00,\n"
    "02/04/2026,SALARY,,\"1,20,000.00\"\n"
)

CREDIT_CARD_CSV = (
    "Txn Date,Merchant Name,Amount,Balance\n"
    "01/04/2026,SWIGGY ORDER,1200.00,1200.00\n"
    "05/04/2026,PAYMENT RECEIVED,-200.00,1000.00\n"
)

CUSTOM_MAPPING = {
    "date": "When",
    "description": "What",
    "debit": "Out",
    "credit": "In",
}


async def _create_account(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    name: str = "Preview Savings",
    account_type: str = "savings",
    opening: str = "10000.0000",
) -> UUID:
    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "name": name,
            "account_type": account_type,
            "institution_name": "HDFC Bank",
            "opening_balance": opening,
            "opening_balance_date": "2026-04-01",
        },
    )
    assert response.status_code == 201, response.text
    return UUID(str(response.json()["id"]))


async def _preview(
    client: AsyncClient,
    headers: dict[str, str],
    account_id: UUID,
    csv_text: str,
    *,
    parser_name: str = "bank_csv",
    mapping: dict[str, str] | None = None,
):
    data = {"account_id": str(account_id), "parser_name": parser_name}
    if mapping is not None:
        data["mapping"] = json.dumps(mapping)
    return await client.post(
        "/api/v1/imports/preview",
        headers=headers,
        files={"file": ("statement.csv", csv_text.encode("utf-8"), "text/csv")},
        data=data,
    )


async def _upload(
    client: AsyncClient,
    headers: dict[str, str],
    account_id: UUID,
    csv_text: str,
    *,
    parser_name: str = "bank_csv",
    mapping: dict[str, str] | None = None,
):
    data = {"account_id": str(account_id), "parser_name": parser_name}
    if mapping is not None:
        data["mapping"] = json.dumps(mapping)
    return await client.post(
        "/api/v1/imports",
        headers=headers,
        files={"file": ("statement.csv", csv_text.encode("utf-8"), "text/csv")},
        data=data,
    )


async def test_preview_reports_rows_without_writing(client: AsyncClient) -> None:
    """Preview parses and reconciles but leaves the ledger and batch table untouched."""
    _, headers = await register_and_login(client, "preview@example.com")
    account_id = await _create_account(client, headers)
    csv_text = SAMPLE_CSV + "31/02/2026,BAD DATE ROW,100.00,,\n"

    response = await _preview(client, headers, account_id, csv_text)
    assert response.status_code == 200, response.text
    preview = response.json()

    assert preview["total_rows"] == 3
    assert preview["ready_rows"] == 2
    assert preview["duplicate_rows"] == 0
    assert preview["error_rows"] == 1
    assert len(preview["rows"]) == 2
    assert all(row["status"] == "ready" for row in preview["rows"])
    assert preview["rows"][0]["amount"] == "5000.0000"
    assert preview["detected_columns"]["balance"] == "Balance"
    assert preview["existing_batch_id"] is None
    assert preview["reconciliation"]["is_consistent"] is True
    assert preview["reconciliation"]["statement_closing_balance"] == "14000.0000"
    assert preview["errors"][0]["error_code"] == "INVALID_DATE"

    transactions = await client.get("/api/v1/transactions", headers=headers)
    assert transactions.status_code == 200
    assert transactions.json()["total"] == 0
    assert (await client.get("/api/v1/imports", headers=headers)).json() == []


async def test_preview_mapping_is_reused_by_upload(client: AsyncClient) -> None:
    """The same explicit mapping drives preview and the confirmed import."""
    _, headers = await register_and_login(client, "mapping@example.com")
    account_id = await _create_account(client, headers)

    preview_response = await _preview(
        client, headers, account_id, CUSTOM_HEADERS_CSV, mapping=CUSTOM_MAPPING
    )
    assert preview_response.status_code == 200, preview_response.text
    preview = preview_response.json()
    assert preview["ready_rows"] == 2
    assert preview["detected_columns"]["date"] == "When"
    assert preview["mapping"]["date"] == "When"

    upload_response = await _upload(
        client, headers, account_id, CUSTOM_HEADERS_CSV, mapping=CUSTOM_MAPPING
    )
    assert upload_response.status_code == 201, upload_response.text
    batch = upload_response.json()
    assert batch["inserted_rows"] == 2
    assert batch["status"] == "completed"
    assert batch["source_metadata"]["column_mapping"]["date"] == "When"
    assert batch["source_metadata"]["statement_type"] == "bank_statement"

    listed = await client.get(
        "/api/v1/transactions", headers=headers, params={"account_id": str(account_id)}
    )
    assert listed.json()["total"] == 2


async def test_preview_marks_duplicates_and_existing_file(client: AsyncClient) -> None:
    """A repeated file is recognised before the user confirms another import."""
    _, headers = await register_and_login(client, "preview-dupe@example.com")
    account_id = await _create_account(client, headers)
    first = (await _upload(client, headers, account_id, SAMPLE_CSV)).json()
    assert first["inserted_rows"] == 2

    response = await _preview(client, headers, account_id, SAMPLE_CSV)
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["ready_rows"] == 0
    assert preview["duplicate_rows"] == 2
    assert all(row["status"] == "duplicate" for row in preview["rows"])
    assert preview["existing_batch_id"] == first["id"]
    assert any("already imported" in warning for warning in preview["warnings"])


async def test_retry_reprocesses_archived_file_into_new_batch(client: AsyncClient) -> None:
    """Retry re-parses the stored raw object without a new upload."""
    _, headers = await register_and_login(client, "retry@example.com")
    account_id = await _create_account(client, headers)
    csv_text = SAMPLE_CSV + "31/02/2026,BAD DATE ROW,100.00,,\n"
    original = (await _upload(client, headers, account_id, csv_text)).json()
    assert original["inserted_rows"] == 2
    assert original["status"] == "partial_failed"

    retried = await client.post(
        f"/api/v1/imports/{original['id']}/retry", headers=headers
    )
    assert retried.status_code == 201, retried.text
    retry_batch = retried.json()
    assert retry_batch["id"] != original["id"]
    assert retry_batch["inserted_rows"] == 0
    assert retry_batch["duplicate_rows"] == 2
    assert retry_batch["error_rows"] == 1
    assert retry_batch["source_metadata"]["retry_of_batch_id"] == original["id"]

    batches = (await client.get("/api/v1/imports", headers=headers)).json()
    assert {batch["id"] for batch in batches} == {original["id"], retry_batch["id"]}


async def test_credit_card_preview_uses_opposite_balance_sign(client: AsyncClient) -> None:
    """Credit-card statements reconcile the positive amount due with a negative ledger."""
    _, headers = await register_and_login(client, "card-preview@example.com")
    account_id = await _create_account(
        client,
        headers,
        name="Preview Card",
        account_type="credit_card",
        opening="0.0000",
    )

    response = await _preview(
        client, headers, account_id, CREDIT_CARD_CSV, parser_name="credit_card_csv"
    )
    assert response.status_code == 200, response.text
    preview = response.json()
    assert [row["direction"] for row in preview["rows"]] == ["debit", "credit"]
    assert preview["reconciliation"]["balance_sign"] == -1
    assert preview["reconciliation"]["is_consistent"] is True
    assert preview["reconciliation"]["ledger_closing_balance"] == "-1000.0000"

    upload = await _upload(
        client, headers, account_id, CREDIT_CARD_CSV, parser_name="credit_card_csv"
    )
    assert upload.status_code == 201, upload.text
    assert upload.json()["inserted_rows"] == 2


async def test_preview_rejects_bad_input_and_foreign_accounts(client: AsyncClient) -> None:
    """Invalid mappings, unknown parsers, malformed files, and foreign accounts fail."""
    _, headers_a = await register_and_login(client, "preview-owner@example.com")
    _, headers_b = await register_and_login(client, "preview-intruder@example.com")
    account_id = await _create_account(client, headers_a)

    bad_mapping = await client.post(
        "/api/v1/imports/preview",
        headers=headers_a,
        files={"file": ("statement.csv", SAMPLE_CSV.encode("utf-8"), "text/csv")},
        data={"account_id": str(account_id), "mapping": "{not-json"},
    )
    assert bad_mapping.status_code == 400

    missing_header = await _preview(
        client,
        headers_a,
        account_id,
        SAMPLE_CSV,
        mapping={"date": "Nope", "description": "Description"},
    )
    assert missing_header.status_code == 400
    assert "not present" in missing_header.json()["detail"]

    bad_upload = await _upload(
        client,
        headers_a,
        account_id,
        SAMPLE_CSV,
        mapping={"date": "Nope", "description": "Description"},
    )
    assert bad_upload.status_code == 400
    assert (await client.get("/api/v1/imports", headers=headers_a)).json() == []

    unknown_parser = await _preview(
        client, headers_a, account_id, SAMPLE_CSV, parser_name="excel_magic"
    )
    assert unknown_parser.status_code == 400

    malformed = await _preview(client, headers_a, account_id, "Foo,Bar\n1,2\n")
    assert malformed.status_code == 422

    foreign = await _preview(client, headers_b, account_id, SAMPLE_CSV)
    assert foreign.status_code == 404


async def test_parser_catalogue_exposes_credit_card_and_mapping(client: AsyncClient) -> None:
    """The UI can discover statement types and mapping capability."""
    _, headers = await register_and_login(client, "parsers@example.com")
    response = await client.get("/api/v1/imports/parsers", headers=headers)
    assert response.status_code == 200, response.text
    catalogue = {item["name"]: item for item in response.json()}
    assert catalogue["credit_card_csv"]["statement_type"] == "credit_card_statement"
    assert catalogue["credit_card_csv"]["supports_mapping"] is True
    assert catalogue["excel"]["supports_mapping"] is False
