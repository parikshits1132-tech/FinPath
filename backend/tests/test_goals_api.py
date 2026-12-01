"""Integration tests for financial goals and projections."""

from __future__ import annotations

from datetime import date

from finpath_core.goals import add_months
from httpx import AsyncClient

from tests.conftest import register_and_login


async def test_goal_crud_and_projection(client: AsyncClient) -> None:
    """Goals are created, projected, updated to completion, and deleted."""
    _, headers = await register_and_login(client, "goals@example.com")

    created = await client.post(
        "/api/v1/goals",
        headers=headers,
        json={
            "name": "Emergency fund",
            "goal_type": "emergency_fund",
            "target_amount": "600000.0000",
            "current_amount": "150000.0000",
            "monthly_contribution": "25000.0000",
            "notes": "Six months of expenses",
        },
    )
    assert created.status_code == 201, created.text
    goal = created.json()
    assert goal["progress_percent"] == 25.0
    assert goal["remaining_amount"] == "450000.0000"
    assert goal["months_remaining"] == 18
    assert goal["projected_completion_date"] == add_months(date.today(), 18).isoformat()
    assert goal["is_complete"] is False
    assert goal["currency"] == "INR"

    listed = await client.get("/api/v1/goals", headers=headers)
    assert listed.status_code == 200
    assert [item["name"] for item in listed.json()] == ["Emergency fund"]

    updated = await client.patch(
        f"/api/v1/goals/{goal['id']}",
        headers=headers,
        json={"current_amount": "600000.0000", "notes": None},
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["is_complete"] is True
    assert body["progress_percent"] == 100.0
    assert body["months_remaining"] == 0
    assert body["notes"] is None

    assert (
        await client.delete(f"/api/v1/goals/{goal['id']}", headers=headers)
    ).status_code == 204
    assert (await client.get("/api/v1/goals", headers=headers)).json() == []


async def test_goal_validation(client: AsyncClient) -> None:
    """Targets must be positive; progress and contributions cannot be negative."""
    _, headers = await register_and_login(client, "goal-validation@example.com")

    for payload in (
        {
            "name": "Zero",
            "goal_type": "savings",
            "target_amount": "0",
        },
        {
            "name": "Negative progress",
            "goal_type": "savings",
            "target_amount": "1000",
            "current_amount": "-1",
        },
        {
            "name": "Negative contribution",
            "goal_type": "savings",
            "target_amount": "1000",
            "monthly_contribution": "-1",
        },
        {
            "name": "Unknown type",
            "goal_type": "holiday",
            "target_amount": "1000",
        },
    ):
        response = await client.post("/api/v1/goals", headers=headers, json=payload)
        assert response.status_code == 422, response.text

    assert (await client.get("/api/v1/goals", headers=headers)).json() == []


async def test_goals_are_isolated_between_users(client: AsyncClient) -> None:
    """Another user cannot read, update, or delete a goal."""
    _, headers_a = await register_and_login(client, "goal-owner@example.com")
    _, headers_b = await register_and_login(client, "goal-intruder@example.com")

    created = await client.post(
        "/api/v1/goals",
        headers=headers_a,
        json={
            "name": "Private goal",
            "goal_type": "education",
            "target_amount": "200000",
        },
    )
    assert created.status_code == 201, created.text
    goal_id = created.json()["id"]

    assert (await client.get("/api/v1/goals", headers=headers_b)).json() == []
    assert (
        await client.get(f"/api/v1/goals/{goal_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.patch(
            f"/api/v1/goals/{goal_id}", headers=headers_b, json={"current_amount": "1"}
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/goals/{goal_id}", headers=headers_b)
    ).status_code == 404
