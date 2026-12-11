"""Seed real provider prices for demo portfolios.

Demo holdings point at *real* instruments, but quantities and cost bases are
synthetic. This service fetches the latest quotes and, where the provider
supports it, dated history for those instruments. It never invents a price: a
provider that lacks coverage leaves the holding unpriced and the valuation
layer reports it as unavailable.

The function is deliberately opt-in (``refresh_prices=True`` when seeding) so
automated tests never make paid or network calls.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import InvestmentHolding, InvestmentInstrument, User
from app.services.market_data.providers.base import ProviderError
from app.services.market_data.services.market_data_service import MarketDataService

logger = logging.getLogger("finpath.demoMarketData")


async def _demo_instruments(session: AsyncSession) -> list[InvestmentInstrument]:
    """Distinct instruments held by demo users (shared across personas)."""
    stmt = (
        select(InvestmentInstrument)
        .join(
            InvestmentHolding,
            InvestmentHolding.instrument_id == InvestmentInstrument.id,
        )
        .join(User, User.id == InvestmentHolding.user_id)
        .where(User.is_demo.is_(True))
        .distinct()
        .order_by(InvestmentInstrument.symbol)
    )
    return list((await session.execute(stmt)).scalars().all())


async def refresh_demo_market_data(
    session: AsyncSession,
    *,
    include_history: bool = True,
    history_days: int = 400,
) -> dict[str, Any]:
    """Refresh quotes/history for demo-held instruments and their FX rates.

    Failures are isolated per instrument so one exhausted quota never aborts a
    seed. The returned summary is safe to log and contains no secrets.
    """
    instruments = await _demo_instruments(session)
    if not instruments:
        return {"instruments": 0, "quotes": 0, "failed": 0, "historical": 0, "fx": 0}

    service = MarketDataService(session)
    now = datetime.now(UTC)
    from_date = now - timedelta(days=max(7, history_days))
    quotes = 0
    failed = 0
    historical = 0
    failures: list[dict[str, str]] = []

    try:
        for instrument in instruments:
            if instrument.provider_status == "unavailable":
                failed += 1
                failures.append(
                    {"symbol": instrument.symbol, "reason": "provider marked unavailable"}
                )
                continue
            try:
                quote = await service.get_latest_price(
                    symbol=instrument.symbol,
                    asset_type=instrument.asset_type,  # type: ignore[arg-type]
                    provider_name=instrument.provider,
                    quote_currency=instrument.quote_currency,
                    provider_asset_id=instrument.provider_asset_id,
                )
            except Exception as exc:  # defensive isolation
                logger.warning("Demo quote failed for %s: %s", instrument.symbol, exc)
                failed += 1
                failures.append({"symbol": instrument.symbol, "reason": type(exc).__name__})
                continue

            if quote is None:
                failed += 1
                failures.append(
                    {"symbol": instrument.symbol, "reason": "no quote returned by provider"}
                )
                continue
            stored = await service.store_price(quote)
            if stored is None:
                failed += 1
                failures.append(
                    {"symbol": instrument.symbol, "reason": "quote rejected by validation"}
                )
                continue
            quotes += 1

            if not include_history:
                continue
            try:
                series = await service.get_historical_prices(
                    instrument.symbol,
                    instrument.asset_type,  # type: ignore[arg-type]
                    instrument.provider,
                    quote_currency=instrument.quote_currency,
                    from_date=from_date,
                    to_date=now,
                    provider_asset_id=instrument.provider_asset_id,
                )
            except ProviderError as exc:
                # Common and expected: e.g. Finnhub candles on a free plan.
                logger.info(
                    "Historical feed unavailable for %s via %s: %s",
                    instrument.symbol,
                    instrument.provider,
                    exc.message,
                )
                continue
            except Exception as exc:  # defensive isolation
                logger.warning(
                    "Historical fetch failed for %s: %s", instrument.symbol, exc
                )
                continue
            for observation in series:
                await service.store_historical_price(observation)
                historical += 1

        currencies = sorted(
            {
                instrument.quote_currency.upper()
                for instrument in instruments
                if instrument.quote_currency.upper() != "INR"
            }
            | {
                holding_currency.upper()
                for holding_currency in (
                    await session.execute(
                        select(InvestmentHolding.cost_currency)
                        .join(User, User.id == InvestmentHolding.user_id)
                        .where(User.is_demo.is_(True))
                        .distinct()
                    )
                ).scalars()
                if holding_currency.upper() != "INR"
            }
        )
        fx = 0
        for currency in currencies:
            try:
                await service.fetch_exchange_rate(currency, "INR")
                fx += 1
            except Exception as exc:
                logger.warning("Demo FX refresh failed for %s/INR: %s", currency, exc)
                failures.append({"symbol": f"{currency}/INR", "reason": type(exc).__name__})
    finally:
        await service.close_providers()

    return {
        "instruments": len(instruments),
        "quotes": quotes,
        "failed": failed,
        "historical": historical,
        "fx": fx,
        "failures": failures[:20],
    }
