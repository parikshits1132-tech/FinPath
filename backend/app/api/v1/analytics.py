"""Time-series and allocation analytics endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.schemas.analytics import AllocationRead, CashFlowSeries
from app.services import analytics as analytics_service

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/cash-flow", response_model=CashFlowSeries)
async def get_cash_flow_series(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    months: Annotated[int, Query(ge=1, le=36)] = 12,
    end_month: Annotated[date | None, Query()] = None,
) -> CashFlowSeries:
    """Return consecutive monthly income/expense points for charting."""
    if end_month is not None and end_month.day != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="end_month must be the first day of a month",
        )
    return await analytics_service.cash_flow_series(
        session, current_user.id, months=months, end_month=end_month
    )


@router.get("/allocation", response_model=AllocationRead)
async def get_allocation(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    month: Annotated[date | None, Query()] = None,
) -> AllocationRead:
    """Return asset and liability composition for a month end."""
    if month is not None and month.day != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="month must be the first day of a month",
        )
    return await analytics_service.allocation(
        session, current_user.id, period_month=month
    )
