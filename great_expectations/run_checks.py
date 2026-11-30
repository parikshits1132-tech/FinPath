"""Great Expectations data-quality gate for the FinPath monthly pipeline.

Validates ``financial_transactions`` and ``net_worth_snapshots`` against
column-level expectation suites and exits non-zero when any expectation fails,
so the Airflow DAG halts before publishing bad data. Runs in its own container
image (see ``Dockerfile``); it connects with the RLS-bypassing owner role so the
checks cover every user's rows.
"""

from __future__ import annotations

import logging
import os
import sys
from typing import TYPE_CHECKING

import great_expectations as gx
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

if TYPE_CHECKING:  # pragma: no cover - typing only
    from great_expectations.core.expectation_suite import ExpectationSuite

logger = logging.getLogger("finpath.dq")

# Columns stored as NUMERIC that are coerced to float for vectorised checks.
_MONEY_COLUMNS = {
    "financial_transactions": ["amount"],
    "net_worth_snapshots": [
        "accounts_cash_total",
        "accounts_debt_total",
        "assets_total",
        "liabilities_total",
        "total_assets",
        "total_liabilities",
        "net_worth",
        "net_worth_identity_delta",
    ],
}


def _engine() -> Engine:
    """Build the synchronous owner-role SQLAlchemy engine."""
    url = os.environ.get("MIGRATION_DATABASE_URL")
    if not url:
        raise SystemExit("MIGRATION_DATABASE_URL is required for the dq gate")
    return create_engine(url)


def _load(engine: Engine, table: str) -> pd.DataFrame:
    """Load a table and coerce its money columns to float."""
    frame = pd.read_sql_table(table, engine)
    for column in _MONEY_COLUMNS.get(table, []):
        if column in frame.columns:
            frame[column] = pd.to_numeric(frame[column])
    return frame


def _financial_transactions_expectations() -> list[object]:
    """Column-level expectations for the transaction ledger."""
    e = gx.expectations
    return [
        e.ExpectColumnValuesToNotBeNull(column="user_id"),
        e.ExpectColumnValuesToNotBeNull(column="account_id"),
        e.ExpectColumnValuesToNotBeNull(column="transaction_date"),
        e.ExpectColumnValuesToNotBeNull(column="description_raw"),
        e.ExpectColumnValuesToNotBeNull(column="fingerprint"),
        e.ExpectColumnValuesToBeInSet(column="direction", value_set=["debit", "credit"]),
        e.ExpectColumnValuesToBeInSet(column="currency", value_set=["INR"]),
        e.ExpectColumnValuesToBeInSet(
            column="categorisation_source",
            value_set=["uncategorised", "rule", "manual"],
        ),
        e.ExpectColumnValuesToBeBetween(column="amount", min_value=0, strict_min=True),
        e.ExpectCompoundColumnsToBeUnique(column_list=["user_id", "fingerprint"]),
    ]


def _net_worth_expectations() -> list[object]:
    """Column-level expectations for monthly net worth snapshots."""
    e = gx.expectations
    return [
        e.ExpectColumnValuesToNotBeNull(column="user_id"),
        e.ExpectColumnValuesToNotBeNull(column="snapshot_month"),
        e.ExpectColumnValuesToNotBeNull(column="net_worth"),
        e.ExpectColumnValuesToBeInSet(column="currency", value_set=["INR"]),
        e.ExpectCompoundColumnsToBeUnique(column_list=["user_id", "snapshot_month"]),
        # net_worth == total_assets - total_liabilities, expressed as a derived
        # delta column and checked within a 1-paisa tolerance.
        e.ExpectColumnValuesToBeBetween(
            column="net_worth_identity_delta", min_value=-0.0001, max_value=0.0001
        ),
    ]


def _prepare(table: str, frame: pd.DataFrame) -> pd.DataFrame:
    """Add any derived columns an expectation depends on."""
    if table == "net_worth_snapshots":
        frame = frame.copy()
        frame["net_worth_identity_delta"] = (
            frame["total_assets"] - frame["total_liabilities"] - frame["net_worth"]
        )
    return frame


def _validate(
    context: gx.DataContext,
    table: str,
    frame: pd.DataFrame,
    expectations: list[object],
) -> list[str]:
    """Run one suite against ``frame`` and return human-readable failures."""
    datasource = context.data_sources.add_pandas(name=f"finpath_{table}")
    asset = datasource.add_dataframe_asset(name=f"{table}_asset")
    batch_definition = asset.add_batch_definition_whole_dataframe(f"{table}_batch")
    batch = batch_definition.get_batch(batch_parameters={"dataframe": frame})

    suite: ExpectationSuite = context.suites.add(
        gx.ExpectationSuite(name=f"{table}_suite")
    )
    for expectation in expectations:
        suite.add_expectation(expectation)

    result = batch.validate(suite)
    failures: list[str] = []
    for check in result.results:
        if check.success:
            continue
        config = check.expectation_config
        detail = ", ".join(f"{k}={v}" for k, v in (config.kwargs or {}).items())
        failures.append(f"{table}: {config.type} ({detail})")
    return failures


def run() -> list[str]:
    """Validate every registered table and return the collected failures."""
    engine = _engine()
    context = gx.get_context(mode="ephemeral")
    failures: list[str] = []
    checks = {
        "financial_transactions": _financial_transactions_expectations(),
        "net_worth_snapshots": _net_worth_expectations(),
    }
    try:
        for table, expectations in checks.items():
            frame = _prepare(table, _load(engine, table))
            logger.info("dq: validating %s (%d rows)", table, len(frame))
            failures.extend(_validate(context, table, frame, expectations))
    finally:
        engine.dispose()
    return failures


def main() -> int:
    """CLI entrypoint for the Great Expectations data-quality gate."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    failures = run()
    for failure in failures:
        logger.error("dq failure: %s", failure)
    print(f"dq_expectations: {'FAILED' if failures else 'PASSED'}")
    return 1 if failures else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
