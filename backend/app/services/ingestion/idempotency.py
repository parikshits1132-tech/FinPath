"""Deterministic idempotency keys for ingestion batches and rows."""

from __future__ import annotations

import hashlib
from typing import Any
from uuid import UUID


def _digest(parts: list[Any]) -> str:
    payload = "|".join("" if part is None else str(part) for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_batch_idempotency_key(
    *,
    user_id: UUID,
    source_code: str | None,
    dataset_type: str,
    checksum: str,
) -> str:
    """Return a stable batch key for one user, source, dataset, and payload."""
    return _digest([user_id, source_code or "", dataset_type, checksum])


def compute_row_idempotency_key(*parts: Any) -> str:
    """Return a stable row key from canonical values.

    Callers must pass the fields that define a row's identity for their
    dataset. The key is deliberately opaque so handlers can evolve their
    identity rules without changing the storage contract.
    """
    return _digest(list(parts))
