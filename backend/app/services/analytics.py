"""Cash-flow series and net-worth allocation analytics."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from finpath_core.cashflow import first_of_month, month_bounds, previous_month
from finpath_core.networth import split_account_balances
from finpath_core.types import quantize_inr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Asset, Liability
from app.schemas.analytics import (
    AllocationRead,
    AllocationSlice,
    CashFlowPoint,
    CashFlowSeries,
)
from app.services import investments as investment_service
from app.services import networth as networth_service
from app.services import transactions as transaction_service

ASSET_CLASS_LABELS = {
    "cash": "Cash",
    "fixed_deposit": "Fixed deposits",
    "epf_ppf": "EPF / PPF",
    "real_estate": "Real estate",
    "gold": "Gold",
    "other": "Other assets",
}

LIABILITY_TYPE_LABELS = {
    "home_loan": "Home loans",
    "auto_loan": "Auto loans",
    "personal_loan": "Personal loans",
    "education_loan": "Education loans",
    "other": "Other liabilities",
}


def _percent(amount: Decimal, total: Decimal) -> float:
    if total == 0:
        return 0.0
    return round(float((amount / total) * Decimal(100)), 2)


async def cash_flow_series(
    session: AsyncSession,
    user_id: UUID,
    *,
    months: int = 12,
    end_month: date | None = None,
) -> CashFlowSeries:
    """Return ``months`` consecutive monthly cash-flow points, oldest first."""
    end = first_of_month(end_month or date.today())
    start = end
    for _ in range(max(months - 1, 0)):
        start = previous_month(start)

    cursor = start
    points: list[CashFlowPoint] = []
    while cursor <= end:
        flow = await transaction_service.cash_flow(session, user_id, cursor)
        points.append(
            CashFlowPoint(
                month=cursor,
                income=flow.income,
                expenses=flow.expenses,
                net=flow.net,
                savings_rate=flow.savings_rate,
                transfers_excluded=flow.transfers_excluded,
            )
        )
        cursor = _next_month(cursor)

    return CashFlowSeries(
        start_month=points[0].month if points else None,
        end_month=points[-1].month if points else None,
        points=points,
    )


def _next_month(value: date) -> date:
    """Return the first day of the month after ``value``."""
    _, end_exclusive = month_bounds(value)
    return end_exclusive


async def _latest_assets_by_class(
    session: AsyncSession, user_id: UUID, as_of: date
) -> dict[str, Decimal]:
    """Return the latest valuation per asset name, grouped by asset class."""
    ranked = (
        select(
            Asset.asset_class.label("asset_class"),
            Asset.current_value.label("current_value"),
            func.row_number()
            .over(
                partition_by=Asset.name,
                order_by=(Asset.valuation_date.desc(), Asset.created_at.desc()),
            )
            .label("rn"),
        )
        .where(Asset.user_id == user_id, Asset.valuation_date <= as_of)
        .subquery()
    )
    rows = (
        await session.execute(
            select(ranked.c.asset_class, func.sum(ranked.c.current_value))
            .where(ranked.c.rn == 1)
            .group_by(ranked.c.asset_class)
        )
    ).all()
    return {str(asset_class): quantize_inr(Decimal(total)) for asset_class, total in rows}


async def _latest_liabilities_by_type(
    session: AsyncSession, user_id: UUID, as_of: date
) -> dict[str, Decimal]:
    """Return the latest outstanding principal per liability name, grouped by type."""
    ranked = (
        select(
            Liability.liability_type.label("liability_type"),
            Liability.principal_outstanding.label("principal_outstanding"),
            func.row_number()
            .over(
                partition_by=Liability.name,
                order_by=(Liability.as_of_date.desc(), Liability.created_at.desc()),
            )
            .label("rn"),
        )
        .where(Liability.user_id == user_id, Liability.as_of_date <= as_of)
        .subquery()
    )
    rows = (
        await session.execute(
            select(ranked.c.liability_type, func.sum(ranked.c.principal_outstanding))
            .where(ranked.c.rn == 1)
            .group_by(ranked.c.liability_type)
        )
    ).all()
    return {str(liability_type): quantize_inr(Decimal(total)) for liability_type, total in rows}


async def allocation(
    session: AsyncSession, user_id: UUID, *, period_month: date | None = None
) -> AllocationRead:
    """Compose an allocation breakdown without double counting credit cards."""
    month = first_of_month(period_month or date.today())
    _, end_exclusive = month_bounds(month)
    as_of = end_exclusive - timedelta(days=1)

    balances = await networth_service._account_balances_as_of(session, user_id, as_of)
    cash, debt = split_account_balances(balances)
    assets = await _latest_assets_by_class(session, user_id, as_of)
    liabilities = await _latest_liabilities_by_type(session, user_id, as_of)
    assets_total = quantize_inr(sum(assets.values(), Decimal("0")))
    liabilities_total = quantize_inr(sum(liabilities.values(), Decimal("0")))
    investment_valuation = await investment_service.value_portfolio(
        session,
        user_id,
        as_of=datetime.combine(as_of, time.max, tzinfo=UTC),
    )
    investments_total = quantize_inr(investment_valuation.market_value_inr or Decimal("0"))

    total_assets = quantize_inr(cash + assets_total + investments_total)
    total_liabilities = quantize_inr(debt + liabilities_total)

    asset_slices: list[AllocationSlice] = []
    if cash > 0:
        asset_slices.append(
            AllocationSlice(
                label="Bank & cash",
                amount=cash,
                percent=_percent(cash, total_assets),
            )
        )
    for asset_class, amount in sorted(assets.items(), key=lambda item: item[1], reverse=True):
        if amount <= 0:
            continue
        asset_slices.append(
            AllocationSlice(
                label=ASSET_CLASS_LABELS.get(asset_class, asset_class),
                amount=amount,
                percent=_percent(amount, total_assets),
            )
        )
    if investments_total > 0:
        asset_slices.append(
            AllocationSlice(
                label="Investments",
                amount=investments_total,
                percent=_percent(investments_total, total_assets),
            )
        )

    liability_slices: list[AllocationSlice] = []
    if debt > 0:
        liability_slices.append(
            AllocationSlice(
                label="Card & overdraft debt",
                amount=debt,
                percent=_percent(debt, total_liabilities),
            )
        )
    for liability_type, amount in sorted(
        liabilities.items(), key=lambda item: item[1], reverse=True
    ):
        if amount <= 0:
            continue
        liability_slices.append(
            AllocationSlice(
                label=LIABILITY_TYPE_LABELS.get(liability_type, liability_type),
                amount=amount,
                percent=_percent(amount, total_liabilities),
            )
        )

    investment_note = (
        "Investment holdings are valued at the latest stored market price on or "
        "before the period end and converted to INR with stored FX rates. "
        "Unpriced holdings are excluded from the total, never treated as zero."
    )
    if investment_valuation.coverage.unpriced_holdings:
        investment_note += (
            f" {investment_valuation.coverage.unpriced_holdings} holding(s) are "
            "currently unpriced."
        )
    if investment_valuation.coverage.fx_unavailable_holdings:
        investment_note += (
            f" {investment_valuation.coverage.fx_unavailable_holdings} priced "
            "holding(s) have no stored FX rate."
        )

    return AllocationRead(
        as_of=as_of,
        accounts_cash_total=cash,
        accounts_debt_total=debt,
        assets_total=assets_total,
        liabilities_total=liabilities_total,
        investments_total=investments_total,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        net_worth=quantize_inr(total_assets - total_liabilities),
        asset_allocation=asset_slices,
        liability_allocation=liability_slices,
        investments_note=investment_note,
    )
