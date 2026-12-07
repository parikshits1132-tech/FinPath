"""Dataset-handler registry."""

from __future__ import annotations

from app.services.ingestion.base import DatasetHandler
from app.services.ingestion.handlers.holdings import HoldingsHandler
from app.services.ingestion.handlers.records import (
    AssetsHandler,
    BalancesHandler,
    LiabilitiesHandler,
)
from app.services.ingestion.handlers.transactions import TransactionsHandler

_HANDLERS: dict[str, DatasetHandler] = {}


def register_handler(handler: DatasetHandler) -> None:
    """Register a handler for its dataset type."""
    _HANDLERS[handler.dataset_type] = handler


def get_handler(dataset_type: str) -> DatasetHandler:
    """Return the handler for ``dataset_type`` or raise a clear error."""
    try:
        return _HANDLERS[dataset_type]
    except KeyError as exc:
        raise ValueError(f"No ingestion handler registered for {dataset_type!r}") from exc


def registered_dataset_types() -> list[str]:
    """Return the dataset types with a registered handler."""
    return sorted(_HANDLERS)


register_handler(TransactionsHandler())
register_handler(HoldingsHandler())
register_handler(AssetsHandler())
register_handler(LiabilitiesHandler())
register_handler(BalancesHandler())
