"""Monthly net worth snapshot endpoints."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from finpath_core.networth import NetWorthTrend
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.schemas.networth import (
    NetWorthBuildRequest,
    NetWorthSeries,
    NetWorthSnapshotRead,
    NetWorthTrendRead,
)
from app.services import networth as networth_service

router = APIRouter(prefix="/net-worth", tags=["net-worth"])


def _trend_read(trend: NetWorthTrend | None, count: int) -> NetWorthTrendRead:
    if trend is None:
        return NetWorthTrendRead(months=count, is_growth=False)
    return NetWorthTrendRead(
        start_month=trend.start_month,
        end_month=trend.end_month,
        start_net_worth=trend.start_net_worth,
        end_net_worth=trend.end_net_worth,
        change_amount=trend.change_amount,
        change_percent=trend.change_percent,
        months=trend.months,
        is_growth=trend.is_growth,
    )


async def _series(session: AsyncSession, user_id: UUID, months: int) -> NetWorthSeries:
    snapshots, trend = await networth_service.list_series(session, user_id, months=months)
    reads = [NetWorthSnapshotRead.model_validate(snapshot) for snapshot in snapshots]
    return NetWorthSeries(
        snapshots=reads,
        latest=reads[-1] if reads else None,
        trend=_trend_read(trend, len(reads)),
    )


@router.get("", response_model=NetWorthSeries)
async def get_net_worth_series(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    months: Annotated[int, Query(ge=1, le=60)] = 12,
) -> NetWorthSeries:
    """Return the trailing months of net worth snapshots and their trend."""
    return await _series(session, current_user.id, months)


@router.post("/build", response_model=NetWorthSeries)
async def build_net_worth(
    payload: NetWorthBuildRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> NetWorthSeries:
    """Build the current month's snapshot and optional estimated history."""
    await networth_service.build_snapshots(
        session,
        current_user.id,
        backfill_estimated=payload.backfill_estimated,
        months=payload.months,
    )
    return await _series(session, current_user.id, payload.months)
