"""Schemas for the generic ingestion kernel: sources, staging, and mappings."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.imports import ImportPreviewError

DatasetType = Literal[
    "transactions",
    "holdings",
    "assets",
    "liabilities",
    "balances",
    "market_prices",
    "exchange_rates",
    "economic_indicators",
]
SourceKind = Literal["file_upload", "api", "historical_file", "synthetic", "manual"]
StagingStatus = Literal["valid", "invalid", "duplicate", "committed", "skipped"]
ValidationSeverity = Literal["error", "warning", "info"]


class DataSourceRead(BaseModel):
    """A catalog entry for one data source."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    category: str
    transport: str
    dataset_types: list[str]
    provider_name: str | None
    is_enabled: bool
    is_demo: bool
    schema_version: str
    config: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class MappingProfileRead(BaseModel):
    """A reusable column-mapping template."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID | None
    source_id: UUID | None
    dataset_type: DatasetType
    name: str
    mapping: dict[str, Any]
    version: int
    is_default: bool
    created_at: datetime
    updated_at: datetime


class MappingProfileCreate(BaseModel):
    """Create a private mapping profile for a catalog source."""

    source_code: str = Field(min_length=1, max_length=120)
    dataset_type: DatasetType
    name: str = Field(min_length=1, max_length=120)
    mapping: dict[str, Any]
    is_default: bool = False


class MappingProfileUpdate(BaseModel):
    """Update a private mapping profile; omitted fields stay unchanged."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    mapping: dict[str, Any] | None = None
    is_default: bool | None = None


class StagingRowRead(BaseModel):
    """One row held in the staging layer before finalization."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    batch_id: UUID
    row_number: int
    dataset_type: DatasetType
    raw_payload: dict[str, Any]
    normalized_payload: dict[str, Any] | None
    fingerprint: str | None
    idempotency_key: str | None
    status: StagingStatus
    errors: list[dict[str, Any]]
    target_table: str | None
    target_id: UUID | None
    created_at: datetime


HoldingAction = Literal["create", "update", "no_change"]


class HoldingPreviewRow(BaseModel):
    """One parsed position and what confirming the import would do to it."""

    row_number: int
    action: HoldingAction
    symbol: str
    name: str
    asset_type: str
    provider: str
    quantity: str
    current_quantity: str | None
    average_cost_per_unit: str | None
    current_average_cost_per_unit: str | None
    market_value: str | None
    as_of_date: date | None
    isin: str | None
    folio: str | None


class HoldingsPreviewRead(BaseModel):
    """Dry-run for a holdings file; no instruments or positions are written."""

    file_name: str
    file_sha256: str
    file_size_bytes: int
    parser_name: str
    source_code: str | None
    total_rows: int
    ready_rows: int
    create_rows: int
    update_rows: int
    no_change_rows: int
    error_rows: int
    rows: list[HoldingPreviewRow]
    errors: list[ImportPreviewError]
    warnings: list[str]
    detected_columns: dict[str, str | None]


RecordAction = Literal["create", "update", "no_change"]


class RecordPreviewRow(BaseModel):
    """One parsed asset/liability/balance row and what confirming would do."""

    row_number: int
    action: RecordAction
    label: str
    fields: dict[str, str | None]
    current: dict[str, str | None] | None = None
    #: True when applying the row would shift an existing account's opening
    #: balance; the import must be confirmed with ``confirm_opening_balance``.
    requires_confirmation: bool = False


class RecordsPreviewRead(BaseModel):
    """Dry-run for an assets, liabilities, or balances file; nothing is written."""

    file_name: str
    file_sha256: str
    file_size_bytes: int
    parser_name: str
    source_code: str | None
    dataset_type: DatasetType
    total_rows: int
    ready_rows: int
    create_rows: int
    update_rows: int
    no_change_rows: int
    error_rows: int
    #: Rows that change an existing account's opening balance and need
    #: ``confirm_opening_balance`` on upload.
    confirmation_required_rows: int
    rows: list[RecordPreviewRow]
    errors: list[ImportPreviewError]
    warnings: list[str]
    detected_columns: dict[str, str | None]
