"""Source registry queries and parser-to-source mapping."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import DataSource

#: Registered parsers mapped to their catalog source code.
PARSER_SOURCE_CODES: dict[str, str] = {
    "bank_csv": "bank_csv",
    "indian_bank_csv": "indian_bank_csv",
    "credit_card_csv": "credit_card_csv",
    "excel": "excel",
    "broker_holdings": "broker_holdings",
    "mutual_fund_holdings": "mutual_fund_holdings",
    "assets_csv": "assets_csv",
    "liabilities_csv": "liabilities_csv",
    "balances_csv": "balances_csv",
}


def source_code_for_parser(parser_name: str) -> str:
    """Return the catalog code for a statement parser."""
    return PARSER_SOURCE_CODES.get(parser_name, "bank_csv")


async def list_sources(
    session: AsyncSession, *, enabled_only: bool = True
) -> list[DataSource]:
    """Return catalog sources ordered by category and name."""
    stmt = select(DataSource).order_by(DataSource.category, DataSource.name)
    if enabled_only:
        stmt = stmt.where(DataSource.is_enabled.is_(True))
    return list((await session.execute(stmt)).scalars().all())


async def get_source_by_code(session: AsyncSession, code: str) -> DataSource | None:
    """Fetch one source by its stable code."""
    return (
        await session.execute(select(DataSource).where(DataSource.code == code))
    ).scalar_one_or_none()


async def get_source_by_id(session: AsyncSession, source_id: UUID) -> DataSource | None:
    """Fetch one source by primary key."""
    return (
        await session.execute(select(DataSource).where(DataSource.id == source_id))
    ).scalar_one_or_none()
