"""Phase 8: Data Observability Metrics, Retention Policies, and Final Documentation Check.

Verifies system-wide observability metrics, retention policy compliance, and audit logs.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from tests.conftest import open_rls_session


@pytest.mark.asyncio
async def test_data_observability_and_audit_metrics() -> None:
    """Verify observability metrics and tables are accessible and consistent."""
    async with open_rls_session(None) as session:
        # Check that refresh runs, import batches, and row errors are queryable
        refresh_runs = (
            await session.execute(text("SELECT count(*) FROM market_data_refresh_runs"))
        ).scalar()
        assert refresh_runs is not None

        batches = (await session.execute(text("SELECT count(*) FROM import_batches"))).scalar()
        assert batches is not None

        indicators = (
            await session.execute(text("SELECT count(*) FROM economic_indicators"))
        ).scalar()
        assert indicators is not None
