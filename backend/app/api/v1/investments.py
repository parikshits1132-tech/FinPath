"""Investment holdings, valuation, performance, and rebalancing endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.jobs.market_data_updater import MarketDataUpdater
from app.schemas.investments import (
    HoldingCreate,
    HoldingRead,
    HoldingUpdate,
    InstrumentRead,
    InvestmentAllocation,
    InvestmentPerformance,
    PortfolioValuation,
    RebalanceRequest,
    RebalanceSimulation,
    RefreshResult,
    RefreshRunRead,
    TargetAllocationRead,
    TargetAllocationReplace,
)
from app.services import investments as investment_service

router = APIRouter(prefix="/investments", tags=["investments"])


@router.get("/instruments", response_model=list[InstrumentRead])
async def list_instruments(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> list[InstrumentRead]:
    """List shared instrument reference data."""
    rows = await investment_service.list_instruments(session)
    return [InstrumentRead.model_validate(row) for row in rows]


@router.get("/holdings", response_model=list[HoldingRead])
async def list_holdings(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> list[HoldingRead]:
    """List the user's holdings with instrument metadata."""
    return await investment_service.list_holdings(session, current_user.id)


@router.post(
    "/holdings", response_model=HoldingRead, status_code=status.HTTP_201_CREATED
)
async def create_holding(
    payload: HoldingCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> HoldingRead:
    """Create a holding, optionally creating the instrument inline."""
    try:
        return await investment_service.create_holding(
            session, current_user.id, payload
        )
    except investment_service.HoldingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except investment_service.DuplicateHoldingError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc


@router.patch("/holdings/{holding_id}", response_model=HoldingRead)
async def update_holding(
    holding_id: UUID,
    payload: HoldingUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> HoldingRead:
    """Update quantity, cost basis, purchase date, or notes."""
    try:
        return await investment_service.update_holding(
            session, current_user.id, holding_id, payload
        )
    except investment_service.HoldingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc


@router.delete("/holdings/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_holding(
    holding_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> Response:
    """Delete one of the user's holdings."""
    try:
        await investment_service.delete_holding(session, current_user.id, holding_id)
    except investment_service.HoldingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/portfolio", response_model=PortfolioValuation)
async def get_portfolio(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    as_of: Annotated[datetime | None, Query()] = None,
) -> PortfolioValuation:
    """Value holdings in INR, exposing coverage and unpriced holdings."""
    return await investment_service.value_portfolio(
        session, current_user.id, as_of=as_of
    )


@router.get("/allocation", response_model=InvestmentAllocation)
async def get_allocation(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> InvestmentAllocation:
    """Market-value allocation over priced holdings only."""
    return await investment_service.allocation(session, current_user.id)


@router.get("/performance", response_model=InvestmentPerformance)
async def get_performance(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    months: Annotated[int, Query(ge=1, le=60)] = 12,
) -> InvestmentPerformance:
    """Holdings-based historical estimate (not TWR/IRR)."""
    return await investment_service.performance(
        session, current_user.id, months=months
    )


@router.post("/refresh", response_model=RefreshResult)
async def refresh_prices(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> RefreshResult:
    """Manually refresh prices for the user's holdings and linked assets."""
    updater = MarketDataUpdater(session)
    result = await updater.refresh_user_portfolio(
        str(current_user.id), scope="manual"
    )
    return RefreshResult(
        run_id=result.get("run_id"),
        status=result["status"],
        total=result["total"],
        success=result["success"],
        failed=result["failed"],
        timestamp=datetime.fromisoformat(result["timestamp"]),
    )


@router.get("/refresh-runs", response_model=list[RefreshRunRead])
async def list_refresh_runs(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[RefreshRunRead]:
    """Return recent refresh audit rows for this user."""
    rows = await MarketDataUpdater(session).list_runs(current_user.id, limit=limit)
    return [RefreshRunRead.model_validate(row) for row in rows]


@router.get("/rebalance/targets", response_model=list[TargetAllocationRead])
async def get_targets(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> list[TargetAllocationRead]:
    """Return stored target weights."""
    rows = await investment_service.list_targets(session, current_user.id)
    return [investment_service.to_target_read(row) for row in rows]


@router.put("/rebalance/targets", response_model=list[TargetAllocationRead])
async def replace_targets(
    payload: TargetAllocationReplace,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> list[TargetAllocationRead]:
    """Replace all target weights atomically."""
    rows = await investment_service.replace_targets(
        session, current_user.id, payload.targets
    )
    return [investment_service.to_target_read(row) for row in rows]


@router.post("/rebalance/simulate", response_model=RebalanceSimulation)
async def simulate_rebalance(
    payload: RebalanceRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> RebalanceSimulation:
    """Simulate target-weight trades. No orders are placed."""
    try:
        return await investment_service.simulate_rebalance(
            session, current_user.id, payload.targets
        )
    except investment_service.NoTargetsError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
