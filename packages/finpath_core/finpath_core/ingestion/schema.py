"""Canonical ingestion contracts shared by every statement connector.

The canonical transaction shape is intentionally small. Connectors are responsible
only for turning a provider-specific export into these fields; deduplication,
categorisation, storage, and ledger writes stay in the backend service layer.

Column mappings let a user correct an ambiguous header without editing the file.
Mappings are expressed as ``canonical field -> source header`` pairs. Any canonical
field that is left unmapped still falls back to alias detection, so a user usually
only needs to supply the one or two columns the parser guessed wrong.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

CANONICAL_FIELDS: tuple[str, ...] = (
    "date",
    "description",
    "debit",
    "credit",
    "amount",
    "type",
    "reference",
    "balance",
)

REQUIRED_FIELDS: tuple[str, ...] = ("date", "description")

MONEY_TOLERANCE = Decimal("0.01")


class MappingError(ValueError):
    """Raised when an explicit column mapping is malformed or unresolvable."""


@dataclass(frozen=True)
class ColumnMapping:
    """Explicit ``canonical field -> source header`` overrides plus parse options."""

    date: str | None = None
    description: str | None = None
    debit: str | None = None
    credit: str | None = None
    amount: str | None = None
    type: str | None = None
    reference: str | None = None
    balance: str | None = None
    date_format: str | None = None
    invert_direction: bool = False

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> ColumnMapping:
        """Validate and build a mapping from untrusted request JSON."""
        if not raw:
            return cls()
        values: dict[str, Any] = {}
        for key, value in raw.items():
            if key not in (*CANONICAL_FIELDS, "date_format", "invert_direction"):
                raise MappingError(f"Unknown mapping field: {key!r}")
            if key in CANONICAL_FIELDS:
                if value is not None and not isinstance(value, str):
                    raise MappingError(f"Mapping field {key!r} must be a header name")
                values[key] = value.strip() if isinstance(value, str) and value.strip() else None
            elif key == "date_format":
                values[key] = value.strip() if isinstance(value, str) and value.strip() else None
            else:
                if not isinstance(value, bool):
                    raise MappingError("invert_direction must be a boolean")
                values[key] = value
        mapping = cls(**values)
        mapping.validate()
        return mapping

    def validate(self) -> None:
        """Reject mappings that contain contradictory amount instructions."""
        if self.amount is not None and (self.debit is not None or self.credit is not None):
            raise MappingError("Map either a single amount column or debit/credit columns, not both")
        if self.date_format is not None:
            # Fail fast on an invalid directive rather than marking every row invalid.
            try:
                date(2000, 1, 2).strftime(self.date_format)
            except ValueError as exc:  # pragma: no cover - defensive
                raise MappingError(f"Invalid date_format: {self.date_format!r}") from exc

    @property
    def is_empty(self) -> bool:
        """Return whether the mapping contains no header overrides or options."""
        return not any(
            getattr(self, name) is not None
            for name in (*CANONICAL_FIELDS, "date_format")
        ) and not self.invert_direction

    def overrides(self) -> dict[str, str]:
        """Return only the header overrides, dropping options and empty values."""
        return {
            name: getattr(self, name)
            for name in CANONICAL_FIELDS
            if getattr(self, name) is not None
        }

    def to_dict(self) -> dict[str, Any]:
        """Serialise the mapping for audit metadata and API responses."""
        payload: dict[str, Any] = dict(self.overrides())
        if self.date_format is not None:
            payload["date_format"] = self.date_format
        if self.invert_direction:
            payload["invert_direction"] = True
        return payload


@dataclass(frozen=True)
class StatementReconciliation:
    """Comparison between the statement's own balance and FinPath's derived ledger."""

    ledger_opening_balance: Decimal
    ledger_closing_balance: Decimal
    statement_opening_balance: Decimal | None
    statement_closing_balance: Decimal | None
    statement_net_movement: Decimal | None
    difference: Decimal | None
    is_consistent: bool | None
    balance_sign: int = 1
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-friendly representation for object metadata."""
        return {
            "ledger_opening_balance": format(self.ledger_opening_balance, "f"),
            "ledger_closing_balance": format(self.ledger_closing_balance, "f"),
            "statement_opening_balance": _optional_text(self.statement_opening_balance),
            "statement_closing_balance": _optional_text(self.statement_closing_balance),
            "statement_net_movement": _optional_text(self.statement_net_movement),
            "difference": _optional_text(self.difference),
            "is_consistent": self.is_consistent,
            "balance_sign": self.balance_sign,
            "note": self.note,
        }


def _optional_text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def reconcile_statement(
    *,
    ledger_opening_balance: Decimal,
    ledger_net_movement: Decimal,
    statement_opening_balance: Decimal | None,
    statement_closing_balance: Decimal | None,
    balance_sign: int = 1,
    tolerance: Decimal = MONEY_TOLERANCE,
    note: str | None = None,
) -> StatementReconciliation | None:
    """Compare statement balances with the derived ledger closing balance.

    ``balance_sign`` lets credit-card statements, which usually publish the amount
    due as a positive number, be compared with FinPath's signed ledger balance.
    Returns ``None`` when the statement exposes no balance column at all.
    """
    if statement_opening_balance is None and statement_closing_balance is None:
        return None
    if balance_sign not in (-1, 1):
        raise ValueError("balance_sign must be 1 or -1")

    ledger_closing = ledger_opening_balance + ledger_net_movement
    adjusted_closing = (
        None if statement_closing_balance is None else statement_closing_balance * balance_sign
    )
    movement = (
        None
        if statement_opening_balance is None or statement_closing_balance is None
        else (statement_closing_balance - statement_opening_balance) * balance_sign
    )
    difference = None if adjusted_closing is None else ledger_closing - adjusted_closing
    is_consistent = None if difference is None else abs(difference) <= tolerance
    return StatementReconciliation(
        ledger_opening_balance=ledger_opening_balance,
        ledger_closing_balance=ledger_closing,
        statement_opening_balance=statement_opening_balance,
        statement_closing_balance=statement_closing_balance,
        statement_net_movement=movement,
        difference=difference,
        is_consistent=is_consistent,
        balance_sign=balance_sign,
        note=note,
    )


@dataclass(frozen=True)
class HoldingRecord:
    """A broker or mutual-fund holding extracted from a statement export."""

    row_number: int
    symbol: str | None
    isin: str | None
    name: str
    quantity: Decimal
    average_cost: Decimal | None
    market_value: Decimal | None
    as_of_date: date | None
    currency: str = "INR"
    folio: str | None = None
    scheme_code: str | None = None


@dataclass(frozen=True)
class HoldingParseResult:
    """Outcome of parsing a holdings export."""

    total_rows: int
    holdings: list[HoldingRecord] = field(default_factory=list)
    errors: list[Any] = field(default_factory=list)
    detected_columns: dict[str, str | None] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AssetRecord:
    """One non-market asset row extracted from a CSV or Excel sheet."""

    row_number: int
    name: str
    asset_class: str
    current_value: Decimal
    valuation_date: date
    currency: str = "INR"
    notes: str | None = None


@dataclass(frozen=True)
class AssetParseResult:
    """Outcome of parsing an asset records file."""

    total_rows: int
    records: list[AssetRecord] = field(default_factory=list)
    errors: list[Any] = field(default_factory=list)
    detected_columns: dict[str, str | None] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class LiabilityRecord:
    """One term-liability row extracted from a CSV or Excel sheet."""

    row_number: int
    name: str
    liability_type: str
    principal_outstanding: Decimal
    as_of_date: date
    interest_rate_annual: Decimal | None = None
    emi_amount: Decimal | None = None
    currency: str = "INR"


@dataclass(frozen=True)
class LiabilityParseResult:
    """Outcome of parsing a liability records file."""

    total_rows: int
    records: list[LiabilityRecord] = field(default_factory=list)
    errors: list[Any] = field(default_factory=list)
    detected_columns: dict[str, str | None] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class BalanceRecord:
    """One account opening-balance row extracted from a CSV or Excel sheet."""

    row_number: int
    account_name: str
    opening_balance: Decimal
    opening_balance_date: date
    account_type: str = ""
    institution_name: str | None = None


@dataclass(frozen=True)
class BalanceParseResult:
    """Outcome of parsing an account balances file."""

    total_rows: int
    records: list[BalanceRecord] = field(default_factory=list)
    errors: list[Any] = field(default_factory=list)
    detected_columns: dict[str, str | None] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def normalise_header(value: str) -> str:
    """Normalise a header for case/spacing/punctuation-insensitive matching."""
    import re

    collapsed = re.sub(r"[^a-z0-9]+", " ", value.strip().lower())
    return re.sub(r"\s+", " ", collapsed).strip()


def resolve_mapping_headers(
    headers: Sequence[str], mapping: ColumnMapping
) -> dict[str, str]:
    """Resolve explicit mapping header names against the file's actual headers."""
    by_normalised = {normalise_header(header): header for header in headers if header.strip()}
    resolved: dict[str, str] = {}
    for canonical, requested in mapping.overrides().items():
        actual = by_normalised.get(normalise_header(requested))
        if actual is None:
            raise MappingError(
                f"Mapped {canonical} column {requested!r} is not present in the file header"
            )
        resolved[canonical] = actual
    return resolved


__all__ = [
    "CANONICAL_FIELDS",
    "MONEY_TOLERANCE",
    "AssetParseResult",
    "AssetRecord",
    "BalanceParseResult",
    "BalanceRecord",
    "ColumnMapping",
    "HoldingParseResult",
    "HoldingRecord",
    "LiabilityParseResult",
    "LiabilityRecord",
    "MappingError",
    "REQUIRED_FIELDS",
    "StatementReconciliation",
    "normalise_header",
    "reconcile_statement",
    "resolve_mapping_headers",
]
