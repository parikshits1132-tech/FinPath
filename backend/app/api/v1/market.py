"""Spec-namespace market endpoints (``/market/*``) over stored data.

These are read-only views of what the ingestion pipeline has already stored —
they never call a provider and never invent a live price. Categories with no
configured feed (indices, commodities) return labelled empty lists until a
licensed provider for them is configured. The operational endpoints
(refresh, mappings, per-symbol reads) live under ``/market-data/*``.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.core.config import get_settings
from app.db.models import (
    ExchangeRate,
    InvestmentInstrument,
    MarketPrice,
    User,
)
from app.schemas.investments import InstrumentRead
from app.schemas.market_data import MarketPriceQuote, MarketPriceRead
from app.services import investments as investment_service
from app.services.market_data.repositories.historical_data_repository import (
    HistoricalDataRepository,
)
from app.services.market_data.services.market_data_service import MarketDataService

router = APIRouter(prefix="/market", tags=["market"])

#: Symbols treated as index-like when present in stored instruments.
_INDEX_TOKENS = ("NIFTY", "SENSEX", "BANKNIFTY", "^", "SPX", "NASDAQ", "DOW")
_COMMODITY_SYMBOLS = {"GOLD", "SILVER", "CRUDEOIL", "NATGAS", "XAUUSD", "XAGUSD"}


def _configured_providers() -> list[dict[str, Any]]:
    settings = get_settings()
    return [
        {"name": "alpha_vantage", "configured": bool(settings.alpha_vantage_api_key)},
        {"name": "coingecko", "configured": True},
        {"name": "frankfurter", "configured": True},
        {"name": "twelvedata", "configured": bool(settings.twelve_data_api_key)},
        {"name": "finnhub", "configured": bool(settings.finnhub_api_key)},
        {"name": "amfi", "configured": settings.amfi_nav_enabled},
        {"name": "rbi", "configured": True},
        {"name": "finpath-synthetic", "configured": True, "synthetic": True},
    ]


@router.get("/overview", summary="Stored market-data overview (counts + freshness)")
async def market_overview(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> dict[str, Any]:
    instruments = await session.scalar(select(func.count()).select_from(InvestmentInstrument))
    prices = await session.scalar(select(func.count()).select_from(MarketPrice))
    fx = await session.scalar(select(func.count()).select_from(ExchangeRate))
    newest = await session.scalar(select(func.max(MarketPrice.retrieved_at)))
    oldest = await session.scalar(select(func.min(MarketPrice.retrieved_at)))
    return {
        "instruments": instruments or 0,
        "latest_prices": prices or 0,
        "exchange_rate_rows": fx or 0,
        "newest_price_at": newest.isoformat() if isinstance(newest, datetime) else None,
        "oldest_price_at": oldest.isoformat() if isinstance(oldest, datetime) else None,
        "providers": _configured_providers(),
        "note": "Stored observations only; no live vendor call is made by reads.",
    }


@router.get("/instruments", response_model=list[InstrumentRead], summary="List instruments")
async def list_market_instruments(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    asset_type: Annotated[str | None, Query()] = None,
    search: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[InstrumentRead]:
    rows = await investment_service.list_instruments(session)
    out: list[InstrumentRead] = []
    for row in rows:
        if asset_type and row.asset_type != asset_type:
            continue
        if search and search.casefold() not in f"{row.symbol} {row.name}".casefold():
            continue
        out.append(InstrumentRead.model_validate(row))
    return out[offset : offset + limit]


@router.get("/quotes", response_model=list[MarketPriceRead], summary="Latest stored quotes")
async def list_market_quotes(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    asset_type: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[MarketPriceRead]:
    stmt = select(MarketPrice).order_by(MarketPrice.retrieved_at.desc()).limit(limit)
    if asset_type:
        stmt = stmt.where(MarketPrice.asset_type == asset_type)
    rows = list((await session.execute(stmt)).scalars().all())
    return [MarketPriceRead.model_validate(r) for r in rows]


@router.get(
    "/historical/{instrument_id}",
    response_model=list[MarketPriceQuote],
    summary="Stored historical prices for an instrument",
)
async def market_historical(
    instrument_id: UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    limit: Annotated[int, Query(ge=1, le=2000)] = 500,
) -> list[MarketPriceQuote]:
    instrument = await session.get(InvestmentInstrument, instrument_id)
    if instrument is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Instrument not found")
    repo = HistoricalDataRepository(session)
    records = await repo.get_historical_prices(
        asset_symbol=instrument.symbol,
        asset_type=instrument.asset_type,  # type: ignore[arg-type]
        provider=instrument.provider,
        limit=limit,
    )
    return [
        MarketPriceQuote(
            asset_symbol=r.asset_symbol,
            asset_name=instrument.name,
            asset_type=r.asset_type,  # type: ignore[arg-type]
            provider=r.provider,
            provider_asset_id=instrument.provider_asset_id,
            price=r.price,
            quote_currency=r.quote_currency,
            market_timestamp=r.observation_timestamp,
            retrieved_at=r.created_at,
            data_frequency=r.data_frequency,
            data_status="stale",
            open_price=r.open_price,
            high_price=r.high_price,
            low_price=r.low_price,
            volume=r.volume,
        )
        for r in records
    ]


async def _instruments_payload(
    session: AsyncSession, predicate: Any, limit: int
) -> list[InstrumentRead]:
    rows = await investment_service.list_instruments(session)
    return [InstrumentRead.model_validate(r) for r in rows if predicate(r)][:limit]


@router.get("/indices", response_model=list[InstrumentRead], summary="Stored index instruments")
async def market_indices(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[InstrumentRead]:
    """Index-like stored instruments; empty until an index feed is configured."""
    return await _instruments_payload(
        session,
        lambda r: any(tok in r.symbol.upper() for tok in _INDEX_TOKENS),
        limit,
    )


@router.get("/commodities", response_model=list[InstrumentRead], summary="Commodity instruments")
async def market_commodities(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[InstrumentRead]:
    return await _instruments_payload(
        session, lambda r: r.symbol.upper() in _COMMODITY_SYMBOLS, limit
    )


@router.get("/crypto", response_model=list[InstrumentRead], summary="Crypto instruments")
async def market_crypto(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[InstrumentRead]:
    return await _instruments_payload(session, lambda r: r.asset_type == "crypto", limit)


@router.get("/mutual-funds", response_model=list[InstrumentRead], summary="Mutual fund schemes")
async def market_mutual_funds(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[InstrumentRead]:
    return await _instruments_payload(session, lambda r: r.asset_type == "mutual_fund", limit)


@router.get("/mutual-funds/{scheme_code}/nav", summary="Latest stored NAV for a scheme")
async def market_fund_nav(
    scheme_code: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> dict[str, Any]:
    repo = HistoricalDataRepository(session)
    for provider in ("amfi", "finpath-synthetic"):
        records = await repo.get_historical_prices(
            asset_symbol=scheme_code,
            asset_type="mutual_fund",
            provider=provider,
            limit=1,
        )
        if records:
            r = records[-1]
            return {
                "scheme_code": scheme_code,
                "provider": r.provider,
                "nav": r.price,
                "currency": r.quote_currency,
                "nav_date": r.observation_timestamp.date().isoformat(),
                "frequency": r.data_frequency,
                "synthetic": provider == "finpath-synthetic",
            }
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"No stored NAV for scheme {scheme_code}",
    )


@router.get("/forex", summary="Latest stored exchange rates per pair")
async def market_forex(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[dict[str, Any]]:
    rows = list(
        (await session.execute(select(ExchangeRate).order_by(ExchangeRate.rate_timestamp.desc())))
        .scalars()
        .all()
    )
    seen: set[tuple[str, str]] = set()
    out: list[dict[str, Any]] = []
    for r in rows:
        key = (r.base_currency, r.quote_currency)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "base_currency": r.base_currency,
                "quote_currency": r.quote_currency,
                "rate": r.exchange_rate,
                "provider": r.provider,
                "rate_timestamp": r.rate_timestamp.isoformat(),
            }
        )
        if len(out) >= limit:
            break
    return out


@router.get("/providers", summary="Configured market-data providers (no secrets)")
async def market_providers(
    current_user: Annotated[User, Depends(get_current_user)],
) -> list[dict[str, Any]]:
    return _configured_providers()


@router.get("/providers/health", summary="Provider availability (quota-safe checks)")
async def market_providers_health(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> list[dict[str, Any]]:
    settings = get_settings()
    checks: list[tuple[str, bool]] = [
        ("alpha_vantage", bool(settings.alpha_vantage_api_key)),
        ("coingecko", True),
        ("frankfurter", True),
        ("twelvedata", bool(settings.twelve_data_api_key)),
        ("finnhub", bool(settings.finnhub_api_key)),
        ("amfi", settings.amfi_nav_enabled),
    ]
    service = MarketDataService(session)
    out: list[dict[str, Any]] = []
    try:
        for name, configured in checks:
            available = await service.check_provider_availability(name) if configured else False
            out.append({"name": name, "configured": configured, "available": available})
    finally:
        await service.close_providers()
    return out
