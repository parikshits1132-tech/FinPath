"""FinPath FastAPI application entrypoint."""

from __future__ import annotations

import logging
import time

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.accounts import router as accounts_router
from app.api.v1.admin_demo import router as admin_demo_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.budgets import router as budgets_router
from app.api.v1.categories import router as categories_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.data_sources import router as data_sources_router
from app.api.v1.exports import router as exports_router
from app.api.v1.goals import router as goals_router
from app.api.v1.health import router as health_router
from app.api.v1.imports import router as imports_router
from app.api.v1.insights import router as insights_router
from app.api.v1.investments import router as investments_router
from app.api.v1.mapping_profiles import router as mapping_profiles_router
from app.api.v1.market import router as market_router
from app.api.v1.market_data import router as market_data_router
from app.api.v1.networth import router as networth_router
from app.api.v1.portfolio import assets_router, liabilities_router
from app.api.v1.transactions import cashflow_router, transactions_router
from app.core import metrics
from app.core.config import get_settings

logger = logging.getLogger("finpath.metrics")


def _path_template(request: Request) -> str:
    """Return the matched route template (low cardinality) or the raw path."""
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else request.url.path


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title="FinPath API",
        version="0.1.0",
        description="Personal finance, cash flow, and net worth intelligence API.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def prometheus_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        """Record request count and latency per route template and status."""
        method = request.method
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            metrics.REQUEST_COUNT.labels(
                method=method, path=_path_template(request), status="500"
            ).inc()
            raise
        duration = time.perf_counter() - start
        path = _path_template(request)
        metrics.REQUEST_COUNT.labels(
            method=method, path=path, status=str(response.status_code)
        ).inc()
        metrics.REQUEST_LATENCY.labels(method=method, path=path).observe(duration)
        return response

    # Root health alias: container/host probes conventionally hit /health,
    # while the versioned route lives at /api/v1/health.
    @app.get("/health", include_in_schema=False)
    async def root_health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics() -> Response:
        """Expose Prometheus metrics, refreshing database-backed gauges first."""
        try:
            await metrics.refresh_gauges()
        except Exception:  # pragma: no cover - never fail a scrape on gauge refresh
            logger.warning("metrics gauge refresh failed", exc_info=True)
        payload, content_type = metrics.render()
        return Response(content=payload, media_type=content_type)

    app.include_router(health_router, prefix="/api/v1")
    app.include_router(dashboard_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(accounts_router, prefix="/api/v1")
    app.include_router(imports_router, prefix="/api/v1")
    app.include_router(data_sources_router, prefix="/api/v1")
    app.include_router(mapping_profiles_router, prefix="/api/v1")
    app.include_router(categories_router, prefix="/api/v1")
    app.include_router(cashflow_router, prefix="/api/v1")
    app.include_router(transactions_router, prefix="/api/v1")
    app.include_router(budgets_router, prefix="/api/v1")
    app.include_router(assets_router, prefix="/api/v1")
    app.include_router(liabilities_router, prefix="/api/v1")
    app.include_router(goals_router, prefix="/api/v1")
    app.include_router(insights_router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(networth_router, prefix="/api/v1")
    app.include_router(market_data_router, prefix="/api/v1")
    app.include_router(market_router, prefix="/api/v1")
    app.include_router(admin_demo_router, prefix="/api/v1")
    app.include_router(investments_router, prefix="/api/v1")
    app.include_router(exports_router, prefix="/api/v1")
    return app


app = create_app()
