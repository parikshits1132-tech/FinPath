"""Add financial goals with user-scoped row-level security.

Creates ``financial_goals`` for savings, retirement, education, home-purchase,
and debt-repayment targets. Additive and backward compatible: existing tables and
rows are untouched.

Revision ID: 0005_financial_goals
Revises: 0004_transfer_linkage
Create Date: 2026-12-01 12:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_financial_goals"
down_revision: str | Sequence[str] | None = "0004_transfer_linkage"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "financial_goals",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("goal_type", sa.Text(), nullable=False),
        sa.Column("target_amount", sa.Numeric(18, 4), nullable=False),
        sa.Column(
            "current_amount", sa.Numeric(18, 4), nullable=False, server_default=sa.text("0")
        ),
        sa.Column(
            "monthly_contribution",
            sa.Numeric(18, 4),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "currency", sa.String(3), nullable=False, server_default=sa.text("'INR'")
        ),
        sa.Column("target_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "goal_type IN ('emergency_fund','savings','retirement','education',"
            "'home_purchase','debt_repayment','other')",
            name="ck_financial_goals_type",
        ),
        sa.CheckConstraint("target_amount > 0", name="ck_financial_goals_target_pos"),
        sa.CheckConstraint(
            "current_amount >= 0", name="ck_financial_goals_current_nonneg"
        ),
        sa.CheckConstraint(
            "monthly_contribution >= 0", name="ck_financial_goals_contribution_nonneg"
        ),
        sa.CheckConstraint(
            "currency = 'INR'", name="ck_financial_goals_currency_inr"
        ),
    )
    op.create_index(
        "ix_financial_goals_user_created",
        "financial_goals",
        ["user_id", sa.text("created_at DESC")],
    )

    op.execute(
        "GRANT SELECT, INSERT, UPDATE, DELETE ON financial_goals TO finpath_app;"
    )
    op.execute("ALTER TABLE financial_goals ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE financial_goals FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY financial_goals_user_isolation ON financial_goals
            FOR ALL
            TO finpath_app
            USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
            WITH CHECK (
                user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid
            );
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS financial_goals_user_isolation ON financial_goals;")
    op.execute("ALTER TABLE financial_goals NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE financial_goals DISABLE ROW LEVEL SECURITY;")
    op.drop_index("ix_financial_goals_user_created", table_name="financial_goals")
    op.drop_table("financial_goals")
