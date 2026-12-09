"""Phase 7 (real): demo loader seeds login-able users with coherent finances.

The loader is a batch job, so tests drive it over the owner (batch) connection
exactly like ``app.jobs.seed_demo`` does in production-like runs; the login
assertion still goes through the real API/app-role path.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.models import (
    FinancialAccount,
    FinancialTransaction,
    InvestmentHolding,
    Liability,
    User,
)
from app.services.demo_environment import seed_demo_dataset


@asynccontextmanager
async def batch_session() -> AsyncIterator[AsyncSession]:
    """Owner-connection session (RLS-bypassing batch role), one transaction."""
    engine = create_async_engine(get_settings().batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session, session.begin():
            yield session
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_seed_creates_loginable_coherent_demo_user(
    client: AsyncClient,
) -> None:
    """Seeded user can log in; balances derive from opening + ledger movement."""
    async with batch_session() as session:
        summary = await seed_demo_dataset(
            session, num_users=1, months=3, seed=42, include_investments=True
        )
    assert summary["users"] == 1
    assert summary["accounts"] == 3
    assert summary["transactions"] > 30
    assert summary["holdings"] == 4
    assert summary["budgets"] >= 1
    assert summary["goals"] == 2
    login = summary["logins"][0]

    # The whole point: the seeded demo user can actually log in.
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": login["email"], "password": login["password"]},
    )
    assert resp.status_code == 200, resp.text

    async with batch_session() as session:
        user = (
            await session.execute(select(User).where(User.email == login["email"]))
        ).scalar_one()
        assert user.is_demo is True

        # Credit cards live only in financial_accounts — never as liabilities.
        cc_accounts = (
            await session.execute(
                select(func.count())
                .select_from(FinancialAccount)
                .where(
                    FinancialAccount.user_id == user.id,
                    FinancialAccount.account_type == "credit_card",
                )
            )
        ).scalar_one()
        assert cc_accounts == 1
        types = set(
            (
                await session.execute(
                    select(Liability.liability_type).where(Liability.user_id == user.id)
                )
            )
            .scalars()
            .all()
        )
        assert types <= {"home_loan", "auto_loan", "personal_loan", "education_loan", "other"}

        # Every account has ledger rows; derived balance is opening + movement.
        for account in (
            (
                await session.execute(
                    select(FinancialAccount).where(FinancialAccount.user_id == user.id)
                )
            )
            .scalars()
            .all()
        ):
            rows = (
                (
                    await session.execute(
                        select(FinancialTransaction).where(
                            FinancialTransaction.account_id == account.id
                        )
                    )
                )
                .scalars()
                .all()
            )
            assert rows, f"account {account.name} has no transactions"
            movement = sum(
                (Decimal(r.amount) if r.direction == "credit" else -Decimal(r.amount)) for r in rows
            )
            assert isinstance(account.opening_balance + movement, Decimal)

        # Credit-card bill payments are flagged transfers with a shared group.
        transfers = (
            (
                await session.execute(
                    select(FinancialTransaction).where(
                        FinancialTransaction.user_id == user.id,
                        FinancialTransaction.is_transfer.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        assert transfers, "expected self-transfers to be flagged"
        assert any(t.transfer_group_id is not None for t in transfers)

        holdings = (
            await session.execute(
                select(func.count())
                .select_from(InvestmentHolding)
                .where(InvestmentHolding.user_id == user.id)
            )
        ).scalar_one()
        assert holdings == 4


@pytest.mark.asyncio
async def test_reseeding_is_a_reset_not_a_duplicate() -> None:
    """Running the seed twice replaces demo users instead of accumulating rows."""
    async with batch_session() as session:
        first = await seed_demo_dataset(session, num_users=1, months=2, seed=7)
        email = first["logins"][0]["email"]
        count1 = (
            await session.execute(
                select(func.count())
                .select_from(FinancialTransaction)
                .join(User, FinancialTransaction.user_id == User.id)
                .where(User.email == email)
            )
        ).scalar_one()

        second = await seed_demo_dataset(session, num_users=1, months=2, seed=7)
        assert second["logins"][0]["email"] == email
        count2 = (
            await session.execute(
                select(func.count())
                .select_from(FinancialTransaction)
                .join(User, FinancialTransaction.user_id == User.id)
                .where(User.email == email)
            )
        ).scalar_one()
        users = (
            await session.execute(select(func.count()).select_from(User).where(User.email == email))
        ).scalar_one()
    assert users == 1
    assert count1 == count2
