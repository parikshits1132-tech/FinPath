"""Add transfer group linkage to the transaction ledger.

Adds a nullable ``transfer_group_id`` to ``financial_transactions`` so the debit and
credit legs of an account-to-account transfer can be linked as one logical movement.
Both legs share a single group id; grouping is additive and does not affect existing
rows (all existing values default to ``NULL`` = unlinked).

Revision ID: 0004_transfer_linkage
Revises: 0003_seed_system_categories
Create Date: 2026-12-01 09:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_transfer_linkage"
down_revision: str | Sequence[str] | None = "0003_seed_system_categories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "financial_transactions",
        sa.Column("transfer_group_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index(
        "ix_financial_tx_user_transfer_group",
        "financial_transactions",
        ["user_id", "transfer_group_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_financial_tx_user_transfer_group", table_name="financial_transactions"
    )
    op.drop_column("financial_transactions", "transfer_group_id")
