"""Schemas for the generic ingestion kernel: sources, staging, and mappings."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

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
