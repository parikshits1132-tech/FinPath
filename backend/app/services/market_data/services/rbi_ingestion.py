"""Ingestion of RBI DBIE-style economic indicator CSV exports.

RBI's Database on Indian Economy (DBIE) publishes downloadable datasets rather
than a real-time security price API. This module parses a CSV export, normalises
each observation, and persists it with full provenance: dataset ID, unit,
frequency, observation date and retrieval timestamp.

The parser is deliberately strict about the fields that must never be guessed
(value, observation date, indicator code) and never writes a fabricated value
when a row is malformed. Rejected rows are reported back to the caller.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EconomicIndicator
from app.services.market_data.providers.rbi import RBI_DATASETS
from app.services.market_data.repositories.economic_indicator_repository import (
    EconomicIndicatorRepository,
    IndicatorObservation,
)

#: Accepted header aliases, normalised to lowercase with punctuation removed.
_COLUMN_ALIASES: dict[str, str] = {
    "indicatorcode": "indicator_code",
    "code": "indicator_code",
    "series": "indicator_code",
    "indicator": "indicator_code",
    "indicatorname": "indicator_name",
    "name": "indicator_name",
    "description": "indicator_name",
    "observationdate": "observation_date",
    "date": "observation_date",
    "period": "observation_date",
    "value": "value",
    "unit": "unit",
    "units": "unit",
    "frequency": "frequency",
    "datasetid": "dataset_id",
    "dataset": "dataset_id",
}

_REQUIRED_COLUMNS = {"indicator_code", "observation_date", "value"}


@dataclass(frozen=True)
class RbiIngestReport:
    """Outcome of one CSV ingestion attempt."""

    dataset_id: str
    rows_read: int
    inserted: int
    updated: int
    rejected: int
    errors: list[dict[str, str]] = field(default_factory=list)

    @property
    def accepted(self) -> int:
        return self.inserted + self.updated


class RbiIngestError(Exception):
    """Raised when the file itself is unusable (missing columns, bad dataset)."""


def _normalise_header(value: str) -> str:
    return "".join(ch for ch in value.strip().lower() if ch.isalnum())


def _normalise_date(value: str) -> date:
    cleaned = value.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date: {value!r}")


def _parse_value(value: str) -> Decimal:
    cleaned = value.strip().replace(",", "")
    if not cleaned:
        raise ValueError("empty value")
    try:
        parsed = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal: {value!r}") from exc
    if not parsed.is_finite():
        raise ValueError(f"non-finite value: {value!r}")
    return parsed


def _dataset_defaults(dataset_id: str, row: dict[str, str]) -> tuple[str, str, str]:
    """Return (name, unit, frequency) using DBIE metadata as a fallback."""
    dataset = RBI_DATASETS.get(dataset_id, {})
    name = (
        row.get("indicator_name", "").strip()
        or dataset.get("name", "")
        or row.get("indicator_code", "").strip()
    )
    unit = row.get("unit", "").strip() or dataset.get("unit", "").strip() or "unknown"
    frequency = (
        row.get("frequency", "").strip()
        or dataset.get("frequency", "").strip()
        or "unknown"
    )
    return name, unit, frequency


async def ingest_csv(
    session: AsyncSession,
    csv_text: str,
    *,
    dataset_id: str,
    retrieved_at: datetime | None = None,
) -> RbiIngestReport:
    """Parse ``csv_text`` and upsert observations for ``dataset_id``.

    Duplicate (dataset, indicator, observation date) keys are updated in place,
    so re-running the same export is idempotent. Malformed rows are skipped and
    reported; a bad row never overwrites a previously stored valid observation.
    """
    dataset_id = dataset_id.strip()
    if not dataset_id:
        raise RbiIngestError("dataset_id is required")

    reader = csv.DictReader(io.StringIO(csv_text))
    if reader.fieldnames is None:
        raise RbiIngestError("CSV file has no header row")

    header_map = {
        name: _COLUMN_ALIASES.get(_normalise_header(name), "")
        for name in reader.fieldnames
    }
    mapped = set(header_map.values())
    missing = _REQUIRED_COLUMNS - mapped
    if missing:
        raise RbiIngestError(
            "CSV is missing required column(s): " + ", ".join(sorted(missing))
        )

    repo = EconomicIndicatorRepository(session)
    inserted = 0
    updated = 0
    rejected = 0
    rows_read = 0
    errors: list[dict[str, str]] = []

    for row_number, raw in enumerate(reader, start=2):
        rows_read += 1
        row: dict[str, str] = {}
        for original, canonical in header_map.items():
            if canonical and original in raw:
                row[canonical] = (raw.get(original) or "").strip()

        if not any(row.values()):
            continue

        try:
            code = row.get("indicator_code", "").strip()
            if not code:
                raise ValueError("missing indicator_code")
            observation_date = _normalise_date(row.get("observation_date", ""))
            value = _parse_value(row.get("value", ""))

            row_dataset = row.get("dataset_id", "").strip()
            if row_dataset and row_dataset != dataset_id:
                raise ValueError(
                    f"row dataset {row_dataset!r} does not match {dataset_id!r}"
                )

            name, unit, frequency = _dataset_defaults(dataset_id, row)
            existing = (
                await session.execute(
                    select(EconomicIndicator.id).where(
                        EconomicIndicator.dataset_id == dataset_id,
                        EconomicIndicator.indicator_code == code,
                        EconomicIndicator.observation_date == observation_date,
                    )
                )
            ).scalar_one_or_none()

            await repo.upsert(
                IndicatorObservation(
                    dataset_id=dataset_id,
                    indicator_code=code,
                    indicator_name=name,
                    unit=unit,
                    frequency=frequency,
                    observation_date=observation_date,
                    value=value,
                    retrieved_at=retrieved_at,
                )
            )
            if existing is None:
                inserted += 1
            else:
                updated += 1
        except ValueError as exc:
            rejected += 1
            if len(errors) < 50:
                errors.append({"row": str(row_number), "reason": str(exc)})

    return RbiIngestReport(
        dataset_id=dataset_id,
        rows_read=rows_read,
        inserted=inserted,
        updated=updated,
        rejected=rejected,
        errors=errors,
    )
