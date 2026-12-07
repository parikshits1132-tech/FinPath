"""Add import provenance metadata and ingestion query indexes.

Additive and backward compatible: the new ``source_metadata`` column is nullable
and existing import batches are untouched. The indexes support the import history
filter, per-batch ledger lookups, and row-error review.

Revision ID: 0006_import_provenance
Revises: 0005_financial_goals
Create Date: 2026-12-02 12:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_import_provenance"
down_revision: str | Sequence[str] | None = "0005_financial_goals"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "import_batches",
        sa.Column("source_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index(
        "ix_import_batches_account_created",
        "import_batches",
        ["account_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_import_row_errors_batch_row",
        "import_row_errors",
        ["user_id", "import_batch_id", "row_number"],
    )
    op.create_index(
        "ix_financial_tx_user_batch",
        "financial_transactions",
        ["user_id", "import_batch_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_financial_tx_user_batch", table_name="financial_transactions")
    op.drop_index("ix_import_row_errors_batch_row", table_name="import_row_errors")
    op.drop_index("ix_import_batches_account_created", table_name="import_batches")
    op.drop_column("import_batches", "source_metadata")
