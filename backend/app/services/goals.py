"""Financial-goal CRUD with deterministic progress projections."""

from __future__ import annotations

from datetime import date
from typing import cast
from uuid import UUID

from finpath_core.goals import GoalProgress, goal_progress
from finpath_core.types import quantize_inr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FinancialGoal
from app.schemas.goals import GoalCreate, GoalRead, GoalType, GoalUpdate


def _progress(goal: FinancialGoal, *, as_of: date) -> GoalProgress:
    return goal_progress(
        goal.target_amount,
        goal.current_amount,
        goal.monthly_contribution,
        as_of=as_of,
    )


def _to_read(goal: FinancialGoal, *, as_of: date) -> GoalRead:
    progress = _progress(goal, as_of=as_of)
    return GoalRead(
        id=goal.id,
        name=goal.name,
        goal_type=cast(GoalType, goal.goal_type),
        target_amount=progress.target_amount,
        current_amount=progress.current_amount,
        monthly_contribution=progress.monthly_contribution,
        remaining_amount=progress.remaining_amount,
        progress_percent=progress.progress_percent,
        months_remaining=progress.months_remaining,
        projected_completion_date=progress.projected_completion_date,
        is_complete=progress.is_complete,
        currency=goal.currency,
        target_date=goal.target_date,
        notes=goal.notes,
        created_at=goal.created_at,
        updated_at=goal.updated_at,
    )


async def list_goals(
    session: AsyncSession, user_id: UUID, *, as_of: date | None = None
) -> list[GoalRead]:
    """Return the user's goals, newest first, with derived progress."""
    when = as_of or date.today()
    goals = (
        await session.execute(
            select(FinancialGoal)
            .where(FinancialGoal.user_id == user_id)
            .order_by(FinancialGoal.created_at.desc())
        )
    ).scalars()
    return [_to_read(goal, as_of=when) for goal in goals]


async def get_goal(
    session: AsyncSession, user_id: UUID, goal_id: UUID, *, as_of: date | None = None
) -> GoalRead | None:
    """Fetch one goal scoped to the current user."""
    goal = (
        await session.execute(
            select(FinancialGoal).where(
                FinancialGoal.id == goal_id,
                FinancialGoal.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if goal is None:
        return None
    return _to_read(goal, as_of=as_of or date.today())


async def create_goal(
    session: AsyncSession, user_id: UUID, payload: GoalCreate
) -> GoalRead:
    """Persist a new financial goal."""
    goal = FinancialGoal(
        user_id=user_id,
        name=payload.name.strip(),
        goal_type=payload.goal_type,
        target_amount=quantize_inr(payload.target_amount),
        current_amount=quantize_inr(payload.current_amount),
        monthly_contribution=quantize_inr(payload.monthly_contribution),
        target_date=payload.target_date,
        notes=(payload.notes or "").strip() or None,
    )
    session.add(goal)
    await session.flush()
    await session.refresh(goal)
    return _to_read(goal, as_of=date.today())


async def update_goal(
    session: AsyncSession, user_id: UUID, goal_id: UUID, payload: GoalUpdate
) -> GoalRead | None:
    """Apply a partial update, allowing target_date/notes to be cleared explicitly."""
    goal = (
        await session.execute(
            select(FinancialGoal).where(
                FinancialGoal.id == goal_id,
                FinancialGoal.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if goal is None:
        return None

    fields = payload.model_fields_set
    if "name" in fields and payload.name is not None:
        goal.name = payload.name.strip()
    if "goal_type" in fields and payload.goal_type is not None:
        goal.goal_type = payload.goal_type
    if "target_amount" in fields and payload.target_amount is not None:
        goal.target_amount = quantize_inr(payload.target_amount)
    if "current_amount" in fields and payload.current_amount is not None:
        goal.current_amount = quantize_inr(payload.current_amount)
    if "monthly_contribution" in fields and payload.monthly_contribution is not None:
        goal.monthly_contribution = quantize_inr(payload.monthly_contribution)
    if "target_date" in fields:
        goal.target_date = payload.target_date
    if "notes" in fields:
        goal.notes = (payload.notes or "").strip() or None

    await session.flush()
    await session.refresh(goal)
    return _to_read(goal, as_of=date.today())


async def delete_goal(session: AsyncSession, user_id: UUID, goal_id: UUID) -> bool:
    """Delete a goal owned by the current user."""
    goal = (
        await session.execute(
            select(FinancialGoal).where(
                FinancialGoal.id == goal_id,
                FinancialGoal.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if goal is None:
        return False
    await session.delete(goal)
    await session.flush()
    return True
