"""Demo-data seeding job: load deterministic synthetic users into PostgreSQL.

Runnable standalone (``python -m app.jobs.seed_demo --users 1``) and via
``scripts/seed-demo.ps1``. Uses the RLS-bypassing batch connection like the
monthly snapshot job. Refuses to run when ENV=production: demo users must
never be mixed into a real deployment.

Prints the demo login(s) to stdout for the operator; passwords are the
generator's documented demo password, stored only as Argon2 hashes.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from typing import Any

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.services.demo_environment import seed_demo_dataset

logger = logging.getLogger("finpath.jobs.seed_demo")


async def run(
    *,
    num_users: int,
    months: int,
    seed: int,
    include_investments: bool,
    refresh_prices: bool = True,
) -> dict[str, Any]:
    """Seed the demo dataset inside one transaction; return the summary."""
    settings = get_settings()
    if settings.env == "production":
        raise RuntimeError("Refusing to seed demo data with ENV=production")
    engine = create_async_engine(settings.batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session, session.begin():
            return await seed_demo_dataset(
                session,
                num_users=num_users,
                months=months,
                seed=seed,
                include_investments=include_investments,
                refresh_prices=refresh_prices,
            )
    finally:
        await engine.dispose()


def main() -> int:
    """CLI entrypoint for demo seeding."""
    parser = argparse.ArgumentParser(description="Seed FinPath demo users/data")
    parser.add_argument("--users", type=int, default=1, help="Number of demo users (default 1)")
    parser.add_argument("--months", type=int, default=12, help="Months of history (default 12)")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic seed (default 42)")
    parser.add_argument(
        "--no-investments",
        action="store_true",
        help="Skip simulated holdings",
    )
    parser.add_argument(
        "--prices",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Fetch live provider quotes/FX/history after seeding (default: yes; "
        "use --no-prices for an offline seed)",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    summary = asyncio.run(
        run(
            num_users=args.users,
            months=args.months,
            seed=args.seed,
            include_investments=not args.no_investments,
            refresh_prices=args.prices,
        )
    )
    logins = summary.pop("logins", [])
    print(f"seed_demo: {summary}")
    for login in logins:
        print(f"  login: {login['email']}  password: {login['password']}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
