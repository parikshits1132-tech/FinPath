"""Tests for synthetic output formats, defect injection, and investment fixtures."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from finpath_core.ingestion import parse_bank_csv
from finpath_core.synthetic import generate_dataset, write_dataset


def test_output_formats_are_selectable(tmp_path: Path) -> None:
    """Callers can request only the formats they need without breaking defaults."""
    dataset = generate_dataset(
        num_users=2, months=2, seed=5, end_month=date(2026, 3, 1)
    )

    parquet_only = write_dataset(dataset, tmp_path / "parquet", formats=("parquet",))
    assert Path(parquet_only["transactions_parquet"]).exists()
    assert not (tmp_path / "parquet" / "statements").exists()
    assert not (tmp_path / "parquet" / "users.json").exists()

    write_dataset(dataset, tmp_path / "json", formats=("json",))
    assert (tmp_path / "json" / "users.json").exists()
    assert not (tmp_path / "json" / "transactions.parquet").exists()

    with pytest.raises(ValueError):
        write_dataset(dataset, tmp_path / "bad", formats=("xml",))


def test_defect_injection_is_deterministic_and_parseable(tmp_path: Path) -> None:
    """Injected duplicates and invalid rows are counted and surfaced by the parser."""
    kwargs = {
        "num_users": 3,
        "months": 3,
        "seed": 17,
        "end_month": date(2026, 3, 1),
        "duplicate_rate": 0.1,
        "missing_value_rate": 0.05,
        "invalid_row_rate": 0.05,
    }
    first = generate_dataset(**kwargs)
    second = generate_dataset(**kwargs)
    assert first.summary() == second.summary()
    assert first.transactions == second.transactions
    assert first.statement_defects == second.statement_defects

    injected = first.injected
    assert injected["duplicates"] > 0
    assert injected["missing_amount"] + injected["missing_description"] > 0
    assert injected["invalid_date"] > 0
    assert first.summary()["statement_rows"] == (
        len(first.transactions) + len(first.statement_defects)
    )

    write_dataset(first, tmp_path)
    parsed_transactions = 0
    parsed_errors = 0
    total_rows = 0
    for statement in (tmp_path / "statements").glob("*.csv"):
        result = parse_bank_csv(statement.read_bytes())
        parsed_transactions += len(result.transactions)
        parsed_errors += len(result.errors)
        total_rows += result.total_rows

    assert parsed_transactions == len(first.transactions)
    assert parsed_errors == len(first.statement_defects)
    assert total_rows == first.summary()["statement_rows"]
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["injected"]["duplicates"] == injected["duplicates"]


def test_investment_fixtures_use_real_identities_without_prices(tmp_path: Path) -> None:
    """Holdings use real securities; quantities are simulated and no price is generated."""
    dataset = generate_dataset(
        num_users=4,
        months=4,
        seed=9,
        end_month=date(2026, 3, 1),
        include_investments=True,
    )
    # Persona baskets: 4 + 4 + 4 + 7 holdings (investor holds the USD sleeve).
    assert len(dataset.holdings) == 19
    usd_holdings = [h for h in dataset.holdings if h["currency"] == "USD"]
    assert {h["symbol"] for h in usd_holdings} == {"AAPL", "MSFT", "NVDA", "VOO", "BTC"}
    assert {h["user_key"] for h in usd_holdings} == {
        "user-000",
        "user-001",
        "user-002",
        "user-003",
    }
    # Prices always come from the named provider at refresh time, never the generator.
    assert dataset.market_prices == []
    assert all(h["is_simulated"] is True for h in dataset.holdings)
    assert all("Simulated demo position" in h["notes"] for h in dataset.holdings)
    assert {h["provider"] for h in dataset.holdings} == {
        "alpha_vantage",
        "amfi",
        "coingecko",
        "finnhub",
    }
    assert all(h["exchange"] for h in dataset.holdings)

    paths = write_dataset(dataset, tmp_path)
    assert Path(paths["holdings_parquet"]).exists()
    assert "market_prices_parquet" not in paths
    table = pq.read_table(paths["holdings_parquet"])
    assert table.num_rows == len(dataset.holdings)
    assert set(table.column_names) >= {
        "user_key",
        "quantity",
        "scheme_code",
        "provider",
        "exchange",
        "is_simulated",
    }


def test_invalid_injection_rates_are_rejected() -> None:
    """Out-of-range probabilities fail fast rather than producing odd datasets."""
    with pytest.raises(ValueError):
        generate_dataset(num_users=1, months=1, duplicate_rate=1.5)
    with pytest.raises(ValueError):
        generate_dataset(num_users=1, months=1, missing_value_rate=-0.1)
    with pytest.raises(ValueError):
        generate_dataset(num_users=1, months=1, invalid_row_rate=2.0)
