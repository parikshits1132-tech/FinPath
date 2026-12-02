"""Deterministic, evidence-backed financial insight generation.

The functions in this module are pure: they take already-computed financial
metrics and produce short observations with explicit evidence. No network calls,
no LLM, and no invented figures are involved. The backend service composes these
observations from real ledger, budget, and net-worth data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from finpath_core.types import quantize_inr

SEVERITY_POSITIVE = "positive"
SEVERITY_INFO = "info"
SEVERITY_WARNING = "warning"


@dataclass(frozen=True)
class Insight:
    """One grounded observation with the numbers that justify it."""

    key: str
    category: str
    severity: str
    title: str
    message: str
    evidence: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class BudgetSnapshot:
    """Budget data needed to generate an observation."""

    category_name: str
    limit_amount: Decimal
    spent_amount: Decimal
    percent_used: float
    is_over_budget: bool


def savings_insight(income: Decimal, expenses: Decimal, savings_rate: float) -> Insight:
    """Observe the monthly savings rate without giving investment advice."""
    net = quantize_inr(income - expenses)
    evidence = {
        "income": str(quantize_inr(income)),
        "expenses": str(quantize_inr(expenses)),
        "net": str(net),
        "savings_rate_percent": f"{savings_rate:.2f}",
    }
    if income == 0:
        return Insight(
            key="savings.no-income",
            category="savings",
            severity=SEVERITY_INFO,
            title="No income recorded this month",
            message=(
                "There is no income in the selected month, so a savings rate cannot be "
                "calculated yet."
            ),
            evidence=evidence,
        )
    if savings_rate >= 30:
        return Insight(
            key="savings.strong",
            category="savings",
            severity=SEVERITY_POSITIVE,
            title="Strong savings rate",
            message=(
                f"You kept {savings_rate:.1f}% of income after expenses this month. "
                "That is above the 30% planning threshold used by FinPath."
            ),
            evidence=evidence,
        )
    if savings_rate < 0:
        return Insight(
            key="savings.deficit",
            category="savings",
            severity=SEVERITY_WARNING,
            title="Spending exceeded income",
            message=(
                f"Expenses were {abs(savings_rate):.1f}% higher than income this month. "
                "Review the largest categories and any one-off purchases."
            ),
            evidence=evidence,
        )
    if savings_rate < 10:
        return Insight(
            key="savings.thin",
            category="savings",
            severity=SEVERITY_WARNING,
            title="Thin savings margin",
            message=(
                f"You kept {savings_rate:.1f}% of income this month. A small buffer leaves "
                "less room for unexpected expenses."
            ),
            evidence=evidence,
        )
    return Insight(
        key="savings.moderate",
        category="savings",
        severity=SEVERITY_INFO,
        title="Moderate savings rate",
        message=(
            f"You kept {savings_rate:.1f}% of income this month. Consistent monthly "
            "contributions matter more than a single strong month."
        ),
        evidence=evidence,
    )


def budget_insights(budgets: list[BudgetSnapshot]) -> list[Insight]:
    """Return over-budget and near-limit observations for the month."""
    insights: list[Insight] = []
    for budget in budgets:
        evidence = {
            "category": budget.category_name,
            "limit": str(quantize_inr(budget.limit_amount)),
            "spent": str(quantize_inr(budget.spent_amount)),
            "percent_used": f"{budget.percent_used:.2f}",
        }
        if budget.is_over_budget:
            insights.append(
                Insight(
                    key=f"budget.over.{budget.category_name}",
                    category="budget",
                    severity=SEVERITY_WARNING,
                    title=f"{budget.category_name} is over budget",
                    message=(
                        f"Spending is {budget.percent_used:.0f}% of the monthly limit. "
                        "Review transactions in this category before adding more spend."
                    ),
                    evidence=evidence,
                )
            )
        elif budget.percent_used >= 80:
            insights.append(
                Insight(
                    key=f"budget.near.{budget.category_name}",
                    category="budget",
                    severity=SEVERITY_INFO,
                    title=f"{budget.category_name} is nearing its limit",
                    message=(
                        f"{budget.percent_used:.0f}% of the monthly budget is used. "
                        "The remaining amount is reported in the budget panel."
                    ),
                    evidence=evidence,
                )
            )
    return insights


def spending_concentration_insight(
    category_totals: list[tuple[str, Decimal]], total_expenses: Decimal
) -> Insight | None:
    """Observe when one category dominates monthly spending."""
    if total_expenses <= 0 or not category_totals:
        return None
    name, amount = max(category_totals, key=lambda item: item[1])
    share = round(float((amount / total_expenses) * Decimal(100)), 2)
    if share < 35:
        return None
    return Insight(
        key=f"spending.concentration.{name}",
        category="spending",
        severity=SEVERITY_INFO if share < 50 else SEVERITY_WARNING,
        title=f"{name} dominates this month's spending",
        message=(
            f"{name} accounts for {share:.1f}% of recorded expenses this month. "
            "Open the category filter to review the individual transactions."
        ),
        evidence={
            "category": name,
            "category_amount": str(quantize_inr(amount)),
            "total_expenses": str(quantize_inr(total_expenses)),
            "share_percent": f"{share:.2f}",
        },
    )


def spending_change_insight(
    current: dict[str, Decimal],
    previous: dict[str, Decimal],
    *,
    minimum_delta: Decimal = Decimal("500"),
) -> Insight | None:
    """Observe the largest month-over-month category increase."""
    changes: list[tuple[str, Decimal, Decimal]] = []
    for name, amount in current.items():
        prior = previous.get(name, Decimal("0"))
        delta = amount - prior
        if delta >= minimum_delta and (prior == 0 or delta / prior >= Decimal("0.25")):
            changes.append((name, amount, delta))
    if not changes:
        return None
    name, amount, delta = max(changes, key=lambda item: item[2])
    prior = previous.get(name, Decimal("0"))
    prior_text = "no prior-month spend" if prior == 0 else f"{prior_text_amount(prior)} last month"
    return Insight(
        key=f"spending.increase.{name}",
        category="spending",
        severity=SEVERITY_WARNING,
        title=f"{name} spending increased",
        message=(
            f"{name} rose by {quantize_inr(delta)} versus the previous month "
            f"({prior_text}). Confirm whether this is a one-off or a new recurring cost."
        ),
        evidence={
            "category": name,
            "current_amount": str(quantize_inr(amount)),
            "previous_amount": str(quantize_inr(prior)),
            "change_amount": str(quantize_inr(delta)),
        },
    )


def prior_text_amount(value: Decimal) -> str:
    """Format a Decimal for an insight sentence without locale surprises."""
    return f"{quantize_inr(value):,.2f}"


def net_worth_insight(
    current_net_worth: Decimal,
    previous_net_worth: Decimal | None,
    change_amount: Decimal | None,
    change_percent: float | None,
) -> Insight | None:
    """Describe the latest snapshot movement when two months exist."""
    if previous_net_worth is None or change_amount is None:
        return None
    evidence = {
        "current_net_worth": str(quantize_inr(current_net_worth)),
        "previous_net_worth": str(quantize_inr(previous_net_worth)),
        "change_amount": str(quantize_inr(change_amount)),
        "change_percent": f"{change_percent:.2f}" if change_percent is not None else "n/a",
    }
    if change_amount > 0:
        return Insight(
            key="networth.up",
            category="net_worth",
            severity=SEVERITY_POSITIVE,
            title="Net worth increased",
            message=(
                f"Net worth rose by {quantize_inr(change_amount)} versus the previous "
                "snapshot. The latest composition is available on the Net Worth page."
            ),
            evidence=evidence,
        )
    if change_amount < 0:
        return Insight(
            key="networth.down",
            category="net_worth",
            severity=SEVERITY_WARNING,
            title="Net worth decreased",
            message=(
                f"Net worth fell by {quantize_inr(abs(change_amount))} versus the previous "
                "snapshot. Check account balances, valuations, and outstanding liabilities."
            ),
            evidence=evidence,
        )
    return Insight(
        key="networth.flat",
        category="net_worth",
        severity=SEVERITY_INFO,
        title="Net worth was unchanged",
        message="The latest net-worth snapshot is unchanged from the previous month.",
        evidence=evidence,
    )
