"""Unified ingestion pipeline orchestration.

The pipeline resolves a source, computes a deterministic batch idempotency key,
and delegates to the handler registered for the dataset type. Dataset-specific
parsing and financial rules stay inside the handlers.
"""

from __future__ import annotations

from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ImportBatch
from app.services.imports import sha256_hex
from app.services.ingestion import mapping_profiles as mapping_profile_service
from app.services.ingestion.base import (
    IngestionRequest,
    PreviewResult,
    ProcessResult,
)
from app.services.ingestion.idempotency import compute_batch_idempotency_key
from app.services.ingestion.registry import get_handler
from app.services.ingestion.sources import get_source_by_code, source_code_for_parser
from app.services.storage import ObjectStorage


class UnknownSourceError(ValueError):
    """Raised when a request names a source that is not in the catalog."""


class IngestionPipeline:
    """Single entry point for previewing and finalizing any dataset import."""

    def __init__(self, session: AsyncSession, storage: ObjectStorage) -> None:
        self.session = session
        self.storage = storage

    async def preview(self, request: IngestionRequest) -> PreviewResult:
        """Preview an import without writing canonical financial rows."""
        resolved = await self._resolve(request)
        return await get_handler(resolved.dataset_type).preview(
            self.session, self.storage, resolved
        )

    async def process(self, request: IngestionRequest) -> ProcessResult:
        """Finalize an import idempotently."""
        resolved = await self._resolve(request)
        handler = get_handler(resolved.dataset_type)

        if resolved.idempotency_key is not None and resolved.source_id is not None:
            existing = (
                await self.session.execute(
                    select(ImportBatch).where(
                        ImportBatch.user_id == resolved.user_id,
                        ImportBatch.source_id == resolved.source_id,
                        ImportBatch.dataset_type == resolved.dataset_type,
                        ImportBatch.idempotency_key == resolved.idempotency_key,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                return ProcessResult(
                    batch=existing,
                    finalized_rows=existing.finalized_rows,
                    skipped_rows=existing.skipped_rows,
                )

        return await handler.process(self.session, self.storage, resolved)

    async def _resolve(self, request: IngestionRequest) -> IngestionRequest:
        """Resolve the source and attach a deterministic idempotency key."""
        resolved = request
        source_code = resolved.source_code
        if source_code is None and resolved.parser_name is not None:
            source_code = source_code_for_parser(resolved.parser_name)

        if resolved.source_id is None and source_code:
            source = await get_source_by_code(self.session, source_code)
            if source is None:
                raise UnknownSourceError(f"Unknown data source {source_code!r}")
            resolved = replace(
                resolved,
                source_id=source.id,
                source_code=source_code,
                schema_version=source.schema_version,
                is_demo=resolved.is_demo or source.is_demo,
            )

        if resolved.mapping_profile_id is not None:
            resolved = replace(
                resolved,
                mapping=await mapping_profile_service.resolve_mapping(
                    self.session,
                    user_id=resolved.user_id,
                    profile_id=resolved.mapping_profile_id,
                    explicit_mapping=resolved.mapping,
                ),
                mapping_profile_id=None,
            )

        if (
            resolved.idempotency_key is None
            and resolved.auto_idempotency
            and resolved.content
            and resolved.source_id
        ):
            resolved = replace(
                resolved,
                idempotency_key=compute_batch_idempotency_key(
                    user_id=resolved.user_id,
                    source_code=resolved.source_code,
                    dataset_type=resolved.dataset_type,
                    checksum=sha256_hex(resolved.content),
                ),
            )
        return resolved
