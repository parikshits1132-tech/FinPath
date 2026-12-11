"""Dashboard aggregation schemas (spec §10/§11).

The dashboard endpoints compose existing domain services (accounts, cash flow,
net worth, investments, budgets, goals) — they never re-implement financial
math. Money fields follow the project-wide ``Money`` convention.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.common import Money
from app.schemas.goals import GoalRead
from app.schemas.transactions import BudgetRead


class AccountOverview(BaseModel):
    """Account totals split by type, with credit cards shown as outstanding."""

    bank_balances: Money
    cash_and_wallet: Money
    cash_and_bank_total: Money
    credit_card_outstanding: Money
    account_count: int


class DashboardOverviewRead(BaseModel):
    """One-shot dashboard summary for the requested month."""

    month: date
    income: Money
    expenses: Money
    net_cash_flow: Money
    savings_rate: float
    total_assets: Money | None
    total_liabilities: Money | None
    net_worth: Money | None
    invested_value: Money | None
    unrealised_gain: Money | None
    accounts: AccountOverview


class DashboardBudgetsRead(BaseModel):
    """Budget totals for a month plus the per-category rows."""

    month: date
    total_limit: Money
    total_spent: Money
    total_remaining: Money
    utilisation_percent: float
    over_budget_count: int
    budgets: list[BudgetRead]


class DashboardGoalsRead(BaseModel):
    """Goal totals plus the per-goal rows."""

    active_goals: int
    total_target: Money
    total_current: Money
    total_monthly_contribution: Money
    overall_progress_percent: float
    goals: list[GoalRead]


class CurrencyExposureBucketRead(BaseModel):
    """One currency's holdings: original value, FX rate, INR equivalent."""

    currency: str
    original_value: Money | None = None
    exchange_rate: Decimal | None = None
    rate_provider: str | None = None
    rate_timestamp: datetime | None = None
    reporting_value_inr: Money | None = None
    percent_of_financial_assets: float | None = None
    holdings_count: int
    unpriced_count: int = 0
    fx_unavailable_count: int = 0


class CurrencyExposureRead(BaseModel):
    """Currency exposure of priced holdings vs total financial assets."""

    reporting_currency: str = "INR"
    as_of: datetime
    total_financial_assets_inr: Money | None = None
    exposures: list[CurrencyExposureBucketRead]
