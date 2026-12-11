"""Add instrument exchange/provider status and per-holding demo provenance.

Revision ID: 0013_instrument_provenance
Revises: 0012_market_price_ohlcv
Create Date: 2026-12-11

Demo portfolios now use real security identities while keeping their
quantities and cost bases explicitly simulated. Two pieces of metadata make
that auditable without mixing it into price data:

* ``investment_instruments.exchange`` — listing venue (NASDAQ, BSE, AMFI, ...)
  so the UI can show where a symbol is actually traded.
* ``investment_instruments.provider_status`` — whether the mapped market-data
  provider has verified coverage (``active``), still needs verification
  (``unverified``), or cannot price it (``unavailable``).
* ``investment_holdings.is_simulated`` — true for demo positions whose quantity
  and cost basis were generated, independent of whether the instrument itself
  is real.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013_instrument_provenance"
down_revision: str | Sequence[str] | None = "0012_market_price_ohlcv"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "investment_instruments",
        sa.Column("exchange", sa.Text(), nullable=True),
    )
    op.add_column(
        "investment_instruments",
        sa.Column(
            "provider_status",
            sa.Text(),
            server_default=sa.text("'active'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_investment_instruments_provider_status",
        "investment_instruments",
        "provider_status IN ('active','unverified','unavailable')",
    )
    op.add_column(
        "investment_holdings",
        sa.Column(
            "is_simulated",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("investment_holdings", "is_simulated")
    op.drop_constraint(
        "ck_investment_instruments_provider_status",
        "investment_instruments",
        type_="check",
    )
    op.drop_column("investment_instruments", "provider_status")
    op.drop_column("investment_instruments", "exchange")
