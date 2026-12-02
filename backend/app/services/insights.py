"""Deterministic insight composition from real ledger, budget, and net-worth data.

The provider is intentionally compute-first: every sentence is derived from
already-calculated metrics and every insight carries the evidence used. An LLM
may later narrate these observations, but it must never supply the numbers.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from finpath_core.cashflow import previous_month
from finpath_core.insights import (
    BudgetSnapshot,
    Insight,
    budget_insights,
    net_worth_insight,
    savings_insight,
    spending_change_insight,
    spending_concentration_insight,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.insights import InsightRead, InsightsRead
from app.schemas.transactions import CashFlowCategory
from app.services import budgets as budget_service
from app.services import networth as networth_service
from app.services import transactions as transaction_service

PROVIDER = "finpath-deterministic"
DATA_SOURCES = ["financial_transactions", "budgets", "net_worth_snapshots"]


def _read(insight: Insight) -> InsightRead:
    return InsightRead(
        key=insight.key,
        category=insight.category,
        severity=insight.severity,
        title=insight.title,
        message=insight.message,
        evidence=insight.evidence,
    )


def _expense_totals(by_category: Sequence[CashFlowCategory]) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = {}
    for item in by_category:
        if item.kind == "expense" and item.category_name and item.amount > 0:
            totals[item.category_name] = Decimal(item.amount)
    return totals


async def build_insights(
    session: AsyncSession, user_id: UUID, period_month: date
) -> InsightsRead:
    """Build the monthly insight bundle without any external model call."""
    current = await transaction_service.cash_flow(session, user_id, period_month)
    prior_month = previous_month(period_month)
    previous = await transaction_service.cash_flow(session, user_id, prior_month)
    budgets = await budget_service.list_budgets(session, user_id, period_month)
    snapshots, _ = await networth_service.list_series(session, user_id, months=2)

    current_expenses = _expense_totals(current.by_category)
    previous_expenses = _expense_totals(previous.by_category)
    total_expenses = sum(current_expenses.values(), Decimal("0"))

    collected: list[Insight] = [
        savings_insight(current.income, current.expenses, current.savings_rate)
    ]

    concentration = spending_concentration_insight(
        list(current_expenses.items()), total_expenses
    )
    if concentration is not None:
        collected.append(concentration)

    change = spending_change_insight(current_expenses, previous_expenses)
    if change is not None:
        collected.append(change)

    collected.extend(
        budget_insights(
            [
                BudgetSnapshot(
                    category_name=budget.category_name,
                    limit_amount=Decimal(budget.limit_amount),
                    spent_amount=Decimal(budget.spent_amount),
                    percent_used=budget.percent_used,
                    is_over_budget=budget.is_over_budget,
                )
                for budget in budgets
            ]
        )
    )

    if len(snapshots) >= 2:
        latest, prior = snapshots[-1], snapshots[-2]
        delta = Decimal(latest.net_worth) - Decimal(prior.net_worth)
        percent = (
            round(float((delta / Decimal(prior.net_worth)) * Decimal(100)), 2)
            if Decimal(prior.net_worth) != 0
            else None
        )
        movement = net_worth_insight(
            Decimal(latest.net_worth),
            Decimal(prior.net_worth),
            delta,
            percent,
        )
        if movement is not None:
            collected.append(movement)

    severity_order = {"warning": 0, "positive": 1, "info": 2}
    collected.sort(key=lambda item: (severity_order.get(item.severity, 9), item.key))

    return InsightsRead(
        period_month=period_month,
        generated_at=datetime.now(UTC),
        provider=PROVIDER,
        data_sources=DATA_SOURCES,
        insights=[_read(insight) for insight in collected],
    )
