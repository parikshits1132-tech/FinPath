"""Deterministic unit tests for market data providers (mocked HTTP, no network)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest

from app.services.market_data.providers.alpha_vantage import AlphaVantageProvider
from app.services.market_data.providers.base import ProviderError
from app.services.market_data.providers.coingecko import CoinGeckoProvider
from app.services.market_data.providers.exchange_rate import ExchangeRateProvider


def _client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def _provider_with(handler, provider):
    provider._client = _client(handler)
    return provider


# --------------------------------------------------------------------------- #
# Alpha Vantage
# --------------------------------------------------------------------------- #
async def test_alpha_vantage_equity_quote_parsing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["function"] == "GLOBAL_QUOTE"
        assert request.url.params["symbol"] == "RELIANCE"
        assert request.url.params["apikey"] == "test-key"
        return httpx.Response(
            200,
            json={
                "Global Quote": {
                    "05. price": "2500.50",
                    "07. latest trading day": "2026-11-30",
                }
            },
        )

    provider = _provider_with(handler, AlphaVantageProvider(api_key="test-key"))
    quote = await provider.get_latest_price("RELIANCE", "equity", "INR")
    assert quote.price == Decimal("2500.50")
    assert quote.quote_currency == "INR"
    assert quote.market_timestamp == datetime(2026, 11, 30, tzinfo=UTC)
    assert quote.provider == "alpha_vantage"
    await provider._close()


async def test_alpha_vantage_forex_symbol_parsing() -> None:
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["from"] = request.url.params["from_symbol"]
        captured["to"] = request.url.params["to_symbol"]
        return httpx.Response(
            200,
            json={"Time Series (FX Daily)": {"2026-11-30": {"4. close": "88.25"}}},
        )

    provider = _provider_with(handler, AlphaVantageProvider(api_key="k"))
    quote = await provider.get_latest_price("USDINR", "forex", "INR")
    assert captured == {"from": "USD", "to": "INR"}
    assert quote.price == Decimal("88.25")
    assert quote.quote_currency == "INR"
    await provider._close()


async def test_alpha_vantage_rate_limit_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"Note": "rate limited"})

    provider = _provider_with(handler, AlphaVantageProvider(api_key="k"))
    with pytest.raises(ProviderError) as exc:
        await provider.get_latest_price("IBM", "equity", "USD")
    assert exc.value.retryable is True
    await provider._close()


async def test_alpha_vantage_note_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"Note": "5 requests per minute"})

    provider = _provider_with(handler, AlphaVantageProvider(api_key="k"))
    with pytest.raises(ProviderError) as exc:
        await provider.get_latest_price("IBM", "equity", "USD")
    assert exc.value.retryable is True
    await provider._close()


async def test_alpha_vantage_missing_key_does_not_hit_network(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Hermetic even when a real key exists in the developer's .env.
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "alpha_vantage_api_key", "")
    provider = AlphaVantageProvider(api_key="")
    with pytest.raises(ProviderError) as exc:
        await provider.get_latest_price("IBM", "equity", "USD")
    assert exc.value.retryable is False


# --------------------------------------------------------------------------- #
# CoinGecko
# --------------------------------------------------------------------------- #
async def test_coingecko_symbol_mapping() -> None:
    provider = CoinGeckoProvider()
    assert provider._resolve_coin_id("BTC") == "bitcoin"
    assert provider._resolve_coin_id("eth") == "ethereum"


async def test_coingecko_latest_price_parsing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/coins/bitcoin")
        return httpx.Response(
            200,
            json={"name": "Bitcoin", "market_data": {"current_price": {"inr": 5_000_000}}},
        )

    provider = _provider_with(handler, CoinGeckoProvider())
    quote = await provider.get_latest_price("btc", "crypto", "INR")
    assert quote.price == Decimal("5000000")
    assert quote.provider_asset_id == "bitcoin"
    assert quote.quote_currency == "INR"
    await provider._close()


async def test_coingecko_multiple_prices_batch() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["ids"] == "bitcoin,ethereum"
        assert request.url.params["vs_currencies"] == "inr"
        return httpx.Response(
            200,
            json={
                "bitcoin": {"inr": 5_000_000, "last_updated_at": 1_700_000_000},
                "ethereum": {"inr": 250_000, "last_updated_at": 1_700_000_000},
            },
        )

    provider = _provider_with(handler, CoinGeckoProvider())
    quotes = await provider.get_multiple_prices(
        [("btc", "crypto"), ("eth", "crypto")], "INR"
    )
    assert {q.asset_symbol for q in quotes} == {"BTC", "ETH"}
    assert quotes[0].market_timestamp == datetime.fromtimestamp(1_700_000_000, tz=UTC)
    await provider._close()


async def test_coingecko_fiat_exchange_rate_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    provider = _provider_with(handler, CoinGeckoProvider())
    with pytest.raises(ProviderError):
        await provider.get_exchange_rate("usd", "inr")
    await provider._close()


async def test_coingecko_rate_limit_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={})

    provider = _provider_with(handler, CoinGeckoProvider())
    with pytest.raises(ProviderError) as exc:
        await provider.get_latest_price("btc", "crypto", "INR")
    assert exc.value.retryable is True
    await provider._close()


# --------------------------------------------------------------------------- #
# Frankfurter
# --------------------------------------------------------------------------- #
async def test_frankfurter_rate_parsing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["from"] == "USD"
        assert request.url.params["to"] == "INR"
        return httpx.Response(200, json={"rates": {"INR": 88.5}, "date": "2026-11-30"})

    provider = _provider_with(handler, ExchangeRateProvider())
    quote = await provider.get_exchange_rate("USD", "INR")
    assert quote.rate == Decimal("88.5")
    assert quote.base_currency == "USD"
    assert quote.quote_currency == "INR"
    assert quote.rate_timestamp == datetime(2026, 11, 30, tzinfo=UTC)
    await provider._close()


async def test_frankfurter_rate_limit_is_retryable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={})

    provider = _provider_with(handler, ExchangeRateProvider())
    with pytest.raises(ProviderError) as exc:
        await provider.get_exchange_rate("USD", "INR")
    assert exc.value.retryable is True
    await provider._close()