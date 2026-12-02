"""Market data API routes."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import User
from app.schemas.market_data import (
    AssetType,
    AssetProviderMappingCreate,
    AssetProviderMappingRead,
    DataStatus,
    ExchangeRateQuote,
    ExchangeRateRead,
    MarketPriceRead,
    MarketPriceQuote,
    MappingStatus,
    PriceRefreshRequest,
    PriceRefreshResponse,
    ProviderStatus,
)
from app.services.market_data.providers.base import MarketDataProvider
from app.services.market_data.services.market_data_service import MarketDataService

router = APIRouter(prefix="/market-data", tags=["market-data"])


def _get_market_data_service(session: AsyncSession) -> MarketDataService:
    return MarketDataService(session)


@router.get(
    "/prices/{symbol}",
    response_model=MarketPriceRead,
    summary="Get the latest market price for a symbol",
)
async def get_price(
    symbol: str,
    asset_type: AssetType = Query(default="equity"),
    provider: str | None = Query(default=None),
    quote_currency: str = Query(default="INR", min_length=3, max_length=3),
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    session: Annotated[AsyncSession, Depends(get_rls_session)] = ...,
) -> MarketPriceRead:
    service = _get_market_data_service(session)
    try:
        quote = await service.get_latest_price(
            symbol=symbol,
            asset_type=asset_type,
            provider_name=provider,
            quote_currency=quote_currency,
        )
    finally:
        await service.close_providers()

    if quote is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No price data available for {symbol}",
        )

    return MarketPriceRead(
        id=UUID(int=0),
        asset_symbol=quote.asset_symbol,
        asset_type=quote.asset_type,
        provider=quote.provider,
        provider_asset_id=quote.provider_asset_id,
        price=quote.price,
        quote_currency=quote.quote_currency,
        market_timestamp=quote.market_timestamp,
        retrieved_at=quote.retrieved_at,
        data_status=quote.data_status,
        created_at=quote.retrieved_at,
    )


@router.post(
    "/prices/refresh",
    response_model=PriceRefreshResponse,
    summary="Refresh prices for portfolio holdings",
)
async def refresh_prices(
    request: PriceRefreshRequest,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    session: Annotated[AsyncSession, Depends(get_rls_session)] = ...,
) -> PriceRefreshResponse:
    from app.jobs.market_data_updater import MarketDataUpdater

    updater = MarketDataUpdater(session)
    result = await updater.refresh_user_portfolio(str(current_user.id))
    return PriceRefreshResponse(
        total=result["total"],
        success=result["success"],
        failed=result["failed"],
        timestamp=datetime.fromisoformat(result["timestamp"]),
    )


@router.get(
    "/prices/{symbol}/history",
    response_model=list[MarketPriceQuote],
    summary="Get historical prices for a symbol",
)
async def get_price_history(
    symbol: str,
    asset_type: AssetType = Query(default="equity"),
    provider: str | None = Query(default=None),
    quote_currency: str = Query(default="INR", min_length=3, max_length=3),
    from_date: datetime | None = Query(default=None),
    to_date: datetime | None = Query(default=None),
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    session: Annotated[AsyncSession, Depends(get_rls_session)] = ...,
) -> list[MarketPriceQuote]:
    from app.services.market_data.repositories.historical_data_repository import (
        HistoricalDataRepository,
    )

    repo = HistoricalDataRepository(session)
    records = await repo.get_historical_prices(
        asset_symbol=symbol,
        asset_type=asset_type,
        provider=provider,
        from_date=from_date,
        to_date=to_date,
    )

    return [
        MarketPriceQuote(
            asset_symbol=r.asset_symbol,
            asset_name=None,
            asset_type=r.asset_type,
            provider=r.provider,
            provider_asset_id=None,
            price=r.price,
            quote_currency=r.quote_currency,
            market_timestamp=r.observation_timestamp,
            retrieved_at=r.created_at,
            data_frequency=r.data_frequency,
            data_status="live",
        )
        for r in records
    ]


@router.get(
    "/exchange-rates/{base_currency}/{quote_currency}",
    response_model=ExchangeRateRead,
    summary="Get exchange rate for a currency pair",
)
async def get_exchange_rate(
    base_currency: str,
    quote_currency: str,
    provider: str | None = Query(default=None),
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    session: Annotated[AsyncSession, Depends(get_rls_session)] = ...,
) -> ExchangeRateRead:
    service = _get_market_data_service(session)
    try:
        rate = await service.get_exchange_rate(base_currency, quote_currency)
    finally:
        await service.close_providers()

    if rate is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No exchange rate available for {base_currency}/{quote_currency}",
        )

    return ExchangeRateRead(
        id=UUID(int=0),
        base_currency=base_currency.upper(),
        quote_currency=quote_currency.upper(),
        exchange_rate=rate,
        provider=provider or "frankfurter",
        rate_timestamp=datetime.now(),
        retrieved_at=datetime.now(),
        created_at=datetime.now(),
    )


@router.post(
    "/exchange-rates/refresh",
    response_model=dict,
    summary="Refresh exchange rates for supported currency pairs",
)
async def refresh_exchange_rates(
    base_currency: str = Query(default="USD"),
    quote_currency: str = Query(default="INR"),
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    session: Annotated[AsyncSession, Depends(get_rls_session)] = ...,
) -> dict:
    from app.services.market_data.providers.exchange_rate import (
        ExchangeRateProvider,
    )

    service = _get_market_data_service(session)
    try:
        fx = ExchangeRateProvider()
        try:
            quote = await fx.get_exchange_rate(base_currency, quote_currency)
            await service.store_exchange_rate(quote)
            return {
                "base_currency": quote.base_currency,
                "quote_currency": quote.quote_currency,
                "rate": quote.rate,
                "provider": quote.provider,
                "retrieved_at": quote.retrieved_at,
            }
        finally:
            await fx._close()
            await service.close_providers()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to refresh exchange rate: {exc!s}",
        )


@router.get(
    "/provider-status",
    response_model=list[ProviderStatus],
    summary="Check availability of all market data providers",
)
async def get_provider_status(
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    session: Annotated[AsyncSession, Depends(get_rls_session)] = ...,
) -> list[ProviderStatus]:
    from app.core.config import get_settings

    settings = get_settings()
    statuses: list[ProviderStatus] = []

    providers = [
        ("alpha_vantage", bool(settings.alpha_vantage_api_key)),
        ("coingecko", bool(settings.coingecko_api_key)),
        ("frankfurter", True),
    ]

    service = _get_market_data_service(session)
    try:
        for name, configured in providers:
            is_available = await service.check_provider_availability(name)
            statuses.append(
                ProviderStatus(
                    provider_name=name,
                    is_available=is_available,
                    is_enabled=configured or name == "frankfurter",
                )
            )
    finally:
        await service.close_providers()

    return statuses


@router.get(
    "/asset-mappings",
    response_model=list[AssetProviderMappingRead],
    summary="List user's asset-to-provider mappings",
)
async def list_asset_mappings(
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    session: Annotated[AsyncSession, Depends(get_rls_session)] = ...,
) -> list[AssetProviderMappingRead]:
    from sqlalchemy import select
    from app.db.models import AssetProviderMapping

    stmt = select(AssetProviderMapping).where(
        AssetProviderMapping.user_id == current_user.id
    )
    result = await session.execute(stmt)
    mappings = result.scalars().all()
    return [AssetProviderMappingRead.model_validate(m) for m in mappings]


@router.post(
    "/asset-mappings",
    response_model=AssetProviderMappingRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create or update an asset-to-provider mapping",
)
async def create_asset_mapping(
    payload: AssetProviderMappingCreate,
    current_user: Annotated[User, Depends(get_current_user)] = ...,
    session: Annotated[AsyncSession, Depends(get_rls_session)] = ...,
) -> AssetProviderMappingRead:
    from sqlalchemy import select
    from app.db.models import AssetProviderMapping

    stmt = select(AssetProviderMapping).where(
        AssetProviderMapping.user_id == current_user.id,
        AssetProviderMapping.asset_symbol == payload.asset_symbol,
        AssetProviderMapping.asset_type == payload.asset_type,
        AssetProviderMapping.provider == payload.provider,
    )
    result = await session.execute(stmt)
    existing = result.scalar_one_or_none()

    if existing:
        existing.provider_asset_id = payload.provider_asset_id
        existing.provider_symbol = payload.provider_symbol
        existing.mapping_status = payload.mapping_status
        existing.last_verified_at = datetime.utcnow()
        await session.flush()
        await session.refresh(existing)
        return AssetProviderMappingRead.model_validate(existing)

    mapping = AssetProviderMapping(
        user_id=current_user.id,
        asset_symbol=payload.asset_symbol,
        asset_type=payload.asset_type,
        provider=payload.provider,
        provider_asset_id=payload.provider_asset_id,
        provider_symbol=payload.provider_symbol,
        mapping_status=payload.mapping_status,
    )
    session.add(mapping)
    await session.flush()
    await session.refresh(mapping)
    return AssetProviderMappingRead.model_validate(mapping)