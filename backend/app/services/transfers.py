"""Transfer source/destination linkage.

A transfer is two ledger rows: a ``debit`` leg on the funding account and an equal
``credit`` leg on the receiving account. The ``is_transfer`` flag already keeps both
legs out of income, expense, budget and savings-rate maths. This module adds the
missing piece: an explicit *link* between the two legs via a shared
``transfer_group_id`` (see Alembic revision ``0004_transfer_linkage``).

Two operations are provided:

* :func:`link_transfer` — the user asserts two specific rows are the legs of one
  transfer; the pair is validated and linked.
* :func:`reconcile_transfers` — a deterministic greedy pass that pairs leftover
  legs with an equal amount in a different account within a date window.

Linking never changes amounts or account balances, so it cannot alter financial
totals; it only records structure that already exists implicitly.
"""

from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import FinancialTransaction
from app.schemas.transactions import TransferPair, TransferReconcileResult

DEFAULT_WINDOW_DAYS = 3


class TransferLinkError(Exception):
    """Raised when two rows cannot be linked as a transfer (validation failure)."""


def _to_pair(
    group_id: UUID,
    debit: FinancialTransaction,
    credit: FinancialTransaction,
) -> TransferPair:
    return TransferPair(
        transfer_group_id=group_id,
        debit_transaction_id=debit.id,
        credit_transaction_id=credit.id,
        amount=debit.amount,
    )


async def _load_transaction(
    session: AsyncSession, user_id: UUID, transaction_id: UUID
) -> FinancialTransaction | None:
    return (
        await session.execute(
            select(FinancialTransaction).where(
                FinancialTransaction.id == transaction_id,
                FinancialTransaction.user_id == user_id,
            )
        )
    ).scalar_one_or_none()


def _split_direction(
    first: FinancialTransaction, second: FinancialTransaction
) -> tuple[FinancialTransaction, FinancialTransaction] | None:
    """Return ``(debit, credit)`` when the pair has one leg of each direction."""
    if first.direction == second.direction:
        return None
    if first.direction == "debit":
        return first, second
    return second, first


async def link_transfer(
    session: AsyncSession,
    user_id: UUID,
    *,
    transaction_id: UUID,
    counterpart_transaction_id: UUID,
) -> TransferPair:
    """Link two transactions as the debit/credit legs of one transfer.

    Raises :class:`LookupError` when a transaction is not visible to the user and
    :class:`TransferLinkError` when the pair is not a valid transfer.
    """
    if transaction_id == counterpart_transaction_id:
        raise TransferLinkError("A transaction cannot be linked to itself")

    first = await _load_transaction(session, user_id, transaction_id)
    second = await _load_transaction(session, user_id, counterpart_transaction_id)
    if first is None or second is None:
        raise LookupError("Transaction not found")

    split = _split_direction(first, second)
    if split is None:
        raise TransferLinkError("A transfer needs exactly one debit and one credit leg")
    debit, credit = split

    if debit.amount != credit.amount:
        raise TransferLinkError("Transfer legs must have equal amounts")
    if debit.account_id == credit.account_id:
        raise TransferLinkError("Transfer legs must be on different accounts")
    if debit.transfer_group_id is not None or credit.transfer_group_id is not None:
        raise TransferLinkError("One or both transactions are already linked")

    group_id = uuid4()
    debit.transfer_group_id = group_id
    credit.transfer_group_id = group_id
    debit.is_transfer = True
    credit.is_transfer = True
    await session.flush()
    return _to_pair(group_id, debit, credit)


async def _unpaired_legs(
    session: AsyncSession, user_id: UUID
) -> list[FinancialTransaction]:
    stmt = (
        select(FinancialTransaction)
        .where(
            FinancialTransaction.user_id == user_id,
            FinancialTransaction.is_transfer.is_(True),
            FinancialTransaction.transfer_group_id.is_(None),
        )
        .order_by(
            FinancialTransaction.transaction_date,
            FinancialTransaction.created_at,
            FinancialTransaction.id,
        )
    )
    return list((await session.execute(stmt)).scalars().all())


def _within_window(left: date, right: date, window_days: int) -> bool:
    return abs((left - right).days) <= window_days


async def reconcile_transfers(
    session: AsyncSession,
    user_id: UUID,
    *,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> TransferReconcileResult:
    """Greedily pair unlinked transfer legs and assign shared group ids.

    Debit legs are processed in chronological order; each is matched to the
    earliest still-unlinked credit leg with an equal amount on a different account
    within ``window_days`` days. The pass is deterministic and idempotent: already
    linked legs are ignored, and re-running produces no further pairs.
    """
    legs = await _unpaired_legs(session, user_id)
    debits = [leg for leg in legs if leg.direction == "debit"]
    credits = [leg for leg in legs if leg.direction == "credit"]

    linked_credit_ids: set[UUID] = set()
    pairs: list[TransferPair] = []
    for debit in debits:
        match = next(
            (
                credit
                for credit in credits
                if credit.id not in linked_credit_ids
                and credit.account_id != debit.account_id
                and credit.amount == debit.amount
                and _within_window(debit.transaction_date, credit.transaction_date, window_days)
            ),
            None,
        )
        if match is None:
            continue
        group_id = uuid4()
        debit.transfer_group_id = group_id
        match.transfer_group_id = group_id
        linked_credit_ids.add(match.id)
        pairs.append(_to_pair(group_id, debit, match))

    if pairs:
        await session.flush()

    linked_debits = len(pairs)
    unpaired = (len(debits) - linked_debits) + (len(credits) - len(linked_credit_ids))
    return TransferReconcileResult(
        pairs_created=len(pairs),
        transactions_linked=len(pairs) * 2,
        unpaired_transfer_legs=unpaired,
        pairs=pairs,
    )
