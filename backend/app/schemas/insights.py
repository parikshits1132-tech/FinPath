"""Schemas for deterministic, evidence-backed insights."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel


class InsightRead(BaseModel):
    """A single grounded financial observation."""

    key: str
    category: str
    severity: str
    title: str
    message: str
    evidence: dict[str, str]


class InsightsRead(BaseModel):
    """Insight bundle for one reporting month."""

    period_month: date
    generated_at: datetime
    provider: str
    data_sources: list[str]
    insights: list[InsightRead]
