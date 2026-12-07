"""Statement upload, preview, status, retry, and row-error resolution endpoints."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from finpath_core.ingestion import (
    ColumnMapping,
    MappingError,
    UnsupportedStatementError,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.core.config import get_settings
from app.db.models import ImportBatch, ImportRowError, User
from app.schemas.imports import (
    ImportBatchRead,
    ImportParserRead,
    ImportPreviewRead,
    ImportRowErrorRead,
    ResolveImportErrorRequest,
)
from app.schemas.ingestion import HoldingsPreviewRead
from app.services import imports as import_service
from app.services.ingestion import IngestionPipeline, IngestionRequest, UnknownSourceError
from app.services.ingestion.handlers.holdings import (
    DEFAULT_HOLDINGS_PARSER,
    HOLDINGS_PARSERS,
    UnknownHoldingsParserError,
)
from app.services.ingestion.mapping_profiles import (
    MappingProfileForbiddenError,
    MappingProfileNotFoundError,
)
from app.services.storage import get_storage

router = APIRouter(prefix="/imports", tags=["imports"])


async def _read_upload(file: UploadFile) -> bytes:
    settings = get_settings()
    content = await file.read(settings.max_import_file_bytes + 1)
    if len(content) > settings.max_import_file_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the {settings.max_import_file_bytes} byte upload limit",
        )
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )
    return content


def _mapping_or_400(raw: str | None) -> ColumnMapping:
    try:
        return import_service.column_mapping_from_json(raw)
    except MappingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid column mapping: {exc}",
        ) from exc


@router.get("/parsers", response_model=list[ImportParserRead])
async def list_import_parsers(
    current_user: Annotated[User, Depends(get_current_user)],
) -> list[import_service.ParserInfo]:
    """List registered statement parsers and their mapping capabilities."""
    return import_service.parser_catalogue()


@router.post("/preview", response_model=ImportPreviewRead)
async def preview_statement(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    account_id: Annotated[UUID, Form()],
    file: Annotated[UploadFile, File()],
    parser_name: Annotated[str, Form()] = "bank_csv",
    mapping: Annotated[str | None, Form()] = None,
    mapping_profile_id: Annotated[UUID | None, Form()] = None,
    row_limit: Annotated[int, Query(ge=1, le=500)] = import_service.PREVIEW_ROW_LIMIT,
) -> dict[str, object]:
    """Parse a statement and report ready/duplicate/error rows without writing."""
    content = await _read_upload(file)
    column_mapping = _mapping_or_400(mapping)
    request = IngestionRequest(
        user_id=current_user.id,
        dataset_type="transactions",
        account_id=account_id,
        file_name=file.filename or "statement.csv",
        content=content,
        parser_name=parser_name,
        mapping=column_mapping.to_dict(),
        mapping_profile_id=mapping_profile_id,
        row_limit=row_limit,
        source_kind="file_upload",
        auto_idempotency=False,
    )
    try:
        preview = await IngestionPipeline(session, get_storage()).preview(request)
    except MappingProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Mapping profile not found"
        ) from exc
    except MappingProfileForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except import_service.UnknownParserError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown parser: {parser_name}",
        ) from exc
    except UnknownSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except MappingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid column mapping: {exc}",
        ) from exc
    except UnsupportedStatementError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found"
        ) from exc
    except import_service.InactiveAccountError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Account '{exc}' is inactive; reactivate it before importing",
        ) from exc
    return preview.details


@router.post("", response_model=ImportBatchRead, status_code=status.HTTP_201_CREATED)
async def upload_statement(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    account_id: Annotated[UUID, Form()],
    file: Annotated[UploadFile, File()],
    parser_name: Annotated[str, Form()] = "bank_csv",
    mapping: Annotated[str | None, Form()] = None,
    mapping_profile_id: Annotated[UUID | None, Form()] = None,
) -> ImportBatch:
    """Upload a bank statement, archive it, parse rows, and deduplicate transactions."""
    content = await _read_upload(file)
    column_mapping = _mapping_or_400(mapping)
    request = IngestionRequest(
        user_id=current_user.id,
        dataset_type="transactions",
        account_id=account_id,
        file_name=file.filename or "statement.csv",
        content=content,
        parser_name=parser_name,
        mapping=column_mapping.to_dict(),
        mapping_profile_id=mapping_profile_id,
        source_kind="file_upload",
        auto_idempotency=False,
    )

    try:
        result = await IngestionPipeline(session, get_storage()).process(request)
    except MappingProfileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Mapping profile not found"
        ) from exc
    except MappingProfileForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except import_service.UnknownParserError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown parser: {parser_name}",
        ) from exc
    except UnknownSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except MappingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid column mapping: {exc}",
        ) from exc
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found"
        ) from exc
    except import_service.InactiveAccountError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Account '{exc}' is inactive; reactivate it before importing",
        ) from exc
    return result.batch


@router.post("/holdings/preview", response_model=HoldingsPreviewRead)
async def preview_holdings(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    file: Annotated[UploadFile, File()],
    parser_name: Annotated[str, Form()] = DEFAULT_HOLDINGS_PARSER,
) -> dict[str, object]:
    """Classify holdings rows as create, update, or no-change without writing."""
    content = await _read_upload(file)
    request = IngestionRequest(
        user_id=current_user.id,
        dataset_type="holdings",
        file_name=file.filename or "holdings.csv",
        content=content,
        parser_name=parser_name,
        source_kind="file_upload",
        auto_idempotency=False,
    )
    try:
        preview = await IngestionPipeline(session, get_storage()).preview(request)
    except UnknownHoldingsParserError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unknown holdings parser: {parser_name}. "
                f"Use one of {sorted(HOLDINGS_PARSERS)}."
            ),
        ) from exc
    except UnknownSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except UnsupportedStatementError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return preview.details


@router.post("/holdings", response_model=ImportBatchRead, status_code=status.HTTP_201_CREATED)
async def upload_holdings(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    file: Annotated[UploadFile, File()],
    parser_name: Annotated[str, Form()] = DEFAULT_HOLDINGS_PARSER,
) -> ImportBatch:
    """Merge a broker or mutual-fund holdings file into investment positions."""
    content = await _read_upload(file)
    request = IngestionRequest(
        user_id=current_user.id,
        dataset_type="holdings",
        file_name=file.filename or "holdings.csv",
        content=content,
        parser_name=parser_name,
        source_kind="file_upload",
        auto_idempotency=False,
    )
    try:
        result = await IngestionPipeline(session, get_storage()).process(request)
    except UnknownHoldingsParserError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unknown holdings parser: {parser_name}. "
                f"Use one of {sorted(HOLDINGS_PARSERS)}."
            ),
        ) from exc
    except UnknownSourceError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except UnsupportedStatementError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    return result.batch


@router.get("", response_model=list[ImportBatchRead])
async def list_import_batches(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    account_id: Annotated[UUID | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[ImportBatch]:
    """List recent import batches for the current user."""
    return await import_service.list_batches(
        session, current_user.id, account_id=account_id, limit=limit
    )


@router.get("/{batch_id}", response_model=ImportBatchRead)
async def get_import_batch(
    batch_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> ImportBatch:
    """Fetch one import batch."""
    batch = await import_service.get_batch(session, current_user.id, batch_id)
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    return batch


@router.post(
    "/{batch_id}/retry",
    response_model=ImportBatchRead,
    status_code=status.HTTP_201_CREATED,
)
async def retry_import_batch(
    batch_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> ImportBatch:
    """Reprocess the archived source file into a new import batch."""
    try:
        batch = await import_service.retry_import(
            session,
            get_storage(),
            user_id=current_user.id,
            batch_id=batch_id,
        )
    except import_service.RawObjectMissingError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The archived source file is no longer available",
        ) from exc
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    return batch


@router.get("/{batch_id}/errors", response_model=list[ImportRowErrorRead])
async def list_import_errors(
    batch_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> list[ImportRowError]:
    """List row-level errors for an import batch."""
    batch = await import_service.get_batch(session, current_user.id, batch_id)
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import not found")
    return await import_service.list_row_errors(session, current_user.id, batch_id)


@router.post(
    "/{batch_id}/errors/{error_id}/resolve",
    response_model=ImportRowErrorRead,
)
async def resolve_import_error(
    batch_id: UUID,
    error_id: UUID,
    payload: ResolveImportErrorRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> ImportRowError:
    """Correct or ignore a single unparseable statement row."""
    corrected_payload = (
        payload.corrected_payload.model_dump(mode="json")
        if payload.corrected_payload is not None
        else None
    )
    try:
        error = await import_service.resolve_row_error(
            session,
            current_user.id,
            batch_id,
            error_id,
            resolution=payload.resolution,
            corrected_payload=corrected_payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if error is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Import row error not found"
        )
    return error
