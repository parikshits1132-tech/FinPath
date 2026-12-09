#!/bin/sh
# FinPath backend entrypoint: bring the database schema to Alembic head before
# starting the app, so an existing pgdata volume created by an older image
# upgrades in place instead of failing with "column ... does not exist".
# Set RUN_MIGRATIONS=false to skip (e.g. when migrations are managed externally).
set -e

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "Running database migrations (alembic upgrade head)..."
  alembic -c /app/backend/alembic.ini upgrade head
fi

exec "$@"
