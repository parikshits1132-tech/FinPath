"""Unit tests for pure categorisation, transfer detection, and budget maths."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from finpath_core.cashflow import budget_variance, month_bounds, previous_month
from finpath_core.categorisation import (
    CategoryRule,
    classify,
    detect_transfer,
    find_matching_rule,
    normalise_text,
    rule_matches,
)


def _rule(
    rule_id: str,
    keyword: str,
    category_id: str,
    *,
    kind: str = "expense",
    priority: int = 100,
    match_type: str = "contains",
    is_active: bool = True,
) -> CategoryRule:
    return CategoryRule(
        id=rule_id,
        keyword=keyword,
        match_type=match_type,
        category_id=category_id,
        category_kind=kind,
        priority=priority,
        is_active=is_active,
    )


def test_rule_matching_contains_and_exact() -> None:
    """Contains is case-insensitive; exact requires a full cleaned match."""
    assert rule_matches("UPI-SWIGGY-BANGALORE", "swiggy", "contains")
    assert not rule_matches("UPI-SWIGGY-BANGALORE", "swiggy", "exact")
    assert rule_matches("  Swiggy   Order ", "swiggy order", "exact")
    assert not rule_matches("anything", "   ", "contains")


def test_normalise_text_collapses_whitespace() -> None:
    """Matching is stable across casing and repeated spaces."""
    assert normalise_text("  UPI   SWIGGY\tOrder ") == "upi swiggy order"


def test_priority_and_tie_break_are_deterministic() -> None:
    """Lower priority wins; equal priorities fall back to rule id order."""
    rules = [
        _rule("rule-b", "swiggy", "cat-b", priority=50),
        _rule("rule-a", "swiggy", "cat-a", priority=50),
        _rule("rule-c", "swiggy", "cat-c", priority=10),
    ]
    assert find_matching_rule(rules, "SWIGGY ORDER") == rules[2]
    without_lowest = rules[:2]
    assert find_matching_rule(without_lowest, "SWIGGY ORDER") == rules[1]


def test_inactive_rules_are_ignored() -> None:
    """Disabled rules never classify transactions."""
    rules = [_rule("rule-a", "swiggy", "cat-a", is_active=False)]
    assert find_matching_rule(rules, "SWIGGY ORDER") is None
    result = classify("SWIGGY ORDER", rules)
    assert result.category_id is None
    assert result.categorisation_source == "uncategorised"


def test_classify_sets_transfer_for_transfer_category() -> None:
    """Matching a transfer-kind category also flags the transaction."""
    rules = [_rule("rule-t", "credit card payment", "cat-t", kind="transfer")]
    result = classify("CREDIT CARD PAYMENT HDFC", rules)
    assert result.category_id == "cat-t"
    assert result.is_transfer is True
    assert result.matched_rule_id == "rule-t"


def test_detect_transfer_keywords() -> None:
    """Own-account and card-bill phrases are flagged even without a rule."""
    assert detect_transfer("SELF TRANSFER TO SAVINGS")
    assert detect_transfer("Credit Card Bill Payment")
    assert not detect_transfer("SWIGGY ORDER")
    result = classify("SELF TRANSFER TO SAVINGS", [])
    assert result.category_id is None
    assert result.is_transfer is True
    assert result.categorisation_source == "uncategorised"


def test_month_bounds_handles_december() -> None:
    """Month boundaries roll over the year correctly."""
    assert month_bounds(date(2026, 11, 1)) == (date(2026, 11, 1), date(2026, 12, 1))
    assert month_bounds(date(2026, 12, 1)) == (date(2026, 12, 1), date(2027, 1, 1))
    assert previous_month(date(2026, 1, 1)) == date(2025, 12, 1)
    with pytest.raises(ValueError):
        month_bounds(date(2026, 11, 2))


def test_budget_variance_uses_decimal_maths() -> None:
    """Remaining, variance, and utilisation stay exact for money values."""
    variance = budget_variance(Decimal("5000.0000"), Decimal("1500.5000"))
    assert variance.remaining_amount == Decimal("3499.5000")
    assert variance.variance_amount == Decimal("-3499.5000")
    assert variance.percent_used == 30.01
    assert variance.is_over_budget is False

    over = budget_variance(Decimal("1000"), Decimal("1250"))
    assert over.is_over_budget is True
    assert over.remaining_amount == Decimal("-250.0000")
    assert over.percent_used == 125.0


def test_zero_limit_budget_never_divides_by_zero() -> None:
    """A zero limit reports 0% when unused and 100% once spent."""
    assert budget_variance(Decimal("0"), Decimal("0")).percent_used == 0.0
    assert budget_variance(Decimal("0"), Decimal("10")).percent_used == 100.0
