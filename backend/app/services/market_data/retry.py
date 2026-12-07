"""Bounded exponential backoff with jitter for provider HTTP calls.

Providers mark transport errors, HTTP 429s and quota notices ``retryable``.
This helper retries only those failures, so invalid symbols or malformed
payloads still fail fast. Tests run with a single attempt by default; pass
``attempts`` explicitly to exercise the loop.
"""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable

from app.core.config import get_settings
from app.services.market_data.providers.base import ProviderError

logger = logging.getLogger("finpath.market_data.retry")


async def with_retry[T](
    operation: Callable[[], Awaitable[T]],
    *,
    provider: str,
    attempts: int | None = None,
    base_delay: float | None = None,
) -> T:
    """Run ``operation`` with exponential backoff and full jitter."""
    settings = get_settings()
    max_attempts = (
        attempts
        if attempts is not None
        else settings.market_data_retry_max_attempts
    )
    if attempts is None and settings.env == "test":
        max_attempts = 1
    max_attempts = max(1, max_attempts)
    delay = (
        base_delay
        if base_delay is not None
        else settings.market_data_retry_base_delay_seconds
    )

    for attempt in range(1, max_attempts + 1):
        try:
            return await operation()
        except ProviderError as exc:
            if not exc.retryable or attempt >= max_attempts:
                raise
            sleep_for = min(delay * (2 ** (attempt - 1)), 30.0)
            sleep_for += random.uniform(0, min(delay, 1.0))
            logger.warning(
                "%s attempt %s/%s failed (%s); retrying in %.2fs",
                provider,
                attempt,
                max_attempts,
                exc.message,
                sleep_for,
            )
            await asyncio.sleep(sleep_for)

    raise AssertionError("unreachable")
