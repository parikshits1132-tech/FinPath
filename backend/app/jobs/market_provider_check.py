"""Live provider verification: one bounded real call per configured provider.

Usage (inside the backend container, keys come from the environment)::

    python -m app.jobs.market_provider_check [--store]

Prints one JSON line per provider with the fetched price (or the sanitized
error). API keys are never printed — error text is scrubbed for
``apikey=``/``token=`` parameters before output. ``--store`` additionally
persists each successful quote through MarketDataService so the stored-price
APIs serve it (provider-labelled, with its real timestamp).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import re
import time
from typing import Any

from app.core.config import get_settings
from app.services.market_data.providers.alpha_vantage import AlphaVantageProvider
from app.services.market_data.providers.amfi import AmfiProvider
from app.services.market_data.providers.base import (
    AssetType,
    MarketDataProvider,
    ProviderError,
)
from app.services.market_data.providers.coingecko import CoinGeckoProvider
from app.services.market_data.providers.exchange_rate import ExchangeRateProvider
from app.services.market_data.providers.finnhub import FinnhubProvider
from app.services.market_data.providers.twelvedata import TwelveDataProvider

logger = logging.getLogger("finpath.jobs.market_provider_check")

_SECRET_RE = re.compile(r"(apikey|token|api_key)=[^&\s\"']+", re.IGNORECASE)


def _sanitize(text: str) -> str:
    return _SECRET_RE.sub(r"\1=***", text)[:300]


async def _check_quote(
    provider: MarketDataProvider, symbol: str, asset_type: AssetType, currency: str
) -> dict[str, Any]:
    """One get_latest_price call; returns a sanitized result dict."""
    started = time.perf_counter()
    try:
        quote = await provider.get_latest_price(symbol, asset_type, currency)
        return {
            "provider": provider.provider_name,
            "ok": True,
            "symbol": quote.asset_symbol,
            "price": str(quote.price),
            "currency": quote.quote_currency,
            "market_timestamp": quote.market_timestamp.isoformat(),
            "data_status": quote.data_status,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "_quote": quote,
        }
    except ProviderError as exc:
        return {
            "provider": provider.provider_name,
            "ok": False,
            "error": _sanitize(exc.message),
            "retryable": exc.retryable,
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    except Exception as exc:  # noqa: BLE001 - report, never leak, keep going
        return {
            "provider": provider.provider_name,
            "ok": False,
            "error": _sanitize(f"{type(exc).__name__}: {exc}"),
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }


async def _check_fx() -> dict[str, Any]:
    provider = ExchangeRateProvider()
    started = time.perf_counter()
    try:
        quote = await provider.get_exchange_rate("USD", "INR")
        return {
            "provider": provider.provider_name,
            "ok": True,
            "symbol": "USD/INR",
            "price": str(quote.rate),
            "currency": "INR",
            "market_timestamp": quote.rate_timestamp.isoformat(),
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "provider": provider.provider_name,
            "ok": False,
            "error": _sanitize(f"{type(exc).__name__}: {exc}"),
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    finally:
        await provider._close()


async def _check_amfi() -> dict[str, Any]:
    settings = get_settings()
    if not settings.amfi_nav_enabled:
        return {"provider": "amfi", "ok": False, "error": "AMFI_NAV_ENABLED is false (skipped)"}
    provider = AmfiProvider()
    started = time.perf_counter()
    try:
        code = await provider.resolve_symbol("Large Cap", "mutual_fund")
        if code is None:
            return {
                "provider": "amfi",
                "ok": False,
                "error": "No scheme matched 'Large Cap' in NAV file",
                "latency_ms": round((time.perf_counter() - started) * 1000),
            }
        quote = await provider.get_latest_price(code, "mutual_fund")
        return {
            "provider": "amfi",
            "ok": True,
            "symbol": code,
            "name": quote.asset_name,
            "price": str(quote.price),
            "currency": quote.quote_currency,
            "market_timestamp": quote.market_timestamp.isoformat(),
            "data_status": quote.data_status,
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "_quote": quote,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "provider": "amfi",
            "ok": False,
            "error": _sanitize(f"{type(exc).__name__}: {exc}"),
            "latency_ms": round((time.perf_counter() - started) * 1000),
        }
    finally:
        await provider._close()


async def run(*, store: bool) -> int:
    """Check every configured provider once; return 0 iff all configured pass."""
    settings = get_settings()
    checks: list[dict[str, Any]] = []

    def configured(name: str, present: bool) -> bool:
        logger.info("%s configured=%s", name, present)
        return present

    if configured("alpha_vantage", bool(settings.alpha_vantage_api_key)):
        provider: MarketDataProvider = AlphaVantageProvider()
        try:
            checks.append(await _check_quote(provider, "AAPL", "equity", "USD"))
        finally:
            await provider._close()
    if configured("twelvedata", bool(settings.twelve_data_api_key)):
        provider = TwelveDataProvider()
        try:
            checks.append(await _check_quote(provider, "AAPL", "equity", "USD"))
        finally:
            await provider._close()
    if configured("finnhub", bool(settings.finnhub_api_key)):
        provider = FinnhubProvider()
        try:
            checks.append(await _check_quote(provider, "AAPL", "equity", "USD"))
        finally:
            await provider._close()
    cg = CoinGeckoProvider()
    try:
        checks.append(await _check_quote(cg, "BTC", "crypto", "INR"))
    finally:
        await cg._close()
    checks.append(await _check_fx())
    checks.append(await _check_amfi())

    storable = []
    for result in checks:
        quote = result.pop("_quote", None)
        if quote is not None:
            storable.append(quote)
        print(json.dumps(result, default=str))
    passed = sum(1 for r in checks if r["ok"])
    print(f"market_provider_check: {passed}/{len(checks)} ok")

    if store and storable:
        from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

        from app.services.market_data.services.market_data_service import MarketDataService

        engine = create_async_engine(settings.batch_database_url, pool_pre_ping=True)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        try:
            async with factory() as session, session.begin():
                service = MarketDataService(session)
                for quote in storable:
                    try:
                        await service.store_price(quote)
                    except Exception as exc:  # noqa: BLE001 - one bad store must not lose the rest
                        logger.warning(
                            "store failed for %s/%s: %s",
                            quote.provider,
                            quote.asset_symbol,
                            _sanitize(str(exc)),
                        )
                print(f"stored {len(storable)} quote(s) via MarketDataService")
        finally:
            await engine.dispose()

    checked = [
        r
        for r in checks
        if not (r["provider"] == "amfi" and not r["ok"] and "skipped" in r.get("error", ""))
    ]
    return 0 if all(r["ok"] for r in checked) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify market-data providers with live calls")
    parser.add_argument("--store", action="store_true", help="Persist fetched quotes")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    return asyncio.run(run(store=args.store))


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
