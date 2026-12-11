"""Dashboard aggregation endpoints (spec §11).

Thin composition layer over existing domain services — every number comes from
the same calculations the individual pages already use:

- accounts: derived balances via ``accounts.list_accounts``
- cash flow: ``transactions.cash_flow`` / ``analytics.cash_flow_series``
- net worth: monthly snapshots via ``networth.list_series``
- investments: ``investments.value_portfolio``
- budgets/goals: their own list services (spend/progress derived there)

No financial math is duplicated here; this router only shapes the payload.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from finpath_core.cashflow import first_of_month
from finpath_core.networth import split_account_balances
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.schemas.analytics import CashFlowSeries
from app.schemas.dashboard import (
    AccountOverview,
    CurrencyExposureBucketRead,
    CurrencyExposureRead,
    DashboardBudgetsRead,
    DashboardGoalsRead,
    DashboardOverviewRead,
)
from app.schemas.investments import PortfolioValuation
from app.schemas.networth import NetWorthSeries
from app.services import accounts as account_service
from app.services import analytics as analytics_service
from app.services import budgets as budget_service
from app.services import goals as goal_service
from app.services import investments as investment_service
from app.services import networth as networth_service
from app.services import transactions as transaction_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _month(value: date | None) -> date:
    return first_of_month(value or date.today())


@router.get("/overview", response_model=DashboardOverviewRead)
async def dashboard_overview(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    month: Annotated[date | None, Query(description="First day of month")] = None,
) -> DashboardOverviewRead:
    """Net worth, cash flow, accounts and portfolio totals for one month."""
    period = _month(month)
    user_id = current_user.id

    account_rows = await account_service.list_accounts(session, user_id, include_inactive=False)
    cash_total, card_debt = split_account_balances(
        [Decimal(a.derived_balance) for a in account_rows]
    )
    cash_and_wallet = sum(
        (Decimal(a.derived_balance) for a in account_rows if a.account_type in ("cash", "wallet")),
        Decimal("0"),
    )
    flow = await transaction_service.cash_flow(session, user_id, period)
    snapshots, _trend = await networth_service.list_series(session, user_id, months=1)
    latest = snapshots[-1] if snapshots else None
    portfolio = await investment_service.value_portfolio(session, user_id)

    return DashboardOverviewRead(
        month=period,
        income=flow.income,
        expenses=flow.expenses,
        net_cash_flow=flow.net,
        savings_rate=flow.savings_rate,
        total_assets=latest.total_assets if latest else None,
        total_liabilities=latest.total_liabilities if latest else None,
        net_worth=latest.net_worth if latest else None,
        invested_value=portfolio.cost_basis_inr,
        unrealised_gain=portfolio.unrealised_gain_inr,
        accounts=AccountOverview(
            bank_balances=cash_total,
            cash_and_wallet=cash_and_wallet,
            cash_and_bank_total=cash_total + cash_and_wallet,
            credit_card_outstanding=card_debt,
            account_count=len(account_rows),
        ),
    )


@router.get("/cash-flow", response_model=CashFlowSeries)
async def dashboard_cash_flow(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    months: Annotated[int, Query(ge=1, le=120)] = 12,
    end_month: Annotated[date | None, Query(description="First day of month")] = None,
    granularity: Annotated[
        Literal["month", "year"], Query(description="Server-side aggregation grain")
    ] = "month",
) -> CashFlowSeries:
    """Income vs expenses series (transfers excluded), monthly or yearly.

    Yearly points are aggregated on the server so the client never performs
    financial arithmetic.
    """
    return await analytics_service.cash_flow_series(
        session,
        current_user.id,
        months=months,
        end_month=_month(end_month),
        granularity=granularity,
    )


@router.get("/net-worth", response_model=NetWorthSeries)
async def dashboard_net_worth(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    months: Annotated[int, Query(ge=1, le=120)] = 12,
) -> NetWorthSeries:
    """Net-worth snapshot series, oldest first (same payload as /net-worth)."""
    from app.api.v1.networth import _series

    return await _series(session, current_user.id, months)


@router.get("/investments", response_model=PortfolioValuation)
async def dashboard_investments(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> PortfolioValuation:
    """Portfolio valuation with freshness/coverage (same payload as /investments/portfolio)."""
    return await investment_service.value_portfolio(session, current_user.id)


@router.get("/budgets", response_model=DashboardBudgetsRead)
async def dashboard_budgets(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    month: Annotated[date, Query(description="First day of month, e.g. 2026-11-01")],
) -> DashboardBudgetsRead:
    """Budget totals for a month with per-category spend/variance rows."""
    if month.day != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="month must be the first day of a month",
        )
    rows = await budget_service.list_budgets(session, current_user.id, month)
    total_limit = sum((Decimal(str(r.limit_amount)) for r in rows), Decimal("0"))
    total_spent = sum((Decimal(str(r.spent_amount)) for r in rows), Decimal("0"))
    utilisation = float((total_spent / total_limit * 100) if total_limit else Decimal("0"))
    return DashboardBudgetsRead(
        month=month,
        total_limit=total_limit,
        total_spent=total_spent,
        total_remaining=total_limit - total_spent,
        utilisation_percent=round(utilisation, 2),
        over_budget_count=sum(1 for r in rows if r.is_over_budget),
        budgets=rows,
    )


@router.get("/currency-exposure", response_model=CurrencyExposureRead)
async def dashboard_currency_exposure(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> CurrencyExposureRead:
    """Holdings grouped by currency with original values, FX rate and INR equivalents.

    Percentages are of total financial assets (latest net-worth snapshot,
    which includes priced investments); ``None`` when no snapshot exists yet.
    """
    now = datetime.now(UTC)
    buckets = await investment_service.currency_exposure(session, current_user.id, as_of=now)
    snapshots, _trend = await networth_service.list_series(session, current_user.id, months=1)
    total_assets = snapshots[-1].total_assets if snapshots else None
    exposures = []
    for bucket in buckets:
        percent = None
        if bucket["reporting_value_inr"] is not None and total_assets:
            percent = round(
                float((bucket["reporting_value_inr"] / total_assets) * Decimal("100")), 2
            )
        exposures.append(
            CurrencyExposureBucketRead(
                currency=bucket["currency"],
                original_value=bucket["original_value"],
                exchange_rate=bucket["exchange_rate"],
                rate_provider=bucket["rate_provider"],
                rate_timestamp=bucket["rate_timestamp"],
                reporting_value_inr=bucket["reporting_value_inr"],
                percent_of_financial_assets=percent,
                holdings_count=bucket["holdings_count"],
                unpriced_count=bucket["unpriced_count"],
                fx_unavailable_count=bucket["fx_unavailable_count"],
            )
        )
    return CurrencyExposureRead(
        as_of=now, total_financial_assets_inr=total_assets, exposures=exposures
    )


@router.get("/goals", response_model=DashboardGoalsRead)
async def dashboard_goals(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> DashboardGoalsRead:
    """Goal totals with per-goal progress rows."""
    rows = await goal_service.list_goals(session, current_user.id)
    total_target = sum((Decimal(str(r.target_amount)) for r in rows), Decimal("0"))
    total_current = sum((Decimal(str(r.current_amount)) for r in rows), Decimal("0"))
    return DashboardGoalsRead(
        active_goals=len(rows),
        total_target=total_target,
        total_current=total_current,
        total_monthly_contribution=sum(
            (Decimal(str(r.monthly_contribution)) for r in rows), Decimal("0")
        ),
        overall_progress_percent=round(
            float(min(Decimal("100"), total_current / total_target * Decimal("100")))
            if total_target
            else 0.0,
            2,
        ),
        goals=rows,
    )
