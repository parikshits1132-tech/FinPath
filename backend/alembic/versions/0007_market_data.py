"""Add market data tables.

Revision ID: 0007_market_data
Revises: 0006_import_provenance
Create Date: 2026-12-02 12:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_market_data"
down_revision: str | Sequence[str] | None = "0006_import_provenance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("assets", sa.Column("asset_symbol", sa.Text(), nullable=True))
    op.add_column("assets", sa.Column("asset_type", sa.Text(), nullable=True))
    op.add_column("assets", sa.Column("isin", sa.Text(), nullable=True))
    op.create_index("ix_assets_user_symbol", "assets", ["user_id", "asset_symbol"])

    op.create_table(
        "market_prices",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("asset_symbol", sa.Text(), nullable=False),
        sa.Column("asset_type", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_asset_id", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(18, 4), nullable=False),
        sa.Column("quote_currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column("market_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("data_status", sa.Text(), server_default=sa.text("'live'"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("price > 0", name="ck_market_prices_price_pos"),
        sa.CheckConstraint(
            "data_status IN ('live','stale','unavailable','error')",
            name="ck_market_prices_data_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "asset_symbol",
            "asset_type",
            "provider",
            name="uq_market_prices_symbol_type_provider",
        ),
    )
    op.create_index("ix_market_prices_symbol_type", "market_prices", ["asset_symbol", "asset_type"])
    op.create_index("ix_market_prices_retrieved_at", "market_prices", ["retrieved_at"])

    op.create_table(
        "historical_market_prices",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("asset_symbol", sa.Text(), nullable=False),
        sa.Column("asset_type", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("price", sa.Numeric(18, 4), nullable=False),
        sa.Column("quote_currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column("observation_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_frequency", sa.Text(), server_default=sa.text("'daily'"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("price > 0", name="ck_historical_market_prices_price_pos"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_historical_market_prices_symbol_type_ts",
        "historical_market_prices",
        ["asset_symbol", "asset_type", "observation_timestamp"],
    )

    op.create_table(
        "exchange_rates",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("base_currency", sa.String(3), nullable=False),
        sa.Column("quote_currency", sa.String(3), nullable=False),
        sa.Column("exchange_rate", sa.Numeric(18, 6), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("rate_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "retrieved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("exchange_rate > 0", name="ck_exchange_rates_rate_pos"),
        sa.CheckConstraint(
            "base_currency != quote_currency",
            name="ck_exchange_rates_base_not_quote",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "base_currency",
            "quote_currency",
            "rate_timestamp",
            name="uq_exchange_rates_base_quote_ts",
        ),
    )
    op.create_index(
        "ix_exchange_rates_base_quote_ts",
        "exchange_rates",
        ["base_currency", "quote_currency", "rate_timestamp"],
    )

    op.create_table(
        "asset_provider_mappings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("internal_asset_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("asset_symbol", sa.Text(), nullable=False),
        sa.Column("asset_type", sa.Text(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_asset_id", sa.Text(), nullable=True),
        sa.Column("provider_symbol", sa.Text(), nullable=True),
        sa.Column("mapping_status", sa.Text(), server_default=sa.text("'active'"), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "mapping_status IN ('active','inactive','unverified','error')",
            name="ck_asset_provider_mappings_status",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_asset_provider_mappings_user_id", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["internal_asset_id"],
            ["assets.id"],
            name="fk_asset_provider_mappings_internal_asset_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "asset_symbol",
            "asset_type",
            "provider",
            name="uq_asset_provider_mappings_user_symbol_type_provider",
        ),
    )
    op.create_index(
        "ix_asset_provider_mappings_user_symbol",
        "asset_provider_mappings",
        ["user_id", "asset_symbol", "asset_type"],
    )
    op.create_index(
        "ix_asset_provider_mappings_provider_id",
        "asset_provider_mappings",
        ["provider", "provider_asset_id"],
    )

    op.create_table(
        "provider_config",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("provider_name", sa.Text(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("rate_limit_per_minute", sa.Integer(), nullable=True),
        sa.Column("rate_limit_per_day", sa.Integer(), nullable=True),
        sa.Column("last_successful_fetch", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_failed_fetch", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failure_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_name", name="uq_provider_config_provider_name"),
    )


def downgrade() -> None:
    op.drop_table("provider_config")
    op.drop_index("ix_asset_provider_mappings_provider_id", table_name="asset_provider_mappings")
    op.drop_index("ix_asset_provider_mappings_user_symbol", table_name="asset_provider_mappings")
    op.drop_table("asset_provider_mappings")
    op.drop_index("ix_exchange_rates_base_quote_ts", table_name="exchange_rates")
    op.drop_table("exchange_rates")
    op.drop_index(
        "ix_historical_market_prices_symbol_type_ts", table_name="historical_market_prices"
    )
    op.drop_table("historical_market_prices")
    op.drop_index("ix_market_prices_retrieved_at", table_name="market_prices")
    op.drop_index("ix_market_prices_symbol_type", table_name="market_prices")
    op.drop_table("market_prices")
    op.drop_index("ix_assets_user_symbol", table_name="assets")
    op.drop_column("assets", "isin")
    op.drop_column("assets", "asset_type")
    op.drop_column("assets", "asset_symbol")
