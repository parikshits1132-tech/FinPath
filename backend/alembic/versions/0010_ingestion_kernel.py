"""Add the generic ingestion kernel: sources, staging rows, mapping profiles.

Revision ID: 0010_ingestion_kernel
Revises: 0009_investments
Create Date: 2026-12-04 10:00:00

The migration extends the existing ``import_batches`` and ``import_row_errors``
tables instead of introducing a parallel batch system. Existing statement
imports keep working: the new columns have safe defaults and ``account_id`` is
only relaxed to nullable for non-account datasets such as holdings.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0010_ingestion_kernel"
down_revision: str | Sequence[str] | None = "0009_investments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_DATASET_TYPES = (
    "transactions",
    "holdings",
    "assets",
    "liabilities",
    "balances",
    "market_prices",
    "exchange_rates",
    "economic_indicators",
)
_DATASET_CHECK = "dataset_type IN (" + ",".join(f"'{value}'" for value in _DATASET_TYPES) + ")"
_SOURCE_KIND_CHECK = (
    "source_kind IN ('file_upload','api','historical_file','synthetic','manual')"
)
_BATCH_STATUS_CHECK = (
    "status IN ('pending','processing','staged','validated','completed',"
    "'partial_failed','failed','cancelled')"
)

_SOURCES = [
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000001"),
        "code": "bank_csv",
        "name": "Bank CSV statement",
        "category": "bank_statement",
        "transport": "csv",
        "dataset_types": ["transactions"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000002"),
        "code": "indian_bank_csv",
        "name": "Indian bank CSV statement",
        "category": "bank_statement",
        "transport": "csv",
        "dataset_types": ["transactions"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000003"),
        "code": "credit_card_csv",
        "name": "Credit card CSV statement",
        "category": "credit_card",
        "transport": "csv",
        "dataset_types": ["transactions"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000004"),
        "code": "excel",
        "name": "Excel statement",
        "category": "bank_statement",
        "transport": "excel",
        "dataset_types": ["transactions"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000005"),
        "code": "broker_holdings",
        "name": "Broker holdings CSV",
        "category": "brokerage",
        "transport": "csv",
        "dataset_types": ["holdings"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000006"),
        "code": "mutual_fund_holdings",
        "name": "Mutual fund holdings CSV",
        "category": "mutual_fund",
        "transport": "csv",
        "dataset_types": ["holdings"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000007"),
        "code": "alpha_vantage",
        "name": "Alpha Vantage",
        "category": "market_data",
        "transport": "api",
        "dataset_types": ["market_prices", "exchange_rates"],
        "provider_name": "alpha_vantage",
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000008"),
        "code": "coingecko",
        "name": "CoinGecko",
        "category": "market_data",
        "transport": "api",
        "dataset_types": ["market_prices"],
        "provider_name": "coingecko",
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000009"),
        "code": "frankfurter",
        "name": "Frankfurter FX",
        "category": "market_data",
        "transport": "api",
        "dataset_types": ["exchange_rates"],
        "provider_name": "frankfurter",
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000010"),
        "code": "rbi_dbie",
        "name": "RBI Database on Indian Economy",
        "category": "economic",
        "transport": "csv",
        "dataset_types": ["economic_indicators"],
        "provider_name": "rbi",
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000011"),
        "code": "finpath_synthetic",
        "name": "FinPath synthetic demo data",
        "category": "synthetic",
        "transport": "synthetic",
        "dataset_types": [
            "transactions",
            "holdings",
            "assets",
            "liabilities",
            "market_prices",
        ],
        "provider_name": "finpath-synthetic",
        "is_enabled": True,
        "is_demo": True,
        "config": {},
        "schema_version": "1",
    },
]


def _grant(table: str, privileges: str) -> None:
    op.execute(f"GRANT {privileges} ON TABLE {table} TO finpath_app;")


def _sql_literal(value: object) -> str:
    """Render a trusted constant as a SQL literal for online/offline migrations."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _enable_user_rls(table: str) -> None:
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
    op.execute(
        f"""
        CREATE POLICY {table}_user_isolation ON {table}
            FOR ALL
            TO finpath_app
            USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
            WITH CHECK (
                user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            );
        """
    )


def upgrade() -> None:
    op.create_table(
        "data_sources",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("transport", sa.Text(), nullable=False),
        sa.Column(
            "dataset_types",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("provider_name", sa.Text(), nullable=True),
        sa.Column(
            "is_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "schema_version", sa.Text(), server_default=sa.text("'1'"), nullable=False
        ),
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
            "category IN ('bank_statement','credit_card','brokerage','mutual_fund',"
            "'market_data','economic','manual','synthetic')",
            name="ck_data_sources_category",
        ),
        sa.CheckConstraint(
            "transport IN ('csv','excel','api','json','synthetic')",
            name="ck_data_sources_transport",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_data_sources_code"),
    )
    op.create_index("ix_data_sources_category", "data_sources", ["category"])
    op.create_index("ix_data_sources_provider_name", "data_sources", ["provider_name"])

    # Seed before enabling row-level security. Sources are global reference
    # data; the application role receives read-only access. Explicit INSERT
    # statements keep the migration usable in Alembic offline (--sql) mode,
    # where JSONB list literals cannot be rendered by bulk_insert.
    for source in _SOURCES:
        op.execute(
            "INSERT INTO data_sources ("
            "id, code, name, category, transport, dataset_types, provider_name, "
            "is_enabled, is_demo, config, schema_version"
            ") VALUES ("
            f"{_sql_literal(str(source['id']))}::uuid, "
            f"{_sql_literal(source['code'])}, "
            f"{_sql_literal(source['name'])}, "
            f"{_sql_literal(source['category'])}, "
            f"{_sql_literal(source['transport'])}, "
            f"{_sql_literal(json.dumps(source['dataset_types']))}::jsonb, "
            f"{_sql_literal(source['provider_name'])}, "
            f"{_sql_literal(source['is_enabled'])}::boolean, "
            f"{_sql_literal(source['is_demo'])}::boolean, "
            f"{_sql_literal(json.dumps(source['config']))}::jsonb, "
            f"{_sql_literal(source['schema_version'])}"
            ");"
        )
    _grant("data_sources", "SELECT")

    # Explicit demo marker on users so synthetic personas can be isolated from
    # real accounts without relying on email-domain conventions.
    op.add_column(
        "users",
        sa.Column(
            "is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )

    op.add_column(
        "import_batches",
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_import_batches_source_id",
        "import_batches",
        "data_sources",
        ["source_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "import_batches",
        sa.Column(
            "dataset_type",
            sa.Text(),
            server_default=sa.text("'transactions'"),
            nullable=False,
        ),
    )
    op.add_column(
        "import_batches",
        sa.Column(
            "source_kind",
            sa.Text(),
            server_default=sa.text("'file_upload'"),
            nullable=False,
        ),
    )
    op.add_column(
        "import_batches", sa.Column("idempotency_key", sa.Text(), nullable=True)
    )
    op.add_column(
        "import_batches",
        sa.Column(
            "schema_version", sa.Text(), server_default=sa.text("'1'"), nullable=False
        ),
    )
    op.add_column(
        "import_batches",
        sa.Column(
            "is_demo", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "import_batches", sa.Column("staging_object_key", sa.Text(), nullable=True)
    )
    op.add_column(
        "import_batches",
        sa.Column(
            "finalized_rows", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
    )
    op.add_column(
        "import_batches",
        sa.Column(
            "skipped_rows", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
    )
    op.alter_column(
        "import_batches",
        "account_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=True,
    )
    op.drop_constraint("ck_import_batches_status", "import_batches", type_="check")
    op.create_check_constraint(
        "ck_import_batches_status", "import_batches", _BATCH_STATUS_CHECK
    )
    op.create_check_constraint(
        "ck_import_batches_dataset_type", "import_batches", _DATASET_CHECK
    )
    op.create_check_constraint(
        "ck_import_batches_source_kind", "import_batches", _SOURCE_KIND_CHECK
    )
    op.create_check_constraint(
        "ck_import_batches_idempotency_source",
        "import_batches",
        "idempotency_key IS NULL OR source_id IS NOT NULL",
    )
    op.create_index(
        "ix_import_batches_user_dataset_created",
        "import_batches",
        ["user_id", "dataset_type", sa.text("created_at DESC")],
    )
    op.create_index(
        "uq_import_batches_idempotency",
        "import_batches",
        ["user_id", "source_id", "dataset_type", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )

    op.create_table(
        "ingestion_staging_rows",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("batch_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("dataset_type", sa.Text(), nullable=False),
        sa.Column(
            "raw_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "normalized_payload",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("fingerprint", sa.String(64), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column(
            "status", sa.Text(), server_default=sa.text("'valid'"), nullable=False
        ),
        sa.Column(
            "errors",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("target_table", sa.Text(), nullable=True),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('valid','invalid','duplicate','committed','skipped')",
            name="ck_ingestion_staging_rows_status",
        ),
        sa.CheckConstraint(_DATASET_CHECK, name="ck_ingestion_staging_rows_dataset_type"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["batch_id"], ["import_batches.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_id", "row_number", name="uq_ingestion_staging_batch_row"),
    )
    op.create_index(
        "ix_ingestion_staging_user_batch_status",
        "ingestion_staging_rows",
        ["user_id", "batch_id", "status"],
    )
    op.create_index(
        "ix_ingestion_staging_fingerprint",
        "ingestion_staging_rows",
        ["user_id", "fingerprint"],
    )
    _grant("ingestion_staging_rows", "SELECT, INSERT, UPDATE, DELETE")
    _enable_user_rls("ingestion_staging_rows")

    op.add_column(
        "import_row_errors",
        sa.Column("staging_row_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_import_row_errors_staging_row_id",
        "import_row_errors",
        "ingestion_staging_rows",
        ["staging_row_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column(
        "import_row_errors",
        sa.Column(
            "dataset_type",
            sa.Text(),
            server_default=sa.text("'transactions'"),
            nullable=False,
        ),
    )
    op.add_column(
        "import_row_errors",
        sa.Column(
            "severity", sa.Text(), server_default=sa.text("'error'"), nullable=False
        ),
    )
    op.add_column("import_row_errors", sa.Column("rule_code", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_import_row_errors_severity",
        "import_row_errors",
        "severity IN ('error','warning','info')",
    )
    op.create_index(
        "ix_import_row_errors_staging_row",
        "import_row_errors",
        ["staging_row_id"],
    )

    op.create_table(
        "ingestion_mapping_profiles",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("dataset_type", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "mapping",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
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
        sa.CheckConstraint(_DATASET_CHECK, name="ck_ingestion_mapping_profiles_dataset_type"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["source_id"], ["data_sources.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_ingestion_mapping_profiles_user",
        "ingestion_mapping_profiles",
        ["user_id", "source_id", "dataset_type", "name", "version"],
        unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_ingestion_mapping_profiles_system",
        "ingestion_mapping_profiles",
        ["source_id", "dataset_type", "name", "version"],
        unique=True,
        postgresql_where=sa.text("user_id IS NULL"),
    )
    op.create_index(
        "ix_ingestion_mapping_profiles_lookup",
        "ingestion_mapping_profiles",
        ["source_id", "dataset_type"],
    )
    _grant("ingestion_mapping_profiles", "SELECT, INSERT, UPDATE, DELETE")
    op.execute("ALTER TABLE ingestion_mapping_profiles ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE ingestion_mapping_profiles FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY ingestion_mapping_profiles_select ON ingestion_mapping_profiles
            FOR SELECT
            TO finpath_app
            USING (
                user_id IS NULL
                OR user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            );
        """
    )
    op.execute(
        """
        CREATE POLICY ingestion_mapping_profiles_insert ON ingestion_mapping_profiles
            FOR INSERT
            TO finpath_app
            WITH CHECK (
                user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            );
        """
    )
    op.execute(
        """
        CREATE POLICY ingestion_mapping_profiles_update ON ingestion_mapping_profiles
            FOR UPDATE
            TO finpath_app
            USING (
                user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            )
            WITH CHECK (
                user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            );
        """
    )
    op.execute(
        """
        CREATE POLICY ingestion_mapping_profiles_delete ON ingestion_mapping_profiles
            FOR DELETE
            TO finpath_app
            USING (
                user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            );
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP POLICY IF EXISTS ingestion_mapping_profiles_delete "
        "ON ingestion_mapping_profiles;"
    )
    op.execute(
        "DROP POLICY IF EXISTS ingestion_mapping_profiles_update "
        "ON ingestion_mapping_profiles;"
    )
    op.execute(
        "DROP POLICY IF EXISTS ingestion_mapping_profiles_insert "
        "ON ingestion_mapping_profiles;"
    )
    op.execute(
        "DROP POLICY IF EXISTS ingestion_mapping_profiles_select "
        "ON ingestion_mapping_profiles;"
    )
    op.execute("ALTER TABLE ingestion_mapping_profiles NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE ingestion_mapping_profiles DISABLE ROW LEVEL SECURITY;")
    op.drop_index(
        "ix_ingestion_mapping_profiles_lookup",
        table_name="ingestion_mapping_profiles",
    )
    op.drop_index(
        "uq_ingestion_mapping_profiles_system",
        table_name="ingestion_mapping_profiles",
    )
    op.drop_index(
        "uq_ingestion_mapping_profiles_user",
        table_name="ingestion_mapping_profiles",
    )
    op.drop_table("ingestion_mapping_profiles")

    op.drop_index("ix_import_row_errors_staging_row", table_name="import_row_errors")
    op.drop_constraint(
        "ck_import_row_errors_severity", "import_row_errors", type_="check"
    )
    op.drop_column("import_row_errors", "rule_code")
    op.drop_column("import_row_errors", "severity")
    op.drop_column("import_row_errors", "dataset_type")
    op.drop_constraint(
        "fk_import_row_errors_staging_row_id",
        "import_row_errors",
        type_="foreignkey",
    )
    op.drop_column("import_row_errors", "staging_row_id")

    op.execute(
        "DROP POLICY IF EXISTS ingestion_staging_rows_user_isolation "
        "ON ingestion_staging_rows;"
    )
    op.execute("ALTER TABLE ingestion_staging_rows NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE ingestion_staging_rows DISABLE ROW LEVEL SECURITY;")
    op.drop_index(
        "ix_ingestion_staging_fingerprint",
        table_name="ingestion_staging_rows",
    )
    op.drop_index(
        "ix_ingestion_staging_user_batch_status",
        table_name="ingestion_staging_rows",
    )
    op.drop_table("ingestion_staging_rows")

    op.drop_index("uq_import_batches_idempotency", table_name="import_batches")
    op.drop_index(
        "ix_import_batches_user_dataset_created", table_name="import_batches"
    )
    op.drop_constraint(
        "ck_import_batches_idempotency_source", "import_batches", type_="check"
    )
    op.drop_constraint("ck_import_batches_source_kind", "import_batches", type_="check")
    op.drop_constraint("ck_import_batches_dataset_type", "import_batches", type_="check")
    op.drop_constraint("ck_import_batches_status", "import_batches", type_="check")
    op.execute(
        "UPDATE import_batches SET status = 'completed' "
        "WHERE status IN ('staged','validated')"
    )
    op.execute(
        "UPDATE import_batches SET status = 'failed' WHERE status = 'cancelled'"
    )
    op.create_check_constraint(
        "ck_import_batches_status",
        "import_batches",
        "status IN ('pending','processing','completed','partial_failed','failed')",
    )

    # Generic batches created after this migration are not valid under the old
    # account-bound schema. Downgrades are a development convenience only.
    op.execute("DELETE FROM import_batches WHERE account_id IS NULL")
    op.alter_column(
        "import_batches",
        "account_id",
        existing_type=postgresql.UUID(as_uuid=True),
        nullable=False,
    )

    op.drop_column("import_batches", "skipped_rows")
    op.drop_column("import_batches", "finalized_rows")
    op.drop_column("import_batches", "staging_object_key")
    op.drop_column("import_batches", "is_demo")
    op.drop_column("import_batches", "schema_version")
    op.drop_column("import_batches", "idempotency_key")
    op.drop_column("import_batches", "source_kind")
    op.drop_column("import_batches", "dataset_type")
    op.drop_constraint(
        "fk_import_batches_source_id", "import_batches", type_="foreignkey"
    )
    op.drop_column("import_batches", "source_id")

    op.drop_index("ix_data_sources_provider_name", table_name="data_sources")
    op.drop_index("ix_data_sources_category", table_name="data_sources")
    op.drop_table("data_sources")
    op.drop_column("users", "is_demo")
