"""Read-only data-source registry endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.schemas.ingestion import DataSourceRead
from app.services.ingestion import sources as source_service

router = APIRouter(prefix="/data-sources", tags=["data-sources"])


@router.get("", response_model=list[DataSourceRead])
async def list_data_sources(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    enabled_only: Annotated[bool, Query()] = True,
) -> list[DataSourceRead]:
    """List the configured ingestion sources and their supported datasets."""
    rows = await source_service.list_sources(session, enabled_only=enabled_only)
    return [DataSourceRead.model_validate(row) for row in rows]


@router.get("/{code}", response_model=DataSourceRead)
async def get_data_source(
    code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> DataSourceRead:
    """Fetch one data source by its stable code."""
    row = await source_service.get_source_by_code(session, code)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Data source {code!r} not found",
        )
    return DataSourceRead.model_validate(row)
