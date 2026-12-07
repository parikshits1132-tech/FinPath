"""Tests for assets, liabilities, and balances record ingestion (Phase 5).

Covers the keyed-record merge semantics: preview without writes, create /
update / no-change classification, duplicate detection on re-import, the
credit-card exclusion, and the explicit opening-balance confirmation gate on
both the balances import and the account PATCH endpoint.
"""

from __future__ import annotations

import io
from decimal import Decimal
from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import select

from app.db.models import Asset, FinancialAccount, Liability
from app.db.session import get_session_factory, set_rls_user_id
from tests.conftest import register_and_login

ASSETS_CSV = (
    "Name,Asset Class,Current Value,Valuation Date,Notes\n"
    "Fixed Deposit 1,fixed deposit,50000,2026-12-01,\n"
    "Gold Jewellery,gold,120000.5000,2026-12-01,Locker\n"
    "Emergency Fund,cash,250000,2026-12-01,\n"
)

ASSETS_CSV_REVALUED = (
    "Name,Asset Class,Current Value,Valuation Date,Notes\n"
    "Fixed Deposit 1,fixed deposit,50000,2026-12-01,\n"
    "Gold Jewellery,gold,130000,2026-12-01,Locker\n"
    "Emergency Fund,cash,250000,2026-12-01,\n"
)

MARKET_CLASS_CSV = (
    "Name,Asset Class,Current Value,Valuation Date\n"
    "Reliance Shares,equity,18000,2026-12-01\n"
    "Gold Coin,gold,10000,2026-12-01\n"
)

INVALID_ASSETS_CSV = (
    "Name,Asset Class,Current Value,Valuation Date,Currency\n"
    "Paintings,impressionist,90000,2026-12-01,\n"
    "Gold Coin,gold,10000,2026-12-01,USD\n"
)

LIABILITIES_CSV = (
    "Name,Type,Principal,Rate,EMI,As Of\n"
    "Home Loan,home loan,2500000,8.5%,18000,2026-12-01\n"
    "Car Loan,auto loan,400000,9.2,9000,2026-12-01\n"
)

CREDIT_CARD_CSV = (
    "Name,Type,Principal,Rate,EMI,As Of\n"
    "Home Loan,home loan,2500000,8.5,18000,2026-12-01\n"
    "Credit Card Bill,credit card,45000,,,2026-12-01\n"
)

INCOMPLETE_LIABILITIES_CSV = (
    "Name,Type,Principal,Rate,EMI,As Of\n"
    "Home Loan,home loan,,8.5,18000,2026-12-01\n"
    "Car Loan,auto loan,400000,9.2,9000,\n"
)

BALANCES_CSV = (
    "Account Name,Account Type,Institution,Opening Balance,Opening Balance Date\n"
    "HDFC Savings,savings,HDFC Bank,25000.75,2026-04-01\n"
)


def _balances_csv(opening_balance: str, opening_date: str = "2026-04-01") -> str:
    return (
        "Account Name,Account Type,Institution,Opening Balance,Opening Balance Date\n"
        f"HDFC Savings,savings,HDFC Bank,{opening_balance},{opening_date}\n"
    )


async def _post_record(
    client: AsyncClient,
    headers: dict[str, str],
    path: str,
    content: str | bytes,
    *,
    filename: str = "records.csv",
    data: dict[str, str] | None = None,
) -> tuple[int, dict]:
    payload = content.encode("utf-8") if isinstance(content, str) else content
    response = await client.post(
        path,
        headers=headers,
        files={"file": (filename, payload, "text/csv")},
        data=data or {},
    )
    return response.status_code, response.json()


async def _preview_record(
    client: AsyncClient,
    headers: dict[str, str],
    path: str,
    content: str,
) -> dict:
    status_code, body = await _post_record(client, headers, path, content)
    assert status_code == 200, body
    return body


async def _error_codes(client: AsyncClient, headers: dict[str, str], batch_id: str) -> list[str]:
    response = await client.get(f"/api/v1/imports/{batch_id}/errors", headers=headers)
    assert response.status_code == 200, response.text
    return [row["rule_code"] for row in response.json()]


async def _assets(user_id: UUID) -> list[Asset]:
    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_user_id(session, user_id)
        return list((await session.execute(select(Asset))).scalars())


async def _liabilities(user_id: UUID) -> list[Liability]:
    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_user_id(session, user_id)
        return list((await session.execute(select(Liability))).scalars())


async def _accounts(user_id: UUID) -> list[FinancialAccount]:
    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_user_id(session, user_id)
        return list((await session.execute(select(FinancialAccount))).scalars())


async def _listed_assets(client: AsyncClient, headers: dict[str, str]) -> dict[str, dict]:
    response = await client.get("/api/v1/assets", headers=headers)
    assert response.status_code == 200, response.text
    return {row["name"]: row for row in response.json()}


async def _create_account(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    name: str = "HDFC Savings",
    opening_balance: str = "10000.0000",
    opening_date: str = "2026-01-01",
) -> dict:
    response = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "name": name,
            "account_type": "savings",
            "institution_name": "HDFC Bank",
            "opening_balance": opening_balance,
            "opening_balance_date": opening_date,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_assets_preview_does_not_write(client: AsyncClient) -> None:
    """Preview classifies asset rows without persisting anything."""
    user_id, headers = await register_and_login(client, "assets-preview@example.com")

    body = await _preview_record(
        client, headers, "/api/v1/imports/assets/preview", ASSETS_CSV
    )

    assert body["dataset_type"] == "assets"
    assert body["source_code"] == "assets_csv"
    assert body["total_rows"] == 3
    assert body["create_rows"] == 3
    assert body["update_rows"] == 0
    assert body["no_change_rows"] == 0
    assert body["error_rows"] == 0
    assert body["rows"][0]["action"] == "create"
    assert body["rows"][0]["fields"]["current_value"] == "50000.0000"
    assert await _assets(user_id) == []


async def test_assets_import_creates_and_reimport_is_noop(client: AsyncClient) -> None:
    """Importing creates assets once; the same file again is a duplicate no-op."""
    user_id, headers = await register_and_login(client, "assets-import@example.com")

    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/assets", ASSETS_CSV
    )
    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["dataset_type"] == "assets"
    assert batch["account_id"] is None
    assert batch["inserted_rows"] == 3
    assert batch["duplicate_rows"] == 0
    assert batch["error_rows"] == 0
    assert batch["finalized_rows"] == 3

    listed = await _listed_assets(client, headers)
    assert set(listed) == {"Fixed Deposit 1", "Gold Jewellery", "Emergency Fund"}
    assert listed["Gold Jewellery"]["current_value"] == "120000.5000"
    assert listed["Gold Jewellery"]["asset_class"] == "gold"
    assert listed["Gold Jewellery"]["notes"] == "Locker"
    assert listed["Fixed Deposit 1"]["valuation_date"] == "2026-12-01"

    status_code, second = await _post_record(
        client, headers, "/api/v1/imports/assets", ASSETS_CSV
    )
    assert status_code == 201, second
    assert second["status"] == "completed"
    assert second["inserted_rows"] == 0
    assert second["duplicate_rows"] == 3
    assert second["finalized_rows"] == 0

    assert len(await _assets(user_id)) == 3


async def test_assets_import_updates_changed_valuation(client: AsyncClient) -> None:
    """Only the changed row updates; unchanged rows stay untouched."""
    _, headers = await register_and_login(client, "assets-update@example.com")

    await _post_record(client, headers, "/api/v1/imports/assets", ASSETS_CSV)
    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/assets", ASSETS_CSV_REVALUED
    )

    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["inserted_rows"] == 0
    assert batch["finalized_rows"] == 1
    assert batch["duplicate_rows"] == 2

    listed = await _listed_assets(client, headers)
    assert listed["Gold Jewellery"]["current_value"] == "130000.0000"
    assert listed["Fixed Deposit 1"]["current_value"] == "50000.0000"


async def test_market_asset_class_rejected_still_imports_valid_rows(
    client: AsyncClient,
) -> None:
    """Equity rows are rejected with a pointer to the holdings import."""
    user_id, headers = await register_and_login(client, "assets-market@example.com")

    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/assets", MARKET_CLASS_CSV
    )
    assert status_code == 201, batch
    assert batch["status"] == "partial_failed"
    assert batch["inserted_rows"] == 1
    assert batch["error_rows"] == 1

    codes = await _error_codes(client, headers, str(batch["id"]))
    assert codes == ["INVALID_ASSET_CLASS"]

    listed = await _listed_assets(client, headers)
    assert set(listed) == {"Gold Coin"}
    assert len(await _assets(user_id)) == 1


async def test_assets_invalid_class_and_currency_are_row_errors(
    client: AsyncClient,
) -> None:
    """Unknown classes and non-INR rows fail instead of being coerced."""
    user_id, headers = await register_and_login(client, "assets-invalid@example.com")

    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/assets", INVALID_ASSETS_CSV
    )
    assert status_code == 201, batch
    assert batch["status"] == "failed"
    assert batch["inserted_rows"] == 0
    assert batch["error_rows"] == 2

    codes = set(await _error_codes(client, headers, str(batch["id"])))
    assert codes == {"INVALID_ASSET_CLASS", "UNSUPPORTED_CURRENCY"}
    assert await _assets(user_id) == []


async def test_assets_excel_import(client: AsyncClient) -> None:
    """An .xlsx assets sheet flows through the same pipeline as CSV."""
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Name", "Asset Class", "Current Value", "Valuation Date"])
    sheet.append(["Sovereign Gold Bond", "gold", 75000, "2026-11-30"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    workbook.close()

    _, headers = await register_and_login(client, "assets-excel@example.com")
    status_code, batch = await _post_record(
        client,
        headers,
        "/api/v1/imports/assets",
        buffer.getvalue(),
        filename="assets.xlsx",
    )
    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["inserted_rows"] == 1

    listed = await _listed_assets(client, headers)
    assert listed["Sovereign Gold Bond"]["current_value"] == "75000.0000"
    assert listed["Sovereign Gold Bond"]["valuation_date"] == "2026-11-30"


async def test_liabilities_import_creates_term_loans(client: AsyncClient) -> None:
    """Term loans import with rate, EMI, and as-of date preserved."""
    user_id, headers = await register_and_login(client, "liabilities-import@example.com")

    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/liabilities", LIABILITIES_CSV
    )
    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["dataset_type"] == "liabilities"
    assert batch["inserted_rows"] == 2

    response = await client.get("/api/v1/liabilities", headers=headers)
    assert response.status_code == 200
    by_name = {row["name"]: row for row in response.json()}
    assert set(by_name) == {"Home Loan", "Car Loan"}
    home = by_name["Home Loan"]
    assert home["liability_type"] == "home_loan"
    assert home["principal_outstanding"] == "2500000.0000"
    assert Decimal(str(home["interest_rate_annual"])) == Decimal("8.5")
    assert home["emi_amount"] == "18000.0000"
    assert home["as_of_date"] == "2026-12-01"
    assert len(await _liabilities(user_id)) == 2


async def test_credit_card_liability_row_is_rejected(client: AsyncClient) -> None:
    """Credit cards are accounts in FinPath, so the liability row fails clearly."""
    user_id, headers = await register_and_login(client, "liabilities-cc@example.com")

    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/liabilities", CREDIT_CARD_CSV
    )
    assert status_code == 201, batch
    assert batch["status"] == "partial_failed"
    assert batch["inserted_rows"] == 1
    assert batch["error_rows"] == 1

    codes = await _error_codes(client, headers, str(batch["id"]))
    assert codes == ["CREDIT_CARD_NOT_A_LIABILITY"]

    liabilities = await _liabilities(user_id)
    assert [row.name for row in liabilities] == ["Home Loan"]


async def test_liability_missing_fields_are_row_errors(client: AsyncClient) -> None:
    """A missing principal or date is a row error, never a zero or a guess."""
    user_id, headers = await register_and_login(client, "liabilities-missing@example.com")

    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/liabilities", INCOMPLETE_LIABILITIES_CSV
    )
    assert status_code == 201, batch
    assert batch["status"] == "failed"
    assert batch["inserted_rows"] == 0
    assert batch["error_rows"] == 2

    codes = set(await _error_codes(client, headers, str(batch["id"])))
    assert codes == {"INVALID_PRINCIPAL", "MISSING_DATE"}
    assert await _liabilities(user_id) == []


async def test_balances_import_creates_account(client: AsyncClient) -> None:
    """A balances file creates an account whose derived balance starts at open."""
    user_id, headers = await register_and_login(client, "balances-create@example.com")

    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/balances", BALANCES_CSV
    )
    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["dataset_type"] == "balances"
    assert batch["account_id"] is None
    assert batch["inserted_rows"] == 1

    response = await client.get("/api/v1/accounts", headers=headers)
    assert response.status_code == 200
    accounts = response.json()
    assert len(accounts) == 1
    assert accounts[0]["name"] == "HDFC Savings"
    assert accounts[0]["account_type"] == "savings"
    assert accounts[0]["institution_name"] == "HDFC Bank"
    assert accounts[0]["opening_balance"] == "25000.7500"
    assert accounts[0]["derived_balance"] == "25000.7500"
    assert accounts[0]["opening_balance_date"] == "2026-04-01"
    assert len(await _accounts(user_id)) == 1


async def test_balances_opening_change_requires_confirmation(
    client: AsyncClient,
) -> None:
    """Changing an existing opening balance is blocked until explicitly confirmed."""
    user_id, headers = await register_and_login(client, "balances-gate@example.com")
    await _create_account(client, headers)

    preview = await _preview_record(
        client, headers, "/api/v1/imports/balances/preview", _balances_csv("50000")
    )
    assert preview["confirmation_required_rows"] == 1
    assert preview["rows"][0]["action"] == "update"
    assert preview["rows"][0]["requires_confirmation"] is True
    assert any("confirm_opening_balance" in w for w in preview["warnings"])

    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/balances", _balances_csv("50000")
    )
    assert status_code == 201, batch
    assert batch["status"] == "failed"
    assert batch["error_rows"] == 1
    assert batch["finalized_rows"] == 0

    codes = await _error_codes(client, headers, str(batch["id"]))
    assert codes == ["OPENING_BALANCE_CONFIRMATION_REQUIRED"]

    accounts = await _accounts(user_id)
    assert len(accounts) == 1
    assert accounts[0].opening_balance == Decimal("10000.0000")
    assert accounts[0].opening_balance_date.isoformat() == "2026-01-01"


async def test_balances_opening_change_applied_with_confirmation(
    client: AsyncClient,
) -> None:
    """With confirmation the new opening balance applies and shifts the balance."""
    _, headers = await register_and_login(client, "balances-confirm@example.com")
    await _create_account(client, headers)

    status_code, batch = await _post_record(
        client,
        headers,
        "/api/v1/imports/balances",
        _balances_csv("50000", opening_date="2026-04-01"),
        data={"confirm_opening_balance": "true"},
    )
    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["error_rows"] == 0
    assert batch["finalized_rows"] == 1

    response = await client.get("/api/v1/accounts", headers=headers)
    account = response.json()[0]
    assert account["opening_balance"] == "50000.0000"
    assert account["opening_balance_date"] == "2026-04-01"
    assert account["derived_balance"] == "50000.0000"


async def test_balances_new_account_requires_account_type(
    client: AsyncClient,
) -> None:
    """A row for a brand-new account must say what kind of account it is."""
    user_id, headers = await register_and_login(client, "balances-type@example.com")

    content = (
        "Account Name,Account Type,Institution,Opening Balance,Opening Balance Date\n"
        "New Wallet,,,3000,2026-04-01\n"
    )
    status_code, batch = await _post_record(
        client, headers, "/api/v1/imports/balances", content
    )
    assert status_code == 201, batch
    assert batch["status"] == "failed"
    assert batch["error_rows"] == 1

    codes = await _error_codes(client, headers, str(batch["id"]))
    assert codes == ["MISSING_ACCOUNT_TYPE"]
    assert await _accounts(user_id) == []


async def test_patch_opening_balance_requires_confirmation(
    client: AsyncClient,
) -> None:
    """PATCH rejects opening-balance shifts without confirm_opening_balance."""
    _, headers = await register_and_login(client, "accounts-gate@example.com")
    created = await _create_account(client, headers)
    account_id = str(created["id"])

    blocked = await client.patch(
        f"/api/v1/accounts/{account_id}",
        headers=headers,
        json={"opening_balance": "20000.0000"},
    )
    assert blocked.status_code == 409
    assert "confirm_opening_balance" in blocked.json()["detail"]

    date_only = await client.patch(
        f"/api/v1/accounts/{account_id}",
        headers=headers,
        json={"opening_balance_date": "2026-02-01"},
    )
    assert date_only.status_code == 409

    confirmed = await client.patch(
        f"/api/v1/accounts/{account_id}",
        headers=headers,
        json={"opening_balance": "20000.0000", "confirm_opening_balance": True},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["opening_balance"] == "20000.0000"

    # Re-sending the same value is not a shift and needs no confirmation.
    same_value = await client.patch(
        f"/api/v1/accounts/{account_id}",
        headers=headers,
        json={"opening_balance": "20000.0000"},
    )
    assert same_value.status_code == 200

    # Unrelated edits never trigger the gate.
    renamed = await client.patch(
        f"/api/v1/accounts/{account_id}",
        headers=headers,
        json={"name": "HDFC Primary"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "HDFC Primary"


async def test_records_unknown_parser_is_rejected(client: AsyncClient) -> None:
    """A statement parser cannot be used to read a record file."""
    _, headers = await register_and_login(client, "records-parser@example.com")

    status_code, body = await _post_record(
        client,
        headers,
        "/api/v1/imports/assets",
        ASSETS_CSV,
        data={"parser_name": "bank_csv"},
    )
    assert status_code == 400
    assert "Unknown parser" in body["detail"]
    assert "assets_csv" in body["detail"]


async def test_records_are_isolated_between_users(client: AsyncClient) -> None:
    """One user's imported records never leak into another user's portfolio."""
    user_a, headers_a = await register_and_login(client, "records-iso-a@example.com")
    user_b, headers_b = await register_and_login(client, "records-iso-b@example.com")

    await _post_record(client, headers_a, "/api/v1/imports/assets", ASSETS_CSV)

    response = await client.get("/api/v1/assets", headers=headers_b)
    assert response.status_code == 200
    assert response.json() == []
    assert await _assets(user_b) == []

    # The same file is a fresh create for the second user, not a shared duplicate.
    status_code, batch = await _post_record(
        client, headers_b, "/api/v1/imports/assets", ASSETS_CSV
    )
    assert status_code == 201, batch
    assert batch["inserted_rows"] == 3
    assert len(await _assets(user_a)) == 3
    assert len(await _assets(user_b)) == 3
