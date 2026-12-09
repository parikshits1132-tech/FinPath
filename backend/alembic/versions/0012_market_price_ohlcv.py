"""Add optional OHLCV columns to market price tables.

Revision ID: 0012_market_price_ohlcv
Revises: 0011_portfolio_record_sources
Create Date: 2026-12-09

Providers that report open/high/low/volume (Alpha Vantage time series, Twelve
Data, Finnhub candles) can now persist them alongside the canonical close
price. Columns are nullable: NULL means "provider did not report it" and is
never back-filled with estimates.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_market_price_ohlcv"
down_revision: str | Sequence[str] | None = "0011_portfolio_record_sources"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_COLUMNS = ("open_price", "high_price", "low_price", "volume")


def upgrade() -> None:
    for table in ("market_prices", "historical_market_prices"):
        for column in _COLUMNS:
            precision = (24, 4) if column == "volume" else (18, 4)
            op.add_column(table, sa.Column(column, sa.Numeric(*precision), nullable=True))


def downgrade() -> None:
    for table in ("market_prices", "historical_market_prices"):
        for column in _COLUMNS:
            op.drop_column(table, column)
