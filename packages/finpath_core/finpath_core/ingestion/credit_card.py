"""Credit-card statement ingestion.

Credit-card exports reuse the bank-statement shape but not its sign convention:
purchases are usually published as positive amounts and payments/refunds as
negative amounts. This connector therefore delegates to the shared CSV engine with
credit-card aliases and an explicit positive-is-debit amount convention.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from finpath_core.ingestion.bank_csv import ParseResult, parse_bank_csv
from finpath_core.ingestion.schema import ColumnMapping
from finpath_core.types import INR


def parse_credit_card_csv(
    data: bytes,
    *,
    mapping: ColumnMapping | Mapping[str, Any] | None = None,
    currency: str = INR,
) -> ParseResult:
    """Parse a credit-card statement CSV into canonical ledger rows.

    A purchase is a ``debit`` because it increases the amount owed, matching
    FinPath's signed credit-card account balance. A payment or refund is a
    ``credit`` because it reduces the amount owed.
    """
    result = parse_bank_csv(
        data,
        mapping=mapping,
        currency=currency,
        signed_amount_direction="positive_debit",
    )
    return replace(
        result,
        warnings=[
            *result.warnings,
            "Credit-card import: purchases map to debit (amount owed) and "
            "payments/refunds map to credit.",
        ],
    )


__all__ = ["parse_credit_card_csv"]
