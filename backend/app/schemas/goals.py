"""Schemas for financial goals and deterministic completion projections."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import Money

GoalType = Literal[
    "emergency_fund",
    "savings",
    "retirement",
    "education",
    "home_purchase",
    "debt_repayment",
    "other",
]


class GoalCreate(BaseModel):
    """Payload to create a financial goal."""

    name: str = Field(min_length=1, max_length=120)
    goal_type: GoalType
    target_amount: Money = Field(gt=0)
    current_amount: Money = Field(default=Decimal("0"), ge=0)
    monthly_contribution: Money = Field(default=Decimal("0"), ge=0)
    target_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)


class GoalUpdate(BaseModel):
    """Partial update; omitted fields keep their current value."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    goal_type: GoalType | None = None
    target_amount: Money | None = Field(default=None, gt=0)
    current_amount: Money | None = Field(default=None, ge=0)
    monthly_contribution: Money | None = Field(default=None, ge=0)
    target_date: date | None = None
    notes: str | None = Field(default=None, max_length=1000)


class GoalRead(BaseModel):
    """Goal enriched with progress and a projected completion date."""

    id: UUID
    name: str
    goal_type: GoalType
    target_amount: Money
    current_amount: Money
    monthly_contribution: Money
    remaining_amount: Money
    progress_percent: float
    months_remaining: int | None
    projected_completion_date: date | None
    is_complete: bool
    currency: str
    target_date: date | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
