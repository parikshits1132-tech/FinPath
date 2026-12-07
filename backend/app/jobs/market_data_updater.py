"""Price refresh orchestration for manual and scheduled runs.

The updater only touches assets the user actually holds (investment holdings and
legacy symbol-linked assets). Each run is recorded in
``market_data_refresh_runs``, protected by a PostgreSQL advisory lock so two
refreshes cannot overlap for the same user. Failures are isolated per asset:
one bad symbol never aborts the rest, and the last valid stored price is kept
when a provider returns nothing usable.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, TypedDict, cast
from uuid import UUID

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import (
    Asset,
    InvestmentHolding,
    InvestmentInstrument,
    MarketDataRefreshRun,
)
from app.services.market_data.providers.base import MarketDataQuote, ProviderError
from app.services.market_data.services.market_data_service import (
    PRICE_PROVIDERS,
    MarketDataService,
)

logger = logging.getLogger("finpath.market_data.job")
AssetTypeLiteral = Literal["equity", "etf", "crypto", "forex"]
RefreshStatus = Literal["running", "success", "partial", "failed", "skipped"]


@dataclass(frozen=True)
class RefreshTarget:
    """One asset the refresh job should price, with its provider identity."""

    symbol: str
    asset_type: AssetTypeLiteral
    provider: str | None
    provider_asset_id: str | None
    quote_currency: str


class RefreshSummary(TypedDict):
    """Outcome of one user's refresh run (API-safe primitives only)."""

    user_id: str
    run_id: UUID | None
    status: RefreshStatus
    total: int
    success: int
    failed: int
    timestamp: str


class FullRefreshSummary(TypedDict):
    """Outcome of a scheduled refresh across every user."""

    users: int
    results: list[RefreshSummary]
    timestamp: str


def _lock_key(user_id: UUID) -> int:
    """Stable signed 63-bit advisory-lock key for one user."""
    return int(user_id.int % (2**63 - 1))


class MarketDataUpdater:
    """Scheduled/manual price update job with idempotent processing."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.settings = get_settings()

    async def _begin_run(
        self, user_id: UUID, scope: str
    ) -> tuple[MarketDataRefreshRun | None, bool]:
        """Try to start a run; return (row, acquired_lock)."""
        acquired = bool(
            await self.session.scalar(
                text("SELECT pg_try_advisory_xact_lock(:key)"),
                {"key": _lock_key(user_id)},
            )
        )
        if not acquired:
            skipped = MarketDataRefreshRun(
                user_id=user_id,
                scope=scope,
                status="skipped",
                total=0,
                success_count=0,
                failure_count=0,
                detail={"reason": "another refresh is already running"},
                completed_at=datetime.now(UTC),
            )
            self.session.add(skipped)
            await self.session.flush()
            await self.session.refresh(skipped)
            return skipped, False

        # A previous crashed run may have left a "running" row behind. The
        # partial unique index allows only one such row per user, so close it
        # before starting a new one.
        await self.session.execute(
            update(MarketDataRefreshRun)
            .where(
                MarketDataRefreshRun.user_id == user_id,
                MarketDataRefreshRun.status == "running",
            )
            .values(
                status="failed",
                completed_at=datetime.now(UTC),
                detail={"reason": "interrupted by a later refresh"},
            )
        )

        run = MarketDataRefreshRun(
            user_id=user_id,
            scope=scope,
            status="running",
            total=0,
            success_count=0,
            failure_count=0,
            detail={},
        )
        self.session.add(run)
        await self.session.flush()
        await self.session.refresh(run)
        return run, True

    async def _finish_run(
        self,
        run: MarketDataRefreshRun,
        *,
        total: int,
        success: int,
        failed: int,
        failures: list[dict[str, str]],
    ) -> None:
        if total == 0 or failed == 0:
            status = "success"
        elif success == 0:
            status = "failed"
        else:
            status = "partial"
        run.total = total
        run.success_count = success
        run.failure_count = failed
        run.status = status
        run.detail = {"failures": failures[:50]}
        run.completed_at = datetime.now(UTC)
        await self.session.flush()

    async def refresh_user_portfolio(
        self,
        user_id: str,
        *,
        scope: str = "manual",
        symbols: list[str] | None = None,
    ) -> RefreshSummary:
        """Refresh prices for one user's holdings and symbol-linked assets."""
        uid = UUID(user_id)
        run, acquired = await self._begin_run(uid, scope)
        if not acquired:
            return {
                "user_id": user_id,
                "run_id": run.id if run else None,
                "status": "skipped",
                "total": 0,
                "success": 0,
                "failed": 0,
                "timestamp": datetime.now(UTC).isoformat(),
            }

        service = MarketDataService(self.session)
        success = 0
        failed = 0
        failures: list[dict[str, str]] = []

        try:
            targets = await self._targets(uid)
            if symbols:
                wanted = {item.strip().upper() for item in symbols if item.strip()}
                targets = [
                    target for target in targets if target.symbol.upper() in wanted
                ]

            # CoinGecko supports true multi-coin requests keyed by explicit
            # coin ID. Group those holdings by quote currency to minimise calls;
            # everything else is fetched individually (and falls back to
            # individual calls if a batch fails).
            batch_groups: dict[str, list[RefreshTarget]] = defaultdict(list)
            individual: list[RefreshTarget] = []
            for target in targets:
                if target.provider == "coingecko" and target.provider_asset_id:
                    batch_groups[target.quote_currency].append(target)
                else:
                    individual.append(target)

            for currency, group in batch_groups.items():
                if len(group) < 2:
                    individual.extend(group)
                    continue
                try:
                    quotes = await service.get_multiple_prices(
                        [(target.symbol, target.asset_type) for target in group],
                        provider_name="coingecko",
                        quote_currency=currency,
                        provider_asset_ids={
                            target.symbol: target.provider_asset_id
                            for target in group
                            if target.provider_asset_id is not None
                        },
                        fallback=False,
                    )
                except ProviderError as exc:
                    logger.warning("CoinGecko batch failed: %s", exc.message)
                    individual.extend(group)
                    continue
                by_symbol = {quote.asset_symbol.upper(): quote for quote in quotes}
                for target in group:
                    quote = by_symbol.get(target.symbol.upper())
                    if quote is None:
                        individual.append(target)
                    elif await self._apply_quote(service, target, quote, failures):
                        success += 1
                    else:
                        failed += 1

            for target in individual:
                try:
                    quote = await service.get_latest_price(
                        symbol=target.symbol,
                        asset_type=target.asset_type,
                        provider_name=target.provider,
                        quote_currency=target.quote_currency,
                        provider_asset_id=target.provider_asset_id,
                    )
                except ProviderError as exc:
                    failed += 1
                    failures.append(
                        {"symbol": target.symbol, "reason": exc.message}
                    )
                    logger.warning(
                        "Provider failed for %s: %s", target.symbol, exc.message
                    )
                    continue
                except Exception as exc:  # pragma: no cover - defensive isolation
                    failed += 1
                    failures.append(
                        {"symbol": target.symbol, "reason": type(exc).__name__}
                    )
                    logger.exception(
                        "Failed to update price for %s: %s", target.symbol, exc
                    )
                    continue

                if quote is None:
                    failed += 1
                    failures.append(
                        {"symbol": target.symbol, "reason": "no price returned"}
                    )
                elif await self._apply_quote(service, target, quote, failures):
                    success += 1
                else:
                    failed += 1

            # Refresh FX so foreign-currency holdings can be valued in INR.
            # Frankfurter is a free provider, so this does not consume a quota.
            fx_currencies = sorted(
                {
                    target.quote_currency.upper()
                    for target in targets
                    if target.quote_currency.upper() != "INR"
                }
            )
            for currency in fx_currencies:
                try:
                    await service.fetch_exchange_rate(currency, "INR")
                    success += 1
                except ProviderError as exc:
                    failed += 1
                    failures.append(
                        {"symbol": f"{currency}/INR", "reason": exc.message}
                    )
                    logger.warning(
                        "FX refresh failed for %s/INR: %s", currency, exc.message
                    )
                except Exception as exc:  # pragma: no cover - defensive isolation
                    failed += 1
                    failures.append(
                        {"symbol": f"{currency}/INR", "reason": type(exc).__name__}
                    )
                    logger.exception("FX refresh failed for %s/INR: %s", currency, exc)
        finally:
            await service.close_providers()

        total = success + failed
        assert run is not None
        await self._finish_run(
            run, total=total, success=success, failed=failed, failures=failures
        )
        return {
            "user_id": user_id,
            "run_id": run.id,
            "status": cast(RefreshStatus, run.status),
            "total": total,
            "success": success,
            "failed": failed,
            "timestamp": datetime.now(UTC).isoformat(),
        }

    async def _apply_quote(
        self,
        service: MarketDataService,
        target: RefreshTarget,
        quote: MarketDataQuote,
        failures: list[dict[str, str]],
    ) -> bool:
        """Validate and persist one quote, isolating per-asset failures."""
        try:
            stored = await service.store_price(quote)
        except Exception as exc:  # pragma: no cover - defensive isolation
            failures.append({"symbol": target.symbol, "reason": type(exc).__name__})
            logger.exception(
                "Failed to store price for %s: %s", target.symbol, exc
            )
            return False
        if stored is None:
            failures.append(
                {"symbol": target.symbol, "reason": "quote rejected by validation"}
            )
            return False
        return True

    async def _targets(self, user_id: UUID) -> list[RefreshTarget]:
        """Return de-duplicated refresh targets for a user's held assets."""
        seen: set[tuple[str, str, str | None]] = set()
        targets: list[RefreshTarget] = []

        holdings = (
            await self.session.execute(
                select(InvestmentInstrument)
                .join(
                    InvestmentHolding,
                    InvestmentHolding.instrument_id == InvestmentInstrument.id,
                )
                .where(InvestmentHolding.user_id == user_id)
            )
        ).scalars().all()
        for instrument in holdings:
            # Instruments with no price feed (for example mutual-fund scheme
            # codes) are deliberately excluded: refreshing them would report a
            # failure on every run for data no provider can supply.
            if instrument.provider not in PRICE_PROVIDERS:
                continue
            key = (instrument.symbol, instrument.asset_type, instrument.provider)
            if key in seen:
                continue
            seen.add(key)
            targets.append(
                RefreshTarget(
                    symbol=instrument.symbol,
                    asset_type=instrument.asset_type,  # type: ignore[arg-type]
                    provider=instrument.provider,
                    provider_asset_id=instrument.provider_asset_id,
                    quote_currency=instrument.quote_currency,
                )
            )

        assets = (
            await self.session.execute(
                select(Asset).where(
                    Asset.user_id == user_id, Asset.asset_symbol.is_not(None)
                )
            )
        ).scalars().all()
        for asset in assets:
            if not asset.asset_symbol:
                continue
            asset_key = (asset.asset_symbol, asset.asset_type or "equity", None)
            if asset_key in seen:
                continue
            seen.add(asset_key)
            targets.append(
                RefreshTarget(
                    symbol=asset.asset_symbol,
                    asset_type=(asset.asset_type or "equity"),  # type: ignore[arg-type]
                    provider=None,
                    provider_asset_id=None,
                    quote_currency=asset.currency or "INR",
                )
            )
        return targets

    async def list_runs(
        self, user_id: UUID, *, limit: int = 20
    ) -> list[MarketDataRefreshRun]:
        """Return the user's most recent refresh runs."""
        stmt = (
            select(MarketDataRefreshRun)
            .where(MarketDataRefreshRun.user_id == user_id)
            .order_by(MarketDataRefreshRun.started_at.desc())
            .limit(max(1, min(limit, 100)))
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def run_full_refresh(self) -> FullRefreshSummary:
        """Refresh every user with holdings or symbol-linked assets.

        Intended for the batch/owner connection used by the scheduled Airflow
        DAG. Each user is processed idempotently and failures stay isolated.
        """
        user_ids: set[UUID] = set()
        holding_users = (
            await self.session.execute(select(InvestmentHolding.user_id).distinct())
        ).scalars().all()
        user_ids.update(holding_users)
        asset_users = (
            await self.session.execute(
                select(Asset.user_id).where(Asset.asset_symbol.is_not(None)).distinct()
            )
        ).scalars().all()
        user_ids.update(asset_users)

        summaries = []
        for user_id in sorted(user_ids, key=str):
            summaries.append(
                await self.refresh_user_portfolio(str(user_id), scope="scheduled")
            )
        return {
            "users": len(summaries),
            "results": summaries,
            "timestamp": datetime.now(UTC).isoformat(),
        }


async def run() -> FullRefreshSummary:
    """Run a full scheduled refresh through the RLS-bypassing batch role."""
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    settings = get_settings()
    engine = create_async_engine(settings.batch_database_url, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with factory() as session, session.begin():
            summary = await MarketDataUpdater(session).run_full_refresh()
        logger.info(
            "market data refresh complete: %s users at %s",
            summary["users"],
            summary["timestamp"],
        )
        return summary
    finally:
        await engine.dispose()


def main() -> int:
    """CLI entrypoint for the scheduled market data batch."""
    summary = asyncio.run(run())
    return int(summary.get("users", 0))


if __name__ == "__main__":
    raise SystemExit(main())
