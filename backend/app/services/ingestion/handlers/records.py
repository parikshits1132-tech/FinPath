"""Dataset handlers for non-market assets, term liabilities, and balances.

These datasets are keyed records rather than ledgers: each parsed row matches an
existing row by a natural key (normalised name plus class/type) or becomes a
new one. Shared merge rules:

- Nothing is ever deleted; re-importing the same file is a no-op.
- Fields absent from the file are left untouched — a missing value never clears
  stored data and never becomes zero.
- Credit-card rows are rejected in the liability handler: cards live only in
  ``financial_accounts``.
- A balances row that would change an existing account's opening balance needs
  ``confirm_opening_balance``; without it the row is reported as an error
  instead of silently shifting derived balances.

Domain policy (asset classes, liability types, currency) lives here so CSV,
Excel, and future API entry obey the same rules; the parsers only validate
shape.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal, cast
from uuid import UUID, uuid4

from finpath_core.ingestion import (
    AssetRecord,
    BalanceRecord,
    LiabilityRecord,
    RowError,
    UnsupportedStatementError,
    parse_assets_csv,
    parse_balances_csv,
    parse_liabilities_csv,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Asset, FinancialAccount, ImportBatch, ImportRowError, Liability
from app.schemas.accounts import AccountCreate, AccountType, AccountUpdate
from app.schemas.portfolio import (
    AssetClass,
    AssetCreate,
    AssetUpdate,
    LiabilityCreate,
    LiabilityType,
    LiabilityUpdate,
)
from app.services import accounts as account_service
from app.services import imports as import_service
from app.services import portfolio as portfolio_service
from app.services.ingestion import staging as staging_service
from app.services.ingestion.base import (
    DatasetType,
    IngestionRequest,
    PreviewResult,
    ProcessResult,
    ValidationIssue,
)
from app.services.storage import ObjectStorage

RecordAction = Literal["create", "update", "no_change"]

#: Asset classes accepted by ``assets`` (the DB check constraint).
ASSET_CLASSES = frozenset({"cash", "fixed_deposit", "epf_ppf", "real_estate", "gold", "other"})
#: Classes that must go through the holdings import instead of assets.
MARKET_ASSET_CLASSES = frozenset({"equity", "etf", "mutual_fund", "crypto", "forex"})
#: Liability types accepted by ``liabilities`` (credit cards excluded by design).
LIABILITY_TYPES = frozenset(
    {"home_loan", "auto_loan", "personal_loan", "education_loan", "other"}
)
#: Spellings treated as a credit card so the rejection message can be specific.
CREDIT_CARD_TYPE_TOKENS = frozenset({"credit_card", "creditcard", "cc", "card"})
#: Account types accepted when a balances row creates a new account.
ACCOUNT_TYPES = frozenset({"checking", "savings", "credit_card", "cash", "wallet"})

CONFIRMATION_REQUIRED_CODE = "OPENING_BALANCE_CONFIRMATION_REQUIRED"

#: Dataset type -> the one parser registered for it. The API layer uses this
#: for defaults and for the "unknown parser" error message.
RECORD_PARSERS: dict[str, str] = {
    "assets": "assets_csv",
    "liabilities": "liabilities_csv",
    "balances": "balances_csv",
}


class UnknownRecordParserError(ValueError):
    """Raised when an import names a parser that cannot read record files."""


def _normalize_token(value: str) -> str:
    """Fold free text like ``'Fixed Deposit'`` into ``'fixed_deposit'``."""
    return re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")


def _norm_name(value: str) -> str:
    """Normalise a record name for matching: trim + lowercase."""
    return value.strip().lower()


def _fmt_dec(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _fingerprint(user_id: UUID, dataset_type: str, identity: str) -> str:
    return hashlib.sha256(f"{user_id}:{dataset_type}:{identity}".encode()).hexdigest()


@dataclass
class _Plan:
    """What one parsed row would do, plus everything applying it needs."""

    action: RecordAction | None
    identity: str
    label: str
    issues: list[ValidationIssue] = field(default_factory=list)
    #: Incoming values, serialised for the preview row.
    fields: dict[str, str | None] = field(default_factory=dict)
    #: Stored values the incoming row would change (``None`` for creates).
    current: dict[str, str | None] | None = None
    #: True when applying would shift an existing account's opening balance.
    requires_confirmation: bool = False
    create_kwargs: dict[str, Any] = field(default_factory=dict)
    update_changes: dict[str, Any] = field(default_factory=dict)
    target_id: UUID | None = None


class _RecordHandler:
    """Shared preview/merge flow; subclasses supply parse, plan, and apply."""

    dataset_type: DatasetType
    default_parser: str
    supported_parsers: frozenset[str]
    subject: str
    target_table: str

    def _parser_name(self, request: IngestionRequest) -> str:
        name = request.parser_name or self.default_parser
        if name not in self.supported_parsers:
            raise UnknownRecordParserError(name)
        return name

    def _parse(
        self, content: bytes
    ) -> tuple[list[Any], list[RowError], int, dict[str, str | None], list[str]]:
        raise NotImplementedError

    async def _plan(self, session: AsyncSession, user_id: UUID, record: Any) -> _Plan:
        raise NotImplementedError

    async def _apply(
        self, session: AsyncSession, user_id: UUID, record: Any, plan: _Plan
    ) -> UUID:
        raise NotImplementedError

    def _raw_payload(self, record: Any) -> dict[str, Any]:
        raise NotImplementedError

    def _checked_parse(
        self, content: bytes
    ) -> tuple[list[Any], list[RowError], int, dict[str, str | None], list[str]]:
        if not content:
            raise UnsupportedStatementError(f"The uploaded {self.subject} file is empty")
        return self._parse(content)

    async def preview(
        self,
        session: AsyncSession,
        storage: ObjectStorage,
        request: IngestionRequest,
    ) -> PreviewResult:
        """Classify every row without writing assets, liabilities, or accounts."""
        parser_name = self._parser_name(request)
        records, parse_errors, total, detected, warnings = self._checked_parse(
            request.content
        )

        issues = [
            ValidationIssue(
                rule_code=error.error_code,
                message=error.error_message,
                severity="error",
                row_number=error.row_number,
            )
            for error in parse_errors
        ]
        rows: list[dict[str, Any]] = []
        counts: dict[RecordAction, int] = {"create": 0, "update": 0, "no_change": 0}
        error_count = len(parse_errors)
        confirmation_required = 0

        for record in records:
            plan = await self._plan(session, request.user_id, record)
            issues.extend(plan.issues)
            if plan.action is None:
                error_count += 1
                continue
            counts[plan.action] += 1
            if plan.requires_confirmation:
                confirmation_required += 1
            rows.append(
                {
                    "row_number": record.row_number,
                    "action": plan.action,
                    "label": plan.label,
                    "fields": plan.fields,
                    "current": plan.current,
                    "requires_confirmation": plan.requires_confirmation,
                }
            )

        preview_warnings = list(warnings)
        if confirmation_required:
            preview_warnings.append(
                f"{confirmation_required} row(s) change an existing account's opening "
                "balance and only apply when the import is confirmed with "
                "confirm_opening_balance."
            )

        ready_rows = sum(counts.values())
        return PreviewResult(
            dataset_type=self.dataset_type,
            total_rows=total,
            ready_rows=ready_rows,
            duplicate_rows=counts["no_change"],
            error_rows=error_count,
            warnings=preview_warnings,
            issues=issues,
            rows=rows,
            metadata={
                "parser_name": parser_name,
                "detected_columns": detected,
                "actions": dict(counts),
                "confirmation_required_rows": confirmation_required,
            },
            details={
                "file_name": request.file_name,
                "file_sha256": import_service.sha256_hex(request.content),
                "file_size_bytes": len(request.content),
                "parser_name": parser_name,
                "source_code": request.source_code,
                "dataset_type": self.dataset_type,
                "total_rows": total,
                "ready_rows": ready_rows,
                "create_rows": counts["create"],
                "update_rows": counts["update"],
                "no_change_rows": counts["no_change"],
                "error_rows": error_count,
                "confirmation_required_rows": confirmation_required,
                "rows": rows,
                "errors": [
                    {
                        "row_number": issue.row_number or 0,
                        "error_code": issue.rule_code,
                        "error_message": issue.message,
                        "raw_row": {},
                    }
                    for issue in issues
                    if issue.severity == "error"
                ],
                "warnings": preview_warnings,
                "detected_columns": detected,
            },
        )

    async def process(
        self,
        session: AsyncSession,
        storage: ObjectStorage,
        request: IngestionRequest,
    ) -> ProcessResult:
        """Archive the file and merge every valid row into canonical tables."""
        parser_name = self._parser_name(request)
        records, parse_errors, total, detected, warnings = self._checked_parse(
            request.content
        )
        confirm_opening_balance = bool(request.metadata.get("confirm_opening_balance", False))
        source_id = request.source_id

        batch_id = uuid4()
        safe_name = import_service.sanitize_filename(request.file_name)
        raw_key = f"raw/{request.user_id}/{batch_id}/{safe_name}"
        digest = import_service.sha256_hex(request.content)

        batch = ImportBatch(
            id=batch_id,
            user_id=request.user_id,
            account_id=None,
            source_id=source_id,
            dataset_type=self.dataset_type,
            source_kind=request.source_kind,
            idempotency_key=request.idempotency_key,
            schema_version=request.schema_version,
            is_demo=request.is_demo,
            parser_name=parser_name,
            file_name=safe_name,
            file_sha256=digest,
            raw_object_key=raw_key,
            file_size_bytes=len(request.content),
            status="processing",
        )
        session.add(batch)
        await session.flush()
        storage.put_object(
            raw_key, request.content, import_service.content_type_for(safe_name)
        )

        created = 0
        updated = 0
        unchanged = 0
        error_count = 0
        row_error_codes: dict[str, int] = {}
        stage_rows: list[dict[str, Any]] = []

        def note_error(code: str) -> None:
            nonlocal error_count
            error_count += 1
            row_error_codes[code] = row_error_codes.get(code, 0) + 1

        def record_error(
            row_number: int, code: str, message: str, raw_payload: dict[str, Any]
        ) -> None:
            stage_rows.append(
                {
                    "row_number": row_number,
                    "raw_payload": raw_payload,
                    "status": "invalid",
                    "errors": [{"rule_code": code, "message": message}],
                }
            )
            note_error(code)
            session.add(
                ImportRowError(
                    user_id=request.user_id,
                    import_batch_id=batch_id,
                    dataset_type=self.dataset_type,
                    severity="error",
                    rule_code=code,
                    row_number=row_number,
                    error_code=code,
                    error_message=message,
                    raw_row=raw_payload,
                )
            )

        for error in parse_errors:
            raw_payload = dict(error.raw_row)
            stage_rows.append(
                {
                    "row_number": error.row_number,
                    "raw_payload": raw_payload,
                    "status": "invalid",
                    "errors": [
                        {"rule_code": error.error_code, "message": error.error_message}
                    ],
                }
            )
            note_error(str(error.error_code))
            session.add(
                ImportRowError(
                    user_id=request.user_id,
                    import_batch_id=batch_id,
                    dataset_type=self.dataset_type,
                    severity="error",
                    rule_code=error.error_code,
                    row_number=error.row_number,
                    error_code=error.error_code,
                    error_message=error.error_message,
                    raw_row=raw_payload,
                )
            )

        for record in records:
            raw_payload = self._raw_payload(record)
            plan = await self._plan(session, request.user_id, record)

            if plan.action is None:
                issue = plan.issues[0]
                record_error(record.row_number, issue.rule_code, issue.message, raw_payload)
                continue

            if plan.requires_confirmation and not confirm_opening_balance:
                record_error(
                    record.row_number,
                    CONFIRMATION_REQUIRED_CODE,
                    (
                        "This row changes an existing account's opening balance. "
                        "Re-run the import with confirm enabled to apply it — "
                        "derived balances for that account will shift."
                    ),
                    raw_payload,
                )
                continue

            if plan.action == "no_change":
                target_id = plan.target_id
                unchanged += 1
            else:
                target_id = await self._apply(session, request.user_id, record, plan)
                if plan.action == "create":
                    created += 1
                else:
                    updated += 1

            stage_rows.append(
                {
                    "row_number": record.row_number,
                    "raw_payload": raw_payload,
                    "normalized_payload": {
                        "action": plan.action,
                        "label": plan.label,
                        "fields": plan.fields,
                    },
                    "fingerprint": _fingerprint(
                        request.user_id, self.dataset_type, plan.identity
                    ),
                    "status": "committed" if plan.action in {"create", "update"} else "skipped",
                    "target_table": self.target_table,
                    "target_id": target_id,
                }
            )

        await staging_service.add_rows(
            session,
            user_id=request.user_id,
            batch_id=batch.id,
            dataset_type=self.dataset_type,
            rows=stage_rows,
        )

        source_metadata: dict[str, Any] = {
            "parser_name": parser_name,
            "dataset_type": self.dataset_type,
            "source_kind": request.source_kind,
            "source_id": None if source_id is None else str(source_id),
            "idempotency_key": request.idempotency_key,
            "is_demo": request.is_demo,
            "schema_version": request.schema_version,
            "mode": "merge",
            "detected_columns": detected,
            "actions": {"create": created, "update": updated, "no_change": unchanged},
            "confirm_opening_balance": confirm_opening_balance,
            "warnings": warnings,
        }

        batch.total_rows = total
        batch.inserted_rows = created
        batch.duplicate_rows = unchanged
        batch.error_rows = error_count
        batch.finalized_rows = created + updated
        batch.skipped_rows = unchanged + error_count
        batch.error_summary = (
            {"by_code": row_error_codes, "warnings": warnings}
            if error_count or warnings
            else None
        )
        batch.source_metadata = source_metadata
        if error_count and (created or updated or unchanged):
            batch.status = "partial_failed"
        elif error_count:
            batch.status = "failed"
        else:
            batch.status = "completed"
        batch.completed_at = datetime.now(UTC)
        await session.flush()

        issues = [
            ValidationIssue(
                rule_code=code,
                message=f"{count} row(s) failed with {code}",
                severity="error",
            )
            for code, count in row_error_codes.items()
        ]
        return ProcessResult(
            batch=batch,
            finalized_rows=created + updated,
            skipped_rows=unchanged + error_count,
            issues=issues,
        )


class AssetsHandler(_RecordHandler):
    """Merge non-market asset valuations (equities/mutual funds are excluded)."""

    dataset_type: DatasetType = "assets"
    default_parser = "assets_csv"
    supported_parsers = frozenset({"assets_csv"})
    subject = "assets"
    target_table = "assets"

    def _parse(
        self, content: bytes
    ) -> tuple[list[Any], list[RowError], int, dict[str, str | None], list[str]]:
        parsed = parse_assets_csv(content)
        return (
            list(parsed.records),
            list(parsed.errors),
            parsed.total_rows,
            parsed.detected_columns,
            list(parsed.warnings),
        )

    def _raw_payload(self, record: AssetRecord) -> dict[str, Any]:
        return {
            "name": record.name,
            "asset_class": record.asset_class,
            "current_value": format(record.current_value, "f"),
            "valuation_date": record.valuation_date.isoformat(),
            "currency": record.currency,
            "notes": record.notes,
        }

    async def _plan(self, session: AsyncSession, user_id: UUID, record: AssetRecord) -> _Plan:
        issues: list[ValidationIssue] = []

        def reject(code: str, message: str) -> None:
            issues.append(
                ValidationIssue(
                    rule_code=code,
                    message=message,
                    severity="error",
                    row_number=record.row_number,
                )
            )

        if len(record.name) > 160:
            reject("NAME_TOO_LONG", "Asset name must be 160 characters or fewer")
        if record.notes is not None and len(record.notes) > 2000:
            reject("NOTES_TOO_LONG", "Notes must be 2000 characters or fewer")

        asset_class = _normalize_token(record.asset_class)
        if not asset_class:
            reject(
                "MISSING_ASSET_CLASS",
                f"Asset class is empty; use one of {', '.join(sorted(ASSET_CLASSES))}",
            )
        elif asset_class in MARKET_ASSET_CLASSES:
            reject(
                "INVALID_ASSET_CLASS",
                "Equity, ETF, mutual-fund, and crypto positions belong in the holdings "
                "import, not in non-market assets",
            )
        elif asset_class not in ASSET_CLASSES:
            reject(
                "INVALID_ASSET_CLASS",
                f"Unknown asset class {record.asset_class!r}; allowed: "
                f"{', '.join(sorted(ASSET_CLASSES))}",
            )
        if record.currency != "INR":
            reject(
                "UNSUPPORTED_CURRENCY",
                f"FinPath stores asset values in INR only; convert {record.currency} "
                "before importing",
            )
        if issues:
            return _Plan(action=None, identity="", label=record.name, issues=issues)

        identity = f"{_norm_name(record.name)}|{asset_class}"
        incoming = {
            "current_value": format(record.current_value, "f"),
            "valuation_date": record.valuation_date.isoformat(),
            "notes": record.notes,
        }
        matches = list(
            (
                await session.execute(
                    select(Asset).where(
                        Asset.user_id == user_id,
                        func.btrim(func.lower(Asset.name)) == _norm_name(record.name),
                        Asset.asset_class == asset_class,
                    )
                )
            ).scalars()
        )
        if len(matches) > 1:
            reject(
                "AMBIGUOUS_MATCH",
                f"{len(matches)} existing assets share this name and class; rename them "
                "so the import can match exactly one row",
            )
            return _Plan(action=None, identity=identity, label=record.name, issues=issues)

        if not matches:
            return _Plan(
                action="create",
                identity=identity,
                label=record.name,
                fields=incoming,
                create_kwargs={
                    "name": record.name.strip(),
                    "asset_class": cast(AssetClass, asset_class),
                    "current_value": record.current_value,
                    "valuation_date": record.valuation_date,
                    "notes": record.notes,
                },
            )

        target = matches[0]
        current = {
            "current_value": format(target.current_value, "f"),
            "valuation_date": target.valuation_date.isoformat(),
            "notes": target.notes,
        }
        changes: dict[str, Any] = {}
        if record.current_value != target.current_value:
            changes["current_value"] = record.current_value
        if record.valuation_date != target.valuation_date:
            changes["valuation_date"] = record.valuation_date
        # An absent notes cell never clears stored notes.
        if record.notes is not None and record.notes != (target.notes or ""):
            changes["notes"] = record.notes
        return _Plan(
            action="update" if changes else "no_change",
            identity=identity,
            label=record.name,
            fields=incoming,
            current=current,
            update_changes=changes,
            target_id=target.id,
        )

    async def _apply(
        self, session: AsyncSession, user_id: UUID, record: AssetRecord, plan: _Plan
    ) -> UUID:
        if plan.action == "create":
            asset = await portfolio_service.create_asset(
                session, user_id, AssetCreate(**plan.create_kwargs)
            )
            return asset.id
        assert plan.target_id is not None
        updated = await portfolio_service.update_asset(
            session, user_id, plan.target_id, AssetUpdate(**plan.update_changes)
        )
        assert updated is not None
        return updated.id


class LiabilitiesHandler(_RecordHandler):
    """Merge term liabilities; credit cards are rejected by design."""

    dataset_type: DatasetType = "liabilities"
    default_parser = "liabilities_csv"
    supported_parsers = frozenset({"liabilities_csv"})
    subject = "liabilities"
    target_table = "liabilities"

    def _parse(
        self, content: bytes
    ) -> tuple[list[Any], list[RowError], int, dict[str, str | None], list[str]]:
        parsed = parse_liabilities_csv(content)
        return (
            list(parsed.records),
            list(parsed.errors),
            parsed.total_rows,
            parsed.detected_columns,
            list(parsed.warnings),
        )

    def _raw_payload(self, record: LiabilityRecord) -> dict[str, Any]:
        return {
            "name": record.name,
            "liability_type": record.liability_type,
            "principal_outstanding": format(record.principal_outstanding, "f"),
            "interest_rate_annual": _fmt_dec(record.interest_rate_annual),
            "emi_amount": _fmt_dec(record.emi_amount),
            "as_of_date": record.as_of_date.isoformat(),
            "currency": record.currency,
        }

    async def _plan(
        self, session: AsyncSession, user_id: UUID, record: LiabilityRecord
    ) -> _Plan:
        issues: list[ValidationIssue] = []

        def reject(code: str, message: str) -> None:
            issues.append(
                ValidationIssue(
                    rule_code=code,
                    message=message,
                    severity="error",
                    row_number=record.row_number,
                )
            )

        if len(record.name) > 160:
            reject("NAME_TOO_LONG", "Liability name must be 160 characters or fewer")

        liability_type = _normalize_token(record.liability_type)
        if not liability_type:
            reject(
                "MISSING_LIABILITY_TYPE",
                f"Liability type is empty; use one of {', '.join(sorted(LIABILITY_TYPES))}",
            )
        elif liability_type in CREDIT_CARD_TYPE_TOKENS:
            reject(
                "CREDIT_CARD_NOT_A_LIABILITY",
                "Credit cards are accounts in FinPath: create a credit_card account and "
                "import its balance instead of recording it as a liability",
            )
        elif liability_type not in LIABILITY_TYPES:
            reject(
                "INVALID_LIABILITY_TYPE",
                f"Unknown liability type {record.liability_type!r}; allowed: "
                f"{', '.join(sorted(LIABILITY_TYPES))}",
            )
        if record.currency != "INR":
            reject(
                "UNSUPPORTED_CURRENCY",
                f"FinPath stores liabilities in INR only; convert {record.currency} "
                "before importing",
            )
        if issues:
            return _Plan(action=None, identity="", label=record.name, issues=issues)

        identity = f"{_norm_name(record.name)}|{liability_type}"
        incoming = {
            "principal_outstanding": format(record.principal_outstanding, "f"),
            "interest_rate_annual": _fmt_dec(record.interest_rate_annual),
            "emi_amount": _fmt_dec(record.emi_amount),
            "as_of_date": record.as_of_date.isoformat(),
        }
        matches = list(
            (
                await session.execute(
                    select(Liability).where(
                        Liability.user_id == user_id,
                        func.btrim(func.lower(Liability.name)) == _norm_name(record.name),
                        Liability.liability_type == liability_type,
                    )
                )
            ).scalars()
        )
        if len(matches) > 1:
            reject(
                "AMBIGUOUS_MATCH",
                f"{len(matches)} existing liabilities share this name and type; rename "
                "them so the import can match exactly one row",
            )
            return _Plan(action=None, identity=identity, label=record.name, issues=issues)

        if not matches:
            return _Plan(
                action="create",
                identity=identity,
                label=record.name,
                fields=incoming,
                create_kwargs={
                    "name": record.name.strip(),
                    "liability_type": cast(LiabilityType, liability_type),
                    "principal_outstanding": record.principal_outstanding,
                    "interest_rate_annual": record.interest_rate_annual,
                    "emi_amount": record.emi_amount,
                    "as_of_date": record.as_of_date,
                },
            )

        target = matches[0]
        current = {
            "principal_outstanding": format(target.principal_outstanding, "f"),
            "interest_rate_annual": _fmt_dec(target.interest_rate_annual),
            "emi_amount": _fmt_dec(target.emi_amount),
            "as_of_date": target.as_of_date.isoformat(),
        }
        changes: dict[str, Any] = {}
        if record.principal_outstanding != target.principal_outstanding:
            changes["principal_outstanding"] = record.principal_outstanding
        # Absent rate/EMI cells never clear stored values.
        if (
            record.interest_rate_annual is not None
            and record.interest_rate_annual != target.interest_rate_annual
        ):
            changes["interest_rate_annual"] = record.interest_rate_annual
        if record.emi_amount is not None and record.emi_amount != target.emi_amount:
            changes["emi_amount"] = record.emi_amount
        if record.as_of_date != target.as_of_date:
            changes["as_of_date"] = record.as_of_date
        return _Plan(
            action="update" if changes else "no_change",
            identity=identity,
            label=record.name,
            fields=incoming,
            current=current,
            update_changes=changes,
            target_id=target.id,
        )

    async def _apply(
        self, session: AsyncSession, user_id: UUID, record: LiabilityRecord, plan: _Plan
    ) -> UUID:
        if plan.action == "create":
            liability = await portfolio_service.create_liability(
                session, user_id, LiabilityCreate(**plan.create_kwargs)
            )
            return liability.id
        assert plan.target_id is not None
        updated = await portfolio_service.update_liability(
            session, user_id, plan.target_id, LiabilityUpdate(**plan.update_changes)
        )
        assert updated is not None
        return updated.id


class BalancesHandler(_RecordHandler):
    """Merge account opening balances with explicit confirmation on changes."""

    dataset_type: DatasetType = "balances"
    default_parser = "balances_csv"
    supported_parsers = frozenset({"balances_csv"})
    subject = "balances"
    target_table = "financial_accounts"

    def _parse(
        self, content: bytes
    ) -> tuple[list[Any], list[RowError], int, dict[str, str | None], list[str]]:
        parsed = parse_balances_csv(content)
        return (
            list(parsed.records),
            list(parsed.errors),
            parsed.total_rows,
            parsed.detected_columns,
            list(parsed.warnings),
        )

    def _raw_payload(self, record: BalanceRecord) -> dict[str, Any]:
        return {
            "account_name": record.account_name,
            "account_type": record.account_type,
            "institution_name": record.institution_name,
            "opening_balance": format(record.opening_balance, "f"),
            "opening_balance_date": record.opening_balance_date.isoformat(),
        }

    async def _plan(
        self, session: AsyncSession, user_id: UUID, record: BalanceRecord
    ) -> _Plan:
        issues: list[ValidationIssue] = []

        def reject(code: str, message: str) -> None:
            issues.append(
                ValidationIssue(
                    rule_code=code,
                    message=message,
                    severity="error",
                    row_number=record.row_number,
                )
            )

        if len(record.account_name) > 120:
            reject("NAME_TOO_LONG", "Account name must be 120 characters or fewer")
        if record.institution_name and len(record.institution_name) > 160:
            reject("FIELD_TOO_LONG", "Institution name must be 160 characters or fewer")
        if issues:
            return _Plan(
                action=None, identity="", label=record.account_name, issues=issues
            )

        incoming = {
            "opening_balance": format(record.opening_balance, "f"),
            "opening_balance_date": record.opening_balance_date.isoformat(),
            "account_type": record.account_type or None,
            "institution_name": record.institution_name,
        }

        by_name = list(
            (
                await session.execute(
                    select(FinancialAccount).where(
                        FinancialAccount.user_id == user_id,
                        FinancialAccount.is_active.is_(True),
                        func.btrim(func.lower(FinancialAccount.name))
                        == _norm_name(record.account_name),
                    )
                )
            ).scalars()
        )
        if record.institution_name:
            wanted = _norm_name(record.institution_name)
            exact = [
                account
                for account in by_name
                if _norm_name(account.institution_name or "") == wanted
            ]
            # A different institution means a different account, not an update.
            candidates = exact
        else:
            candidates = by_name

        if len(candidates) > 1:
            reject(
                "AMBIGUOUS_MATCH",
                f"{len(candidates)} active accounts share this name; add an institution "
                "column or rename them so the import can match exactly one row",
            )
            return _Plan(
                action=None,
                identity=_norm_name(record.account_name),
                label=record.account_name,
                issues=issues,
            )

        if not candidates:
            account_type = _normalize_token(record.account_type)
            if not record.account_type:
                reject(
                    "MISSING_ACCOUNT_TYPE",
                    f"Account type is required to create {record.account_name!r}; "
                    f"allowed: {', '.join(sorted(ACCOUNT_TYPES))}",
                )
            elif account_type not in ACCOUNT_TYPES:
                reject(
                    "INVALID_ACCOUNT_TYPE",
                    f"Unknown account type {record.account_type!r}; allowed: "
                    f"{', '.join(sorted(ACCOUNT_TYPES))}",
                )
            if issues:
                return _Plan(
                    action=None,
                    identity=_norm_name(record.account_name),
                    label=record.account_name,
                    issues=issues,
                )
            return _Plan(
                action="create",
                identity=_norm_name(record.account_name),
                label=record.account_name,
                fields=incoming,
                create_kwargs={
                    "name": record.account_name.strip(),
                    "account_type": cast(AccountType, account_type),
                    "institution_name": record.institution_name,
                    "opening_balance": record.opening_balance,
                    "opening_balance_date": record.opening_balance_date,
                },
            )

        target = candidates[0]
        current = {
            "opening_balance": format(target.opening_balance, "f"),
            "opening_balance_date": target.opening_balance_date.isoformat(),
            "account_type": target.account_type,
            "institution_name": target.institution_name,
        }
        changes: dict[str, Any] = {}
        if record.opening_balance != target.opening_balance:
            changes["opening_balance"] = record.opening_balance
        if record.opening_balance_date != target.opening_balance_date:
            changes["opening_balance_date"] = record.opening_balance_date
        return _Plan(
            action="update" if changes else "no_change",
            identity=_norm_name(record.account_name),
            label=record.account_name,
            fields=incoming,
            current=current,
            requires_confirmation=bool(changes),
            update_changes=changes,
            target_id=target.id,
        )

    async def _apply(
        self, session: AsyncSession, user_id: UUID, record: BalanceRecord, plan: _Plan
    ) -> UUID:
        if plan.action == "create":
            account = await account_service.create_account(
                session, user_id, AccountCreate(**plan.create_kwargs)
            )
            return account.id
        assert plan.target_id is not None
        updated = await account_service.update_account(
            session,
            user_id,
            plan.target_id,
            AccountUpdate(**plan.update_changes, confirm_opening_balance=True),
        )
        assert updated is not None
        return updated.id
