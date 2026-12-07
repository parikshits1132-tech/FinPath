"""Repository for historical economic indicators such as RBI DBIE datasets."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EconomicIndicator


@dataclass(frozen=True)
class IndicatorObservation:
    """One normalised historical observation from a public dataset."""

    dataset_id: str
    indicator_code: str
    indicator_name: str
    unit: str
    frequency: str
    observation_date: date
    value: Decimal
    provider: str = "rbi_dbief"
    retrieved_at: datetime | None = None


class EconomicIndicatorRepository:
    """Idempotent persistence for economic indicator observations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def upsert(
        self, observation: IndicatorObservation
    ) -> EconomicIndicator:
        stmt = select(EconomicIndicator).where(
            EconomicIndicator.dataset_id == observation.dataset_id,
            EconomicIndicator.indicator_code == observation.indicator_code,
            EconomicIndicator.observation_date == observation.observation_date,
        )
        existing = (await self.session.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            existing.indicator_name = observation.indicator_name
            existing.unit = observation.unit
            existing.frequency = observation.frequency
            existing.value = observation.value
            existing.provider = observation.provider
            if observation.retrieved_at is not None:
                existing.retrieved_at = observation.retrieved_at
            await self.session.flush()
            await self.session.refresh(existing)
            return existing

        row = EconomicIndicator(
            dataset_id=observation.dataset_id,
            indicator_code=observation.indicator_code,
            indicator_name=observation.indicator_name,
            unit=observation.unit,
            frequency=observation.frequency,
            observation_date=observation.observation_date,
            value=observation.value,
            provider=observation.provider,
            **(
                {"retrieved_at": observation.retrieved_at}
                if observation.retrieved_at is not None
                else {}
            ),
        )
        self.session.add(row)
        await self.session.flush()
        await self.session.refresh(row)
        return row

    async def list(
        self, *, indicator_code: str | None = None, limit: int = 500
    ) -> list[EconomicIndicator]:
        stmt = select(EconomicIndicator)
        if indicator_code:
            stmt = stmt.where(EconomicIndicator.indicator_code == indicator_code)
        stmt = stmt.order_by(
            EconomicIndicator.indicator_code,
            EconomicIndicator.observation_date.desc(),
        ).limit(max(1, min(limit, 2000)))
        return list((await self.session.execute(stmt)).scalars().all())
