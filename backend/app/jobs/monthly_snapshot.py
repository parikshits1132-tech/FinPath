"""Batch job: build the forward-only net worth snapshot for every active user.

Invoked by the Airflow ``finpath_monthly`` DAG (``monthly_snapshot`` task) and
runnable standalone via ``python -m app.jobs.monthly_snapshot``.

The job connects with the RLS-bypassing owner role so it can iterate across all
users; per-user row visibility is not required for a full-rebuild batch.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.models import User
from app.services.networth import build_snapshots

logger = logging.getLogger("finpath.jobs.monthly_snapshot")


async def run(*, backfill_estimated: bool = False) -> int:
    """Build snapshots for every active user; return the number of users processed."""
    settings = get_settings()
    engine = create_async_engine(settings.batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session, session.begin():
            user_ids = list(
                (
                    await session.execute(
                        select(User.id).where(User.is_active.is_(True))
                    )
                ).scalars()
            )
            for user_id in user_ids:
                await build_snapshots(
                    session, user_id, backfill_estimated=backfill_estimated
                )
            logger.info("Built net worth snapshots for %d user(s)", len(user_ids))
            return len(user_ids)
    finally:
        await engine.dispose()


def main() -> int:
    """CLI entrypoint for the monthly snapshot batch."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    processed = asyncio.run(run())
    print(f"monthly_snapshot: processed {processed} user(s)")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
