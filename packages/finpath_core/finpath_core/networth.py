"""Decimal-safe net worth composition and 12-month trend maths.

Net worth is assembled from four independent, already-deduplicated totals:

* ``accounts_cash_total`` — positive derived balances across the user's accounts.
* ``accounts_debt_total`` — the owed (negative) portion of those same accounts.
* ``assets_total`` — non-market asset valuations (``assets`` table).
* ``liabilities_total`` — term liabilities (``liabilities`` table).

Credit cards live only in ``financial_accounts`` (``account_type = 'credit_card'``)
and the ``liabilities`` table rejects ``credit_card``, so a card balance can only
ever reach ``accounts_debt_total`` and is never double counted in
``liabilities_total``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from finpath_core.types import quantize_inr


@dataclass(frozen=True)
class NetWorthResult:
    """Fully composed net worth totals for one month."""

    accounts_cash_total: Decimal
    accounts_debt_total: Decimal
    assets_total: Decimal
    liabilities_total: Decimal
    total_assets: Decimal
    total_liabilities: Decimal
    net_worth: Decimal
    breakdown: dict[str, str]

    @property
    def is_negative(self) -> bool:
        """Return whether liabilities exceed assets."""
        return self.net_worth < 0


def split_account_balances(
    balances: Iterable[Decimal],
) -> tuple[Decimal, Decimal]:
    """Split derived account balances into positive cash and owed debt.

    Each balance contributes exactly once: a positive balance adds to cash, a
    negative balance adds its magnitude to debt. This mirrors the MVP invariant
    "positive balances in assets, ``abs(min(balance, 0))`` in liabilities".
    """
    cash = Decimal("0")
    debt = Decimal("0")
    for balance in balances:
        amount = quantize_inr(Decimal(balance))
        if amount >= 0:
            cash += amount
        else:
            debt += -amount
    return quantize_inr(cash), quantize_inr(debt)


def compose_net_worth(
    *,
    accounts_cash_total: Decimal,
    accounts_debt_total: Decimal,
    assets_total: Decimal,
    liabilities_total: Decimal,
) -> NetWorthResult:
    """Assemble the four component totals into a consistent net worth snapshot."""
    cash = quantize_inr(Decimal(accounts_cash_total))
    debt = quantize_inr(Decimal(accounts_debt_total))
    assets = quantize_inr(Decimal(assets_total))
    liabilities = quantize_inr(Decimal(liabilities_total))

    total_assets = quantize_inr(cash + assets)
    total_liabilities = quantize_inr(debt + liabilities)
    net_worth = quantize_inr(total_assets - total_liabilities)

    return NetWorthResult(
        accounts_cash_total=cash,
        accounts_debt_total=debt,
        assets_total=assets,
        liabilities_total=liabilities,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        net_worth=net_worth,
        breakdown={
            "accounts_cash_total": format(cash, "f"),
            "accounts_debt_total": format(debt, "f"),
            "assets_total": format(assets, "f"),
            "liabilities_total": format(liabilities, "f"),
        },
    )


@dataclass(frozen=True)
class NetWorthTrend:
    """Month-over-month movement across a snapshot series."""

    start_month: date
    end_month: date
    start_net_worth: Decimal
    end_net_worth: Decimal
    change_amount: Decimal
    change_percent: float
    months: int

    @property
    def is_growth(self) -> bool:
        """Return whether net worth grew over the window."""
        return self.change_amount > 0


def net_worth_trend(points: list[tuple[date, Decimal]]) -> NetWorthTrend | None:
    """Summarise a chronologically ordered ``(month, net_worth)`` series.

    Returns ``None`` when fewer than two points are available.
    """
    if len(points) < 2:
        return None
    ordered = sorted(points, key=lambda point: point[0])
    start_month, start_value = ordered[0]
    end_month, end_value = ordered[-1]
    start = quantize_inr(Decimal(start_value))
    end = quantize_inr(Decimal(end_value))
    change = quantize_inr(end - start)
    if start == 0:
        percent = 0.0 if end == 0 else 100.0
    else:
        percent = round(float((change / start) * Decimal(100)), 2)
    return NetWorthTrend(
        start_month=start_month,
        end_month=end_month,
        start_net_worth=start,
        end_net_worth=end,
        change_amount=change,
        change_percent=percent,
        months=len(ordered),
    )
