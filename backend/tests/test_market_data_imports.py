"""Import smoke tests ensuring every market data module loads (regression guard)."""

from __future__ import annotations

import importlib

import pytest

MODULES = [
    "app.services.market_data.providers.base",
    "app.services.market_data.providers.alpha_vantage",
    "app.services.market_data.providers.coingecko",
    "app.services.market_data.providers.exchange_rate",
    "app.services.market_data.providers.rbi",
    "app.services.market_data.repositories.market_price_repository",
    "app.services.market_data.repositories.exchange_rate_repository",
    "app.services.market_data.repositories.historical_data_repository",
    "app.services.market_data.services.price_normalization_service",
    "app.services.market_data.services.price_validation_service",
    "app.services.market_data.services.currency_conversion_service",
    "app.services.market_data.services.historical_data_service",
    "app.services.market_data.services.market_data_service",
    "app.api.v1.market_data",
    "app.jobs.market_data_updater",
    "app.main",
]


@pytest.mark.parametrize("module", MODULES)
def test_module_imports(module: str) -> None:
    assert importlib.import_module(module) is not None