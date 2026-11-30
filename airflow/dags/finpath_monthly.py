"""FinPath monthly pipeline DAG: ``monthly_snapshot -> dbt_run -> dq_expectations``.

Each step is executed in its own isolated container image through ``DockerOperator``
(the API backend image for the Python jobs, the dedicated dbt image for
transformations, and the Great Expectations image for the data-quality gate), so
the scheduler never runs domain, transformation, or data-quality code in-process.
Image and network names are overridable via environment variables.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.providers.docker.operators.docker import DockerOperator

DAG_ID = "finpath_monthly"
BACKEND_IMAGE = os.getenv("FINPATH_BACKEND_IMAGE", "finpath-backend:latest")
DBT_IMAGE = os.getenv("FINPATH_DBT_IMAGE", "finpath-dbt:latest")
GE_IMAGE = os.getenv("FINPATH_GE_IMAGE", "finpath-ge:latest")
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
    "BATCH_DATABASE_URL": (
        f"postgresql+asyncpg://{POSTGRES_USER}:{POSTGRES_PASSWORD}@postgres:5432/{POSTGRES_DB}"
    ),
    "JWT_SECRET_KEY": os.getenv(
        "JWT_SECRET_KEY", "dev-only-change-me-before-production-minimum-32-bytes"
    ),
    "STORAGE_BACKEND": os.getenv("STORAGE_BACKEND", "auto"),
    "MINIO_ENDPOINT": os.getenv("MINIO_ENDPOINT", "http://objectstore:9000"),
    "MINIO_ACCESS_KEY": os.getenv("MINIO_ACCESS_KEY", "minioadmin"),
    "MINIO_SECRET_KEY": os.getenv("MINIO_SECRET_KEY", "minioadmin"),
    "MINIO_BUCKET": os.getenv("MINIO_BUCKET", "finpath"),
    "DBT_HOST": "postgres",
    "DBT_PORT": "5432",
    "DBT_USER": POSTGRES_USER,
    "DBT_PASSWORD": POSTGRES_PASSWORD,
    "DBT_DBNAME": POSTGRES_DB,
    "DBT_SCHEMA": "analytics",
}

default_args = {
    "owner": "finpath",
    "retries": 1,
    "retry_delay": timedelta(minutes=5),
}

with DAG(
    dag_id=DAG_ID,
    description="Monthly net worth snapshot, dbt transforms, and data-quality gate.",
    schedule="0 2 1 * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["finpath", "networth", "dbt"],
) as dag:
    monthly_snapshot = DockerOperator(
        task_id="monthly_snapshot",
        image=BACKEND_IMAGE,
        command="python -m app.jobs.monthly_snapshot",
        environment=PIPELINE_ENV,
        network_mode=DOCKER_NETWORK,
        docker_url=DOCKER_URL,
        auto_remove="success",
        mount_tmp_dir=False,
    )

    dbt_run = DockerOperator(
        task_id="dbt_run",
        image=DBT_IMAGE,
        command="run --project-dir /opt/dbt --profiles-dir /opt/dbt",
        environment=PIPELINE_ENV,
        network_mode=DOCKER_NETWORK,
        docker_url=DOCKER_URL,
        auto_remove="success",
        mount_tmp_dir=False,
    )

    dq_expectations = DockerOperator(
        task_id="dq_expectations",
        image=GE_IMAGE,
        environment=PIPELINE_ENV,
        network_mode=DOCKER_NETWORK,
        docker_url=DOCKER_URL,
        auto_remove="success",
        mount_tmp_dir=False,
    )

    monthly_snapshot >> dbt_run >> dq_expectations
