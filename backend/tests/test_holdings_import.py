"""Tests for holdings ingestion: broker and mutual-fund position imports."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

import pytest
from httpx import AsyncClient
from pydantic import ValidationError
from sqlalchemy import select

from app.db.models import InvestmentHolding, InvestmentInstrument
from app.db.session import get_session_factory, set_rls_user_id
from app.schemas.investments import InstrumentCreate
from tests.conftest import register_and_login

BROKER_CSV = (
    "Symbol,Name,Quantity,Average Cost,Market Value,ISIN\n"
    "INFY,Infosys Ltd,10,1500.50,16000,INE009A01021\n"
    "TCS,Tata Consultancy Services,5,3200.00,17500,INE467B01029\n"
)

MF_CSV = (
    "Scheme Name,Scheme Code,Folio No,Units,NAV,Market Value\n"
    "Parag Parikh Flexi Cap,122639,4482193,125.4300,78.5500,9852.03\n"
    "HDFC Index Fund Nifty 50,119066,9931025,300.0000,180.2500,54075.00\n"
)

NO_COST_CSV = (
    "Symbol,Name,Quantity,Market Value\n"
    "INFY,Infosys Ltd,10,16000\n"
)

ZERO_QTY_CSV = (
    "Symbol,Name,Quantity,Average Cost\n"
    "INFY,Infosys Ltd,0,1500.50\n"
)


async def _upload_holdings(
    client: AsyncClient,
    headers: dict[str, str],
    content: str,
    *,
    parser_name: str = "broker_holdings",
    filename: str = "holdings.csv",
) -> tuple[int, dict]:
    response = await client.post(
        "/api/v1/imports/holdings",
        headers=headers,
        files={"file": (filename, content.encode("utf-8"), "text/csv")},
        data={"parser_name": parser_name},
    )
    body = response.json()
    return response.status_code, body


async def _preview_holdings(
    client: AsyncClient,
    headers: dict[str, str],
    content: str,
    *,
    parser_name: str = "broker_holdings",
) -> dict:
    response = await client.post(
        "/api/v1/imports/holdings/preview",
        headers=headers,
        files={"file": ("holdings.csv", content.encode("utf-8"), "text/csv")},
        data={"parser_name": parser_name},
    )
    assert response.status_code == 200, response.text
    return response.json()


async def _holdings(user_id: UUID) -> list[InvestmentHolding]:
    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_user_id(session, user_id)
        rows = (
            await session.execute(
                select(InvestmentHolding).order_by(InvestmentHolding.id)
            )
        ).scalars()
        return list(rows)


async def test_broker_holdings_preview_does_not_write(client: AsyncClient) -> None:
    """Preview classifies rows and leaves instruments and holdings untouched."""
    user_id, headers = await register_and_login(client, "holdings-preview@example.com")

    body = await _preview_holdings(client, headers, BROKER_CSV)

    assert body["total_rows"] == 2
    assert body["create_rows"] == 2
    assert body["update_rows"] == 0
    assert body["no_change_rows"] == 0
    assert body["error_rows"] == 0
    assert body["rows"][0]["action"] == "create"
    assert body["rows"][0]["symbol"] == "INFY"
    assert body["rows"][0]["asset_type"] == "equity"

    assert await _holdings(user_id) == []


async def test_broker_holdings_import_creates_positions(client: AsyncClient) -> None:
    """A broker file creates instruments and positions with its own cost basis."""
    user_id, headers = await register_and_login(client, "holdings-broker@example.com")

    status_code, batch = await _upload_holdings(client, headers, BROKER_CSV)
    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["dataset_type"] == "holdings"
    assert batch["account_id"] is None
    assert batch["inserted_rows"] == 2
    assert batch["duplicate_rows"] == 0
    assert batch["error_rows"] == 0
    assert batch["finalized_rows"] == 2

    holdings = await _holdings(user_id)
    assert len(holdings) == 2
    by_symbol = {row.instrument_id: row for row in holdings}
    assert len(by_symbol) == 2

    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_user_id(session, user_id)
        instruments = {
            row.symbol: row
            for row in (await session.execute(select(InvestmentInstrument))).scalars()
        }
    assert instruments["INFY"].asset_type == "equity"
    assert instruments["INFY"].provider == "alpha_vantage"
    assert instruments["INFY"].isin == "INE009A01021"

    infy = next(row for row in holdings if row.instrument_id == instruments["INFY"].id)
    assert infy.quantity == Decimal("10")
    assert infy.average_cost_per_unit == Decimal("1500.50")
    assert infy.cost_currency == "INR"


async def test_reimporting_holdings_is_a_no_op(client: AsyncClient) -> None:
    """Re-uploading the same file reports no-change and writes nothing."""
    user_id, headers = await register_and_login(client, "holdings-reimport@example.com")

    await _upload_holdings(client, headers, BROKER_CSV)
    status_code, batch = await _upload_holdings(client, headers, BROKER_CSV)

    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["inserted_rows"] == 0
    assert batch["duplicate_rows"] == 2
    assert batch["finalized_rows"] == 0
    assert batch["skipped_rows"] == 2

    holdings = await _holdings(user_id)
    assert len(holdings) == 2
    assert {row.quantity for row in holdings} == {Decimal("10"), Decimal("5")}


async def test_changed_quantity_updates_the_position(client: AsyncClient) -> None:
    """A new quantity in a later file updates the existing holding in place."""
    user_id, headers = await register_and_login(client, "holdings-update@example.com")

    await _upload_holdings(client, headers, BROKER_CSV)
    changed = BROKER_CSV.replace("INFY,Infosys Ltd,10,", "INFY,Infosys Ltd,12,")
    status_code, batch = await _upload_holdings(client, headers, changed)

    assert status_code == 201, batch
    assert batch["inserted_rows"] == 0
    assert batch["duplicate_rows"] == 1
    assert batch["finalized_rows"] == 1
    assert batch["source_metadata"]["actions"] == {
        "create": 0,
        "update": 1,
        "no_change": 1,
    }

    holdings = await _holdings(user_id)
    quantities = sorted(row.quantity for row in holdings)
    assert quantities == [Decimal("5"), Decimal("12")]


async def test_market_value_is_never_used_as_cost_basis(client: AsyncClient) -> None:
    """A file without average cost is rejected rather than stored as zero."""
    user_id, headers = await register_and_login(client, "holdings-nocost@example.com")

    status_code, batch = await _upload_holdings(client, headers, NO_COST_CSV)
    assert status_code == 201, batch
    assert batch["status"] == "failed"
    assert batch["error_rows"] == 1
    assert batch["inserted_rows"] == 0

    assert await _holdings(user_id) == []

    errors = await client.get(
        f"/api/v1/imports/{batch['id']}/errors", headers=headers
    )
    assert errors.status_code == 200
    payload = errors.json()
    assert payload[0]["rule_code"] == "MISSING_COST_BASIS"
    assert payload[0]["dataset_type"] == "holdings"


async def test_zero_quantity_rows_are_reported(client: AsyncClient) -> None:
    """An empty position is surfaced as an error instead of silently dropped."""
    user_id, headers = await register_and_login(client, "holdings-zero@example.com")

    status_code, batch = await _upload_holdings(client, headers, ZERO_QTY_CSV)
    assert status_code == 201, batch
    assert batch["status"] == "failed"
    assert batch["error_rows"] == 1

    errors = await client.get(
        f"/api/v1/imports/{batch['id']}/errors", headers=headers
    )
    assert errors.json()[0]["rule_code"] == "ZERO_QUANTITY"
    assert await _holdings(user_id) == []


async def test_mutual_fund_holdings_import(client: AsyncClient) -> None:
    """Mutual-fund statements become amfi instruments with folio provenance."""
    user_id, headers = await register_and_login(client, "holdings-mf@example.com")

    status_code, batch = await _upload_holdings(
        client, headers, MF_CSV, parser_name="mutual_fund_holdings"
    )
    assert status_code == 201, batch
    assert batch["status"] == "completed"
    assert batch["inserted_rows"] == 2

    holdings = await _holdings(user_id)
    assert len(holdings) == 2
    assert {row.cost_currency for row in holdings} == {"INR"}

    factory = get_session_factory()
    async with factory() as session, session.begin():
        await set_rls_user_id(session, user_id)
        instruments = list(
            (await session.execute(select(InvestmentInstrument))).scalars()
        )
    assert {row.asset_type for row in instruments} == {"mutual_fund"}
    assert {row.provider for row in instruments} == {"amfi"}
    # The AMFI scheme code is carried as the provider's asset id.
    assert {row.provider_asset_id for row in instruments} == {"122639", "119066"}


async def test_holdings_are_isolated_between_users(client: AsyncClient) -> None:
    """One user's imported positions never appear in another user's portfolio."""
    _, headers_a = await register_and_login(client, "holdings-iso-a@example.com")
    user_b, headers_b = await register_and_login(client, "holdings-iso-b@example.com")

    await _upload_holdings(client, headers_a, BROKER_CSV)

    response = await client.get("/api/v1/investments/holdings", headers=headers_b)
    assert response.status_code == 200
    assert response.json() == []
    assert await _holdings(user_b) == []


async def test_unknown_holdings_parser_is_rejected(client: AsyncClient) -> None:
    """A statement parser cannot be used to read a position file."""
    _, headers = await register_and_login(client, "holdings-parser@example.com")

    status_code, body = await _upload_holdings(
        client, headers, BROKER_CSV, parser_name="bank_csv"
    )
    assert status_code == 400
    assert "Unknown holdings parser" in body["detail"]


async def test_empty_holdings_file_is_rejected(client: AsyncClient) -> None:
    """An empty upload fails cleanly before any parsing happens."""
    _, headers = await register_and_login(client, "holdings-empty@example.com")

    response = await client.post(
        "/api/v1/imports/holdings/preview",
        headers=headers,
        files={"file": ("holdings.csv", b"", "text/csv")},
        data={"parser_name": "broker_holdings"},
    )
    assert response.status_code == 400


def test_crypto_instrument_requires_provider_asset_id() -> None:
    """Crypto instruments keep the bare-ticker rejection enforced on import."""
    with pytest.raises(ValidationError, match="provider_asset_id is required"):
        InstrumentCreate(
            symbol="SOL",
            name="Solana",
            asset_type="crypto",
            provider="coingecko",
        )


def test_mutual_fund_instrument_requires_an_allowed_provider() -> None:
    """Only providers without a fund NAV feed yet are accepted for funds."""
    with pytest.raises(ValidationError, match="not priced by the configured"):
        InstrumentCreate(
            symbol="PPFC",
            name="Parag Parikh Flexi Cap",
            asset_type="mutual_fund",
            provider="alpha_vantage",
        )

    allowed = InstrumentCreate(
        symbol="PPFC",
        name="Parag Parikh Flexi Cap",
        asset_type="mutual_fund",
        provider="amfi",
        provider_asset_id="122639",
    )
    assert allowed.provider == "amfi"
