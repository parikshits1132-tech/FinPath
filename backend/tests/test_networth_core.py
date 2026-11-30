"""Unit tests for Decimal-safe net worth composition and trend maths."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from finpath_core.networth import compose_net_worth, net_worth_trend, split_account_balances


def test_split_account_balances_counts_each_balance_once() -> None:
    """Positive balances become cash, owed balances become debt (no double counting)."""
    cash, debt = split_account_balances(
        [Decimal("100000.0000"), Decimal("-20000.0000"), Decimal("0.0000")]
    )
    assert cash == Decimal("100000.0000")
    assert debt == Decimal("20000.0000")


def test_compose_net_worth_totals() -> None:
    """Component totals roll up into assets, liabilities, and net worth."""
    result = compose_net_worth(
        accounts_cash_total=Decimal("100000.0000"),
        accounts_debt_total=Decimal("20000.0000"),
        assets_total=Decimal("500000.0000"),
        liabilities_total=Decimal("100000.0000"),
    )
    assert result.total_assets == Decimal("600000.0000")
    assert result.total_liabilities == Decimal("120000.0000")
    assert result.net_worth == Decimal("480000.0000")
    assert result.is_negative is False
    assert result.breakdown["accounts_debt_total"] == "20000.0000"
    assert result.breakdown["assets_total"] == "500000.0000"


def test_compose_net_worth_negative() -> None:
    """Net worth below zero is flagged."""
    result = compose_net_worth(
        accounts_cash_total=Decimal("0"),
        accounts_debt_total=Decimal("50000.0000"),
        assets_total=Decimal("10000.0000"),
        liabilities_total=Decimal("0"),
    )
    assert result.net_worth == Decimal("-40000.0000")
    assert result.is_negative is True


def test_net_worth_trend_growth() -> None:
    """Trend reports absolute and percentage movement across the window."""
    trend = net_worth_trend(
        [(date(2026, 1, 1), Decimal("100.0000")), (date(2026, 2, 1), Decimal("150.0000"))]
    )
    assert trend is not None
    assert trend.change_amount == Decimal("50.0000")
    assert trend.change_percent == 50.0
    assert trend.is_growth is True
    assert trend.months == 2


def test_net_worth_trend_requires_two_points() -> None:
    """A trend needs at least two snapshots."""
    assert net_worth_trend([(date(2026, 1, 1), Decimal("100.0000"))]) is None
    assert net_worth_trend([]) is None
