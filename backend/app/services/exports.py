"""CSV export builders shared by the API export endpoints.

Every builder returns a newline-terminated CSV document with a header row.
Money values are rendered as fixed-point decimals (never floats), matching the
API's JSON serialisation contract.
"""

from __future__ import annotations

import csv
import io
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.services import accounts as accounts_service
from app.services import budgets as budgets_service
from app.services import networth as networth_service
from app.services import portfolio as portfolio_service
from app.services import transactions as transactions_service


def _render(headers: list[str], rows: list[list[object]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buffer.getvalue()


def _money(value: Decimal | None) -> str:
    return "" if value is None else format(value, "f")


async def transactions_csv(
    session: AsyncSession,
    user_id: UUID,
    *,
    account_id: UUID | None = None,
    category_id: UUID | None = None,
    direction: str | None = None,
    is_transfer: bool | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    search: str | None = None,
) -> str:
    """Export the filtered ledger as CSV."""
    rows = await transactions_service.export_transactions(
        session,
        user_id,
        account_id=account_id,
        category_id=category_id,
        direction=direction,
        is_transfer=is_transfer,
        date_from=date_from,
        date_to=date_to,
        search=search,
    )
    return _render(
        [
            "date",
            "account",
            "description",
            "category",
            "kind",
            "direction",
            "amount",
            "currency",
            "is_transfer",
            "source",
        ],
        [
            [
                row.transaction_date.isoformat(),
                row.account_name,
                row.description_raw,
                row.category_name or "",
                row.category_kind or "",
                row.direction,
                _money(row.amount),
                row.currency,
                "yes" if row.is_transfer else "no",
                row.categorisation_source,
            ]
            for row in rows
        ],
    )


async def net_worth_csv(session: AsyncSession, user_id: UUID, *, months: int = 12) -> str:
    """Export the trailing net worth snapshots as CSV."""
    snapshots, _ = await networth_service.list_series(session, user_id, months=months)
    return _render(
        [
            "snapshot_month",
            "currency",
            "accounts_cash_total",
            "accounts_debt_total",
            "assets_total",
            "liabilities_total",
            "total_assets",
            "total_liabilities",
            "net_worth",
            "is_estimated",
            "computed_at",
        ],
        [
            [
                snapshot.snapshot_month.isoformat(),
                snapshot.currency,
                _money(snapshot.accounts_cash_total),
                _money(snapshot.accounts_debt_total),
                _money(snapshot.assets_total),
                _money(snapshot.liabilities_total),
                _money(snapshot.total_assets),
                _money(snapshot.total_liabilities),
                _money(snapshot.net_worth),
                "yes" if snapshot.is_estimated else "no",
                snapshot.computed_at.isoformat(),
            ]
            for snapshot in snapshots
        ],
    )


async def budgets_csv(session: AsyncSession, user_id: UUID, period_month: date) -> str:
    """Export one month's budgets with spend and variance as CSV."""
    budgets = await budgets_service.list_budgets(session, user_id, period_month)
    return _render(
        [
            "category",
            "period_month",
            "limit",
            "spent",
            "remaining",
            "variance",
            "percent_used",
            "is_over_budget",
        ],
        [
            [
                budget.category_name,
                budget.period_month.isoformat(),
                _money(budget.limit_amount),
                _money(budget.spent_amount),
                _money(budget.remaining_amount),
                _money(budget.variance_amount),
                f"{budget.percent_used:.2f}",
                "yes" if budget.is_over_budget else "no",
            ]
            for budget in budgets
        ],
    )


async def accounts_csv(session: AsyncSession, user_id: UUID) -> str:
    """Export the user's accounts with derived balances as CSV."""
    accounts = await accounts_service.list_accounts(session, user_id)
    return _render(
        [
            "name",
            "type",
            "institution",
            "currency",
            "opening_balance",
            "derived_balance",
            "transaction_count",
            "is_active",
        ],
        [
            [
                account.name,
                account.account_type,
                account.institution_name or "",
                account.currency,
                _money(account.opening_balance),
                _money(account.derived_balance),
                account.transaction_count,
                "yes" if account.is_active else "no",
            ]
            for account in accounts
        ],
    )


async def assets_csv(session: AsyncSession, user_id: UUID) -> str:
    """Export non-market assets as CSV."""
    assets = await portfolio_service.list_assets(session, user_id)
    return _render(
        ["name", "asset_class", "current_value", "currency", "valuation_date", "notes"],
        [
            [
                asset.name,
                asset.asset_class,
                _money(asset.current_value),
                asset.currency,
                asset.valuation_date.isoformat(),
                asset.notes or "",
            ]
            for asset in assets
        ],
    )


async def liabilities_csv(session: AsyncSession, user_id: UUID) -> str:
    """Export term liabilities as CSV."""
    liabilities = await portfolio_service.list_liabilities(session, user_id)
    return _render(
        [
            "name",
            "liability_type",
            "principal_outstanding",
            "interest_rate_annual",
            "emi_amount",
            "currency",
            "as_of_date",
        ],
        [
            [
                liability.name,
                liability.liability_type,
                _money(liability.principal_outstanding),
                _money(liability.interest_rate_annual),
                _money(liability.emi_amount),
                liability.currency,
                liability.as_of_date.isoformat(),
            ]
            for liability in liabilities
        ],
    )
