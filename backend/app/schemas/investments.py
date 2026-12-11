"""Schemas for investment holdings, valuation, performance, and rebalancing.

All monetary totals reported to clients are in INR and use :data:`Money`
(fixed 4-decimal strings). Quantities and unit prices keep higher precision.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from app.schemas.common import Money

AssetType = Literal["equity", "etf", "mutual_fund", "crypto", "forex"]
PriceStatus = Literal["live", "stale", "unavailable", "fx_unavailable"]
ProviderStatus = Literal["active", "unverified", "unavailable"]
RefreshScope = Literal["manual", "scheduled"]
RefreshStatus = Literal["running", "success", "partial", "failed", "skipped"]

#: Providers accepted for mutual-fund instruments. AMFI is the scheme-code
#: authority and, when ``AMFI_NAV_ENABLED=true``, also supplies end-of-day NAVs.
MUTUAL_FUND_PROVIDERS = frozenset({"amfi"})

DecimalText = Annotated[
    Decimal,
    PlainSerializer(lambda value: format(value, "f"), return_type=str, when_used="json"),
]


class InstrumentCreate(BaseModel):
    """Instrument metadata supplied when adding a holding."""

    symbol: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=160)
    asset_type: AssetType
    provider: str = Field(min_length=1, max_length=50)
    provider_asset_id: str | None = Field(default=None, max_length=128)
    quote_currency: str = Field(default="INR", min_length=3, max_length=3)
    isin: str | None = Field(default=None, max_length=12)
    exchange: str | None = Field(default=None, max_length=32)
    provider_status: ProviderStatus = "active"

    @model_validator(mode="after")
    def _validate_provider(self) -> InstrumentCreate:
        self.symbol = self.symbol.strip().upper()
        self.provider = self.provider.strip().lower()
        self.quote_currency = self.quote_currency.upper()
        if self.exchange is not None:
            self.exchange = self.exchange.strip().upper()
        if self.asset_type == "crypto":
            if self.provider_asset_id is None or not self.provider_asset_id.strip():
                raise ValueError(
                    "provider_asset_id is required for crypto (e.g. 'bitcoin'), "
                    "not a bare ticker"
                )
            if self.provider != "coingecko":
                raise ValueError("crypto holdings must use the coingecko provider")
        if self.asset_type in {"equity", "etf"} and self.provider not in {
            "alpha_vantage",
            "finnhub",
            "twelvedata",
            "coingecko",
        }:
            raise ValueError(
                "equity/etf holdings must use alpha_vantage, finnhub, twelvedata "
                "(or coingecko for explicitly mapped instruments)"
            )
        if self.asset_type == "mutual_fund" and self.provider not in MUTUAL_FUND_PROVIDERS:
            raise ValueError(
                "mutual fund holdings are not priced by the configured market-data "
                f"providers; use one of {sorted(MUTUAL_FUND_PROVIDERS)} as the "
                "instrument provider (they stay unpriced until a fund NAV provider "
                "is connected)"
            )
        if self.asset_type == "forex" and self.provider != "frankfurter":
            raise ValueError("forex holdings must use the frankfurter provider")
        return self


class InstrumentRead(BaseModel):
    """Stored instrument metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    symbol: str
    name: str
    asset_type: AssetType
    provider: str
    provider_asset_id: str | None
    quote_currency: str
    isin: str | None
    exchange: str | None = None
    provider_status: ProviderStatus = "active"
    created_at: datetime
    updated_at: datetime


class HoldingCreate(BaseModel):
    """Create a holding, optionally creating its instrument in the same call."""

    instrument_id: UUID | None = None
    instrument: InstrumentCreate | None = None
    quantity: Decimal = Field(gt=0, max_digits=24, decimal_places=8)
    average_cost_per_unit: Decimal = Field(ge=0, max_digits=20, decimal_places=6)
    cost_currency: str | None = Field(default=None, min_length=3, max_length=3)
    purchased_at: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _require_one_instrument(self) -> HoldingCreate:
        if (self.instrument_id is None) == (self.instrument is None):
            raise ValueError("provide exactly one of instrument_id or instrument")
        if self.cost_currency is not None:
            self.cost_currency = self.cost_currency.upper()
        return self


class HoldingUpdate(BaseModel):
    """Partial update of quantity, cost basis, or notes."""

    quantity: Decimal | None = Field(default=None, gt=0, max_digits=24, decimal_places=8)
    average_cost_per_unit: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=6
    )
    cost_currency: str | None = Field(default=None, min_length=3, max_length=3)
    purchased_at: date | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _normalise_currency(self) -> HoldingUpdate:
        if self.cost_currency is not None:
            self.cost_currency = self.cost_currency.upper()
        return self


class HoldingRead(BaseModel):
    """Stored holding with instrument metadata (no valuation)."""

    id: UUID
    instrument_id: UUID
    symbol: str
    name: str
    asset_type: AssetType
    provider: str
    provider_asset_id: str | None
    quote_currency: str
    isin: str | None
    exchange: str | None = None
    provider_status: ProviderStatus = "active"
    quantity: DecimalText
    average_cost_per_unit: DecimalText
    cost_currency: str
    purchased_at: date | None
    notes: str | None
    is_simulated: bool = False
    created_at: datetime
    updated_at: datetime


class HoldingValuation(BaseModel):
    """Market and cost valuation for one holding."""

    holding_id: UUID
    instrument_id: UUID
    symbol: str
    name: str
    asset_type: AssetType
    provider: str
    provider_asset_id: str | None
    exchange: str | None = None
    provider_status: ProviderStatus = "active"
    quote_currency: str
    isin: str | None = None
    quantity: DecimalText
    average_cost_per_unit: DecimalText
    cost_currency: str
    purchased_at: date | None = None
    notes: str | None = None
    is_simulated: bool = False
    market_price: DecimalText | None
    price_currency: str | None
    price_timestamp: datetime | None
    price_retrieved_at: datetime | None
    price_status: PriceStatus
    fx_rate: DecimalText | None
    market_value: DecimalText | None
    market_value_inr: Money | None
    cost_basis: DecimalText
    cost_basis_inr: Money | None
    unrealised_gain_inr: Money | None
    unrealised_gain_percent: float | None


class CoverageRead(BaseModel):
    """How much of the portfolio has a trustworthy market price."""

    total_holdings: int
    priced_holdings: int
    stale_holdings: int
    unpriced_holdings: int
    fx_unavailable_holdings: int
    priced_percent: float


class PortfolioValuation(BaseModel):
    """Holdings-based portfolio value in INR at a point in time.

    Unpriced holdings are reported explicitly and never contribute a fabricated
    zero to the totals. ``market_value_inr`` is ``None`` when no holding has a
    usable price.
    """

    as_of: datetime
    reporting_currency: str = "INR"
    holdings: list[HoldingValuation]
    holdings_count: int
    market_value_inr: Money | None
    cost_basis_inr: Money | None
    unrealised_gain_inr: Money | None
    unrealised_gain_percent: float | None
    coverage: CoverageRead
    simulated_holdings: int = 0
    is_estimate: bool = True
    warnings: list[str] = Field(default_factory=list)
    methodology: str = (
        "Quantity x latest stored market price, converted with the latest stored "
        "FX rate on or before the valuation moment. Unpriced holdings are excluded "
        "from totals rather than valued at zero. Not a realised return."
    )


class AllocationItem(BaseModel):
    """Market value and share for one allocation bucket."""

    key: str
    label: str
    market_value_inr: Money
    percent: float
    holdings_count: int


class InvestmentAllocation(BaseModel):
    """Market-value allocation for valued holdings only."""

    as_of: datetime
    reporting_currency: str = "INR"
    total_market_value_inr: Money | None
    by_asset_type: list[AllocationItem]
    by_holding: list[AllocationItem]
    coverage: CoverageRead
    unpriced_symbols: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PerformancePoint(BaseModel):
    """Estimated portfolio value at one historical observation date."""

    as_of: date
    market_value_inr: Money
    covered_holdings: int
    total_holdings: int
    coverage_percent: float


class InvestmentPerformance(BaseModel):
    """Holdings-based historical performance estimate.

    This is deliberately **not** a time-weighted or money-weighted return. It
    values today's quantities at historical prices, so it does not model buys,
    sells, or cash flows.
    """

    start_date: date | None
    end_date: date | None
    start_value_inr: Money | None
    end_value_inr: Money | None
    change_amount_inr: Money | None
    change_percent: float | None
    cost_basis_inr: Money | None
    points: list[PerformancePoint]
    coverage: CoverageRead
    is_estimate: bool = True
    methodology: str = (
        "Current quantities valued at the latest historical observation on or "
        "before each month end. Labelled an estimate: it is holdings-based and "
        "does not model cash flows, nor is it TWR/IRR."
    )
    warnings: list[str] = Field(default_factory=list)


class TargetAllocation(BaseModel):
    """One target weight by asset type."""

    asset_type: AssetType
    target_weight: Decimal = Field(ge=0, le=100, max_digits=7, decimal_places=4)


class TargetAllocationRead(TargetAllocation):
    """Stored target weight."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    updated_at: datetime


class TargetAllocationReplace(BaseModel):
    """Replace all target weights for the user."""

    targets: list[TargetAllocation]

    @model_validator(mode="after")
    def _check_total(self) -> TargetAllocationReplace:
        total = sum((target.target_weight for target in self.targets), Decimal("0"))
        if total > Decimal("100"):
            raise ValueError("target weights must not add up to more than 100%")
        seen = {target.asset_type for target in self.targets}
        if len(seen) != len(self.targets):
            raise ValueError("each asset type may appear only once")
        return self


class RebalanceRow(BaseModel):
    """Current versus target weight for one asset type."""

    asset_type: AssetType
    current_value_inr: Money
    current_percent: float
    target_percent: float
    target_value_inr: Money
    drift_percent: float
    action: Literal["buy", "sell", "hold"]
    amount_inr: Money


class SimulatedTrade(BaseModel):
    """A simulated (never executed) trade within one asset type."""

    symbol: str
    name: str
    action: Literal["buy", "sell"]
    amount_inr: Money
    estimated_quantity: DecimalText | None
    price_status: PriceStatus


class RebalanceSimulation(BaseModel):
    """Rebalancing simulation output. No orders are placed."""

    as_of: datetime
    reporting_currency: str = "INR"
    total_market_value_inr: Money | None
    rows: list[RebalanceRow]
    trades: list[SimulatedTrade]
    coverage: CoverageRead
    is_simulation: bool = True
    warnings: list[str] = Field(default_factory=list)
    methodology: str = (
        "Simulated trades sized from valued holdings only. No orders are placed "
        "and no quantities are changed. Drift is current weight minus target weight."
    )


class RebalanceRequest(BaseModel):
    """Optional ad-hoc targets; when omitted the stored targets are used."""

    targets: list[TargetAllocation] | None = None

    @model_validator(mode="after")
    def _check_total(self) -> RebalanceRequest:
        if self.targets is not None:
            total = sum((target.target_weight for target in self.targets), Decimal("0"))
            if total > Decimal("100"):
                raise ValueError("target weights must not add up to more than 100%")
        return self


class RefreshResult(BaseModel):
    """Outcome of a manual price refresh."""

    run_id: UUID | None
    status: RefreshStatus
    total: int
    success: int
    failed: int
    timestamp: datetime


class RefreshRunRead(BaseModel):
    """Audit record for one price refresh."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    scope: RefreshScope
    status: RefreshStatus
    total: int
    success_count: int
    failure_count: int
    detail: dict[str, object]
    started_at: datetime
    completed_at: datetime | None


class RefreshRequest(BaseModel):
    """Manual refresh request body."""

    scope: RefreshScope = "manual"


class EconomicIndicatorRead(BaseModel):
    """One historical economic observation (e.g. RBI DBIE)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    dataset_id: str
    indicator_code: str
    indicator_name: str
    unit: str
    frequency: str
    observation_date: date
    value: DecimalText
    provider: str
    retrieved_at: datetime
