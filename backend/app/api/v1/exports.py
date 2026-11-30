"""CSV export endpoints for the dashboard and offline analysis."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.schemas.transactions import Direction
from app.services import exports as export_service

router = APIRouter(prefix="/exports", tags=["exports"])


def _csv_response(filename: str, content: str) -> Response:
    return Response(
        content=content,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/transactions.csv")
async def export_transactions(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    account_id: Annotated[UUID | None, Query()] = None,
    category_id: Annotated[UUID | None, Query()] = None,
    direction: Annotated[Direction | None, Query()] = None,
    is_transfer: Annotated[bool | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
) -> Response:
    """Download the filtered ledger as a CSV attachment."""
    content = await export_service.transactions_csv(
        session,
        current_user.id,
        account_id=account_id,
        category_id=category_id,
        direction=direction,
        is_transfer=is_transfer,
        date_from=date_from,
        date_to=date_to,
        search=search,
    )
    return _csv_response("finpath-transactions.csv", content)


@router.get("/net-worth.csv")
async def export_net_worth(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    months: Annotated[int, Query(ge=1, le=60)] = 12,
) -> Response:
    """Download the trailing net worth snapshots as CSV."""
    content = await export_service.net_worth_csv(session, current_user.id, months=months)
    return _csv_response("finpath-net-worth.csv", content)


@router.get("/budgets.csv")
async def export_budgets(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    month: Annotated[date, Query(description="First day of the month, e.g. 2026-11-01")],
) -> Response:
    """Download one month's budgets as CSV."""
    if month.day != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="month must be the first day of a month",
        )
    content = await export_service.budgets_csv(session, current_user.id, month)
    return _csv_response(f"finpath-budgets-{month.isoformat()}.csv", content)


@router.get("/accounts.csv")
async def export_accounts(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> Response:
    """Download accounts with derived balances as CSV."""
    content = await export_service.accounts_csv(session, current_user.id)
    return _csv_response("finpath-accounts.csv", content)


@router.get("/assets.csv")
async def export_assets(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> Response:
    """Download non-market assets as CSV."""
    content = await export_service.assets_csv(session, current_user.id)
    return _csv_response("finpath-assets.csv", content)


@router.get("/liabilities.csv")
async def export_liabilities(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> Response:
    """Download term liabilities as CSV."""
    content = await export_service.liabilities_csv(session, current_user.id)
    return _csv_response("finpath-liabilities.csv", content)
