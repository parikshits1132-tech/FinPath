"""Seed data sources for asset, liability, and balance record imports.

Phase 5 of the ingestion plan adds three keyed-record datasets to the generic
kernel: non-market assets, term liabilities, and account opening balances.
Each dataset needs a ``data_sources`` catalog entry so import batches carry
source lineage and the pipeline's parser-to-source resolution succeeds.
"""

from __future__ import annotations

import json
import uuid

from alembic import op

revision = "0011_portfolio_record_sources"
down_revision = "0010_ingestion_kernel"
branch_labels = None
depends_on = None

_SOURCES = [
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000012"),
        "code": "assets_csv",
        "name": "Non-market assets file",
        "category": "manual",
        "transport": "csv",
        "dataset_types": ["assets"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000013"),
        "code": "liabilities_csv",
        "name": "Term liabilities file",
        "category": "manual",
        "transport": "csv",
        "dataset_types": ["liabilities"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
    {
        "id": uuid.UUID("00000000-0000-4000-8000-000000000014"),
        "code": "balances_csv",
        "name": "Account opening balances file",
        "category": "manual",
        "transport": "csv",
        "dataset_types": ["balances"],
        "provider_name": None,
        "is_enabled": True,
        "is_demo": False,
        "config": {},
        "schema_version": "1",
    },
]


def _sql_literal(value: object) -> str:
    """Render a trusted constant as a SQL literal for online/offline migrations."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def upgrade() -> None:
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


def downgrade() -> None:
    # Import batches referencing these sources keep their lineage via the
    # ondelete SET NULL foreign key.
    op.execute(
        "DELETE FROM data_sources WHERE code IN "
        "('assets_csv', 'liabilities_csv', 'balances_csv');"
    )
