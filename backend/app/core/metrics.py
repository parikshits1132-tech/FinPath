"""Prometheus metrics for the FinPath API.

Request latency/counts are captured by middleware, while a handful of domain
gauges (import failures, open row errors, transaction volume, and the freshness
of the latest net worth snapshot) are refreshed from the database each time the
``/metrics`` endpoint is scraped. Domain gauges use the RLS-bypassing owner
connection so they aggregate across every user.
"""

from __future__ import annotations

import logging
from datetime import UTC

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.models import FinancialTransaction, ImportBatch, ImportRowError, NetWorthSnapshot

logger = logging.getLogger("finpath.metrics")

REQUEST_COUNT = Counter(
    "finpath_http_requests_total",
    "Total HTTP requests handled by the API.",
    ["method", "path", "status"],
)
REQUEST_LATENCY = Histogram(
    "finpath_http_request_duration_seconds",
    "HTTP request latency in seconds.",
    ["method", "path"],
)

LAST_SNAPSHOT_TIMESTAMP = Gauge(
    "finpath_last_snapshot_timestamp_seconds",
    "Unix timestamp of the most recently computed net worth snapshot.",
)
SNAPSHOT_COUNT = Gauge(
    "finpath_net_worth_snapshots_total",
    "Number of net worth snapshot rows across all users.",
)
TRANSACTION_COUNT = Gauge(
    "finpath_transactions_total",
    "Number of financial transaction rows across all users.",
)
IMPORT_FAILURES = Gauge(
    "finpath_import_failures_total",
    "Import batches that finished as failed or partial_failed.",
)
OPEN_IMPORT_ERRORS = Gauge(
    "finpath_open_import_errors_total",
    "Import row errors that are still awaiting resolution.",
)


async def refresh_gauges() -> None:
    """Refresh the domain gauges from the database (best-effort)."""
    settings = get_settings()
    engine = create_async_engine(settings.batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session:
            last_snapshot = (
                await session.execute(select(func.max(NetWorthSnapshot.computed_at)))
            ).scalar_one_or_none()
            snapshots = (
                await session.execute(select(func.count(NetWorthSnapshot.id)))
            ).scalar_one()
            transactions = (
                await session.execute(select(func.count(FinancialTransaction.id)))
            ).scalar_one()
            failures = (
                await session.execute(
                    select(func.count(ImportBatch.id)).where(
                        ImportBatch.status.in_(("failed", "partial_failed"))
                    )
                )
            ).scalar_one()
            open_errors = (
                await session.execute(
                    select(func.count(ImportRowError.id)).where(
                        ImportRowError.resolution_status == "open"
                    )
                )
            ).scalar_one()
    finally:
        await engine.dispose()

    SNAPSHOT_COUNT.set(snapshots)
    TRANSACTION_COUNT.set(transactions)
    IMPORT_FAILURES.set(failures)
    OPEN_IMPORT_ERRORS.set(open_errors)
    if last_snapshot is not None:
        if last_snapshot.tzinfo is None:
            last_snapshot = last_snapshot.replace(tzinfo=UTC)
        LAST_SNAPSHOT_TIMESTAMP.set(last_snapshot.timestamp())


def render() -> tuple[bytes, str]:
    """Render the Prometheus text exposition and its content type."""
    return generate_latest(), CONTENT_TYPE_LATEST
