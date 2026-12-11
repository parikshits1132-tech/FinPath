"""Forward-only monthly net worth snapshot builder.

Snapshots are computed from already-deduplicated components:

* account balances derived from ``opening_balance`` plus ledger movements up to
  the month end, split into positive cash and owed debt;
* priced investment holdings valued as of the month end (latest stored price
  and FX rate on or before that moment; unpriced holdings are counted in the
  breakdown, never silently zeroed);
* the latest asset valuation per asset name as of the month end;
* the latest liability outstanding per liability name as of the month end.

The builder is **forward-only**: it always (re)computes the current month and,
when ``backfill_estimated`` is set, fills earlier months that have no snapshot
yet, flagging those synthetic-history rows ``is_estimated = true``. Truthful
snapshots are never overwritten and no future months are ever written.

Credit cards exist only in ``financial_accounts`` while ``liabilities`` forbids
``credit_card``, so a card balance is counted exactly once (as account debt).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from uuid import UUID

from finpath_core.cashflow import first_of_month, month_bounds, previous_month
from finpath_core.networth import (
    NetWorthResult,
    NetWorthTrend,
    compose_net_worth,
    net_worth_trend,
    split_account_balances,
)
from finpath_core.types import INR, quantize_inr
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Asset,
    FinancialAccount,
    FinancialTransaction,
    Liability,
    NetWorthSnapshot,
)

BACKFILL_DEFAULT_MONTHS = 12


def _month_end(period_month: date) -> date:
    """Return the last calendar day of ``period_month``."""
    _, end_exclusive = month_bounds(period_month)
    return end_exclusive - timedelta(days=1)


async def _account_balances_as_of(
    session: AsyncSession, user_id: UUID, as_of: date
) -> list[Decimal]:
    """Return derived balances for every account opened on or before ``as_of``."""
    net_change = func.coalesce(
        func.sum(
            case(
                (FinancialTransaction.direction == "credit", FinancialTransaction.amount),
                else_=-FinancialTransaction.amount,
            )
        ),
        Decimal("0"),
    )
    stmt = (
        select(FinancialAccount.opening_balance + net_change)
        .select_from(FinancialAccount)
        .outerjoin(
            FinancialTransaction,
            (FinancialTransaction.account_id == FinancialAccount.id)
            & (FinancialTransaction.user_id == FinancialAccount.user_id)
            & (FinancialTransaction.transaction_date <= as_of),
        )
        .where(
            FinancialAccount.user_id == user_id,
            FinancialAccount.opening_balance_date <= as_of,
        )
        .group_by(FinancialAccount.id, FinancialAccount.opening_balance)
    )
    return [Decimal(row[0]) for row in (await session.execute(stmt)).all()]


async def _asset_total_as_of(session: AsyncSession, user_id: UUID, as_of: date) -> Decimal:
    """Return the sum of the latest valuation per asset name on or before ``as_of``."""
    ranked = (
        select(
            Asset.name.label("name"),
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
    total = (
        await session.execute(
            select(func.coalesce(func.sum(ranked.c.current_value), Decimal("0"))).where(
                ranked.c.rn == 1
            )
        )
    ).scalar_one()
    return quantize_inr(Decimal(total))


async def _liability_total_as_of(session: AsyncSession, user_id: UUID, as_of: date) -> Decimal:
    """Return the sum of the latest outstanding principal per liability name."""
    ranked = (
        select(
            Liability.name.label("name"),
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
    total = (
        await session.execute(
            select(func.coalesce(func.sum(ranked.c.principal_outstanding), Decimal("0"))).where(
                ranked.c.rn == 1
            )
        )
    ).scalar_one()
    return quantize_inr(Decimal(total))


async def _components_as_of(session: AsyncSession, user_id: UUID, as_of: date) -> NetWorthResult:
    """Compute the composed net worth components for one point in time.

    Total assets = derived account cash + non-market assets (``assets`` table)
    + priced investment holdings at ``as_of`` (latest stored price and FX rate
    on or before that moment). Unpriced/FX-missing holdings contribute nothing
    and are counted in the breakdown — never valued at zero silently.
    """
    balances = await _account_balances_as_of(session, user_id, as_of)
    cash, debt = split_account_balances(balances)
    assets_total = await _asset_total_as_of(session, user_id, as_of)
    liabilities_total = await _liability_total_as_of(session, user_id, as_of)

    from app.services import investments as investment_service

    moment = datetime.combine(as_of, time.max).replace(tzinfo=UTC)
    valued_rows = await investment_service._value_rows(session, user_id, as_of=moment)
    investments_total = quantize_inr(
        sum(
            (row.market_value_inr for row in valued_rows if row.market_value_inr is not None),
            Decimal("0"),
        )
    )
    priced_count = sum(1 for row in valued_rows if row.market_value_inr is not None)
    unpriced_count = len(valued_rows) - priced_count

    result = compose_net_worth(
        accounts_cash_total=cash,
        accounts_debt_total=debt,
        assets_total=assets_total + investments_total,
        liabilities_total=liabilities_total,
    )
    # Breakdown dict is mutable even though the dataclass is frozen.
    result.breakdown["non_market_assets_total"] = format(quantize_inr(assets_total), "f")
    result.breakdown["investments_total"] = format(investments_total, "f")
    result.breakdown["investments_priced_count"] = str(priced_count)
    result.breakdown["investments_unpriced_count"] = str(unpriced_count)
    return result


async def _get_snapshot(
    session: AsyncSession, user_id: UUID, snapshot_month: date
) -> NetWorthSnapshot | None:
    return (
        await session.execute(
            select(NetWorthSnapshot).where(
                NetWorthSnapshot.user_id == user_id,
                NetWorthSnapshot.snapshot_month == snapshot_month,
            )
        )
    ).scalar_one_or_none()


async def _write_snapshot(
    session: AsyncSession,
    user_id: UUID,
    snapshot_month: date,
    *,
    is_estimated: bool,
    overwrite: bool,
) -> NetWorthSnapshot:
    """Persist one month's snapshot, optionally refreshing an existing row."""
    result = await _components_as_of(session, user_id, _month_end(snapshot_month))
    existing = await _get_snapshot(session, user_id, snapshot_month)
    if existing is not None:
        if not overwrite:
            return existing
        existing.accounts_cash_total = result.accounts_cash_total
        existing.accounts_debt_total = result.accounts_debt_total
        existing.assets_total = result.assets_total
        existing.liabilities_total = result.liabilities_total
        existing.total_assets = result.total_assets
        existing.total_liabilities = result.total_liabilities
        existing.net_worth = result.net_worth
        existing.breakdown = result.breakdown
        existing.is_estimated = is_estimated
        existing.computed_at = datetime.now(UTC)
        await session.flush()
        await session.refresh(existing)
        return existing

    snapshot = NetWorthSnapshot(
        user_id=user_id,
        snapshot_month=snapshot_month,
        currency=INR,
        accounts_cash_total=result.accounts_cash_total,
        accounts_debt_total=result.accounts_debt_total,
        assets_total=result.assets_total,
        liabilities_total=result.liabilities_total,
        total_assets=result.total_assets,
        total_liabilities=result.total_liabilities,
        net_worth=result.net_worth,
        breakdown=result.breakdown,
        is_estimated=is_estimated,
        is_incremental=True,
    )
    session.add(snapshot)
    await session.flush()
    await session.refresh(snapshot)
    return snapshot


async def build_snapshots(
    session: AsyncSession,
    user_id: UUID,
    *,
    backfill_estimated: bool = False,
    months: int = BACKFILL_DEFAULT_MONTHS,
    as_of: date | None = None,
) -> list[NetWorthSnapshot]:
    """Build the forward snapshot and, optionally, estimated history."""
    current_month = first_of_month(as_of or date.today())
    written = [
        await _write_snapshot(session, user_id, current_month, is_estimated=False, overwrite=True)
    ]

    if backfill_estimated and months > 1:
        month = current_month
        for _ in range(months - 1):
            month = previous_month(month)
            if await _get_snapshot(session, user_id, month) is not None:
                continue
            written.append(
                await _write_snapshot(session, user_id, month, is_estimated=True, overwrite=False)
            )
    return written


async def list_series(
    session: AsyncSession, user_id: UUID, *, months: int = BACKFILL_DEFAULT_MONTHS
) -> tuple[list[NetWorthSnapshot], NetWorthTrend | None]:
    """Return the trailing ``months`` snapshots (ascending) and their trend."""
    stmt = (
        select(NetWorthSnapshot)
        .where(NetWorthSnapshot.user_id == user_id)
        .order_by(NetWorthSnapshot.snapshot_month.desc())
        .limit(months)
    )
    snapshots = list((await session.execute(stmt)).scalars().all())
    snapshots.reverse()
    trend = net_worth_trend(
        [(snapshot.snapshot_month, snapshot.net_worth) for snapshot in snapshots]
    )
    return snapshots, trend
