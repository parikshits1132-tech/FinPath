"""Tests for Phase 7 Demo Environment Seeding."""

from __future__ import annotations

import pytest
from app.services.demo_environment import DemoEnvironmentService
from tests.conftest import open_rls_session


@pytest.mark.asyncio
async def test_demo_environment_creation_and_reset() -> None:
    """Test creating and resetting a synthetic demo user."""
    async with open_rls_session(None) as session:
        service = DemoEnvironmentService(session)
        user = await service.seed_demo_user(seed=999, email_prefix="testdemo")
        assert user is not None
        assert user.email == "testdemo_999@finpath.demo"
        assert user.base_currency == "INR"

        # Re-running should successfully reset and re-create without unique constraint errors
        user_reset = await service.seed_demo_user(seed=999, email_prefix="testdemo")
        assert user_reset is not None
        assert user_reset.email == "testdemo_999@finpath.demo"
