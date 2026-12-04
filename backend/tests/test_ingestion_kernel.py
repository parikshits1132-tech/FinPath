"""Tests for the generic ingestion kernel: sources, idempotency, and staging."""

from __future__ import annotations

import hashlib
from uuid import UUID

from httpx import AsyncClient
from sqlalchemy import func, select

from app.db.models import (
    FinancialAccount,
    FinancialTransaction,
    ImportBatch,
    IngestionMappingProfile,
    IngestionStagingRow,
)
from app.services.ingestion import IngestionPipeline, IngestionRequest
from app.services.ingestion import sources as source_service
from app.services.ingestion import staging as staging_service
from app.services.storage import get_storage
from tests.conftest import open_rls_session, register_and_login

SAMPLE_CSV = (
    "Date,Description,Debit,Credit,Reference\n"
    "01/04/2026,SWIGGY ORDER,450.50,,TXN1\n"
    "02/04/2026,SALARY CREDIT,,120000.00,SAL1\n"
)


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


async def test_data_source_registry_is_seeded(client: AsyncClient) -> None:
    """The migration seeds statement, market-data, economic, and synthetic sources."""
    _, headers = await register_and_login(client, "kernel-sources@example.com")

    response = await client.get("/api/v1/data-sources", headers=headers)
    assert response.status_code == 200, response.text
    sources = response.json()
    codes = {source["code"] for source in sources}
    assert {
        "bank_csv",
        "credit_card_csv",
        "excel",
        "broker_holdings",
        "mutual_fund_holdings",
        "alpha_vantage",
        "coingecko",
        "frankfurter",
        "rbi_dbie",
        "finpath_synthetic",
    } <= codes
    assert all(source["is_enabled"] for source in sources)

    synthetic = next(source for source in sources if source["code"] == "finpath_synthetic")
    assert synthetic["is_demo"] is True
    assert "holdings" in synthetic["dataset_types"]

    one = await client.get("/api/v1/data-sources/bank_csv", headers=headers)
    assert one.status_code == 200
    assert one.json()["category"] == "bank_statement"


async def test_statement_pipeline_is_idempotent(client: AsyncClient) -> None:
    """Re-running the same batch returns the original batch and no new rows."""
    user_id, headers = await register_and_login(client, "kernel-idempotent@example.com")
    account_id = await _create_account(client, headers)

    request = IngestionRequest(
        user_id=user_id,
        dataset_type="transactions",
        account_id=account_id,
        file_name="statement.csv",
        content=SAMPLE_CSV.encode("utf-8"),
        parser_name="bank_csv",
    )

    async with open_rls_session(user_id) as session:
        pipeline = IngestionPipeline(session, get_storage())
        first = await pipeline.process(request)
        second = await pipeline.process(request)

        assert first.batch.id == second.batch.id
        assert first.batch.dataset_type == "transactions"
        assert first.batch.source_id is not None
        assert first.batch.idempotency_key is not None
        assert first.batch.finalized_rows == 2
        assert first.batch.skipped_rows == 0
        assert second.finalized_rows == first.finalized_rows

        count = (
            await session.execute(
                select(func.count()).select_from(FinancialTransaction)
            )
        ).scalar_one()
        assert count == 2

        batch = (
            await session.execute(
                select(ImportBatch).where(ImportBatch.id == first.batch.id)
            )
        ).scalar_one()
        assert batch.file_sha256 == hashlib.sha256(SAMPLE_CSV.encode("utf-8")).hexdigest()


async def test_staging_rows_are_user_scoped(client: AsyncClient) -> None:
    """Staging rows are visible only to their owner under RLS."""
    user_a, _ = await register_and_login(client, "kernel-staging-a@example.com")
    user_b, _ = await register_and_login(client, "kernel-staging-b@example.com")

    async with open_rls_session(user_a) as session:
        source = await source_service.get_source_by_code(session, "broker_holdings")
        assert source is not None
        batch = ImportBatch(
            user_id=user_a,
            account_id=None,
            source_id=source.id,
            dataset_type="holdings",
            source_kind="file_upload",
            parser_name="broker_holdings",
            file_name="holdings.csv",
            file_sha256="a" * 64,
            raw_object_key=f"raw/{user_a}/staging/holdings.csv",
            file_size_bytes=1,
            status="staged",
        )
        session.add(batch)
        await session.flush()
        rows = await staging_service.add_rows(
            session,
            user_id=user_a,
            batch_id=batch.id,
            dataset_type="holdings",
            rows=[
                {
                    "row_number": 1,
                    "raw_payload": {"symbol": "INFY", "quantity": "10"},
                    "normalized_payload": {"symbol": "INFY", "quantity": "10"},
                    "fingerprint": "f" * 64,
                }
            ],
        )
        assert len(rows) == 1
        assert rows[0].status == "valid"

    async with open_rls_session(user_b) as session:
        count_b = (
            await session.execute(
                select(func.count()).select_from(IngestionStagingRow)
            )
        ).scalar_one()
        assert count_b == 0

    async with open_rls_session(user_a) as session:
        count_a = (
            await session.execute(
                select(func.count()).select_from(IngestionStagingRow)
            )
        ).scalar_one()
        assert count_a == 1


async def test_user_mapping_profiles_are_isolated(client: AsyncClient) -> None:
    """User mapping profiles are private; the table exists for reuse."""
    user_a, _ = await register_and_login(client, "kernel-map-a@example.com")
    user_b, _ = await register_and_login(client, "kernel-map-b@example.com")

    async with open_rls_session(user_a) as session:
        source = await source_service.get_source_by_code(session, "bank_csv")
        assert source is not None
        session.add(
            IngestionMappingProfile(
                user_id=user_a,
                source_id=source.id,
                dataset_type="transactions",
                name="HDFC savings",
                mapping={"date": "Date", "amount": "Debit"},
                version=1,
                is_default=True,
            )
        )
        await session.flush()

    async with open_rls_session(user_b) as session:
        count_b = (
            await session.execute(
                select(func.count()).select_from(IngestionMappingProfile)
            )
        ).scalar_one()
        assert count_b == 0

    async with open_rls_session(user_a) as session:
        profile = (
            await session.execute(
                select(IngestionMappingProfile).where(
                    IngestionMappingProfile.user_id == user_a
                )
            )
        ).scalar_one()
        assert profile.name == "HDFC savings"


async def test_generic_batch_can_exist_without_account(client: AsyncClient) -> None:
    """Non-statement batches are not tied to a financial account."""
    user_id, _ = await register_and_login(client, "kernel-batch@example.com")

    async with open_rls_session(user_id) as session:
        source = await source_service.get_source_by_code(session, "broker_holdings")
        assert source is not None
        batch = ImportBatch(
            user_id=user_id,
            account_id=None,
            source_id=source.id,
            dataset_type="holdings",
            source_kind="file_upload",
            parser_name="broker_holdings",
            file_name="holdings.csv",
            file_sha256="b" * 64,
            raw_object_key=f"raw/{user_id}/batch/holdings.csv",
            file_size_bytes=1,
            status="staged",
        )
        session.add(batch)
        await session.flush()
        assert batch.account_id is None
        assert batch.dataset_type == "holdings"

    async with open_rls_session(user_id) as session:
        account_count = (
            await session.execute(
                select(func.count()).select_from(FinancialAccount)
            )
        ).scalar_one()
        assert account_count == 0
        stored = (
            await session.execute(
                select(ImportBatch).where(ImportBatch.id == batch.id)
            )
        ).scalar_one()
        assert stored.account_id is None
        assert stored.finalized_rows == 0
        assert stored.skipped_rows == 0
        assert stored.is_demo is False


async def test_batch_defaults_are_database_safe(client: AsyncClient) -> None:
    """Existing-style batches receive the transaction defaults after migration."""
    user_id, _ = await register_and_login(client, "kernel-defaults@example.com")

    async with open_rls_session(user_id) as session:
        batch = ImportBatch(
            user_id=user_id,
            account_id=None,
            parser_name="bank_csv",
            file_name="legacy.csv",
            file_sha256="c" * 64,
            raw_object_key=f"raw/{user_id}/legacy/legacy.csv",
            file_size_bytes=1,
            status="pending",
        )
        session.add(batch)
        await session.flush()
        await session.refresh(batch)
        assert batch.dataset_type == "transactions"
        assert batch.source_kind == "file_upload"
        assert batch.schema_version == "1"
        assert batch.is_demo is False
        assert batch.finalized_rows == 0
        assert batch.skipped_rows == 0
        assert batch.account_id is None
