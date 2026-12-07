"""Staging-row persistence for the generic ingestion pipeline."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IngestionStagingRow


async def add_rows(
    session: AsyncSession,
    *,
    user_id: UUID,
    batch_id: UUID,
    dataset_type: str,
    rows: Sequence[dict[str, Any]],
) -> list[IngestionStagingRow]:
    """Persist normalized rows in the staging layer.

    Each input mapping may provide ``row_number``, ``raw_payload``,
    ``normalized_payload``, ``fingerprint``, ``idempotency_key``, ``status``,
    ``errors``, ``target_table``, and ``target_id``. Missing optional fields
    receive safe defaults; ``raw_payload`` is required.
    """
    staged: list[IngestionStagingRow] = []
    for index, row in enumerate(rows, start=1):
        staged.append(
            IngestionStagingRow(
                user_id=user_id,
                batch_id=batch_id,
                row_number=int(row.get("row_number", index)),
                dataset_type=str(row.get("dataset_type", dataset_type)),
                raw_payload=row["raw_payload"],
                normalized_payload=row.get("normalized_payload"),
                fingerprint=row.get("fingerprint"),
                idempotency_key=row.get("idempotency_key"),
                status=str(row.get("status", "valid")),
                errors=list(row.get("errors", [])),
                target_table=row.get("target_table"),
                target_id=row.get("target_id"),
            )
        )
    session.add_all(staged)
    await session.flush()
    return staged


async def list_rows(
    session: AsyncSession,
    *,
    user_id: UUID,
    batch_id: UUID,
    status: str | None = None,
) -> list[IngestionStagingRow]:
    """Return staging rows for one batch, optionally filtered by status."""
    stmt = (
        select(IngestionStagingRow)
        .where(
            IngestionStagingRow.user_id == user_id,
            IngestionStagingRow.batch_id == batch_id,
        )
        .order_by(IngestionStagingRow.row_number)
    )
    if status is not None:
        stmt = stmt.where(IngestionStagingRow.status == status)
    return list((await session.execute(stmt)).scalars().all())


async def mark_committed(
    session: AsyncSession,
    *,
    row: IngestionStagingRow,
    target_table: str,
    target_id: UUID,
) -> IngestionStagingRow:
    """Mark one staging row as committed to its canonical table."""
    row.status = "committed"
    row.target_table = target_table
    row.target_id = target_id
    await session.flush()
    return row
