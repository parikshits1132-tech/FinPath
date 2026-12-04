"""Dataset handlers registered with the ingestion kernel."""

from __future__ import annotations

from app.services.ingestion.handlers.transactions import TransactionsHandler

__all__ = ["TransactionsHandler"]
