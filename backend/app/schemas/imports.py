"""Pydantic schemas for statement imports, previews, and row-error resolution."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import Money

ImportStatus = Literal[
    "pending",
    "processing",
    "staged",
    "validated",
    "completed",
    "partial_failed",
    "failed",
    "cancelled",
]
ResolutionStatus = Literal["open", "corrected", "ignored"]
PreviewRowStatus = Literal["ready", "duplicate"]


class ImportBatchRead(BaseModel):
    """Import batch metadata and counts."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    account_id: UUID | None
    source_id: UUID | None
    dataset_type: str
    source_kind: str
    idempotency_key: str | None
    schema_version: str
    is_demo: bool
    parser_name: str
    file_name: str
    file_sha256: str
    raw_object_key: str
    parsed_parquet_key: str | None
    staging_object_key: str | None
    file_size_bytes: int
    status: ImportStatus
    total_rows: int
    inserted_rows: int
    duplicate_rows: int
    error_rows: int
    finalized_rows: int
    skipped_rows: int
    error_summary: dict[str, Any] | None
    source_metadata: dict[str, Any] | None
    created_at: datetime
    completed_at: datetime | None


class ImportRowErrorRead(BaseModel):
    """An unresolved or resolved row-level import error."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    import_batch_id: UUID
    staging_row_id: UUID | None
    dataset_type: str
    severity: str
    rule_code: str | None
    row_number: int
    error_code: str
    error_message: str
    raw_row: dict[str, Any]
    resolution_status: ResolutionStatus
    corrected_payload: dict[str, Any] | None
    resolved_at: datetime | None


class CorrectedTransactionPayload(BaseModel):
    """Manually validated replacement for an unparseable statement row."""

    transaction_date: date
    direction: Literal["debit", "credit"]
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=4)
    description_raw: str = Field(min_length=1, max_length=1000)
    description_clean: str | None = Field(default=None, max_length=1000)
    reference_number: str | None = Field(default=None, max_length=200)


class ResolveImportErrorRequest(BaseModel):
    """Resolution for a single row error."""

    resolution: Literal["corrected", "ignored"]
    corrected_payload: CorrectedTransactionPayload | None = None

    @model_validator(mode="after")
    def validate_payload_for_resolution(self) -> ResolveImportErrorRequest:
        """Corrected rows require a payload; ignored rows must not carry one."""
        if self.resolution == "corrected" and self.corrected_payload is None:
            raise ValueError("corrected_payload is required when resolution is 'corrected'")
        if self.resolution == "ignored" and self.corrected_payload is not None:
            raise ValueError("corrected_payload must be omitted when resolution is 'ignored'")
        return self


class ImportPreviewTransaction(BaseModel):
    """One parsed row shown in the pre-import preview."""

    row_number: int
    transaction_date: date
    direction: Literal["debit", "credit"]
    amount: Money
    currency: str
    description_raw: str
    description_clean: str
    reference_number: str | None
    fingerprint: str
    status: PreviewRowStatus


class ImportPreviewError(BaseModel):
    """One unparseable row shown in the pre-import preview."""

    row_number: int
    error_code: str
    error_message: str
    raw_row: dict[str, Any]


class ImportReconciliationRead(BaseModel):
    """Statement-versus-ledger balance comparison."""

    ledger_opening_balance: Money
    ledger_closing_balance: Money
    statement_opening_balance: Money | None
    statement_closing_balance: Money | None
    statement_net_movement: Money | None
    difference: Money | None
    is_consistent: bool | None
    balance_sign: int
    note: str | None


class ImportPreviewRead(BaseModel):
    """Dry-run result for a statement; no rows are written by this response."""

    file_name: str
    file_sha256: str
    file_size_bytes: int
    parser_name: str
    statement_type: str
    account_id: UUID
    currency: str
    total_rows: int
    ready_rows: int
    duplicate_rows: int
    error_rows: int
    rows: list[ImportPreviewTransaction]
    errors: list[ImportPreviewError]
    detected_columns: dict[str, str | None]
    mapping: dict[str, Any]
    headers: list[str]
    delimiter: str
    header_line_number: int
    warnings: list[str]
    reconciliation: ImportReconciliationRead | None
    existing_batch_id: UUID | None
    preview_row_limit: int


class ImportParserRead(BaseModel):
    """Capabilities of a registered import parser."""

    name: str
    statement_type: str
    supports_mapping: bool
