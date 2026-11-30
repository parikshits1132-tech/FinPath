"""Tests for the Prometheus metrics endpoint and request instrumentation."""

from __future__ import annotations

import re

from httpx import AsyncClient

from tests.conftest import register_and_login
from tests.helpers import create_account


def _sample(payload: str, metric: str) -> float | None:
    """Return the numeric value of an unlabelled metric sample, if present."""
    match = re.search(rf"^{re.escape(metric)} ([0-9.eE+-]+)$", payload, re.MULTILINE)
    return float(match.group(1)) if match else None


async def test_metrics_endpoint_exposes_prometheus_text(client: AsyncClient) -> None:
    """The scrape endpoint serves Prometheus text and records request latency."""
    health = await client.get("/api/v1/health")
    assert health.status_code == 200, health.text

    response = await client.get("/metrics")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/plain")

    body = response.text
    assert "finpath_http_requests_total" in body
    assert "finpath_http_request_duration_seconds" in body
    # The route template is used as the path label (low cardinality, so path
    # parameters are collapsed). FastAPI reports included routers' templates
    # without the include prefix, so match on the route suffix.
    request_lines = [
        line for line in body.splitlines() if line.startswith("finpath_http_requests_total{")
    ]
    assert any("/health" in line for line in request_lines), request_lines
    assert any('method="GET"' in line for line in request_lines), request_lines


async def test_metrics_gauges_refresh_from_database(client: AsyncClient) -> None:
    """Domain gauges reflect the database after a scrape, including snapshot freshness."""
    _, headers = await register_and_login(client, "metrics@example.com")
    await create_account(client, headers, opening_balance="100000.0000")
    built = await client.post("/api/v1/net-worth/build", headers=headers, json={})
    assert built.status_code == 200, built.text

    response = await client.get("/metrics")
    assert response.status_code == 200, response.text
    body = response.text

    snapshots = _sample(body, "finpath_net_worth_snapshots_total")
    transactions = _sample(body, "finpath_transactions_total")
    last_snapshot = _sample(body, "finpath_last_snapshot_timestamp_seconds")

    assert snapshots is not None and snapshots >= 1
    assert transactions is not None and transactions >= 0
    assert last_snapshot is not None and last_snapshot > 0
