"""Generic ingestion kernel: requests, results, and dataset-handler contract."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ImportBatch
from app.services.storage import ObjectStorage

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
ValidationSeverity = Literal["error", "warning", "info"]


@dataclass(frozen=True)
class ValidationIssue:
    """One validation finding with a stable code and severity."""

    rule_code: str
    message: str
    severity: ValidationSeverity = "error"
    row_number: int | None = None
    field: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-safe representation for staging/error persistence."""
        return {
            "rule_code": self.rule_code,
            "message": self.message,
            "severity": self.severity,
            "row_number": self.row_number,
            "field": self.field,
        }


@dataclass(frozen=True)
class IngestionRequest:
    """Everything one dataset handler needs to preview or persist an import."""

    user_id: UUID
    dataset_type: DatasetType
    source_code: str | None = None
    source_id: UUID | None = None
    source_kind: SourceKind = "file_upload"
    account_id: UUID | None = None
    file_name: str = ""
    content: bytes = b""
    parser_name: str | None = None
    mapping: dict[str, Any] | None = None
    mapping_profile_id: UUID | None = None
    row_limit: int | None = None
    idempotency_key: str | None = None
    auto_idempotency: bool = True
    is_demo: bool = False
    schema_version: str = "1"
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PreviewResult:
    """Dry-run outcome for one dataset import; no canonical rows are written."""

    dataset_type: DatasetType
    total_rows: int
    ready_rows: int
    duplicate_rows: int
    error_rows: int
    warnings: list[str] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    rows: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    #: Handler-specific payload for compatibility endpoints that need the full
    #: original preview response (for example the statement import screen).
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProcessResult:
    """Outcome of a finalized import."""

    batch: ImportBatch
    finalized_rows: int
    skipped_rows: int
    issues: list[ValidationIssue] = field(default_factory=list)


class DatasetHandler(Protocol):
    """Contract implemented by every dataset-specific ingestion handler."""

    dataset_type: DatasetType

    async def preview(
        self,
        session: AsyncSession,
        storage: ObjectStorage,
        request: IngestionRequest,
    ) -> PreviewResult:
        """Validate and summarize an import without writing canonical rows."""
        ...

    async def process(
        self,
        session: AsyncSession,
        storage: ObjectStorage,
        request: IngestionRequest,
    ) -> ProcessResult:
        """Finalize an import and write canonical rows idempotently."""
        ...
