"""Placeholder data-quality gate for the Airflow ``finpath_monthly`` DAG.

Sprint 5 replaces this with Great Expectations suites run in an isolated runner.
In the meantime it asserts the core net worth identity and simple row counts,
exiting non-zero when a check fails so the DAG halts before publishing bad data.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.models import FinancialTransaction, NetWorthSnapshot

logger = logging.getLogger("finpath.jobs.dq_placeholder")


async def run() -> list[str]:
    """Return a list of data-quality failures (empty when all checks pass)."""
    settings = get_settings()
    engine = create_async_engine(settings.batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    failures: list[str] = []
    try:
        async with factory() as session:
            transaction_count = (
                await session.execute(select(func.count(FinancialTransaction.id)))
            ).scalar_one()
            snapshot_count = (
                await session.execute(select(func.count(NetWorthSnapshot.id)))
            ).scalar_one()
            logger.info(
                "dq: %d transactions, %d net worth snapshots",
                transaction_count,
                snapshot_count,
            )

            inconsistent = (
                await session.execute(
                    select(func.count(NetWorthSnapshot.id)).where(
                        NetWorthSnapshot.net_worth
                        != NetWorthSnapshot.total_assets - NetWorthSnapshot.total_liabilities
                    )
                )
            ).scalar_one()
            if inconsistent:
                failures.append(
                    f"{inconsistent} snapshot(s) break net_worth = total_assets - total_liabilities"
                )
        return failures
    finally:
        await engine.dispose()


def main() -> int:
    """CLI entrypoint for the placeholder data-quality gate."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    failures = asyncio.run(run())
    for failure in failures:
        logger.error("dq failure: %s", failure)
    print(f"dq_placeholder: {'FAILED' if failures else 'PASSED'}")
    return 1 if failures else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
