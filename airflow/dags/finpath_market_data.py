"""FinPath market-data refresh DAG.

Runs the price/FX refresh as an isolated container so the scheduler never holds
provider credentials or database connections in-process. The job itself is
idempotent and takes a per-user advisory lock, so overlapping DAG runs are safe
even if Airflow retries.

Provider API keys are read from the backend environment: configure them in the
Airflow container env (or a Docker secret) — they are never stored in the DAG.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.docker.operators.docker import DockerOperator

DAG_ID = "finpath_market_data"
BACKEND_IMAGE = os.getenv("FINPATH_BACKEND_IMAGE", "finpath-backend:latest")
DOCKER_NETWORK = os.getenv("FINPATH_DOCKER_NETWORK", "finpath_default")
DOCKER_URL = os.getenv("FINPATH_DOCKER_URL", "unix://var/run/docker.sock")

POSTGRES_USER = os.getenv("POSTGRES_USER", "finpath")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "finpath_dev_password")
POSTGRES_DB = os.getenv("POSTGRES_DB", "finpath")
APP_DB_PASSWORD = os.getenv("APP_DB_PASSWORD", "finpath_app_dev_password")

PIPELINE_ENV = {
    "ENV": "dev",
    "DATABASE_URL": (
        f"postgresql+asyncpg://finpath_app:{APP_DB_PASSWORD}@postgres:5432/{POSTGRES_DB}"
    ),
    "MIGRATION_DATABASE_URL": (
        f"postgresql+psycopg://{POSTGRES_USER}:{POSTGRES_PASSWORD}@postgres:5432/{POSTGRES_DB}"
    ),
    # The batch job iterates every user, so it uses the RLS-bypassing owner role.
    "BATCH_DATABASE_URL": (
        f"postgresql+asyncpg://{POSTGRES_USER}:{POSTGRES_PASSWORD}@postgres:5432/{POSTGRES_DB}"
    ),
    "JWT_SECRET_KEY": os.getenv(
        "JWT_SECRET_KEY", "dev-only-change-me-before-production-minimum-32-bytes"
    ),
    "STORAGE_BACKEND": os.getenv("STORAGE_BACKEND", "auto"),
    "ALPHA_VANTAGE_API_KEY": os.getenv("ALPHA_VANTAGE_API_KEY", ""),
    "COINGECKO_API_KEY": os.getenv("COINGECKO_API_KEY", ""),
    "EXCHANGE_RATE_API_KEY": os.getenv("EXCHANGE_RATE_API_KEY", ""),
    "MARKET_DATA_REQUEST_TIMEOUT_SECONDS": os.getenv(
        "MARKET_DATA_REQUEST_TIMEOUT_SECONDS", "10"
    ),
    "MARKET_DATA_RETRY_MAX_ATTEMPTS": os.getenv("MARKET_DATA_RETRY_MAX_ATTEMPTS", "3"),
    "MARKET_DATA_STALE_THRESHOLD_MINUTES": os.getenv(
        "MARKET_DATA_STALE_THRESHOLD_MINUTES", "240"
    ),
}

default_args = {
    "owner": "finpath",
    "retries": 2,
    "retry_delay": timedelta(minutes=10),
}

with DAG(
    dag_id=DAG_ID,
    description="Refresh stored market prices and FX rates for held assets.",
    schedule="*/30 * * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["finpath", "market-data"],
) as dag:
    refresh_market_data = DockerOperator(
        task_id="refresh_market_data",
        image=BACKEND_IMAGE,
        command="python -m app.jobs.market_data_updater",
        environment=PIPELINE_ENV,
        network_mode=DOCKER_NETWORK,
        docker_url=DOCKER_URL,
        auto_remove="success",
        mount_tmp_dir=False,
    )
