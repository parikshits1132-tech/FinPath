"""Grant privileges on market data tables and enable RLS on user-scoped mappings.

Revision ID: 0008_market_data_rls
Revises: 0007_market_data
Create Date: 2026-12-02 13:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0008_market_data_rls"
down_revision: str | Sequence[str] | None = "0007_market_data"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Tables created in 0007 were added after 0002 granted privileges, so the
# non-superuser application role has no access to them yet.
_MARKET_DATA_TABLES = (
    "market_prices",
    "historical_market_prices",
    "exchange_rates",
    "asset_provider_mappings",
    "provider_config",
)


def upgrade() -> None:
    for table in _MARKET_DATA_TABLES:
        op.execute(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table} TO finpath_app;"
        )

    # asset_provider_mappings is user-scoped and must enforce the same isolation
    # as every other user table (see 0002_rls_policies).
    op.execute("ALTER TABLE asset_provider_mappings ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE asset_provider_mappings FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY asset_provider_mappings_user_isolation ON asset_provider_mappings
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
    op.execute(
        "DROP POLICY IF EXISTS asset_provider_mappings_user_isolation "
        "ON asset_provider_mappings;"
    )
    op.execute("ALTER TABLE asset_provider_mappings NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE asset_provider_mappings DISABLE ROW LEVEL SECURITY;")

    for table in _MARKET_DATA_TABLES:
        op.execute(
            f"REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLE {table} FROM finpath_app;"
        )