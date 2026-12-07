"""Unified financial-data ingestion kernel.

Public entry points:

- :class:`~app.services.ingestion.pipeline.IngestionPipeline` for preview and
  finalization.
- :mod:`app.services.ingestion.sources` for the data-source registry.
- :mod:`app.services.ingestion.registry` for dataset handlers.
"""

from __future__ import annotations

from app.services.ingestion.base import (
    DatasetHandler,
    IngestionRequest,
    PreviewResult,
    ProcessResult,
    ValidationIssue,
)
from app.services.ingestion.pipeline import IngestionPipeline, UnknownSourceError
from app.services.ingestion.registry import (
    get_handler,
    register_handler,
    registered_dataset_types,
)

__all__ = [
    "DatasetHandler",
    "IngestionPipeline",
    "IngestionRequest",
    "PreviewResult",
    "ProcessResult",
    "UnknownSourceError",
    "ValidationIssue",
    "get_handler",
    "register_handler",
    "registered_dataset_types",
]
