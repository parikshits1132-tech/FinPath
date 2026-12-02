"""Transaction browsing, manual categorisation, and cash-flow endpoints."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.schemas.transactions import (
    CashFlowRead,
    Direction,
    TransactionCreate,
    TransactionList,
    TransactionRead,
    TransactionUpdate,
    TransferLinkRequest,
    TransferPair,
    TransferReconcileResult,
)
from app.services import transactions as transaction_service
from app.services import transfers as transfer_service
from app.services.categorisation import UnknownCategoryError
from app.services.imports import InactiveAccountError
from app.services.transfers import TransferLinkError

cashflow_router = APIRouter(tags=["cash-flow"])
transactions_router = APIRouter(prefix="/transactions", tags=["transactions"])


@cashflow_router.get("/cash-flow", response_model=CashFlowRead)
async def get_cash_flow(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    month: Annotated[date, Query(description="First day of the month, e.g. 2026-11-01")],
) -> CashFlowRead:
    """Monthly income and expenses with transfers excluded."""
    if month.day != 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="month must be the first day of a month",
        )
    return await transaction_service.cash_flow(session, current_user.id, month)


@transactions_router.post("", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    payload: TransactionCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> TransactionRead:
    """Record a transaction manually, without a statement file."""
    try:
        return await transaction_service.create_transaction(session, current_user.id, payload)
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Account not found"
        ) from exc
    except InactiveAccountError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Account '{exc}' is inactive; reactivate it before adding transactions",
        ) from exc
    except UnknownCategoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Category not found"
        ) from exc


@transactions_router.get("", response_model=TransactionList)
async def list_transactions(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    account_id: Annotated[UUID | None, Query()] = None,
    category_id: Annotated[UUID | None, Query()] = None,
    direction: Annotated[Direction | None, Query()] = None,
    is_transfer: Annotated[bool | None, Query()] = None,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> TransactionList:
    """List transactions with filters, pagination, and transfer-aware totals."""
    return await transaction_service.list_transactions(
        session,
        current_user.id,
        account_id=account_id,
        category_id=category_id,
        direction=direction,
        is_transfer=is_transfer,
        date_from=date_from,
        date_to=date_to,
        search=search,
        limit=limit,
        offset=offset,
    )


@transactions_router.get("/{transaction_id}", response_model=TransactionRead)
async def get_transaction(
    transaction_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> TransactionRead:
    """Fetch one transaction."""
    transaction = await transaction_service.get_transaction(
        session, current_user.id, transaction_id
    )
    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        )
    return transaction


@transactions_router.patch("/{transaction_id}", response_model=TransactionRead)
async def update_transaction(
    transaction_id: UUID,
    payload: TransactionUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> TransactionRead:
    """Manually categorise a transaction and/or override the transfer flag."""
    try:
        transaction = await transaction_service.update_transaction(
            session, current_user.id, transaction_id, payload
        )
    except UnknownCategoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Category not found"
        ) from exc
    if transaction is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        )
    return transaction


@transactions_router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    transaction_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> Response:
    """Delete a transaction; a paired transfer counterpart is unlinked first."""
    deleted = await transaction_service.delete_transaction(
        session, current_user.id, transaction_id
    )
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@transactions_router.post("/transfers/reconcile", response_model=TransferReconcileResult)
async def reconcile_transfers(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    window_days: Annotated[int, Query(ge=0, le=30)] = 3,
) -> TransferReconcileResult:
    """Automatically pair unlinked transfer legs within a date window."""
    return await transfer_service.reconcile_transfers(
        session, current_user.id, window_days=window_days
    )


@transactions_router.post("/transfers/link", response_model=TransferPair)
async def link_transfer(
    payload: TransferLinkRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> TransferPair:
    """Link two transactions as the debit/credit legs of one transfer."""
    try:
        return await transfer_service.link_transfer(
            session,
            current_user.id,
            transaction_id=payload.transaction_id,
            counterpart_transaction_id=payload.counterpart_transaction_id,
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        ) from exc
    except TransferLinkError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
