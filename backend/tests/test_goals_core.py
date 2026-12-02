"""Unit tests for deterministic goal progress projections."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from finpath_core.goals import add_months, goal_progress


def test_add_months_clamps_day_and_rolls_year() -> None:
    """Month arithmetic is calendar-correct for short months and year ends."""
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 12, 15), 1) == date(2027, 1, 15)
    assert add_months(date(2026, 11, 1), 12) == date(2027, 11, 1)
    with pytest.raises(ValueError):
        add_months(date(2026, 11, 1), -1)


def test_goal_progress_rounds_up_monthly_contributions() -> None:
    """A partial month requires one more contribution, not a fractional month."""
    progress = goal_progress(
        Decimal("100000"),
        Decimal("25000"),
        Decimal("5000"),
        as_of=date(2026, 11, 1),
    )
    assert progress.remaining_amount == Decimal("75000.0000")
    assert progress.progress_percent == 25.0
    assert progress.months_remaining == 15
    assert progress.projected_completion_date == date(2028, 2, 1)
    assert progress.is_complete is False


def test_goal_with_no_contribution_has_no_projection() -> None:
    """Zero contribution never invents a completion date."""
    progress = goal_progress(
        Decimal("50000"),
        Decimal("10000"),
        Decimal("0"),
        as_of=date(2026, 11, 1),
    )
    assert progress.months_remaining is None
    assert progress.projected_completion_date is None


def test_completed_goal_reports_zero_remaining() -> None:
    """Over-funded goals clamp progress at 100% and complete immediately."""
    progress = goal_progress(
        Decimal("10000"),
        Decimal("12500"),
        Decimal("1000"),
        as_of=date(2026, 11, 1),
    )
    assert progress.remaining_amount == Decimal("0.0000")
    assert progress.progress_percent == 100.0
    assert progress.months_remaining == 0
    assert progress.projected_completion_date == date(2026, 11, 1)
    assert progress.is_complete is True


def test_invalid_goal_inputs_are_rejected() -> None:
    """Target must be positive and balances/contributions non-negative."""
    with pytest.raises(ValueError):
        goal_progress(Decimal("0"), Decimal("0"), Decimal("0"), as_of=date(2026, 11, 1))
    with pytest.raises(ValueError):
        goal_progress(Decimal("1"), Decimal("-1"), Decimal("0"), as_of=date(2026, 11, 1))
    with pytest.raises(ValueError):
        goal_progress(Decimal("1"), Decimal("0"), Decimal("-1"), as_of=date(2026, 11, 1))
