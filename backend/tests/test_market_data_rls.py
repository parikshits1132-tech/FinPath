"""Direct DB-level Row-Level Security test for asset_provider_mappings."""

from __future__ import annotations

from sqlalchemy import select

from app.db.models import AssetProviderMapping
from tests.conftest import open_rls_session, register_and_login


async def test_asset_provider_mapping_rls_isolation(client) -> None:
    user_a, _ = await register_and_login(client, "rlsa@example.com")
    user_b, _ = await register_and_login(client, "rlsb@example.com")

    # User A inserts a mapping.
    async with open_rls_session(user_a) as session:
        session.add(
            AssetProviderMapping(
                user_id=user_a,
                asset_symbol="INFY",
                asset_type="equity",
                provider="alpha_vantage",
                provider_asset_id="INFY",
            )
        )
        await session.flush()

    # User B's session must see zero rows even with no explicit user filter.
    async with open_rls_session(user_b) as session:
        rows = (
            await session.execute(select(AssetProviderMapping))
        ).scalars().all()
        assert rows == []

    # User A sees their own row.
    async with open_rls_session(user_a) as session:
        rows = (
            await session.execute(select(AssetProviderMapping))
        ).scalars().all()
        assert len(rows) == 1
        assert rows[0].asset_symbol == "INFY"