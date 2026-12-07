"""Statement import orchestration: preview, parse, deduplicate, archive, resolve."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from finpath_core.fingerprint import (
    clean_description,
    compute_fingerprint,
    fingerprint_occurrence_key,
)
from finpath_core.ingestion import (
    ColumnMapping,
    MappingError,
    ParseResult,
    UnsupportedStatementError,
    parse_bank_csv,
    parse_credit_card_csv,
    parse_statement_excel,
    reconcile_statement,
)
from finpath_core.parquet import records_to_parquet_bytes
from finpath_core.types import INR
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    FinancialAccount,
    FinancialTransaction,
    ImportBatch,
    ImportRowError,
)
from app.services.categorisation import classify_transaction, load_rules
from app.services.storage import ObjectStorage

# Parser registry. ``statement_type`` drives the UI and audit metadata; the callable
# stays a plain ``bytes -> ParseResult`` function so new formats only need one entry.
PARSER_REGISTRY: dict[str, Any] = {
    "bank_csv": parse_bank_csv,
    "indian_bank_csv": parse_bank_csv,
    "credit_card_csv": parse_credit_card_csv,
    "excel": parse_statement_excel,
}

PARSER_STATEMENT_TYPES: dict[str, str] = {
    "bank_csv": "bank_statement",
    "indian_bank_csv": "bank_statement",
    "credit_card_csv": "credit_card_statement",
    "excel": "excel_statement",
}

PARSER_SUPPORTS_MAPPING: dict[str, bool] = {
    "bank_csv": True,
    "indian_bank_csv": True,
    "credit_card_csv": True,
    "excel": False,
}

PREVIEW_ROW_LIMIT = 100

CREDIT_CARD_NOTE = (
    "Credit-card statements publish the amount owed as a positive number; "
    "FinPath compares it with the opposite ledger sign."
)


def content_type_for(filename: str) -> str:
    """Return the object-store content type for a statement upload."""
    lowered = filename.lower()
    if lowered.endswith(".xlsx"):
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if lowered.endswith(".xls"):
        return "application/vnd.ms-excel"
    return "text/csv"


class InactiveAccountError(Exception):
    """Raised when a statement targets an archived account."""


class UnknownParserError(Exception):
    """Raised when an import references an unknown parser."""


class RawObjectMissingError(Exception):
    """Raised when a retry cannot find the archived source file."""


@dataclass(frozen=True)
class ParserInfo:
    """Public description of a registered statement parser."""

    name: str
    statement_type: str
    supports_mapping: bool


def parser_catalogue() -> list[ParserInfo]:
    """Return the registered parsers and their capabilities for the import UI."""
    return [
        ParserInfo(
            name=name,
            statement_type=PARSER_STATEMENT_TYPES.get(name, "statement"),
            supports_mapping=PARSER_SUPPORTS_MAPPING.get(name, False),
        )
        for name in PARSER_REGISTRY
    ]


def sha256_hex(data: bytes) -> str:
    """Return the lowercase hex SHA-256 digest of ``data``."""
    return hashlib.sha256(data).hexdigest()


def sanitize_filename(name: str) -> str:
    """Reduce an uploaded filename to a safe object-key segment."""
    candidate = Path(name or "statement.csv").name
    candidate = re.sub(r"[^A-Za-z0-9._-]+", "_", candidate).strip("._")
    return (candidate or "statement.csv")[:200]


def column_mapping_from_json(raw: str | None) -> ColumnMapping:
    """Parse and validate a JSON column-mapping form field."""
    if not raw:
        return ColumnMapping()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MappingError("Column mapping must be valid JSON") from exc
    if not isinstance(payload, dict):
        raise MappingError("Column mapping must be a JSON object")
    return ColumnMapping.from_dict(payload)


def _chunks(values: list[str], size: int = 5_000) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def _parse(
    parser_name: str,
    content: bytes,
    *,
    mapping: ColumnMapping,
    currency: str,
) -> ParseResult:
    if parser_name == "excel":
        return parse_statement_excel(content)
    if parser_name == "credit_card_csv":
        return parse_credit_card_csv(content, mapping=mapping, currency=currency)
    return parse_bank_csv(content, mapping=mapping, currency=currency)


async def _existing_fingerprints(
    session: AsyncSession, user_id: UUID, fingerprints: list[str]
) -> set[str]:
    found: set[str] = set()
    for chunk in _chunks(fingerprints):
        rows = (
            await session.execute(
                select(FinancialTransaction.fingerprint).where(
                    FinancialTransaction.user_id == user_id,
                    FinancialTransaction.fingerprint.in_(chunk),
                )
            )
        ).scalars()
        found.update(rows)
    return found


async def _account_net_movement(
    session: AsyncSession, user_id: UUID, account_id: UUID
) -> Decimal:
    """Return the existing ledger's ``credits - debits`` for one account."""
    rows = (
        await session.execute(
            select(
                FinancialTransaction.direction,
                func.coalesce(func.sum(FinancialTransaction.amount), 0),
            )
            .where(
                FinancialTransaction.user_id == user_id,
                FinancialTransaction.account_id == account_id,
            )
            .group_by(FinancialTransaction.direction)
        )
    ).all()
    totals = {str(direction): Decimal(str(total)) for direction, total in rows}
    return totals.get("credit", Decimal("0")) - totals.get("debit", Decimal("0"))


def _build_rows(
    parsed: ParseResult,
    *,
    user_id: UUID,
    account_id: UUID,
    currency: str = INR,
) -> list[dict[str, Any]]:
    """Assign within-file occurrence indices and fingerprints to parsed rows."""
    occurrence_counter: Counter[tuple[str, str, str, str, str, str]] = Counter()
    rows: list[dict[str, Any]] = []
    for transaction in parsed.transactions:
        row_currency = transaction.currency or currency
        key = fingerprint_occurrence_key(
            transaction_date=transaction.transaction_date,
            amount=transaction.amount,
            direction=transaction.direction,
            description_clean=transaction.description_clean,
            reference_number=transaction.reference_number,
            currency=row_currency,
        )
        occurrence_index = occurrence_counter[key]
        occurrence_counter[key] += 1
        fingerprint = compute_fingerprint(
            user_id=str(user_id),
            account_id=str(account_id),
            transaction_date=transaction.transaction_date,
            amount=transaction.amount,
            direction=transaction.direction,
            description_clean=transaction.description_clean,
            reference_number=transaction.reference_number,
            occurrence_index=occurrence_index,
            currency=row_currency,
        )
        rows.append(
            {
                "row_number": transaction.row_number,
                "transaction_date": transaction.transaction_date.isoformat(),
                "direction": transaction.direction,
                "amount": format(transaction.amount, "f"),
                "currency": row_currency,
                "description_raw": transaction.description_raw,
                "description_clean": transaction.description_clean,
                "reference_number": transaction.reference_number or "",
                "balance_after": (
                    None
                    if transaction.balance_after is None
                    else format(transaction.balance_after, "f")
                ),
                "occurrence_index": occurrence_index,
                "fingerprint": fingerprint,
                "is_duplicate": False,
            }
        )
    return rows


def _row_movement(rows: list[dict[str, Any]]) -> Decimal:
    movement = Decimal("0")
    for row in rows:
        if row["is_duplicate"]:
            continue
        amount = Decimal(str(row["amount"]))
        movement += amount if row["direction"] == "credit" else -amount
    return movement


async def _reconciliation(
    session: AsyncSession,
    account: FinancialAccount,
    parsed: ParseResult,
    rows: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Compare the statement's balance column with FinPath's derived ledger."""
    if parsed.statement_closing_balance is None:
        return None
    existing_movement = await _account_net_movement(session, account.user_id, account.id)
    is_credit_card = account.account_type == "credit_card"
    reconciliation = reconcile_statement(
        ledger_opening_balance=Decimal(account.opening_balance),
        ledger_net_movement=existing_movement + _row_movement(rows),
        statement_opening_balance=(
            None if is_credit_card else parsed.statement_opening_balance
        ),
        statement_closing_balance=parsed.statement_closing_balance,
        balance_sign=-1 if is_credit_card else 1,
        note=CREDIT_CARD_NOTE if is_credit_card else None,
    )
    return None if reconciliation is None else reconciliation.to_dict()


async def _duplicate_file_batch(
    session: AsyncSession, user_id: UUID, file_sha256: str, *, exclude_batch_id: UUID
) -> ImportBatch | None:
    return (
        await session.execute(
            select(ImportBatch)
            .where(
                ImportBatch.user_id == user_id,
                ImportBatch.file_sha256 == file_sha256,
                ImportBatch.id != exclude_batch_id,
                ImportBatch.status.in_(("completed", "partial_failed")),
            )
            .order_by(ImportBatch.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


def _merge_warnings(parsed: ParseResult, extra: list[str]) -> list[str]:
    warnings = list(parsed.warnings)
    for item in extra:
        if item not in warnings:
            warnings.append(item)
    return warnings


async def _load_account(
    session: AsyncSession, user_id: UUID, account_id: UUID
) -> FinancialAccount:
    account = (
        await session.execute(
            select(FinancialAccount).where(
                FinancialAccount.id == account_id,
                FinancialAccount.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if account is None:
        raise LookupError("Account not found")
    if not account.is_active:
        raise InactiveAccountError(account.name)
    return account


async def preview_import(
    session: AsyncSession,
    *,
    user_id: UUID,
    account_id: UUID,
    file_name: str,
    content: bytes,
    parser_name: str = "bank_csv",
    mapping: ColumnMapping | None = None,
    row_limit: int = PREVIEW_ROW_LIMIT,
) -> dict[str, Any]:
    """Parse in memory and report what an import would do, without writing rows."""
    if parser_name not in PARSER_REGISTRY:
        raise UnknownParserError(parser_name)
    mapping = mapping or ColumnMapping()
    account = await _load_account(session, user_id, account_id)

    parsed = _parse(parser_name, content, mapping=mapping, currency=account.currency)
    if parsed.total_rows == 0:
        raise UnsupportedStatementError("The file contains no data rows")

    rows = _build_rows(
        parsed, user_id=user_id, account_id=account_id, currency=account.currency
    )
    existing = await _existing_fingerprints(
        session, user_id, [str(row["fingerprint"]) for row in rows]
    )
    seen = set(existing)
    ready = 0
    duplicates = 0
    for row in rows:
        fingerprint = str(row["fingerprint"])
        if fingerprint in seen:
            row["is_duplicate"] = True
            duplicates += 1
        else:
            seen.add(fingerprint)
            ready += 1

    digest = sha256_hex(content)
    prior_batch = await _duplicate_file_batch(
        session, user_id, digest, exclude_batch_id=uuid.uuid4()
    )
    warnings = _merge_warnings(
        parsed,
        (
            [
                f"This exact file was already imported in batch {prior_batch.id}; "
                "duplicate rows will be skipped."
            ]
            if prior_batch is not None
            else []
        ),
    )
    reconciliation = await _reconciliation(session, account, parsed, rows)

    safe_name = sanitize_filename(file_name)
    preview_rows = [
        {
            "row_number": row["row_number"],
            "transaction_date": row["transaction_date"],
            "direction": row["direction"],
            "amount": row["amount"],
            "currency": row["currency"],
            "description_raw": row["description_raw"],
            "description_clean": row["description_clean"],
            "reference_number": row["reference_number"] or None,
            "fingerprint": row["fingerprint"],
            "status": "duplicate" if row["is_duplicate"] else "ready",
        }
        for row in rows[: max(1, min(row_limit, 500))]
    ]

    return {
        "file_name": safe_name,
        "file_sha256": digest,
        "file_size_bytes": len(content),
        "parser_name": parser_name,
        "statement_type": PARSER_STATEMENT_TYPES.get(parser_name, "statement"),
        "account_id": account_id,
        "currency": parsed.currency,
        "total_rows": parsed.total_rows,
        "ready_rows": ready,
        "duplicate_rows": duplicates,
        "error_rows": len(parsed.errors),
        "rows": preview_rows,
        "errors": [
            {
                "row_number": error.row_number,
                "error_code": error.error_code,
                "error_message": error.error_message,
                "raw_row": error.raw_row,
            }
            for error in parsed.errors[: max(1, min(row_limit, 500))]
        ],
        "detected_columns": parsed.detected_columns,
        "mapping": mapping.to_dict(),
        "headers": parsed.headers,
        "delimiter": parsed.delimiter,
        "header_line_number": parsed.header_line_number,
        "warnings": warnings,
        "reconciliation": reconciliation,
        "existing_batch_id": None if prior_batch is None else prior_batch.id,
        "preview_row_limit": max(1, min(row_limit, 500)),
    }


async def process_import(
    session: AsyncSession,
    storage: ObjectStorage,
    *,
    user_id: UUID,
    account_id: UUID,
    file_name: str,
    content: bytes,
    parser_name: str = "bank_csv",
    mapping: ColumnMapping | None = None,
    retry_of_batch_id: UUID | None = None,
    source_id: UUID | None = None,
    dataset_type: str = "transactions",
    source_kind: str = "file_upload",
    idempotency_key: str | None = None,
    is_demo: bool = False,
    schema_version: str = "1",
) -> ImportBatch:
    """Parse, deduplicate, and persist one uploaded statement.

    The optional metadata arguments are used by the generic ingestion kernel.
    Existing callers that omit them keep the original statement behaviour.
    """
    if parser_name not in PARSER_REGISTRY:
        raise UnknownParserError(parser_name)
    mapping = mapping or ColumnMapping()

    if idempotency_key is not None:
        if source_id is None:
            raise ValueError("source_id is required when idempotency_key is set")
        existing_batch = (
            await session.execute(
                select(ImportBatch).where(
                    ImportBatch.user_id == user_id,
                    ImportBatch.source_id == source_id,
                    ImportBatch.dataset_type == dataset_type,
                    ImportBatch.idempotency_key == idempotency_key,
                )
            )
        ).scalar_one_or_none()
        if existing_batch is not None:
            return existing_batch

    account = await _load_account(session, user_id, account_id)

    batch_id = uuid.uuid4()
    safe_name = sanitize_filename(file_name)
    raw_key = f"raw/{user_id}/{batch_id}/{safe_name}"
    digest = sha256_hex(content)
    batch = ImportBatch(
        id=batch_id,
        user_id=user_id,
        account_id=account_id,
        source_id=source_id,
        dataset_type=dataset_type,
        source_kind=source_kind,
        idempotency_key=idempotency_key,
        schema_version=schema_version,
        is_demo=is_demo,
        parser_name=parser_name,
        file_name=safe_name,
        file_sha256=digest,
        raw_object_key=raw_key,
        file_size_bytes=len(content),
        status="processing",
    )
    session.add(batch)
    await session.flush()

    storage.put_object(raw_key, content, content_type_for(safe_name))

    source_metadata: dict[str, Any] = {
        "parser_name": parser_name,
        "statement_type": PARSER_STATEMENT_TYPES.get(parser_name, "statement"),
        "dataset_type": dataset_type,
        "source_kind": source_kind,
        "source_id": None if source_id is None else str(source_id),
        "idempotency_key": idempotency_key,
        "is_demo": is_demo,
        "schema_version": schema_version,
        "column_mapping": mapping.to_dict(),
        "mapping_supported": PARSER_SUPPORTS_MAPPING.get(parser_name, False),
        "retry_of_batch_id": None if retry_of_batch_id is None else str(retry_of_batch_id),
        "currency": account.currency,
    }

    try:
        parsed: ParseResult = _parse(
            parser_name, content, mapping=mapping, currency=account.currency
        )
    except UnsupportedStatementError as exc:
        # A mapping error is user input and propagates to the API as a 400;
        # structural statement failures stay batch-level.
        batch.status = "failed"
        batch.error_summary = {"parse_error": str(exc)}
        batch.source_metadata = source_metadata
        batch.completed_at = datetime.now(UTC)
        await session.flush()
        return batch

    if parsed.total_rows == 0:
        batch.status = "failed"
        batch.error_summary = {"parse_error": "The file contains no data rows"}
        batch.source_metadata = source_metadata
        batch.completed_at = datetime.now(UTC)
        await session.flush()
        return batch

    rows = _build_rows(
        parsed, user_id=user_id, account_id=account_id, currency=account.currency
    )
    fingerprints = [str(row["fingerprint"]) for row in rows]
    existing = await _existing_fingerprints(session, user_id, fingerprints)
    rules = await load_rules(session, user_id)

    inserted = 0
    duplicates = 0
    for row in rows:
        fingerprint = str(row["fingerprint"])
        if fingerprint in existing:
            row["is_duplicate"] = True
            duplicates += 1
            continue
        existing.add(fingerprint)
        inserted += 1
        classification = classify_transaction(str(row["description_clean"]), rules)
        category_id = (
            uuid.UUID(classification.category_id)
            if classification.category_id is not None
            else None
        )
        session.add(
            FinancialTransaction(
                user_id=user_id,
                account_id=account_id,
                import_batch_id=batch_id,
                transaction_date=date.fromisoformat(str(row["transaction_date"])),
                direction=str(row["direction"]),
                amount=Decimal(str(row["amount"])),
                currency=str(row["currency"]),
                description_raw=str(row["description_raw"]),
                description_clean=str(row["description_clean"]),
                reference_number=str(row["reference_number"]) or None,
                category_id=category_id,
                categorisation_source=classification.categorisation_source,
                is_transfer=classification.is_transfer,
                fingerprint=fingerprint,
            )
        )

    for error in parsed.errors:
        session.add(
            ImportRowError(
                user_id=user_id,
                import_batch_id=batch_id,
                row_number=error.row_number,
                error_code=error.error_code,
                error_message=error.error_message,
                raw_row=error.raw_row,
            )
        )

    parquet_key = f"parsed/{user_id}/{batch_id}/rows.parquet"
    storage.put_object(
        parquet_key,
        records_to_parquet_bytes(rows),
        "application/vnd.apache.parquet",
    )

    prior_batch = await _duplicate_file_batch(
        session, user_id, digest, exclude_batch_id=batch_id
    )
    extra_warnings = []
    if prior_batch is not None:
        extra_warnings.append(
            f"This exact file was already imported in batch {prior_batch.id}; "
            "duplicate rows were skipped."
        )
    warnings = _merge_warnings(parsed, extra_warnings)
    reconciliation = await _reconciliation(session, account, parsed, rows)

    source_metadata.update(
        {
            "detected_columns": parsed.detected_columns,
            "headers": parsed.headers,
            "delimiter": parsed.delimiter,
            "header_line_number": parsed.header_line_number,
            "warnings": warnings,
            "reconciliation": reconciliation,
            "duplicate_of_batch_id": None if prior_batch is None else str(prior_batch.id),
            "occurrence_scope": "file",
        }
    )

    error_codes = Counter(error.error_code for error in parsed.errors)
    summary: dict[str, Any] | None = None
    if parsed.errors or warnings:
        summary = {
            "by_code": dict(error_codes),
            "warnings": warnings,
            "detected_columns": parsed.detected_columns,
        }

    batch.total_rows = parsed.total_rows
    batch.inserted_rows = inserted
    batch.duplicate_rows = duplicates
    batch.error_rows = len(parsed.errors)
    batch.finalized_rows = inserted
    batch.skipped_rows = duplicates
    batch.parsed_parquet_key = parquet_key
    batch.error_summary = summary
    batch.source_metadata = source_metadata
    if parsed.errors and (inserted > 0 or duplicates > 0):
        batch.status = "partial_failed"
    elif parsed.errors:
        batch.status = "failed"
    else:
        batch.status = "completed"
    batch.completed_at = datetime.now(UTC)
    await session.flush()
    return batch


async def retry_import(
    session: AsyncSession,
    storage: ObjectStorage,
    *,
    user_id: UUID,
    batch_id: UUID,
) -> ImportBatch | None:
    """Re-process an archived statement into a new batch without re-uploading."""
    original = await get_batch(session, user_id, batch_id)
    if original is None:
        return None
    try:
        content = storage.get_object(original.raw_object_key)
    except Exception as exc:  # noqa: BLE001 - storage backends raise different errors
        raise RawObjectMissingError(original.raw_object_key) from exc

    account_id = original.account_id
    if account_id is None:
        # Holdings, assets, liabilities, and balances batches are not bound to
        # an account; reprocess them through the generic pipeline instead of
        # the account-scoped statement importer. The imports are local because
        # the ingestion pipeline imports this module at load time.
        from app.services.ingestion import IngestionPipeline, IngestionRequest
        from app.services.ingestion.base import DatasetType, SourceKind

        result = await IngestionPipeline(session, storage).process(
            IngestionRequest(
                user_id=user_id,
                dataset_type=cast(DatasetType, original.dataset_type),
                file_name=original.file_name,
                content=content,
                parser_name=original.parser_name,
                source_id=original.source_id,
                source_kind=cast(SourceKind, original.source_kind),
                is_demo=original.is_demo,
                schema_version=original.schema_version,
                auto_idempotency=False,
                metadata={"retry_of_batch_id": str(original.id)},
            )
        )
        return result.batch

    metadata = original.source_metadata or {}
    mapping_payload = metadata.get("column_mapping")
    mapping = ColumnMapping()
    if isinstance(mapping_payload, dict):
        try:
            mapping = ColumnMapping.from_dict(mapping_payload)
        except MappingError:
            mapping = ColumnMapping()

    return await process_import(
        session,
        storage,
        user_id=user_id,
        account_id=account_id,
        file_name=original.file_name,
        content=content,
        parser_name=original.parser_name,
        mapping=mapping,
        retry_of_batch_id=original.id,
        source_id=original.source_id,
        dataset_type=original.dataset_type,
        source_kind=original.source_kind,
        is_demo=original.is_demo,
        schema_version=original.schema_version,
    )


async def list_batches(
    session: AsyncSession, user_id: UUID, *, account_id: UUID | None = None, limit: int = 50
) -> list[ImportBatch]:
    """Return recent import batches for a user, newest first."""
    stmt = select(ImportBatch).where(ImportBatch.user_id == user_id)
    if account_id is not None:
        stmt = stmt.where(ImportBatch.account_id == account_id)
    stmt = stmt.order_by(ImportBatch.created_at.desc()).limit(limit)
    return list((await session.execute(stmt)).scalars().all())


async def get_batch(
    session: AsyncSession, user_id: UUID, batch_id: UUID
) -> ImportBatch | None:
    """Fetch one import batch scoped to the current user."""
    return (
        await session.execute(
            select(ImportBatch).where(
                ImportBatch.id == batch_id,
                ImportBatch.user_id == user_id,
            )
        )
    ).scalar_one_or_none()


async def list_row_errors(
    session: AsyncSession, user_id: UUID, batch_id: UUID
) -> list[ImportRowError]:
    """Return all row errors for a batch ordered by original line number."""
    stmt = (
        select(ImportRowError)
        .where(
            ImportRowError.user_id == user_id,
            ImportRowError.import_batch_id == batch_id,
        )
        .order_by(ImportRowError.row_number)
    )
    return list((await session.execute(stmt)).scalars().all())


async def next_free_fingerprint(
    session: AsyncSession,
    *,
    user_id: UUID,
    account_id: UUID,
    transaction_date: date,
    amount: Decimal,
    direction: str,
    description_clean: str,
    reference_number: str | None,
) -> tuple[int, str]:
    """Return the lowest unused ``(occurrence_index, fingerprint)`` for a row.

    Used by both import correction and manual entry so a new ledger row never
    collides with the ``uq_financial_tx_user_fingerprint`` constraint.
    """
    for index in range(10_000):
        fingerprint = compute_fingerprint(
            user_id=str(user_id),
            account_id=str(account_id),
            transaction_date=transaction_date,
            amount=amount,
            direction=direction,
            description_clean=description_clean,
            reference_number=reference_number,
            occurrence_index=index,
        )
        existing = (
            await session.execute(
                select(FinancialTransaction.id)
                .where(
                    FinancialTransaction.user_id == user_id,
                    FinancialTransaction.fingerprint == fingerprint,
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing is None:
            return index, fingerprint
    raise RuntimeError("Could not allocate a unique fingerprint occurrence index")


async def resolve_row_error(
    session: AsyncSession,
    user_id: UUID,
    batch_id: UUID,
    error_id: UUID,
    *,
    resolution: str,
    corrected_payload: dict[str, Any] | None,
) -> ImportRowError | None:
    """Apply a correction or ignore decision to a row error.

    Returns ``None`` when the error is not visible to the current user.
    """
    error = (
        await session.execute(
            select(ImportRowError).where(
                ImportRowError.id == error_id,
                ImportRowError.user_id == user_id,
                ImportRowError.import_batch_id == batch_id,
            )
        )
    ).scalar_one_or_none()
    if error is None:
        return None
    if error.resolution_status != "open":
        raise ValueError("Row error has already been resolved")

    batch = await get_batch(session, user_id, batch_id)
    if batch is None:
        return None

    if resolution == "corrected":
        if corrected_payload is None:
            raise ValueError("corrected_payload is required")
        account_id = batch.account_id
        if account_id is None:
            raise ValueError(
                "Row errors can only be corrected for account-bound statement batches"
            )
        transaction_date = date.fromisoformat(str(corrected_payload["transaction_date"]))
        direction = str(corrected_payload["direction"])
        amount = Decimal(str(corrected_payload["amount"]))
        description_raw = str(corrected_payload["description_raw"])
        description_clean = str(
            corrected_payload.get("description_clean") or clean_description(description_raw)
        )
        reference_number = corrected_payload.get("reference_number")
        reference_text = str(reference_number).strip() if reference_number else None

        _, fingerprint = await next_free_fingerprint(
            session,
            user_id=user_id,
            account_id=account_id,
            transaction_date=transaction_date,
            amount=amount,
            direction=direction,
            description_clean=description_clean,
            reference_number=reference_text,
        )
        rules = await load_rules(session, user_id)
        classification = classify_transaction(description_clean, rules)
        category_id = (
            UUID(classification.category_id)
            if classification.category_id is not None
            else None
        )
        session.add(
            FinancialTransaction(
                user_id=user_id,
                account_id=account_id,
                import_batch_id=batch.id,
                transaction_date=transaction_date,
                direction=direction,
                amount=amount,
                description_raw=description_raw,
                description_clean=description_clean,
                reference_number=reference_text,
                category_id=category_id,
                categorisation_source=classification.categorisation_source,
                is_transfer=classification.is_transfer,
                fingerprint=fingerprint,
            )
        )
        error.resolution_status = "corrected"
        error.corrected_payload = corrected_payload
        batch.inserted_rows = batch.inserted_rows + 1
    else:
        error.resolution_status = "ignored"

    error.resolved_at = datetime.now(UTC)
    await session.flush()

    open_errors = (
        await session.execute(
            select(func.count(ImportRowError.id)).where(
                ImportRowError.import_batch_id == batch_id,
                ImportRowError.resolution_status == "open",
            )
        )
    ).scalar_one()
    if int(open_errors) == 0 and batch.status != "failed":
        batch.status = "completed"
    await session.flush()
    return error
