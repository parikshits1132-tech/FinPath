"""Schemas for monthly net worth snapshots and 12-month trend summaries."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Money


class NetWorthSnapshotRead(BaseModel):
    """One monthly net worth snapshot with its component breakdown."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    snapshot_month: date
    currency: str
    accounts_cash_total: Money
    accounts_debt_total: Money
    assets_total: Money
    liabilities_total: Money
    total_assets: Money
    total_liabilities: Money
    net_worth: Money
    breakdown: dict[str, Any]
    is_estimated: bool
    is_incremental: bool
    computed_at: datetime


class NetWorthBuildRequest(BaseModel):
    """Options for building the forward snapshot and optional estimated history."""

    backfill_estimated: bool = False
    months: int = Field(default=12, ge=1, le=60)


class NetWorthTrendRead(BaseModel):
    """Net worth movement across the returned window."""

    start_month: date | None = None
    end_month: date | None = None
    start_net_worth: Money | None = None
    end_net_worth: Money | None = None
    change_amount: Money | None = None
    change_percent: float | None = None
    months: int
    is_growth: bool


class NetWorthSeries(BaseModel):
    """Snapshot series plus a derived trend summary for the dashboard."""

    snapshots: list[NetWorthSnapshotRead]
    latest: NetWorthSnapshotRead | None
    trend: NetWorthTrendRead
