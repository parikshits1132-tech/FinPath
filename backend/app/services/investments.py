"""Investment holdings, valuation, allocation, performance, and rebalancing.

Financial rules enforced here:

* quantities and unit prices use ``Decimal`` (never floats);
* market value is ``quantity x stored market price`` and is only reported when a
  stored price exists — a missing price is ``None``, never zero;
* INR totals use stored FX observations on or before the valuation timestamp and
  are ``None`` when no rate exists;
* cost basis is user-recorded and never overwritten by market data;
* rebalancing is a simulation and never creates orders.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Any, Literal, cast
from uuid import UUID

from finpath_core.cashflow import first_of_month, month_bounds
from finpath_core.types import quantize_inr
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import get_settings
from app.db.models import (
    HistoricalMarketPrice,
    InvestmentHolding,
    InvestmentInstrument,
    MarketPrice,
    PortfolioTarget,
)
from app.schemas.investments import (
    AllocationItem,
    CoverageRead,
    HoldingCreate,
    HoldingRead,
    HoldingUpdate,
    HoldingValuation,
    InstrumentCreate,
    InvestmentAllocation,
    InvestmentPerformance,
    PerformancePoint,
    PortfolioValuation,
    PriceStatus,
    RebalanceRow,
    RebalanceSimulation,
    SimulatedTrade,
    TargetAllocation,
    TargetAllocationRead,
)

ASSET_TYPE_LABELS: dict[str, str] = {
    "equity": "Equities",
    "etf": "ETFs",
    "mutual_fund": "Mutual funds",
    "crypto": "Crypto",
    "forex": "Foreign exchange",
}

_UNIT_QUANT = Decimal("0.00000001")
_RATE_PRECISION = Decimal("0.0000000001")


class HoldingNotFoundError(Exception):
    """Raised when a holding does not belong to the user."""


class DuplicateHoldingError(Exception):
    """Raised when the user already holds the instrument."""


class NoTargetsError(Exception):
    """Raised when rebalancing is requested without target weights."""


@dataclass(frozen=True)
class _PricePoint:
    """A stored price observation used for valuation."""

    price: Decimal
    quote_currency: str
    market_timestamp: datetime
    retrieved_at: datetime
    data_status: str


@dataclass(frozen=True)
class _Valuation:
    holding: InvestmentHolding
    instrument: InvestmentInstrument
    price: _PricePoint | None
    market_value: Decimal | None
    market_value_inr: Decimal | None
    cost_basis_inr: Decimal | None
    fx_rate: Decimal | None
    price_status: PriceStatus


async def _instrument_for(
    session: AsyncSession, instrument_id: UUID
) -> InvestmentInstrument | None:
    return (
        await session.execute(
            select(InvestmentInstrument).where(InvestmentInstrument.id == instrument_id)
        )
    ).scalar_one_or_none()


async def get_or_create_instrument(
    session: AsyncSession, payload: InstrumentCreate
) -> InvestmentInstrument:
    """Find an instrument by its provider identity, creating it if needed."""
    stmt = select(InvestmentInstrument).where(
        InvestmentInstrument.symbol == payload.symbol,
        InvestmentInstrument.asset_type == payload.asset_type,
        InvestmentInstrument.provider == payload.provider,
    )
    existing = (await session.execute(stmt)).scalar_one_or_none()
    if existing is not None:
        return existing

    instrument = InvestmentInstrument(
        symbol=payload.symbol,
        name=payload.name,
        asset_type=payload.asset_type,
        provider=payload.provider,
        provider_asset_id=payload.provider_asset_id,
        quote_currency=payload.quote_currency,
        isin=payload.isin,
        exchange=payload.exchange,
        provider_status=payload.provider_status,
    )
    session.add(instrument)
    await session.flush()
    await session.refresh(instrument)
    return instrument


async def list_instruments(session: AsyncSession) -> list[InvestmentInstrument]:
    """Return global instrument reference data, newest first."""
    stmt = select(InvestmentInstrument).order_by(
        InvestmentInstrument.asset_type, InvestmentInstrument.symbol
    )
    return list((await session.execute(stmt)).scalars().all())


def _to_holding_read(holding: InvestmentHolding, instrument: InvestmentInstrument) -> HoldingRead:
    return HoldingRead(
        id=holding.id,
        instrument_id=instrument.id,
        symbol=instrument.symbol,
        name=instrument.name,
        asset_type=instrument.asset_type,  # type: ignore[arg-type]
        provider=instrument.provider,
        provider_asset_id=instrument.provider_asset_id,
        quote_currency=instrument.quote_currency,
        isin=instrument.isin,
        exchange=instrument.exchange,
        provider_status=instrument.provider_status,  # type: ignore[arg-type]
        quantity=holding.quantity,
        average_cost_per_unit=holding.average_cost_per_unit,
        cost_currency=holding.cost_currency,
        purchased_at=holding.purchased_at,
        notes=holding.notes,
        is_simulated=holding.is_simulated,
        created_at=holding.created_at,
        updated_at=holding.updated_at,
    )


async def _holding_rows(
    session: AsyncSession, user_id: UUID
) -> list[tuple[InvestmentHolding, InvestmentInstrument]]:
    stmt = (
        select(InvestmentHolding, InvestmentInstrument)
        .join(
            InvestmentInstrument,
            InvestmentInstrument.id == InvestmentHolding.instrument_id,
        )
        .where(InvestmentHolding.user_id == user_id)
        .order_by(InvestmentInstrument.asset_type, InvestmentInstrument.symbol)
    )
    return [(holding, instrument) for holding, instrument in (await session.execute(stmt)).all()]


async def list_holdings(session: AsyncSession, user_id: UUID) -> list[HoldingRead]:
    """Return the user's holdings with instrument metadata."""
    return [
        _to_holding_read(holding, instrument)
        for holding, instrument in await _holding_rows(session, user_id)
    ]


async def create_holding(
    session: AsyncSession, user_id: UUID, payload: HoldingCreate
) -> HoldingRead:
    """Add a holding, creating or reusing the instrument as needed."""
    if payload.instrument_id is not None:
        instrument = await _instrument_for(session, payload.instrument_id)
        if instrument is None:
            raise HoldingNotFoundError("Instrument not found")
    else:
        assert payload.instrument is not None
        instrument = await get_or_create_instrument(session, payload.instrument)

    existing = (
        await session.execute(
            select(InvestmentHolding).where(
                InvestmentHolding.user_id == user_id,
                InvestmentHolding.instrument_id == instrument.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise DuplicateHoldingError(
            "You already hold this instrument; edit the existing holding instead"
        )

    holding = InvestmentHolding(
        user_id=user_id,
        instrument_id=instrument.id,
        quantity=payload.quantity,
        average_cost_per_unit=payload.average_cost_per_unit,
        cost_currency=payload.cost_currency or instrument.quote_currency,
        purchased_at=payload.purchased_at,
        notes=payload.notes,
    )
    session.add(holding)
    await session.flush()
    await session.refresh(holding)
    return _to_holding_read(holding, instrument)


async def _owned_holding(
    session: AsyncSession, user_id: UUID, holding_id: UUID
) -> tuple[InvestmentHolding, InvestmentInstrument] | None:
    stmt = (
        select(InvestmentHolding, InvestmentInstrument)
        .join(
            InvestmentInstrument,
            InvestmentInstrument.id == InvestmentHolding.instrument_id,
        )
        .where(
            InvestmentHolding.id == holding_id,
            InvestmentHolding.user_id == user_id,
        )
    )
    row = (await session.execute(stmt)).one_or_none()
    return (row[0], row[1]) if row else None


async def update_holding(
    session: AsyncSession, user_id: UUID, holding_id: UUID, payload: HoldingUpdate
) -> HoldingRead:
    """Apply a partial update to a user's holding."""
    row = await _owned_holding(session, user_id, holding_id)
    if row is None:
        raise HoldingNotFoundError("Holding not found")
    holding, instrument = row
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(holding, field, value)
    await session.flush()
    await session.refresh(holding)
    return _to_holding_read(holding, instrument)


async def delete_holding(session: AsyncSession, user_id: UUID, holding_id: UUID) -> None:
    """Delete a user's holding. Instruments are shared and are kept."""
    row = await _owned_holding(session, user_id, holding_id)
    if row is None:
        raise HoldingNotFoundError("Holding not found")
    await session.delete(row[0])
    await session.flush()


async def _latest_prices(
    session: AsyncSession,
    instruments: list[InvestmentInstrument],
    *,
    as_of: datetime | None = None,
) -> dict[tuple[str, str, str], _PricePoint]:
    """Return the latest stored observation per instrument at or before ``as_of``.

    The ``market_prices`` table holds the most recent observation per
    instrument, while ``historical_market_prices`` holds dated history. A
    historical valuation therefore cannot just read ``market_prices``: if its
    timestamp is after ``as_of`` the current row must be ignored and the latest
    older historical observation used instead.
    """
    if not instruments:
        return {}

    conditions = [
        (MarketPrice.asset_symbol == instrument.symbol)
        & (MarketPrice.asset_type == instrument.asset_type)
        & (MarketPrice.provider == instrument.provider)
        for instrument in instruments
    ]
    prices: dict[tuple[str, str, str], _PricePoint] = {}

    latest_stmt = select(MarketPrice).where(or_(*conditions))
    if as_of is not None:
        latest_stmt = latest_stmt.where(MarketPrice.market_timestamp <= as_of)
    for row in (await session.execute(latest_stmt)).scalars().all():
        key = (row.asset_symbol, row.asset_type, row.provider)
        prices[key] = _PricePoint(
            price=row.price,
            quote_currency=row.quote_currency,
            market_timestamp=row.market_timestamp,
            retrieved_at=row.retrieved_at,
            data_status=row.data_status,
        )

    history_conditions: list[ColumnElement[bool]] = [
        (HistoricalMarketPrice.asset_symbol == instrument.symbol)
        & (HistoricalMarketPrice.asset_type == instrument.asset_type)
        & (HistoricalMarketPrice.provider == instrument.provider)
        for instrument in instruments
    ]
    history_filters: list[ColumnElement[bool]] = [or_(*history_conditions)]
    if as_of is not None:
        history_filters.append(HistoricalMarketPrice.observation_timestamp <= as_of)
    # Keep only the newest observation per instrument key.
    ranked = (
        select(
            HistoricalMarketPrice.id.label("id"),
            func.row_number()
            .over(
                partition_by=(
                    HistoricalMarketPrice.asset_symbol,
                    HistoricalMarketPrice.asset_type,
                    HistoricalMarketPrice.provider,
                ),
                order_by=HistoricalMarketPrice.observation_timestamp.desc(),
            )
            .label("rn"),
        )
        .where(*history_filters)
        .subquery()
    )
    history_stmt = select(HistoricalMarketPrice).where(
        HistoricalMarketPrice.id.in_(select(ranked.c.id).where(ranked.c.rn == 1))
    )
    for hist in (await session.execute(history_stmt)).scalars().all():
        key = (hist.asset_symbol, hist.asset_type, hist.provider)
        current = prices.get(key)
        if current is None or hist.observation_timestamp > current.market_timestamp:
            prices[key] = _PricePoint(
                price=hist.price,
                quote_currency=hist.quote_currency,
                market_timestamp=hist.observation_timestamp,
                retrieved_at=hist.created_at,
                data_status="live",
            )
    return prices


def _price_status(price: _PricePoint, as_of: datetime) -> PriceStatus:
    settings = get_settings()
    threshold = timedelta(minutes=settings.market_data_stale_threshold_minutes)
    if price.data_status == "stale":
        return "stale"
    reference = price.market_timestamp
    if reference.tzinfo is None:
        reference = reference.replace(tzinfo=UTC)
    if as_of - reference > threshold:
        return "stale"
    return "live"


async def _value_rows(session: AsyncSession, user_id: UUID, *, as_of: datetime) -> list[_Valuation]:
    from app.services.market_data.services.currency_conversion_service import (
        CurrencyConversionService,
    )

    rows = await _holding_rows(session, user_id)
    prices = await _latest_prices(session, [instrument for _, instrument in rows], as_of=as_of)
    fx = CurrencyConversionService(session)
    valuations: list[_Valuation] = []

    for holding, instrument in rows:
        price = prices.get((instrument.symbol, instrument.asset_type, instrument.provider))
        cost_basis = (holding.quantity * holding.average_cost_per_unit).quantize(_UNIT_QUANT)
        cost_basis_inr: Decimal | None
        if holding.cost_currency == "INR":
            cost_basis_inr = quantize_inr(cost_basis)
        else:
            cost_basis_inr = await fx.convert(cost_basis, holding.cost_currency, "INR", as_of=as_of)

        market_value = (holding.quantity * price.price).quantize(_UNIT_QUANT) if price else None
        market_value_inr: Decimal | None = None
        fx_rate: Decimal | None = None
        status: PriceStatus = "unavailable"
        if price is not None:
            status = _price_status(price, as_of)
            fx_rate = await fx.get_rate(price.quote_currency, "INR", as_of=as_of)
            if fx_rate is None:
                status = "fx_unavailable"
            else:
                market_value_inr = quantize_inr(
                    (holding.quantity * price.price * fx_rate).quantize(_UNIT_QUANT)
                )

        valuations.append(
            _Valuation(
                holding=holding,
                instrument=instrument,
                price=price,
                market_value=market_value,
                market_value_inr=market_value_inr,
                cost_basis_inr=cost_basis_inr,
                fx_rate=fx_rate,
                price_status=status,
            )
        )
    return valuations


def _coverage(valuations: list[_Valuation]) -> CoverageRead:
    total = len(valuations)
    priced = sum(1 for row in valuations if row.price is not None)
    stale = sum(1 for row in valuations if row.price_status == "stale")
    unpriced = sum(1 for row in valuations if row.price is None)
    fx_missing = sum(1 for row in valuations if row.price is not None and row.fx_rate is None)
    return CoverageRead(
        total_holdings=total,
        priced_holdings=priced,
        stale_holdings=stale,
        unpriced_holdings=unpriced,
        fx_unavailable_holdings=fx_missing,
        priced_percent=round((priced / total) * 100, 2) if total else 0.0,
    )


def _holding_valuation(row: _Valuation) -> HoldingValuation:
    gain: Decimal | None = None
    gain_percent: float | None = None
    if row.market_value_inr is not None and row.cost_basis_inr is not None:
        gain = quantize_inr(row.market_value_inr - row.cost_basis_inr)
        if row.cost_basis_inr != 0:
            gain_percent = round(float((gain / row.cost_basis_inr) * Decimal("100")), 2)
        elif gain == 0:
            gain_percent = 0.0

    return HoldingValuation(
        holding_id=row.holding.id,
        instrument_id=row.instrument.id,
        symbol=row.instrument.symbol,
        name=row.instrument.name,
        asset_type=row.instrument.asset_type,  # type: ignore[arg-type]
        provider=row.instrument.provider,
        provider_asset_id=row.instrument.provider_asset_id,
        exchange=row.instrument.exchange,
        provider_status=row.instrument.provider_status,  # type: ignore[arg-type]
        quote_currency=row.instrument.quote_currency,
        isin=row.instrument.isin,
        quantity=row.holding.quantity,
        average_cost_per_unit=row.holding.average_cost_per_unit,
        cost_currency=row.holding.cost_currency,
        purchased_at=row.holding.purchased_at,
        notes=row.holding.notes,
        is_simulated=row.holding.is_simulated,
        market_price=row.price.price if row.price else None,
        price_currency=row.price.quote_currency if row.price else None,
        price_timestamp=row.price.market_timestamp if row.price else None,
        price_retrieved_at=row.price.retrieved_at if row.price else None,
        price_status=row.price_status,
        fx_rate=row.fx_rate,
        market_value=row.market_value,
        market_value_inr=row.market_value_inr,
        cost_basis=(row.holding.quantity * row.holding.average_cost_per_unit).quantize(_UNIT_QUANT),
        cost_basis_inr=row.cost_basis_inr,
        unrealised_gain_inr=gain,
        unrealised_gain_percent=gain_percent,
    )


async def value_portfolio(
    session: AsyncSession, user_id: UUID, *, as_of: datetime | None = None
) -> PortfolioValuation:
    """Value all holdings in INR, reporting missing prices explicitly."""
    moment = as_of or datetime.now(UTC)
    rows = await _value_rows(session, user_id, as_of=moment)
    holdings = [_holding_valuation(row) for row in rows]
    coverage = _coverage(rows)

    valued = [row for row in rows if row.market_value_inr is not None]
    market_value = (
        quantize_inr(
            sum(
                (cast(Decimal, row.market_value_inr) for row in valued),
                Decimal("0"),
            )
        )
        if valued
        else (Decimal("0") if not rows else None)
    )
    costed = [row for row in rows if row.cost_basis_inr is not None]
    cost_basis = (
        quantize_inr(
            sum(
                (cast(Decimal, row.cost_basis_inr) for row in costed),
                Decimal("0"),
            )
        )
        if costed
        else (Decimal("0") if not rows else None)
    )
    gains = [row for row in valued if row.cost_basis_inr is not None]
    unrealised_gain: Decimal | None = None
    unrealised_gain_percent: float | None = None
    if gains:
        gain_total = quantize_inr(
            sum(
                (
                    cast(Decimal, row.market_value_inr) - cast(Decimal, row.cost_basis_inr)
                    for row in gains
                ),
                Decimal("0"),
            )
        )
        cost_total = quantize_inr(
            sum(
                (cast(Decimal, row.cost_basis_inr) for row in gains),
                Decimal("0"),
            )
        )
        unrealised_gain = gain_total
        if cost_total != 0:
            unrealised_gain_percent = round(float((gain_total / cost_total) * Decimal("100")), 2)
        elif gain_total == 0:
            unrealised_gain_percent = 0.0

    warnings: list[str] = []
    if coverage.unpriced_holdings:
        warnings.append(
            f"{coverage.unpriced_holdings} holding(s) have no stored market price "
            "and are excluded from the value; they are not treated as zero."
        )
    if coverage.fx_unavailable_holdings:
        warnings.append(
            f"{coverage.fx_unavailable_holdings} priced holding(s) could not be "
            "converted to INR because no stored FX rate exists."
        )
    if coverage.stale_holdings:
        warnings.append(
            f"{coverage.stale_holdings} stored price(s) are older than the "
            "configured freshness threshold."
        )

    return PortfolioValuation(
        as_of=moment,
        holdings=holdings,
        holdings_count=len(rows),
        market_value_inr=market_value,
        cost_basis_inr=cost_basis,
        unrealised_gain_inr=unrealised_gain,
        unrealised_gain_percent=unrealised_gain_percent,
        coverage=coverage,
        simulated_holdings=sum(1 for row in rows if row.holding.is_simulated),
        warnings=warnings,
    )


async def allocation(session: AsyncSession, user_id: UUID) -> InvestmentAllocation:
    """Allocation by asset type and holding, over valued holdings only."""
    valuation = await value_portfolio(session, user_id)
    valued = [row for row in valuation.holdings if row.market_value_inr is not None]
    total = (
        quantize_inr(
            sum(
                (cast(Decimal, row.market_value_inr) for row in valued),
                Decimal("0"),
            )
        )
        if valued
        else None
    )
    by_type: dict[str, Decimal] = {}
    by_type_count: dict[str, int] = {}
    for row in valued:
        amount = cast(Decimal, row.market_value_inr)
        by_type[row.asset_type] = by_type.get(row.asset_type, Decimal("0")) + amount
        by_type_count[row.asset_type] = by_type_count.get(row.asset_type, 0) + 1

    def _percent(amount: Decimal) -> float:
        if not total:
            return 0.0
        return round(float((amount / total) * Decimal("100")), 2)

    return InvestmentAllocation(
        as_of=valuation.as_of,
        total_market_value_inr=total,
        by_asset_type=[
            AllocationItem(
                key=key,
                label=ASSET_TYPE_LABELS.get(key, key),
                market_value_inr=quantize_inr(amount),
                percent=_percent(amount),
                holdings_count=by_type_count[key],
            )
            for key, amount in sorted(by_type.items(), key=lambda item: item[1], reverse=True)
        ],
        by_holding=[
            AllocationItem(
                key=row.symbol,
                label=row.name,
                market_value_inr=cast(Decimal, row.market_value_inr),
                percent=_percent(cast(Decimal, row.market_value_inr)),
                holdings_count=1,
            )
            for row in sorted(
                valued,
                key=lambda item: item.market_value_inr or Decimal("0"),
                reverse=True,
            )
        ],
        coverage=valuation.coverage,
        unpriced_symbols=[row.symbol for row in valuation.holdings if row.market_price is None],
        warnings=valuation.warnings,
    )


async def currency_exposure(
    session: AsyncSession, user_id: UUID, *, as_of: datetime | None = None
) -> list[dict[str, Any]]:
    """Group valued holdings by price currency with FX provenance.

    Original-currency values are preserved alongside reporting-currency
    (INR) equivalents. Unpriced or FX-missing holdings are counted, never
    valued at zero. INR holdings carry an identity rate of 1.
    """
    from app.services.market_data.services.currency_conversion_service import (
        CurrencyConversionService,
    )

    moment = as_of or datetime.now(UTC)
    rows = await _value_rows(session, user_id, as_of=moment)
    fx = CurrencyConversionService(session)

    buckets: dict[str, dict[str, Any]] = {}
    for row in rows:
        currency = (
            row.price.quote_currency.upper()
            if row.price is not None
            else row.instrument.quote_currency.upper()
        )
        bucket = buckets.setdefault(
            currency,
            {
                "currency": currency,
                "original_value": None,
                "exchange_rate": None,
                "rate_provider": None,
                "rate_timestamp": None,
                "reporting_value_inr": None,
                "holdings_count": 0,
                "unpriced_count": 0,
                "fx_unavailable_count": 0,
            },
        )
        bucket["holdings_count"] += 1
        if row.price is None:
            bucket["unpriced_count"] += 1
            continue
        if row.market_value is not None:
            bucket["original_value"] = (bucket["original_value"] or Decimal("0")) + row.market_value
        if row.market_value_inr is None:
            bucket["fx_unavailable_count"] += 1
            continue
        bucket["reporting_value_inr"] = (
            bucket["reporting_value_inr"] or Decimal("0")
        ) + row.market_value_inr
        if bucket["exchange_rate"] is None:
            if currency == "INR":
                bucket["exchange_rate"] = Decimal("1")
                bucket["rate_provider"] = "reporting_currency"
                bucket["rate_timestamp"] = moment
            else:
                bucket["exchange_rate"] = row.fx_rate
                record = await fx.get_rate_record(currency, "INR", as_of=moment)
                if record is not None:
                    bucket["rate_provider"] = record.provider
                    bucket["rate_timestamp"] = record.rate_timestamp
                else:
                    bucket["rate_provider"] = "derived"
                    bucket["rate_timestamp"] = None

    out: list[dict[str, Any]] = []
    for bucket in buckets.values():
        if bucket["original_value"] is not None:
            bucket["original_value"] = quantize_inr(bucket["original_value"])
        if bucket["reporting_value_inr"] is not None:
            bucket["reporting_value_inr"] = quantize_inr(bucket["reporting_value_inr"])
        out.append(bucket)
    return sorted(out, key=lambda b: b["reporting_value_inr"] or Decimal("-1"), reverse=True)


def _month_ends(months: int, end: date | None = None) -> list[date]:
    current = first_of_month(end or date.today())
    months_list: list[date] = []
    cursor = current
    for _ in range(months):
        months_list.append(month_bounds(cursor)[1] - timedelta(days=1))
        previous_month_last = cursor - timedelta(days=1)
        cursor = first_of_month(previous_month_last)
    months_list.reverse()
    return months_list


async def performance(
    session: AsyncSession, user_id: UUID, *, months: int = 12
) -> InvestmentPerformance:
    """Estimate historical value using current quantities and stored prices."""
    from app.services.market_data.services.currency_conversion_service import (
        CurrencyConversionService,
    )

    months = max(1, min(months, 60))
    points_dates = _month_ends(months)
    end = datetime.combine(points_dates[-1], time.max, tzinfo=UTC)

    rows = await _holding_rows(session, user_id)
    fx = CurrencyConversionService(session)
    current = await value_portfolio(session, user_id)
    coverage = current.coverage
    warnings: list[str] = []

    # Fetch each instrument's history once, then pick the latest observation at
    # or before each month end.
    history: dict[UUID, list[HistoricalMarketPrice]] = {}
    for _, instrument in rows:
        stmt = (
            select(HistoricalMarketPrice)
            .where(
                HistoricalMarketPrice.asset_symbol == instrument.symbol,
                HistoricalMarketPrice.asset_type == instrument.asset_type,
                HistoricalMarketPrice.provider == instrument.provider,
                HistoricalMarketPrice.observation_timestamp <= end,
            )
            .order_by(HistoricalMarketPrice.observation_timestamp)
        )
        history[instrument.id] = list((await session.execute(stmt)).scalars().all())

    current_prices = await _latest_prices(session, [instrument for _, instrument in rows])
    points: list[PerformancePoint] = []
    for point_date in points_dates:
        point_moment = datetime.combine(point_date, time.max, tzinfo=UTC)
        total = Decimal("0")
        covered = 0
        for holding, instrument in rows:
            series = history.get(instrument.id, [])
            timestamps = [item.observation_timestamp for item in series]
            index = bisect.bisect_right(timestamps, point_moment)
            price: Decimal | None = None
            currency: str | None = None
            if index > 0:
                price = series[index - 1].price
                currency = series[index - 1].quote_currency
            else:
                latest = current_prices.get(
                    (instrument.symbol, instrument.asset_type, instrument.provider)
                )
                if latest is not None:
                    market_ts = latest.market_timestamp
                    if market_ts.tzinfo is None:
                        market_ts = market_ts.replace(tzinfo=UTC)
                    if market_ts <= point_moment:
                        price = latest.price
                        currency = latest.quote_currency
            if price is None or currency is None:
                continue
            rate = await fx.get_rate(currency, "INR", as_of=point_moment)
            if rate is None:
                continue
            total += holding.quantity * price * rate
            covered += 1

        if covered:
            points.append(
                PerformancePoint(
                    as_of=point_date,
                    market_value_inr=quantize_inr(total),
                    covered_holdings=covered,
                    total_holdings=len(rows),
                    coverage_percent=round((covered / len(rows)) * 100, 2) if rows else 0.0,
                )
            )

    start_value = points[0].market_value_inr if points else None
    end_value = points[-1].market_value_inr if points else None
    change_amount: Decimal | None = None
    change_percent: float | None = None
    if start_value is not None and end_value is not None:
        change_amount = quantize_inr(end_value - start_value)
        if start_value != 0:
            change_percent = round(float((change_amount / start_value) * Decimal("100")), 2)
    if not points:
        warnings.append("No stored historical prices are available for this period.")
    if coverage.unpriced_holdings:
        warnings.append(
            "Some current holdings have no stored price and are absent from every point."
        )

    return InvestmentPerformance(
        start_date=points[0].as_of if points else None,
        end_date=points[-1].as_of if points else None,
        start_value_inr=start_value,
        end_value_inr=end_value,
        change_amount_inr=change_amount,
        change_percent=change_percent,
        cost_basis_inr=current.cost_basis_inr,
        points=points,
        coverage=coverage,
        warnings=warnings,
    )


async def list_targets(session: AsyncSession, user_id: UUID) -> list[PortfolioTarget]:
    """Return the user's stored target allocation rows."""
    stmt = (
        select(PortfolioTarget)
        .where(PortfolioTarget.user_id == user_id)
        .order_by(PortfolioTarget.asset_type)
    )
    return list((await session.execute(stmt)).scalars().all())


async def replace_targets(
    session: AsyncSession, user_id: UUID, targets: list[TargetAllocation]
) -> list[PortfolioTarget]:
    """Replace every target weight for the user atomically."""
    await session.execute(delete(PortfolioTarget).where(PortfolioTarget.user_id == user_id))
    rows = [
        PortfolioTarget(
            user_id=user_id,
            asset_type=target.asset_type,
            target_weight=target.target_weight,
        )
        for target in targets
    ]
    session.add_all(rows)
    await session.flush()
    for row in rows:
        await session.refresh(row)
    return rows


def to_target_read(row: PortfolioTarget) -> TargetAllocationRead:
    return TargetAllocationRead(
        id=row.id,
        asset_type=row.asset_type,  # type: ignore[arg-type]
        target_weight=row.target_weight,
        updated_at=row.updated_at,
    )


async def simulate_rebalance(
    session: AsyncSession,
    user_id: UUID,
    targets: list[TargetAllocation] | None = None,
) -> RebalanceSimulation:
    """Simulate trades needed to reach target weights. Nothing is executed."""
    valuation = await value_portfolio(session, user_id)
    stored = await list_targets(session, user_id)
    active_targets = (
        targets
        if targets is not None and len(targets) > 0
        else [
            TargetAllocation(
                asset_type=row.asset_type,  # type: ignore[arg-type]
                target_weight=row.target_weight,
            )
            for row in stored
        ]
    )
    if not active_targets:
        raise NoTargetsError("No target allocation configured")

    total = valuation.market_value_inr
    valued = [row for row in valuation.holdings if row.market_value_inr is not None]
    by_type: dict[str, Decimal] = {}
    for row in valued:
        assert row.market_value_inr is not None
        by_type[row.asset_type] = by_type.get(row.asset_type, Decimal("0")) + row.market_value_inr

    warnings: list[str] = []
    if total is None:
        warnings.append("No holding has a usable INR market value; the simulation cannot be sized.")
        total_value = Decimal("0")
    else:
        total_value = total

    target_map: dict[str, Decimal] = {
        target.asset_type: target.target_weight for target in active_targets
    }
    keys = sorted(set(by_type) | set(target_map))
    tolerance = Decimal("0.50")
    rows: list[RebalanceRow] = []
    trades: list[SimulatedTrade] = []

    for key in keys:
        current_value = by_type.get(key, Decimal("0"))
        current_percent = (
            (current_value / total_value) * Decimal("100") if total_value else Decimal("0")
        )
        target_percent = target_map.get(key, Decimal("0"))
        target_value = quantize_inr(total_value * target_percent / Decimal("100"))
        drift = current_percent - target_percent
        action: Literal["buy", "sell", "hold"]
        if abs(drift) <= tolerance:
            action = "hold"
            amount = Decimal("0")
        elif drift > 0:
            action = "sell"
            amount = quantize_inr(current_value - target_value)
        else:
            action = "buy"
            amount = quantize_inr(target_value - current_value)
        rows.append(
            RebalanceRow(
                asset_type=key,  # type: ignore[arg-type]
                current_value_inr=quantize_inr(current_value),
                current_percent=round(float(current_percent), 2),
                target_percent=float(target_percent),
                target_value_inr=target_value,
                drift_percent=round(float(drift), 2),
                action=action,
                amount_inr=amount,
            )
        )

        if action == "hold" or amount <= 0:
            continue
        bucket = [row for row in valued if row.asset_type == key]
        if not bucket:
            warnings.append(
                f"No priced {ASSET_TYPE_LABELS.get(key, key).lower()} holding exists to "
                f"simulate the {action} target."
            )
            continue
        bucket_total = sum((row.market_value_inr or Decimal("0") for row in bucket), Decimal("0"))
        for row in bucket:
            if bucket_total <= 0 or row.market_value_inr is None:
                continue
            share = row.market_value_inr / bucket_total
            trade_amount = quantize_inr(amount * share)
            if trade_amount <= 0:
                continue
            estimated_quantity: Decimal | None = None
            if row.quantity > 0:
                unit_price_inr = row.market_value_inr / row.quantity
                if unit_price_inr > 0:
                    estimated_quantity = (trade_amount / unit_price_inr).quantize(_UNIT_QUANT)
            trades.append(
                SimulatedTrade(
                    symbol=row.symbol,
                    name=row.name,
                    action=action,
                    amount_inr=trade_amount,
                    estimated_quantity=estimated_quantity,
                    price_status=row.price_status,
                )
            )

    if valuation.coverage.unpriced_holdings:
        warnings.append(
            "Unpriced holdings are excluded from the simulation base; the output "
            "does not assume they are worth zero."
        )

    return RebalanceSimulation(
        as_of=valuation.as_of,
        total_market_value_inr=valuation.market_value_inr,
        rows=rows,
        trades=trades,
        coverage=valuation.coverage,
        warnings=warnings,
    )


async def conversion_rate(
    session: AsyncSession, base: str, quote: str, *, as_of: datetime | None = None
) -> Decimal | None:
    """Expose the stored FX rate used by valuation (for diagnostics/tests)."""
    from app.services.market_data.services.currency_conversion_service import (
        CurrencyConversionService,
    )

    return await CurrencyConversionService(session).get_rate(base, quote, as_of=as_of)


async def count_holdings(session: AsyncSession, user_id: UUID) -> int:
    """Return the number of holdings for a user."""
    return int(
        (
            await session.execute(
                select(func.count(InvestmentHolding.id)).where(InvestmentHolding.user_id == user_id)
            )
        ).scalar_one()
    )
