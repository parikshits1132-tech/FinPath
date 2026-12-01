"""Tests for Excel (.xlsx) statement ingestion and the shared CSV pipeline."""

from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import openpyxl
from finpath_core.ingestion import parse_statement_excel
from httpx import AsyncClient

from tests.conftest import register_and_login


def _workbook_bytes(rows: list[list[object]]) -> bytes:
    """Build an in-memory .xlsx workbook with a single active sheet."""
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_excel_parser_handles_typed_cells() -> None:
    """Typed date/number cells reuse the CSV parser's aliases and validation."""
    data = _workbook_bytes(
        [
            ["Date", "Description", "Debit", "Credit"],
            [datetime(2026, 4, 1), "SWIGGY ORDER", 450.5, None],
            [datetime(2026, 4, 2), "SALARY CREDIT", None, 120000],
            [None, None, None, None],
        ]
    )
    result = parse_statement_excel(data)
    assert len(result.transactions) == 2
    first = result.transactions[0]
    assert first.transaction_date == date(2026, 4, 1)
    assert first.direction == "debit"
    assert first.amount == Decimal("450.5")
    second = result.transactions[1]
    assert second.direction == "credit"
    assert second.amount == Decimal("120000")


async def test_excel_upload_imports_transactions(client: AsyncClient) -> None:
    """An .xlsx upload is archived with the Excel content type and inserted."""
    user_id, headers = await register_and_login(client, "excel@example.com")
    account = await client.post(
        "/api/v1/accounts",
        headers=headers,
        json={
            "name": "Excel Savings",
            "account_type": "savings",
            "institution_name": "HDFC Bank",
            "opening_balance": "10000.0000",
            "opening_balance_date": "2026-04-01",
        },
    )
    assert account.status_code == 201, account.text
    account_id = UUID(str(account.json()["id"]))

    data = _workbook_bytes(
        [
            ["Date", "Description", "Debit", "Credit", "Reference"],
            [datetime(2026, 4, 1), "SWIGGY ORDER", 450.5, None, "TXN1"],
            [datetime(2026, 4, 2), "SALARY CREDIT", None, 120000, "SAL1"],
            [datetime(2026, 4, 5), "AMAZON PURCHASE", 2999, None, "TXN4"],
        ]
    )
    response = await client.post(
        "/api/v1/imports",
        headers=headers,
        files={
            "file": (
                "statement.xlsx",
                data,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"account_id": str(account_id), "parser_name": "excel"},
    )
    assert response.status_code == 201, response.text
    batch = response.json()
    assert batch["parser_name"] == "excel"
    assert batch["status"] == "completed"
    assert batch["total_rows"] == 3
    assert batch["inserted_rows"] == 3
    assert batch["error_rows"] == 0
    assert batch["raw_object_key"].endswith(".xlsx")

    listed = await client.get(
        "/api/v1/transactions", headers=headers, params={"account_id": str(account_id)}
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 3
