"""Dataset handlers registered with the ingestion kernel."""

from __future__ import annotations

from app.services.ingestion.handlers.holdings import HoldingsHandler
from app.services.ingestion.handlers.records import (
    AssetsHandler,
    BalancesHandler,
    LiabilitiesHandler,
)
from app.services.ingestion.handlers.transactions import TransactionsHandler

__all__ = [
    "AssetsHandler",
    "BalancesHandler",
    "HoldingsHandler",
    "LiabilitiesHandler",
    "TransactionsHandler",
]
