"""Schemas for time-series and allocation analytics."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from app.schemas.common import Money


class CashFlowPoint(BaseModel):
    """One month of transfer-aware cash-flow metrics."""

    month: date
    income: Money
    expenses: Money
    net: Money
    savings_rate: float
    transfers_excluded: Money


class CashFlowSeries(BaseModel):
    """Chronologically ordered monthly cash-flow points."""

    start_month: date | None
    end_month: date | None
    points: list[CashFlowPoint]


class AllocationSlice(BaseModel):
    """One component of an asset or liability allocation."""

    label: str
    amount: Money
    percent: float


class AllocationRead(BaseModel):
    """Net-worth composition at a point in time, in INR."""

    as_of: date
    accounts_cash_total: Money
    accounts_debt_total: Money
    assets_total: Money
    liabilities_total: Money
    investments_total: Money
    total_assets: Money
    total_liabilities: Money
    net_worth: Money
    asset_allocation: list[AllocationSlice]
    liability_allocation: list[AllocationSlice]
    investments_note: str = (
        "Investment holdings are valued at stored market prices on or before the "
        "period end. Unpriced holdings are excluded rather than counted as zero."
    )
