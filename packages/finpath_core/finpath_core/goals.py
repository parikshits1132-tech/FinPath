"""Deterministic financial-goal progress projection helpers.

All monetary maths uses :class:`~decimal.Decimal`. Projections are simple
monthly-contribution estimates, never compound-return promises: they answer
"at the current pace, when would this goal be funded?".
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, Decimal

from finpath_core.types import quantize_inr


@dataclass(frozen=True)
class GoalProgress:
    """Derived progress for one financial goal."""

    target_amount: Decimal
    current_amount: Decimal
    remaining_amount: Decimal
    progress_percent: float
    monthly_contribution: Decimal
    months_remaining: int | None
    projected_completion_date: date | None
    is_complete: bool


def add_months(value: date, months: int) -> date:
    """Return ``value`` advanced by whole calendar months, clamping the day."""
    if months < 0:
        raise ValueError("months must be non-negative")
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    # Clamp to the last valid day of the target month (e.g. 31 Jan + 1 month).
    day = min(value.day, _days_in_month(year, month))
    return date(year, month, day)


def _days_in_month(year: int, month: int) -> int:
    if month == 12:
        return 31
    return (date(year, month + 1, 1) - date(year, month, 1)).days


def goal_progress(
    target_amount: Decimal,
    current_amount: Decimal,
    monthly_contribution: Decimal,
    *,
    as_of: date,
) -> GoalProgress:
    """Compute remaining amount, utilisation, and a deterministic completion date.

    A zero (or negative) monthly contribution yields no projected date because
    the goal would never complete at that pace. Completed goals report zero
    months remaining and the as-of date as the completion date.
    """
    target = quantize_inr(target_amount)
    current = quantize_inr(current_amount)
    contribution = quantize_inr(monthly_contribution)

    if target <= 0:
        raise ValueError("target_amount must be positive")
    if current < 0:
        raise ValueError("current_amount must be non-negative")
    if contribution < 0:
        raise ValueError("monthly_contribution must be non-negative")

    remaining = quantize_inr(max(target - current, Decimal("0")))
    percent = round(float((min(current, target) / target) * Decimal(100)), 2)
    is_complete = remaining == 0

    if is_complete:
        months_remaining: int | None = 0
        projected: date | None = as_of
    elif contribution == 0:
        months_remaining = None
        projected = None
    else:
        # ROUND_CEILING means 10.1 months becomes 11 monthly contributions.
        months_remaining = int(
            (remaining / contribution).to_integral_value(rounding=ROUND_CEILING)
        )
        projected = add_months(as_of, months_remaining)

    return GoalProgress(
        target_amount=target,
        current_amount=current,
        remaining_amount=remaining,
        progress_percent=percent,
        monthly_contribution=contribution,
        months_remaining=months_remaining,
        projected_completion_date=projected,
        is_complete=is_complete,
    )
