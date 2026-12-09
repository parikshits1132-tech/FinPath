"""Pydantic schemas for market data API."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

AssetType = Literal["equity", "etf", "crypto", "forex", "mutual_fund"]
DataStatus = Literal["live", "stale", "unavailable", "error"]
MappingStatus = Literal["active", "inactive", "unverified", "error"]


class MarketPriceRead(BaseModel):
    """Latest market price for an asset symbol."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    asset_symbol: str
    asset_type: AssetType
    provider: str
    provider_asset_id: str | None = None
    price: Decimal
    quote_currency: str
    market_timestamp: datetime
    retrieved_at: datetime
    data_status: DataStatus
    open_price: Decimal | None = None
    high_price: Decimal | None = None
    low_price: Decimal | None = None
    volume: Decimal | None = None
    created_at: datetime


class MarketPriceQuote(BaseModel):
    """Normalised price quote from a provider."""

    asset_symbol: str
    asset_name: str | None = None
    asset_type: AssetType
    provider: str
    provider_asset_id: str | None = None
    price: Decimal = Field(gt=0)
    quote_currency: str
    market_timestamp: datetime
    retrieved_at: datetime
    data_frequency: str = "intraday"
    data_status: DataStatus = "live"
    open_price: Decimal | None = None
    high_price: Decimal | None = None
    low_price: Decimal | None = None
    volume: Decimal | None = None


class ExchangeRateRead(BaseModel):
    """Currency conversion rate."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    base_currency: str
    quote_currency: str
    exchange_rate: Decimal
    provider: str
    rate_timestamp: datetime
    retrieved_at: datetime
    created_at: datetime


class ExchangeRateQuote(BaseModel):
    """Exchange rate quote from a provider."""

    base_currency: str
    quote_currency: str
    rate: Decimal = Field(gt=0)
    provider: str
    rate_timestamp: datetime
    retrieved_at: datetime


class AssetProviderMappingRead(BaseModel):
    """User's asset-to-provider mapping."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    internal_asset_id: UUID | None = None
    asset_symbol: str
    asset_type: str
    provider: str
    provider_asset_id: str | None = None
    provider_symbol: str | None = None
    mapping_status: MappingStatus
    last_verified_at: datetime | None = None
    created_at: datetime


class AssetProviderMappingCreate(BaseModel):
    """Payload to create or update an asset-provider mapping."""

    asset_symbol: str = Field(min_length=1, max_length=20)
    asset_type: AssetType
    provider: str = Field(min_length=1, max_length=50)
    provider_asset_id: str | None = Field(default=None, max_length=100)
    provider_symbol: str | None = Field(default=None, max_length=50)
    mapping_status: MappingStatus = "active"


class ProviderStatus(BaseModel):
    """Provider health status."""

    provider_name: str
    is_available: bool
    is_enabled: bool
    last_error: str | None = None


class PriceRefreshRequest(BaseModel):
    """Request to refresh prices for specific symbols."""

    symbols: list[str] | None = None
    asset_type: AssetType = "equity"
    provider: str | None = None
    quote_currency: str = "INR"


class PriceRefreshResponse(BaseModel):
    """Response from a price refresh operation."""

    total: int
    success: int
    failed: int
    timestamp: datetime