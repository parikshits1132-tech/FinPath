"""CRUD endpoints for reusable column-mapping profiles."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from finpath_core.ingestion import MappingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import IngestionMappingProfile, User
from app.schemas.ingestion import (
    DatasetType,
    MappingProfileCreate,
    MappingProfileRead,
    MappingProfileUpdate,
)
from app.services.ingestion import mapping_profiles as profile_service
from app.services.ingestion import sources as source_service

router = APIRouter(prefix="/mapping-profiles", tags=["mapping-profiles"])


async def _source_id_or_404(session: AsyncSession, source_code: str) -> UUID:
    source = await source_service.get_source_by_code(session, source_code)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Data source {source_code!r} not found",
        )
    return source.id


@router.get("", response_model=list[MappingProfileRead])
async def list_mapping_profiles(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    source_code: Annotated[str | None, Query()] = None,
    dataset_type: Annotated[DatasetType | None, Query()] = None,
    include_system: Annotated[bool, Query()] = True,
) -> list[IngestionMappingProfile]:
    """List the current user's profiles plus visible system templates."""
    source_id = None
    if source_code is not None:
        source_id = await _source_id_or_404(session, source_code)
    return await profile_service.list_profiles(
        session,
        current_user.id,
        source_id=source_id,
        dataset_type=dataset_type,
        include_system=include_system,
    )


@router.post("", response_model=MappingProfileRead, status_code=status.HTTP_201_CREATED)
async def create_mapping_profile(
    payload: MappingProfileCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> IngestionMappingProfile:
    """Create a private mapping profile for a source and dataset."""
    source_id = await _source_id_or_404(session, payload.source_code)
    try:
        return await profile_service.create_profile(
            session,
            user_id=current_user.id,
            source_id=source_id,
            dataset_type=payload.dataset_type,
            name=payload.name,
            mapping=payload.mapping,
            is_default=payload.is_default,
        )
    except MappingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid column mapping: {exc}",
        ) from exc
    except profile_service.MappingProfileConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/{profile_id}", response_model=MappingProfileRead)
async def get_mapping_profile(
    profile_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> IngestionMappingProfile:
    """Fetch one visible mapping profile."""
    profile = await profile_service.get_profile(session, current_user.id, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Mapping profile not found"
        )
    return profile


@router.put("/{profile_id}", response_model=MappingProfileRead)
async def update_mapping_profile(
    profile_id: UUID,
    payload: MappingProfileUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> IngestionMappingProfile:
    """Update a private mapping profile; system templates are read-only."""
    try:
        return await profile_service.update_profile(
            session,
            user_id=current_user.id,
            profile_id=profile_id,
            name=payload.name,
            mapping=payload.mapping,
            is_default=payload.is_default,
        )
    except profile_service.MappingProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Mapping profile not found"
        ) from exc
    except profile_service.MappingProfileForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System mapping templates are read-only",
        ) from exc
    except profile_service.MappingProfileConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except MappingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid column mapping: {exc}",
        ) from exc


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mapping_profile(
    profile_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> Response:
    """Delete a private mapping profile; system templates are read-only."""
    try:
        await profile_service.delete_profile(
            session, user_id=current_user.id, profile_id=profile_id
        )
    except profile_service.MappingProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Mapping profile not found"
        ) from exc
    except profile_service.MappingProfileForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="System mapping templates are read-only",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
