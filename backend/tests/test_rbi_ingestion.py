"""Tests for RBI DBIE CSV ingestion into economic_indicators."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.db.models import EconomicIndicator
from app.services.market_data.services.rbi_ingestion import (
    RbiIngestError,
    ingest_csv,
)
from tests.conftest import open_rls_session

CSV_TEXT = """indicator_code,observation_date,value
CPI_GENERAL,2026-08-01,186.2
CPI_GENERAL,2026-09-01,187.1
CPI_FOOD,2026-09-01,193.4
"""


async def test_ingest_records_dataset_provenance_and_is_idempotent() -> None:
    retrieved_at = datetime(2026, 10, 2, 9, 30, tzinfo=UTC)
    async with open_rls_session(None) as session:
        first = await ingest_csv(
            session,
            CSV_TEXT,
            dataset_id="RBI_DBIE_CPI",
            retrieved_at=retrieved_at,
        )
        assert first.rows_read == 3
        assert first.inserted == 3
        assert first.updated == 0
        assert first.rejected == 0

    async with open_rls_session(None) as session:
        second = await ingest_csv(
            session,
            CSV_TEXT,
            dataset_id="RBI_DBIE_CPI",
            retrieved_at=retrieved_at,
        )
        assert second.inserted == 0
        assert second.updated == 3
        rows = (
            (
                await session.execute(
                    select(EconomicIndicator).order_by(
                        EconomicIndicator.indicator_code
                    )
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 3
        general = next(row for row in rows if row.indicator_code == "CPI_GENERAL")
        assert general.dataset_id == "RBI_DBIE_CPI"
        assert general.unit == "index"
        assert general.frequency == "monthly"
        assert general.observation_date.isoformat() == "2026-08-01"
        assert general.value == Decimal("186.2")
        assert general.retrieved_at == retrieved_at


async def test_bad_rows_are_rejected_and_do_not_overwrite_valid_data() -> None:
    bad_csv = """indicator_code,observation_date,value
CPI_GENERAL,2026-08-01,186.2
CPI_GENERAL,not-a-date,999
CPI_GENERAL,2026-09-01,
,2026-09-01,10
"""
    async with open_rls_session(None) as session:
        report = await ingest_csv(session, bad_csv, dataset_id="RBI_DBIE_CPI")
        assert report.inserted == 1
        assert report.rejected == 3
        assert len(report.errors) == 3
        rows = (await session.execute(select(EconomicIndicator))).scalars().all()
        assert len(rows) == 1
        assert rows[0].value == Decimal("186.2")


async def test_missing_required_columns_raise() -> None:
    async with open_rls_session(None) as session:
        with pytest.raises(RbiIngestError):
            await ingest_csv(
                session,
                "indicator_code,value\nCPI_GENERAL,100\n",
                dataset_id="RBI_DBIE_CPI",
            )


async def test_unknown_dataset_requires_unit_and_frequency() -> None:
    csv_text = """indicator_code,observation_date,value,unit,frequency
CUSTOM_SERIES,2026-09-01,42.5,percent,monthly
"""
    async with open_rls_session(None) as session:
        report = await ingest_csv(
            session, csv_text, dataset_id="RBI_CUSTOM_DATASET"
        )
        assert report.inserted == 1
        row = (
            await session.execute(
                select(EconomicIndicator).where(
                    EconomicIndicator.dataset_id == "RBI_CUSTOM_DATASET"
                )
            )
        ).scalar_one()
        assert row.unit == "percent"
        assert row.frequency == "monthly"
