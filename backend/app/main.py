"""FinPath FastAPI application entrypoint."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.accounts import router as accounts_router
from app.api.v1.auth import router as auth_router
from app.api.v1.budgets import router as budgets_router
from app.api.v1.categories import router as categories_router
from app.api.v1.health import router as health_router
from app.api.v1.imports import router as imports_router
from app.api.v1.networth import router as networth_router
from app.api.v1.portfolio import assets_router, liabilities_router
from app.api.v1.transactions import cashflow_router, transactions_router
from app.core.config import get_settings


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
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(accounts_router, prefix="/api/v1")
    app.include_router(imports_router, prefix="/api/v1")
    app.include_router(categories_router, prefix="/api/v1")
    app.include_router(cashflow_router, prefix="/api/v1")
    app.include_router(transactions_router, prefix="/api/v1")
    app.include_router(budgets_router, prefix="/api/v1")
    app.include_router(assets_router, prefix="/api/v1")
    app.include_router(liabilities_router, prefix="/api/v1")
    app.include_router(networth_router, prefix="/api/v1")
    return app


app = create_app()
