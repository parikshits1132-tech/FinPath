"""Market data API routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_rls_session
from app.db.models import AssetProviderMapping, User
from app.schemas.investments import EconomicIndicatorRead
from app.schemas.market_data import (
    AssetProviderMappingCreate,
    AssetProviderMappingRead,
    AssetType,
    ExchangeRateRead,
    MarketPriceQuote,
    MarketPriceRead,
    PriceRefreshRequest,
    PriceRefreshResponse,
    ProviderStatus,
)
from app.services.market_data.repositories.economic_indicator_repository import (
    EconomicIndicatorRepository,
)
from app.services.market_data.repositories.historical_data_repository import (
    HistoricalDataRepository,
)
from app.services.market_data.repositories.market_price_repository import (
    MarketPriceRepository,
)
from app.services.market_data.services.market_data_service import MarketDataService

router = APIRouter(prefix="/market-data", tags=["market-data"])

#: Placeholder UUID used when a rate is derived from a stored inverse pair and
#: therefore has no standalone row of its own.
_DERIVED_ID = UUID(int=0)


def _get_market_data_service(session: AsyncSession) -> MarketDataService:
    return MarketDataService(session)


@router.get(
    "/prices/{symbol}",
    response_model=MarketPriceRead,
    summary="Get the latest stored market price for a symbol",
)
async def get_price(
    symbol: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    asset_type: Annotated[AssetType, Query()] = "equity",
    provider: Annotated[str | None, Query()] = None,
    quote_currency: Annotated[str, Query(min_length=3, max_length=3)] = "INR",
) -> MarketPriceRead:
    # Read the stored observation: market data is populated by the
    # scheduled/manual pipeline, so a read never consumes provider quota.
    repo = MarketPriceRepository(session)
    stored = await repo.get_latest_price(symbol.upper(), asset_type, provider)
    if stored is None or stored.quote_currency.upper() != quote_currency.upper():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(f"No stored {quote_currency} price for {symbol}; refresh prices first"),
        )
    return MarketPriceRead.model_validate(stored)


@router.post(
    "/prices/refresh",
    response_model=PriceRefreshResponse,
    summary="Refresh prices for portfolio holdings",
)
async def refresh_prices(
    request: PriceRefreshRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> PriceRefreshResponse:
    from app.jobs.market_data_updater import MarketDataUpdater

    updater = MarketDataUpdater(session)
    result = await updater.refresh_user_portfolio(
        str(current_user.id), scope="manual", symbols=request.symbols
    )
    return PriceRefreshResponse(
        total=result["total"],
        success=result["success"],
        failed=result["failed"],
        timestamp=datetime.fromisoformat(result["timestamp"]),
    )


@router.get(
    "/prices/{symbol}/history",
    response_model=list[MarketPriceQuote],
    summary="Get stored historical prices for a symbol",
)
async def get_price_history(
    symbol: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    asset_type: Annotated[AssetType, Query()] = "equity",
    provider: Annotated[str | None, Query()] = None,
    from_date: Annotated[datetime | None, Query()] = None,
    to_date: Annotated[datetime | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 500,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[MarketPriceQuote]:
    repo = HistoricalDataRepository(session)
    records = await repo.get_historical_prices(
        asset_symbol=symbol,
        asset_type=asset_type,
        provider=provider,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )

    return [
        MarketPriceQuote(
            asset_symbol=r.asset_symbol,
            asset_name=None,
            asset_type=cast(AssetType, r.asset_type),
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
    summary="Get the latest stored exchange rate for a currency pair",
)
async def get_exchange_rate(
    base_currency: str,
    quote_currency: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    provider: Annotated[str | None, Query()] = None,
) -> ExchangeRateRead:
    from app.services.market_data.services.currency_conversion_service import (
        CurrencyConversionService,
    )

    fx = CurrencyConversionService(session)
    record = await fx.get_rate_record(base_currency, quote_currency)
    if record is not None:
        return ExchangeRateRead(
            id=record.id,
            base_currency=base_currency.upper(),
            quote_currency=quote_currency.upper(),
            exchange_rate=record.exchange_rate,
            provider=provider or record.provider,
            rate_timestamp=record.rate_timestamp,
            retrieved_at=record.retrieved_at,
            created_at=record.created_at,
        )

    derived = await fx.get_rate(base_currency, quote_currency)
    if derived is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No stored exchange rate for {base_currency}/{quote_currency}",
        )
    now = datetime.now(UTC)
    return ExchangeRateRead(
        id=_DERIVED_ID,
        base_currency=base_currency.upper(),
        quote_currency=quote_currency.upper(),
        exchange_rate=derived,
        provider=provider or "derived-from-stored-inverse",
        rate_timestamp=now,
        retrieved_at=now,
        created_at=now,
    )


@router.post(
    "/exchange-rates/refresh",
    response_model=dict,
    summary="Refresh exchange rates for supported currency pairs",
)
async def refresh_exchange_rates(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    base_currency: Annotated[str, Query(min_length=3, max_length=3)] = "USD",
    quote_currency: Annotated[str, Query(min_length=3, max_length=3)] = "INR",
) -> dict[str, object]:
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
        ) from exc


@router.get(
    "/provider-status",
    response_model=list[ProviderStatus],
    summary="Check availability of market data providers",
)
async def get_provider_status(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> list[ProviderStatus]:
    from app.core.config import get_settings

    settings = get_settings()
    statuses: list[ProviderStatus] = []

    # (name, configured, enabled-without-config, may-check-over-network)
    providers = [
        ("alpha_vantage", bool(settings.alpha_vantage_api_key), False, True),
        ("coingecko", True, False, True),
        ("frankfurter", True, True, True),
        (
            "twelvedata",
            bool(settings.twelve_data_api_key),
            False,
            bool(settings.twelve_data_api_key),
        ),
        ("finnhub", bool(settings.finnhub_api_key), False, bool(settings.finnhub_api_key)),
        ("amfi", settings.amfi_nav_enabled, False, settings.amfi_nav_enabled),
    ]

    service = _get_market_data_service(session)
    try:
        for name, configured, always_enabled, may_check in providers:
            is_available = await service.check_provider_availability(name) if may_check else False
            statuses.append(
                ProviderStatus(
                    provider_name=name,
                    is_available=is_available,
                    is_enabled=configured or always_enabled,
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
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> list[AssetProviderMappingRead]:
    stmt = select(AssetProviderMapping).where(AssetProviderMapping.user_id == current_user.id)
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
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
) -> AssetProviderMappingRead:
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
        existing.last_verified_at = datetime.now(UTC)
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


@router.get(
    "/economic-indicators",
    response_model=list[EconomicIndicatorRead],
    summary="List stored historical economic indicators (e.g. RBI DBIE)",
)
async def list_economic_indicators(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_rls_session)],
    indicator_code: Annotated[str | None, Query(max_length=64)] = None,
    limit: Annotated[int, Query(ge=1, le=2000)] = 200,
) -> list[EconomicIndicatorRead]:
    """Return historical observations with dataset/unit/frequency provenance.

    RBI DBIE is an economic-statistics dataset, not a real-time security price
    feed; values here are never used as market prices.
    """
    rows = await EconomicIndicatorRepository(session).list(
        indicator_code=indicator_code, limit=limit
    )
    return [EconomicIndicatorRead.model_validate(row) for row in rows]
