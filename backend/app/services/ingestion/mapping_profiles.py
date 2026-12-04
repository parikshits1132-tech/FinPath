"""Reusable column-mapping profiles for statement and dataset imports."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from finpath_core.ingestion import ColumnMapping
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IngestionMappingProfile


class MappingProfileNotFoundError(LookupError):
    """Raised when a mapping profile is not visible to the current user."""


class MappingProfileForbiddenError(PermissionError):
    """Raised when a user tries to modify a system mapping template."""


class MappingProfileConflictError(ValueError):
    """Raised when a user already has a profile with the same name."""


def normalize_mapping(mapping: dict[str, Any]) -> dict[str, Any]:
    """Validate and canonicalise a mapping payload.

    Raises :class:`finpath_core.ingestion.MappingError` for malformed mappings.
    """
    return ColumnMapping.from_dict(mapping).to_dict()


def merge_mappings(
    profile_mapping: dict[str, Any] | None,
    explicit_mapping: dict[str, Any] | None,
) -> dict[str, Any]:
    """Merge a saved profile with explicit request overrides (explicit wins)."""
    merged = dict(profile_mapping or {})
    merged.update(explicit_mapping or {})
    return merged


async def list_profiles(
    session: AsyncSession,
    user_id: UUID,
    *,
    source_id: UUID | None = None,
    dataset_type: str | None = None,
    include_system: bool = True,
) -> list[IngestionMappingProfile]:
    """Return user profiles plus visible system templates."""
    stmt = select(IngestionMappingProfile)
    if include_system:
        stmt = stmt.where(
            or_(
                IngestionMappingProfile.user_id == user_id,
                IngestionMappingProfile.user_id.is_(None),
            )
        )
    else:
        stmt = stmt.where(IngestionMappingProfile.user_id == user_id)
    if source_id is not None:
        stmt = stmt.where(IngestionMappingProfile.source_id == source_id)
    if dataset_type is not None:
        stmt = stmt.where(IngestionMappingProfile.dataset_type == dataset_type)
    stmt = stmt.order_by(
        IngestionMappingProfile.is_default.desc(),
        IngestionMappingProfile.name,
        IngestionMappingProfile.version.desc(),
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_profile(
    session: AsyncSession,
    user_id: UUID,
    profile_id: UUID,
) -> IngestionMappingProfile | None:
    """Fetch a user-owned profile or a readable system template."""
    stmt = select(IngestionMappingProfile).where(
        IngestionMappingProfile.id == profile_id,
        or_(
            IngestionMappingProfile.user_id == user_id,
            IngestionMappingProfile.user_id.is_(None),
        ),
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def _assert_name_available(
    session: AsyncSession,
    *,
    user_id: UUID,
    source_id: UUID,
    dataset_type: str,
    name: str,
    exclude_id: UUID | None = None,
) -> None:
    stmt = select(IngestionMappingProfile.id).where(
        IngestionMappingProfile.user_id == user_id,
        IngestionMappingProfile.source_id == source_id,
        IngestionMappingProfile.dataset_type == dataset_type,
        IngestionMappingProfile.name == name,
    )
    if exclude_id is not None:
        stmt = stmt.where(IngestionMappingProfile.id != exclude_id)
    if (await session.execute(stmt)).scalar_one_or_none() is not None:
        raise MappingProfileConflictError(
            f"A mapping profile named {name!r} already exists for this source and dataset"
        )


async def _clear_other_defaults(
    session: AsyncSession,
    *,
    user_id: UUID,
    source_id: UUID,
    dataset_type: str,
    exclude_id: UUID | None = None,
) -> None:
    stmt = (
        update(IngestionMappingProfile)
        .where(
            IngestionMappingProfile.user_id == user_id,
            IngestionMappingProfile.source_id == source_id,
            IngestionMappingProfile.dataset_type == dataset_type,
            IngestionMappingProfile.is_default.is_(True),
        )
        .values(is_default=False)
    )
    if exclude_id is not None:
        stmt = stmt.where(IngestionMappingProfile.id != exclude_id)
    await session.execute(stmt)


async def create_profile(
    session: AsyncSession,
    *,
    user_id: UUID,
    source_id: UUID,
    dataset_type: str,
    name: str,
    mapping: dict[str, Any],
    is_default: bool = False,
) -> IngestionMappingProfile:
    """Create a private mapping profile for the current user."""
    normalized = normalize_mapping(mapping)
    await _assert_name_available(
        session,
        user_id=user_id,
        source_id=source_id,
        dataset_type=dataset_type,
        name=name,
    )
    if is_default:
        await _clear_other_defaults(
            session,
            user_id=user_id,
            source_id=source_id,
            dataset_type=dataset_type,
        )
    profile = IngestionMappingProfile(
        user_id=user_id,
        source_id=source_id,
        dataset_type=dataset_type,
        name=name,
        mapping=normalized,
        version=1,
        is_default=is_default,
    )
    session.add(profile)
    await session.flush()
    await session.refresh(profile)
    return profile


async def update_profile(
    session: AsyncSession,
    *,
    user_id: UUID,
    profile_id: UUID,
    name: str | None = None,
    mapping: dict[str, Any] | None = None,
    is_default: bool | None = None,
) -> IngestionMappingProfile:
    """Update a user-owned profile; system templates are read-only."""
    profile = await get_profile(session, user_id, profile_id)
    if profile is None:
        raise MappingProfileNotFoundError(profile_id)
    if profile.user_id is None:
        raise MappingProfileForbiddenError(profile_id)

    if name is not None and name != profile.name:
        source_id = profile.source_id
        if source_id is None:
            raise MappingProfileForbiddenError(profile_id)
        await _assert_name_available(
            session,
            user_id=user_id,
            source_id=source_id,
            dataset_type=profile.dataset_type,
            name=name,
            exclude_id=profile.id,
        )
        profile.name = name
    if mapping is not None:
        profile.mapping = normalize_mapping(mapping)
    if is_default is not None:
        if is_default:
            source_id = profile.source_id
            if source_id is None:
                raise MappingProfileForbiddenError(profile_id)
            await _clear_other_defaults(
                session,
                user_id=user_id,
                source_id=source_id,
                dataset_type=profile.dataset_type,
                exclude_id=profile.id,
            )
        profile.is_default = is_default
    await session.flush()
    await session.refresh(profile)
    return profile


async def delete_profile(
    session: AsyncSession,
    *,
    user_id: UUID,
    profile_id: UUID,
) -> None:
    """Delete a user-owned profile; system templates are read-only."""
    profile = await get_profile(session, user_id, profile_id)
    if profile is None:
        raise MappingProfileNotFoundError(profile_id)
    if profile.user_id is None:
        raise MappingProfileForbiddenError(profile_id)
    await session.delete(profile)
    await session.flush()


async def resolve_mapping(
    session: AsyncSession,
    *,
    user_id: UUID,
    profile_id: UUID,
    explicit_mapping: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve a saved profile plus explicit overrides into a validated mapping."""
    profile = await get_profile(session, user_id, profile_id)
    if profile is None:
        raise MappingProfileNotFoundError(profile_id)
    merged = merge_mappings(profile.mapping, explicit_mapping)
    return ColumnMapping.from_dict(merged).to_dict()
