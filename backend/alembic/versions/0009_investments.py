"""Add investment holdings, targets, refresh runs, and economic indicators.

Revision ID: 0009_investments
Revises: 0008_market_data_rls
Create Date: 2026-12-03 09:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0009_investments"
down_revision: str | Sequence[str] | None = "0008_market_data_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_USER_SCOPED_TABLES = (
    "investment_holdings",
    "portfolio_targets",
    "market_data_refresh_runs",
)


def upgrade() -> None:
    # Historical ingestion must be idempotent. Remove any pre-existing
    # duplicates before enforcing the unique observation key.
    op.execute(
        """
        DELETE FROM historical_market_prices a
        USING historical_market_prices b
        WHERE a.id > b.id
          AND a.asset_symbol = b.asset_symbol
          AND a.asset_type = b.asset_type
          AND a.provider = b.provider
          AND a.observation_timestamp = b.observation_timestamp;
        """
    )
    op.create_unique_constraint(
        "uq_historical_market_prices_observation",
        "historical_market_prices",
        ["asset_symbol", "asset_type", "provider", "observation_timestamp"],
    )

    op.create_table(
        "investment_instruments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("asset_type", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_asset_id", sa.Text(), nullable=True),
        sa.Column("quote_currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column("isin", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "asset_type IN ('equity','etf','mutual_fund','crypto','forex')",
            name="ck_investment_instruments_asset_type",
        ),
        sa.CheckConstraint(
            "asset_type <> 'crypto' OR provider_asset_id IS NOT NULL",
            name="ck_investment_instruments_crypto_provider_id",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "symbol",
            "asset_type",
            "provider",
            name="uq_investment_instruments_symbol_type_provider",
        ),
    )
    op.create_index(
        "ix_investment_instruments_asset_type",
        "investment_instruments",
        ["asset_type"],
    )
    op.create_index(
        "ix_investment_instruments_provider_asset",
        "investment_instruments",
        ["provider", "provider_asset_id"],
    )

    op.create_table(
        "investment_holdings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("instrument_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("quantity", sa.Numeric(24, 8), nullable=False),
        sa.Column("average_cost_per_unit", sa.Numeric(20, 6), nullable=False),
        sa.Column("cost_currency", sa.String(3), nullable=False),
        sa.Column("purchased_at", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("quantity > 0", name="ck_investment_holdings_quantity_pos"),
        sa.CheckConstraint(
            "average_cost_per_unit >= 0",
            name="ck_investment_holdings_cost_nonneg",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_investment_holdings_user_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["instrument_id"],
            ["investment_instruments.id"],
            name="fk_investment_holdings_instrument_id",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "instrument_id",
            name="uq_investment_holdings_user_instrument",
        ),
    )
    op.create_index("ix_investment_holdings_user", "investment_holdings", ["user_id"])
    op.create_index("ix_investment_holdings_instrument", "investment_holdings", ["instrument_id"])

    op.create_table(
        "portfolio_targets",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("asset_type", sa.Text(), nullable=False),
        sa.Column("target_weight", sa.Numeric(7, 4), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "asset_type IN ('equity','etf','mutual_fund','crypto','forex')",
            name="ck_portfolio_targets_asset_type",
        ),
        sa.CheckConstraint(
            "target_weight >= 0 AND target_weight <= 100",
            name="ck_portfolio_targets_weight_range",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_portfolio_targets_user_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "asset_type", name="uq_portfolio_targets_user_asset_type"),
    )

    op.create_table(
        "market_data_refresh_runs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("total", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("success_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("failure_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "detail",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "scope IN ('manual','scheduled')",
            name="ck_market_data_refresh_runs_scope",
        ),
        sa.CheckConstraint(
            "status IN ('running','success','partial','failed','skipped')",
            name="ck_market_data_refresh_runs_status",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name="fk_market_data_refresh_runs_user_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_market_data_refresh_runs_user_started",
        "market_data_refresh_runs",
        ["user_id", sa.text("started_at DESC")],
    )
    op.create_index(
        "uq_market_data_refresh_runs_running",
        "market_data_refresh_runs",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'running'"),
    )

    op.create_table(
        "economic_indicators",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("dataset_id", sa.Text(), nullable=False),
        sa.Column("indicator_code", sa.Text(), nullable=False),
        sa.Column("indicator_name", sa.Text(), nullable=False),
        sa.Column("unit", sa.Text(), nullable=False),
        sa.Column("frequency", sa.Text(), nullable=False),
        sa.Column("observation_date", sa.Date(), nullable=False),
        sa.Column("value", sa.Numeric(24, 6), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column(
            "retrieved_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "dataset_id",
            "indicator_code",
            "observation_date",
            name="uq_economic_indicators_dataset_code_date",
        ),
    )
    op.create_index(
        "ix_economic_indicators_code_date",
        "economic_indicators",
        ["indicator_code", sa.text("observation_date DESC")],
    )

    for table in (
        "investment_instruments",
        "investment_holdings",
        "portfolio_targets",
        "market_data_refresh_runs",
        "economic_indicators",
    ):
        op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table} TO finpath_app;")

    for table in _USER_SCOPED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {table}_user_isolation ON {table}
                FOR ALL
                TO finpath_app
                USING (
                    user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                )
                WITH CHECK (
                    user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
                );
            """
        )


def downgrade() -> None:
    for table in _USER_SCOPED_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_user_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    for table in (
        "economic_indicators",
        "market_data_refresh_runs",
        "portfolio_targets",
        "investment_holdings",
        "investment_instruments",
    ):
        op.execute(f"REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLE {table} FROM finpath_app;")

    op.drop_index("ix_economic_indicators_code_date", table_name="economic_indicators")
    op.drop_table("economic_indicators")
    op.drop_index(
        "uq_market_data_refresh_runs_running",
        table_name="market_data_refresh_runs",
    )
    op.drop_index(
        "ix_market_data_refresh_runs_user_started",
        table_name="market_data_refresh_runs",
    )
    op.drop_table("market_data_refresh_runs")
    op.drop_table("portfolio_targets")
    op.drop_index("ix_investment_holdings_instrument", table_name="investment_holdings")
    op.drop_index("ix_investment_holdings_user", table_name="investment_holdings")
    op.drop_table("investment_holdings")
    op.drop_index(
        "ix_investment_instruments_provider_asset",
        table_name="investment_instruments",
    )
    op.drop_index(
        "ix_investment_instruments_asset_type",
        table_name="investment_instruments",
    )
    op.drop_table("investment_instruments")
    op.drop_constraint(
        "uq_historical_market_prices_observation",
        "historical_market_prices",
        type_="unique",
    )
