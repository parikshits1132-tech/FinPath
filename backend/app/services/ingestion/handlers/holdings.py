"""Holdings dataset handler for broker and mutual-fund position imports.

Holdings exports are point-in-time snapshots rather than ledgers, so this
handler never touches balances, budgets, income, or expenses. It reuses the
parsers in ``finpath_core`` and the instrument/holding writers in
``app.services.investments``; only the merge decision and batch bookkeeping
live here.

Merge semantics: every parsed row becomes ``create``, ``update``, or
``no_change``. Rows are never deleted, so re-importing the same file is a
no-op. Cost basis is only ever taken from the statement's average-cost column
and is never derived from market value; a missing cost basis is reported as an
error rather than stored as zero.
"""

from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from finpath_core.ingestion import (
    HoldingParseResult,
    HoldingRecord,
    UnsupportedStatementError,
    parse_broker_csv,
    parse_mutual_fund_csv,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ImportBatch,
    ImportRowError,
    InvestmentHolding,
    InvestmentInstrument,
)
from app.schemas.investments import InstrumentCreate
from app.services import imports as import_service
from app.services import investments as investment_service
from app.services.ingestion import staging as staging_service
from app.services.ingestion.base import (
    DatasetType,
    IngestionRequest,
    PreviewResult,
    ProcessResult,
    ValidationIssue,
)
from app.services.storage import ObjectStorage

#: Registered holdings parsers and the position kind each one produces.
HOLDINGS_PARSERS: dict[str, Literal["broker", "mutual_fund"]] = {
    "broker_holdings": "broker",
    "mutual_fund_holdings": "mutual_fund",
}

DEFAULT_HOLDINGS_PARSER = "broker_holdings"

HoldingAction = Literal["create", "update", "no_change"]


class UnknownHoldingsParserError(ValueError):
    """Raised when an import names a parser that cannot read positions."""


def _kind_for(parser_name: str) -> Literal["broker", "mutual_fund"]:
    try:
        return HOLDINGS_PARSERS[parser_name]
    except KeyError as exc:
        raise UnknownHoldingsParserError(parser_name) from exc


def _parse(content: bytes, kind: Literal["broker", "mutual_fund"]) -> HoldingParseResult:
    return parse_broker_csv(content) if kind == "broker" else parse_mutual_fund_csv(content)


def _asset_type(record: HoldingRecord, kind: Literal["broker", "mutual_fund"]) -> str:
    """Infer the instrument class from the statement kind and its identifiers."""
    if kind == "mutual_fund" or record.folio or record.scheme_code:
        return "mutual_fund"
    return "equity"


def _provider_for(asset_type: str, currency: str = "INR") -> str:
    """Return a provider that can price this asset class/currency.

    US-listed equities/ETFs use Finnhub (verified free-tier quotes); Indian
    equities use Alpha Vantage's BSE symbols; mutual funds use AMFI scheme
    codes. Imported rows start ``unverified`` until a quote is stored.
    """
    if asset_type == "mutual_fund":
        return "amfi"
    if currency.upper() == "USD":
        return "finnhub"
    return "alpha_vantage"


def _exchange_for(provider: str) -> str | None:
    return {
        "alpha_vantage": "BSE",
        "finnhub": "US",
        "amfi": "AMFI",
        "coingecko": "Crypto",
    }.get(provider)


def _symbol_from_name(name: str) -> str | None:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "", name).upper()
    return cleaned[:32] or None


def _symbol_for(record: HoldingRecord, asset_type: str) -> str | None:
    """Resolve the instrument symbol, falling back to scheme code or ISIN."""
    if record.symbol and record.symbol.strip():
        return record.symbol.strip().upper()[:32]
    if asset_type == "mutual_fund" and record.scheme_code and record.scheme_code.strip():
        return record.scheme_code.strip().upper()[:32]
    if record.isin and record.isin.strip():
        return record.isin.strip().upper()[:32]
    return _symbol_from_name(record.name)


def _is_zero(value: Decimal | None) -> bool:
    return value is not None and value == 0


def classify(
    record: HoldingRecord,
    holding: InvestmentHolding | None,
) -> tuple[HoldingAction | None, list[ValidationIssue]]:
    """Decide what one parsed row does, or report why it cannot be applied.

    Returns ``(action, issues)``. ``action`` is ``None`` when the row must not
    be written at all; the issues then explain the rejection.
    """
    issues: list[ValidationIssue] = []

    if record.quantity == 0:
        issues.append(
            ValidationIssue(
                rule_code="ZERO_QUANTITY",
                message=(
                    "Quantity is zero, so FinPath will not store an empty position. "
                    "Close the holding manually if it was sold out."
                ),
                severity="error",
                row_number=record.row_number,
                field="quantity",
            )
        )
        return None, issues

    if holding is None:
        if record.average_cost is None:
            issues.append(
                ValidationIssue(
                    rule_code="MISSING_COST_BASIS",
                    message=(
                        "Average cost is missing. FinPath will not record a zero cost "
                        "basis, so add the cost column or enter this holding manually."
                    ),
                    severity="error",
                    row_number=record.row_number,
                    field="average_cost",
                )
            )
            return None, issues
        return "create", issues

    changed = holding.quantity != record.quantity
    if record.average_cost is not None and holding.average_cost_per_unit != record.average_cost:
        changed = True
    return ("update" if changed else "no_change"), issues


async def _find_instrument(
    session: AsyncSession,
    record: HoldingRecord,
    asset_type: str,
    provider: str,
) -> InvestmentInstrument | None:
    """Locate an existing instrument without creating one (preview is read-only)."""
    if record.isin and record.isin.strip():
        stmt = (
            select(InvestmentInstrument)
            .where(
                InvestmentInstrument.isin == record.isin.strip(),
                InvestmentInstrument.asset_type == asset_type,
            )
            .limit(1)
        )
        found = (await session.execute(stmt)).scalar_one_or_none()
        if found is not None:
            return found

    symbol = _symbol_for(record, asset_type)
    if symbol is None:
        return None
    stmt = (
        select(InvestmentInstrument)
        .where(
            InvestmentInstrument.symbol == symbol,
            InvestmentInstrument.asset_type == asset_type,
            InvestmentInstrument.provider == provider,
        )
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def _create_instrument(
    session: AsyncSession,
    record: HoldingRecord,
    asset_type: str,
    provider: str,
) -> InvestmentInstrument:
    """Create or reuse the instrument, enforcing the schema's provider rules."""
    symbol = _symbol_for(record, asset_type)
    if symbol is None:
        raise ValueError("no symbol could be derived for this instrument")
    return await investment_service.get_or_create_instrument(
        session,
        InstrumentCreate(
            symbol=symbol,
            name=record.name.strip(),
            asset_type=asset_type,  # type: ignore[arg-type]
            provider=provider,
            provider_asset_id=record.scheme_code or None,
            quote_currency=record.currency or "INR",
            isin=record.isin or None,
            exchange=_exchange_for(provider),
            provider_status="unverified",
        ),
    )


async def _existing_holding(
    session: AsyncSession, user_id: UUID, instrument_id: UUID
) -> InvestmentHolding | None:
    return (
        await session.execute(
            select(InvestmentHolding).where(
                InvestmentHolding.user_id == user_id,
                InvestmentHolding.instrument_id == instrument_id,
            )
        )
    ).scalar_one_or_none()


def _raw_payload(record: HoldingRecord) -> dict[str, Any]:
    return {
        "symbol": record.symbol,
        "isin": record.isin,
        "name": record.name,
        "quantity": format(record.quantity, "f"),
        "average_cost": None if record.average_cost is None else format(record.average_cost, "f"),
        "market_value": None if record.market_value is None else format(record.market_value, "f"),
        "as_of_date": None if record.as_of_date is None else record.as_of_date.isoformat(),
        "currency": record.currency,
        "folio": record.folio,
        "scheme_code": record.scheme_code,
    }


def _normalized_payload(
    record: HoldingRecord,
    *,
    action: HoldingAction,
    symbol: str,
    asset_type: str,
) -> dict[str, Any]:
    payload = _raw_payload(record)
    payload.update(
        {
            "action": action,
            "symbol": symbol,
            "asset_type": asset_type,
            # Deliberately excludes market_value: cost basis never comes from it.
            "average_cost_per_unit": (
                None if record.average_cost is None else format(record.average_cost, "f")
            ),
        }
    )
    return payload


class HoldingsHandler:
    """Merge broker and mutual-fund position exports into investment holdings."""

    dataset_type: DatasetType = "holdings"

    async def preview(
        self,
        session: AsyncSession,
        storage: ObjectStorage,
        request: IngestionRequest,
    ) -> PreviewResult:
        """Classify every row without creating instruments or holdings."""
        parser_name = request.parser_name or DEFAULT_HOLDINGS_PARSER
        kind = _kind_for(parser_name)
        if not request.content:
            raise UnsupportedStatementError("The uploaded holdings file is empty")

        parsed = _parse(request.content, kind)
        rows: list[dict[str, Any]] = []
        issues: list[ValidationIssue] = []
        counts = {"create": 0, "update": 0, "no_change": 0}
        error_count = 0

        for error in parsed.errors:
            error_count += 1
            issues.append(
                ValidationIssue(
                    rule_code=str(error.error_code),
                    message=str(error.error_message),
                    severity="error",
                    row_number=int(error.row_number),
                )
            )

        for record in parsed.holdings:
            asset_type = _asset_type(record, kind)
            provider = _provider_for(asset_type, record.currency or "INR")
            instrument = await _find_instrument(session, record, asset_type, provider)
            holding = None
            if instrument is not None:
                holding = await _existing_holding(session, request.user_id, instrument.id)

            action, row_issues = classify(record, holding)
            issues.extend(row_issues)
            if action is None:
                error_count += 1
                continue
            counts[action] += 1
            symbol = (
                instrument.symbol
                if instrument is not None
                else _symbol_for(record, asset_type) or ""
            )
            rows.append(
                {
                    "row_number": record.row_number,
                    "action": action,
                    "symbol": symbol,
                    "name": record.name,
                    "asset_type": asset_type,
                    "provider": provider,
                    "quantity": format(record.quantity, "f"),
                    "current_quantity": (
                        None if holding is None else format(holding.quantity, "f")
                    ),
                    "average_cost_per_unit": (
                        None
                        if record.average_cost is None
                        else format(record.average_cost, "f")
                    ),
                    "current_average_cost_per_unit": (
                        None
                        if holding is None
                        else format(holding.average_cost_per_unit, "f")
                    ),
                    "market_value": (
                        None if record.market_value is None else format(record.market_value, "f")
                    ),
                    "as_of_date": record.as_of_date,
                    "isin": record.isin,
                    "folio": record.folio,
                }
            )

        warnings = list(parsed.warnings)
        if not parsed.holdings and not parsed.errors:
            warnings.append("The holdings file contains no data rows.")

        return PreviewResult(
            dataset_type=self.dataset_type,
            total_rows=parsed.total_rows,
            ready_rows=sum(counts.values()),
            duplicate_rows=counts["no_change"],
            error_rows=error_count,
            warnings=warnings,
            issues=issues,
            rows=rows,
            metadata={
                "parser_name": parser_name,
                "kind": kind,
                "detected_columns": parsed.detected_columns,
                "actions": counts,
            },
            details={
                "parser_name": parser_name,
                "source_code": request.source_code,
                "total_rows": parsed.total_rows,
                "ready_rows": sum(counts.values()),
                "create_rows": counts["create"],
                "update_rows": counts["update"],
                "no_change_rows": counts["no_change"],
                "error_rows": error_count,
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
                "warnings": warnings,
                "detected_columns": parsed.detected_columns,
                "file_name": request.file_name,
                "file_sha256": import_service.sha256_hex(request.content),
                "file_size_bytes": len(request.content),
            },
        )

    async def process(
        self,
        session: AsyncSession,
        storage: ObjectStorage,
        request: IngestionRequest,
    ) -> ProcessResult:
        """Archive the file and merge every valid row into holdings."""
        parser_name = request.parser_name or DEFAULT_HOLDINGS_PARSER
        kind = _kind_for(parser_name)
        if not request.content:
            raise UnsupportedStatementError("The uploaded holdings file is empty")

        parsed = _parse(request.content, kind)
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
        error_count = len(parsed.errors)
        stage_rows: list[dict[str, Any]] = []
        row_error_codes: dict[str, int] = {}

        def note_error(code: str) -> None:
            nonlocal error_count
            error_count += 1
            row_error_codes[code] = row_error_codes.get(code, 0) + 1

        for error in parsed.errors:
            row_error_codes[str(error.error_code)] = (
                row_error_codes.get(str(error.error_code), 0) + 1
            )
            stage_rows.append(
                {
                    "row_number": error.row_number,
                    "raw_payload": dict(error.raw_row),
                    "status": "invalid",
                    "errors": [
                        {"rule_code": error.error_code, "message": error.error_message}
                    ],
                }
            )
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
                    raw_row=dict(error.raw_row),
                )
            )

        for record in parsed.holdings:
            asset_type = _asset_type(record, kind)
            provider = _provider_for(asset_type, record.currency or "INR")
            instrument = await _find_instrument(session, record, asset_type, provider)
            holding = None
            if instrument is not None:
                holding = await _existing_holding(session, request.user_id, instrument.id)

            action, row_issues = classify(record, holding)
            raw_payload = _raw_payload(record)

            if action is None:
                issue = row_issues[0]
                stage_rows.append(
                    {
                        "row_number": record.row_number,
                        "raw_payload": raw_payload,
                        "status": "invalid",
                        "errors": [issue.to_dict()],
                    }
                )
                note_error(issue.rule_code)
                session.add(
                    ImportRowError(
                        user_id=request.user_id,
                        import_batch_id=batch_id,
                        dataset_type=self.dataset_type,
                        severity=issue.severity,
                        rule_code=issue.rule_code,
                        row_number=record.row_number,
                        error_code=issue.rule_code,
                        error_message=issue.message,
                        raw_row=raw_payload,
                    )
                )
                continue

            symbol = _symbol_for(record, asset_type)
            if instrument is None:
                # A row that cannot resolve to a symbol cannot be classified as
                # create either, so surface it instead of inventing an identity.
                if symbol is None:
                    message = "No symbol, scheme code, ISIN, or usable name for this row"
                    stage_rows.append(
                        {
                            "row_number": record.row_number,
                            "raw_payload": raw_payload,
                            "status": "invalid",
                            "errors": [{"rule_code": "MISSING_SYMBOL", "message": message}],
                        }
                    )
                    note_error("MISSING_SYMBOL")
                    session.add(
                        ImportRowError(
                            user_id=request.user_id,
                            import_batch_id=batch_id,
                            dataset_type=self.dataset_type,
                            severity="error",
                            rule_code="MISSING_SYMBOL",
                            row_number=record.row_number,
                            error_code="MISSING_SYMBOL",
                            error_message=message,
                            raw_row=raw_payload,
                        )
                    )
                    continue
                instrument = await _create_instrument(session, record, asset_type, provider)

            if action == "create":
                assert record.average_cost is not None
                holding = InvestmentHolding(
                    user_id=request.user_id,
                    instrument_id=instrument.id,
                    quantity=record.quantity,
                    average_cost_per_unit=record.average_cost,
                    cost_currency=record.currency or instrument.quote_currency,
                    purchased_at=record.as_of_date,
                )
                session.add(holding)
                await session.flush()
                await session.refresh(holding)
                created += 1
            elif action == "update":
                assert holding is not None
                holding.quantity = record.quantity
                if record.average_cost is not None:
                    # Cost basis only moves when the statement states a new
                    # average cost; market value is never used as a cost.
                    holding.average_cost_per_unit = record.average_cost
                await session.flush()
                updated += 1
            else:
                unchanged += 1

            stage_rows.append(
                {
                    "row_number": record.row_number,
                    "raw_payload": raw_payload,
                    "normalized_payload": _normalized_payload(
                        record,
                        action=action,
                        symbol=instrument.symbol,
                        asset_type=asset_type,
                    ),
                    "fingerprint": _fingerprint(request.user_id, instrument.id),
                    "status": (
                        "committed" if action in {"create", "update"} else "skipped"
                    ),
                    "target_table": "investment_holdings",
                    "target_id": holding.id if holding is not None else None,
                }
            )

        await staging_service.add_rows(
            session,
            user_id=request.user_id,
            batch_id=batch.id,
            dataset_type=self.dataset_type,
            rows=stage_rows,
        )

        warnings = list(parsed.warnings)
        source_metadata: dict[str, Any] = {
            "parser_name": parser_name,
            "kind": kind,
            "dataset_type": self.dataset_type,
            "source_kind": request.source_kind,
            "source_id": None if source_id is None else str(source_id),
            "idempotency_key": request.idempotency_key,
            "is_demo": request.is_demo,
            "schema_version": request.schema_version,
            "mode": "merge",
            "detected_columns": parsed.detected_columns,
            "actions": {"create": created, "update": updated, "no_change": unchanged},
            "warnings": warnings,
        }

        batch.total_rows = parsed.total_rows
        batch.inserted_rows = created
        batch.duplicate_rows = unchanged
        batch.error_rows = error_count
        batch.finalized_rows = created + updated
        batch.skipped_rows = unchanged + error_count
        batch.error_summary = (
            {"by_code": row_error_codes, "warnings": warnings} if error_count or warnings else None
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


def _fingerprint(user_id: UUID, instrument_id: UUID) -> str:
    """Stable staging fingerprint for one user's position in one instrument."""
    return hashlib.sha256(f"{user_id}:{instrument_id}".encode()).hexdigest()
