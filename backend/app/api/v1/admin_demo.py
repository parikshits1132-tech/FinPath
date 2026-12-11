"""Admin demo-data endpoints (spec §11, Phase 8).

Generation runs as a tracked background job so HTTP requests never block on a
large seed; reset deletes only ``is_demo`` users. Guarded to non-production
environments: demo data must never be generated into a real deployment.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.models import User
from app.services.demo_environment import reset_demo_users, seed_demo_dataset

logger = logging.getLogger("finpath.admin.demo_data")

router = APIRouter(prefix="/admin/demo-data", tags=["admin-demo-data"])

_MAX_USERS_PER_JOB = 500


class DemoGenerateRequest(BaseModel):
    users: int = Field(default=1, ge=1, le=_MAX_USERS_PER_JOB)
    months: int = Field(default=12, ge=1, le=36)
    seed: int = 42
    include_investments: bool = True
    refresh_prices: bool = True


class DemoJobRead(BaseModel):
    job_id: UUID
    status: str  # running | completed | failed
    summary: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None


_JOBS: dict[UUID, DemoJobRead] = {}


def _require_dev_environment(user: User) -> None:
    if get_settings().env == "production":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo data operations are disabled in production",
        )


async def _run_generate(job_id: UUID, payload: DemoGenerateRequest) -> None:
    job = _JOBS[job_id]
    engine = create_async_engine(get_settings().batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session, session.begin():
            summary = await seed_demo_dataset(
                session,
                num_users=payload.users,
                months=payload.months,
                seed=payload.seed,
                include_investments=payload.include_investments,
                refresh_prices=payload.refresh_prices,
            )
        job.status = "completed"
        job.summary = {k: v for k, v in summary.items() if k != "logins"}
        job.summary["logins"] = summary.get("logins", [])
    except Exception as exc:  # noqa: BLE001 - recorded on the job, surfaced via GET
        logger.exception("Demo generation job %s failed", job_id)
        job.status = "failed"
        job.error = str(exc)
    finally:
        job.finished_at = datetime.now(UTC)
        await engine.dispose()


@router.post(
    "/generate",
    response_model=DemoJobRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Start a tracked demo-data generation job",
)
async def generate_demo_data(
    payload: DemoGenerateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
) -> DemoJobRead:
    _require_dev_environment(current_user)
    if any(job.status == "running" for job in _JOBS.values()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A demo-data job is already running",
        )
    job = DemoJobRead(job_id=uuid4(), status="running", created_at=datetime.now(UTC))
    _JOBS[job.job_id] = job
    asyncio.create_task(_run_generate(job.job_id, payload))
    return job


@router.get(
    "/jobs/{job_id}",
    response_model=DemoJobRead,
    summary="Poll a demo-data generation job",
)
async def get_demo_job(
    job_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
) -> DemoJobRead:
    _require_dev_environment(current_user)
    job = _JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo-data job not found")
    return job


@router.post("/reset", summary="Delete all demo (is_demo) users and their data")
async def reset_demo_data(
    current_user: Annotated[User, Depends(get_current_user)],
) -> dict[str, Any]:
    _require_dev_environment(current_user)
    engine = create_async_engine(get_settings().batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session, session.begin():
            deleted = await reset_demo_users(session)
    finally:
        await engine.dispose()
    return {"deleted_users": deleted}
