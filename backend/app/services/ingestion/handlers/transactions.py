"""Statement dataset handler built on the existing import service."""

from __future__ import annotations

from finpath_core.ingestion import ColumnMapping
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import imports as import_service
from app.services.ingestion.base import (
    DatasetType,
    IngestionRequest,
    PreviewResult,
    ProcessResult,
    ValidationIssue,
)
from app.services.ingestion.sources import get_source_by_code, source_code_for_parser
from app.services.storage import ObjectStorage


class TransactionsHandler:
    """Adapter that keeps statement parsing in ``app.services.imports``."""

    dataset_type: DatasetType = "transactions"

    async def preview(
        self,
        session: AsyncSession,
        storage: ObjectStorage,
        request: IngestionRequest,
    ) -> PreviewResult:
        """Preview a statement using the same parser a confirmed import uses."""
        if request.account_id is None:
            raise ValueError("Transaction imports require an account_id")
        parser_name = request.parser_name or "bank_csv"
        mapping = ColumnMapping.from_dict(request.mapping or {})
        result = await import_service.preview_import(
            session,
            user_id=request.user_id,
            account_id=request.account_id,
            file_name=request.file_name,
            content=request.content,
            parser_name=parser_name,
            mapping=mapping,
            row_limit=request.row_limit or import_service.PREVIEW_ROW_LIMIT,
        )
        issues = [
            ValidationIssue(
                rule_code=str(error["error_code"]),
                message=str(error["error_message"]),
                severity="error",
                row_number=int(error["row_number"]),
            )
            for error in result["errors"]
        ]
        return PreviewResult(
            dataset_type=self.dataset_type,
            total_rows=int(result["total_rows"]),
            ready_rows=int(result["ready_rows"]),
            duplicate_rows=int(result["duplicate_rows"]),
            error_rows=int(result["error_rows"]),
            warnings=list(result["warnings"]),
            issues=issues,
            rows=list(result["rows"]),
            metadata={
                "parser_name": parser_name,
                "statement_type": result["statement_type"],
                "detected_columns": result["detected_columns"],
                "mapping": result["mapping"],
                "reconciliation": result["reconciliation"],
            },
            details=result,
        )

    async def process(
        self,
        session: AsyncSession,
        storage: ObjectStorage,
        request: IngestionRequest,
    ) -> ProcessResult:
        """Finalize a statement import through the existing import service."""
        if request.account_id is None:
            raise ValueError("Transaction imports require an account_id")
        parser_name = request.parser_name or "bank_csv"
        mapping = ColumnMapping.from_dict(request.mapping or {})

        source_id = request.source_id
        if source_id is None:
            source_code = request.source_code or source_code_for_parser(parser_name)
            source = await get_source_by_code(session, source_code)
            if source is not None:
                source_id = source.id

        batch = await import_service.process_import(
            session,
            storage,
            user_id=request.user_id,
            account_id=request.account_id,
            file_name=request.file_name,
            content=request.content,
            parser_name=parser_name,
            mapping=mapping,
            source_id=source_id,
            dataset_type=self.dataset_type,
            source_kind=request.source_kind,
            idempotency_key=request.idempotency_key,
            is_demo=request.is_demo,
            schema_version=request.schema_version,
        )
        issues: list[ValidationIssue] = []
        if batch.error_summary:
            for code, count in (batch.error_summary.get("by_code") or {}).items():
                issues.append(
                    ValidationIssue(
                        rule_code=str(code),
                        message=f"{count} row(s) failed with {code}",
                        severity="error",
                    )
                )
        return ProcessResult(
            batch=batch,
            finalized_rows=batch.finalized_rows,
            skipped_rows=batch.skipped_rows,
            issues=issues,
        )
