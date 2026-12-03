"""CLI job: ingest an RBI DBIE CSV export into ``economic_indicators``.

Usage::

    python -m app.jobs.rbi_indicator_ingest data/cpi.csv --dataset RBI_DBIE_CPI

The job uses the RLS-bypassing batch role because economic indicators are global
reference data, not user-scoped rows. It is idempotent: re-running the same
export updates existing observations instead of duplicating them.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.services.market_data.providers.rbi import RBI_DATASETS
from app.services.market_data.services.rbi_ingestion import RbiIngestReport, ingest_csv


async def run(path: Path, dataset_id: str) -> RbiIngestReport:
    settings = get_settings()
    engine = create_async_engine(settings.batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        csv_text = path.read_text(encoding="utf-8-sig")
        async with factory() as session, session.begin():
            return await ingest_csv(session, csv_text, dataset_id=dataset_id)
    finally:
        await engine.dispose()


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest an RBI DBIE CSV export into economic_indicators."
    )
    parser.add_argument("path", type=Path, help="Path to the CSV export")
    parser.add_argument(
        "--dataset",
        required=True,
        help="DBIE dataset ID, e.g. RBI_DBIE_CPI",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if not args.path.exists():
        print(f"file not found: {args.path}", file=sys.stderr)
        return 2
    if args.dataset not in RBI_DATASETS:
        print(
            f"warning: {args.dataset!r} is not a documented dataset; "
            f"known IDs: {', '.join(sorted(RBI_DATASETS))}",
            file=sys.stderr,
        )
    report = asyncio.run(run(args.path, args.dataset))
    print(
        f"dataset={report.dataset_id} read={report.rows_read} "
        f"inserted={report.inserted} updated={report.updated} "
        f"rejected={report.rejected}"
    )
    for error in report.errors:
        print(f"  row {error['row']}: {error['reason']}", file=sys.stderr)
    return 0 if report.rejected == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
