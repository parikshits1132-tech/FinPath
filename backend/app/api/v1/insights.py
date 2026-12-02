"""Grounded financial-insight endpoint."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.schemas.insights import InsightsRead
from app.services import insights as insight_service

router = APIRouter(prefix="/insights", tags=["insights"])


@router.get("", response_model=InsightsRead)
async def get_insights(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    month: Annotated[date, Query(description="First day of the month, e.g. 2026-11-01")],
) -> InsightsRead:
    """Return deterministic, evidence-backed observations for one month."""
    if month.day != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="month must be the first day of a month",
        )
    return await insight_service.build_insights(session, current_user.id, month)
