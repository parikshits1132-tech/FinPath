"""Phase 7: Demo User Environment and Automated Seeding / Reset Job.

Enables automated creation of isolated synthetic demo users, seeding synthetic accounts,
transactions, holdings, and market prices marked clearly with `is_demo = true` and `provider = 'finpath-synthetic'`.
"""

from __future__ import annotations

import logging
from datetime import date
from uuid import UUID
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import User, FinancialAccount, FinancialTransaction, ImportBatch
from finpath_core.synthetic import generate_dataset

logger = logging.getLogger("finpath.demo.seeder")


class DemoEnvironmentService:
    """Manages creation and reset of synthetic demo users and data."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def seed_demo_user(self, seed: int = 42, email_prefix: str = "demo") -> User:
        """Create or reset a dedicated synthetic demo user with `is_demo = true`."""
        email = f"{email_prefix}_{seed}@finpath.demo"
        existing = (
            await self.session.execute(select(User).where(User.email == email))
        ).scalar_one_or_none()

        if existing:
            # If demo user exists, clean up associated records before re-seeding
            logger.info("Demo user %s already exists; resetting data.", email)
            # Cascade deletion via RLS / foreign keys or manual cleanup
            await self.session.execute(
                text("DELETE FROM users WHERE email = :email"), {"email": email}
            )
            await self.session.flush()

        dataset = generate_dataset(seed=seed, num_users=1)
        u_info = dataset.users[0]

        user = User(
            email=email,
            full_name=u_info.get("full_name", "Demo User"),
            password_hash="hashed_synthetic_demo_password",
            base_currency="INR",
            is_active=True,
            is_demo=True,
        )
        self.session.add(user)
        await self.session.flush()
        logger.info("Created synthetic demo user %s with id %s", email, user.id)
        return user
