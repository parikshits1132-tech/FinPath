# FinPath

Personal finance, cash flow, and net worth intelligence platform (India-first, INR default) built with transparent, reproducible data-engineering practices.

## Architecture (MVP)
- **Core Domain (`packages/finpath_core`)**: Pure, stateless Python functions using `Decimal` for all money math.
- **Backend (`backend/`)**: FastAPI, SQLAlchemy 2.0 (async), Alembic migrations, `pwdlib` (Argon2) + JWT auth, PostgreSQL Row-Level Security (`finpath_app` non-superuser role).
- **Frontend (`frontend/`)**: React + TypeScript (Vite) workspace for auth, accounts, transaction review, and statement imports.
- **Data & Observability (added in Sprints 2–5)**: S3-compatible object storage (RustFS locally; MinIO API) for raw CSV + Parquet archival, dbt Core on PostgreSQL, Apache Airflow DAG, Great Expectations, Prometheus + Grafana, React + TypeScript dashboard.

## Quick Start (Windows PowerShell)

1. Copy environment template and start Postgres, the S3-compatible object store, and run migrations:
   ```powershell
   .\scripts\setup.ps1
   ```
2. Start the API and web UI:
   ```powershell
   .\scripts\dev.ps1
   ```
3. Run backend lint, typecheck, and tests (including PostgreSQL RLS isolation tests):
   ```powershell
   .\scripts\test.ps1
   ```
4. Generate the deterministic synthetic demo dataset (CSV + JSON + Parquet):
   ```powershell
   .\scripts\seed.ps1
   ```

API docs are available at `http://localhost:8000/docs`, health check at `http://localhost:8000/api/v1/health`, and the web UI at `http://localhost:5173`. The S3 object-store console is at `http://localhost:9001` (`minioadmin` / `minioadmin`). Local development uses RustFS (Apache-2.0, S3-compatible) because MinIO's public images and binaries were withdrawn in 2026; the storage adapter remains S3/MinIO-compatible.

## Implemented API (Sprints 1–5)

| Area | Endpoints |
|---|---|
| Auth | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `GET/PATCH/DELETE /api/v1/me` |
| Accounts | `GET/POST /api/v1/accounts`, `GET/PATCH/DELETE /api/v1/accounts/{id}` (derived balances; `409` unless `confirm_delete_transactions=true`) |
| Imports | `POST/GET /api/v1/imports`, `GET /api/v1/imports/{id}`, `GET /api/v1/imports/{id}/errors`, `POST /api/v1/imports/{id}/errors/{error_id}/resolve` |
| Categories & rules | `GET/POST /api/v1/categories`, `PATCH/DELETE /api/v1/categories/{id}`, `GET/POST /api/v1/rules`, `PATCH/DELETE /api/v1/rules/{id}`, `POST /api/v1/categorisation/apply` |
| Transactions | `GET/POST /api/v1/transactions` (filters + pagination; `POST` records a manual entry), `GET/PATCH/DELETE /api/v1/transactions/{id}`, `GET /api/v1/cash-flow?month=YYYY-MM-01` |
| Transfers | `POST /api/v1/transactions/transfers/link` (link a debit/credit pair), `POST /api/v1/transactions/transfers/reconcile?window_days=3` (auto-pair unlinked legs) |
| Budgets | `GET/POST /api/v1/budgets?month=YYYY-MM-01`, `PATCH/DELETE /api/v1/budgets/{id}` (spend, remaining, variance) |
| Assets & liabilities | `GET/POST/PATCH/DELETE /api/v1/assets/{id}`, `GET/POST/PATCH/DELETE /api/v1/liabilities/{id}` |
| Net worth | `GET /api/v1/net-worth?months=12` (snapshot series + trend), `POST /api/v1/net-worth/build` (`backfill_estimated`, `months`) |
| CSV exports | `GET /api/v1/exports/transactions.csv`, `net-worth.csv`, `budgets.csv?month=YYYY-MM-01`, `accounts.csv`, `assets.csv`, `liabilities.csv` |
| Observability | `GET /metrics` (Prometheus text exposition: request rate/latency, import failures, open row errors, snapshot freshness) |

Money is always serialised as a fixed 4-decimal string (for example `"12000.2500"`) to avoid floating-point loss. Raw uploads and parsed `rows.parquet` files are archived in S3-compatible object storage (RustFS locally) under `raw/{user_id}/{batch_id}/` and `parsed/{user_id}/{batch_id}/`.

The `exports/*.csv` endpoints (Sprint 5) reuse the same filters and `Decimal` maths as the JSON API, streaming a `text/csv` attachment with money rendered as fixed 4-decimal strings. `GET /metrics` is served for Prometheus scraping and is excluded from the OpenAPI schema.

Imported transactions are categorised deterministically by the user's keyword rules. Rows that look like own-account or credit-card bill payments are flagged `is_transfer` and excluded from cash flow and budget spend, while still being reported separately.

Transfer linking (advanced roadmap item **R1**) records the source↔destination structure of a transfer. A transfer is two rows — a `debit` leg on the funding account and an equal `credit` leg on the receiving account. `POST /api/v1/transactions/transfers/link` validates and links a user-chosen pair (exactly one debit and one credit, equal amounts, different accounts, not already linked), sharing a `transfer_group_id` on both rows. `POST /api/v1/transactions/transfers/reconcile` deterministically pairs leftover `is_transfer` legs with an equal amount on a different account within `window_days` (default 3); the pass is idempotent, so re-running never re-links existing groups. Linking never changes amounts or account balances, so it cannot alter financial totals — the shared `transfer_group_id` is also returned on transaction reads.

Manual entry (advanced roadmap item **R2**) lets a user record a transaction with no statement file via `POST /api/v1/transactions`. The row stores the given date, direction, a positive `Decimal` amount, and a description; `description_clean` is derived deterministically and a unique deduplication fingerprint is allocated using the same occurrence-index scheme as imports, so manual and imported rows never collide and stay idempotent. Choosing a `transfer` category flags the row `is_transfer` (excluded from cash flow and budget spend); omitting the category stores it as uncategorised. `DELETE /api/v1/transactions/{id}` removes a row and, when it was a paired transfer leg, clears the `transfer_group_id` on the surviving leg so no dangling transfer group remains.

## Web UI (Sprints 3–5)

The React + TypeScript app lives in `frontend/` and runs on Vite at `http://localhost:5173`:

| Route | Purpose |
|---|---|
| `/dashboard` | Unified overview (index route): net worth and cash-flow KPIs, spending by category, budget utilisation, 12-month net worth trend, recent transactions, and CSV export buttons |
| `/login` | Sign in or create an account (JWT access + refresh tokens) |
| `/accounts` | Create, edit, archive, and safely delete accounts; derived balances and credit-card totals |
| `/transactions` | Month/account/category/direction/transfer filters, search, pagination, inline categorisation, and transfer toggling |
| `/budgets` | Monthly per-category limits with spend, remaining, variance, and utilisation bars |
| `/portfolio` | Non-market assets and term liabilities (with secured-asset links); credit cards stay in Accounts |
| `/net-worth` | 12-month net worth trend chart and table, with a build action and estimated-history backfill |
| `/imports` | Upload bank CSVs, review batch history, and correct or ignore row-level errors |

The Vite dev server proxies `/api` to the backend container, so the UI needs no CORS configuration. The `frontend` Compose service installs dependencies and starts the dev server; `npm run build` (typecheck + production bundle) runs in CI and can be executed locally with:

```powershell
docker compose build frontend
docker compose run --rm frontend npm run build
```

## Net Worth & Data Pipeline (Sprints 4–5)

The net worth builder is **forward-only**: `POST /api/v1/net-worth/build` always writes the current month truthfully, and with `backfill_estimated=true` it also fills the trailing months as flagged `is_estimated=true` rows (existing months are never overwritten). Credit-card balances live only in `financial_accounts`, so card debt is counted once via `accounts_debt_total` and never double-counted with `liabilities` (which forbids the `credit_card` type).

Analytics and orchestration run under the **Full Stack (`pipeline`) profile**, in isolated runner containers separate from the API runtime:

- `dbt/` — dbt Core project (staging views plus `dim_date`, `fact_cash_flow`, `fact_net_worth` marts) executing in the dedicated `finpath-dbt` image, connecting as the RLS-bypassing owner role and publishing to the `analytics` schema.
- `great_expectations/` — the data-quality gate in the dedicated `finpath-ge` image. `run_checks.py` loads `financial_transactions` and `net_worth_snapshots` into pandas and validates them with Great Expectations 1.x (non-null keys, allowed enum values, positive amounts, unique `user_id`+`fingerprint` / `user_id`+`snapshot_month`, and the `total_assets - total_liabilities - net_worth` identity within ±0.0001). It exits non-zero on any failed expectation, failing the DAG run.
- `airflow/` — the `finpath_monthly` DAG (schedule `0 2 1 * *`) chains `monthly_snapshot -> dbt_run -> dq_expectations` through `DockerOperator`, so the scheduler never runs domain, transform, or data-quality code in-process.

```powershell
docker compose --profile pipeline up -d --build   # core stack + Airflow (LocalExecutor) + dbt + Great Expectations runners
docker compose --profile pipeline run --rm dbt    # run dbt manually (add `test` to run data tests)
docker compose --profile pipeline run --rm great_expectations   # run the data-quality gate manually
```

The Airflow webserver is at `http://localhost:8080` (`airflow` / `airflow` by default; override with `AIRFLOW_USERNAME` / `AIRFLOW_PASSWORD`). Pipeline connections are configurable via `BATCH_DATABASE_URL` and the `DBT_*` variables in `.env`.

## Monitoring (Sprint 5)

The `monitoring` Compose profile adds Prometheus and Grafana, pre-provisioned from `monitoring/`:

- `prometheus` scrapes the backend `GET /metrics` endpoint every 15s (import failures, open row errors, transaction/snapshot volume, and the age of the newest net worth snapshot are refreshed from PostgreSQL on each scrape using the RLS-bypassing owner connection).
- `grafana` ships the **FinPath Overview** dashboard (API request rate per route, p95 API latency, import failures, open import row errors, age of the latest snapshot, and transactions ingested) with the Prometheus datasource provisioned as code.

```powershell
docker compose --profile monitoring up -d   # core stack + Prometheus + Grafana
```

Prometheus is at `http://localhost:9090` and Grafana at `http://localhost:3000` (`admin` / `grafana` by default; override with `GRAFANA_USERNAME` / `GRAFANA_PASSWORD`).

## Compose RAM Profiles

| Profile | Services | Host Docker/WSL2 budget | Verification |
|---|---|---|---|
| **Core (default)** | `postgres`, `objectstore`, `backend`, `frontend` | **4 GB** | `.\scripts\verify-ram.ps1 -Profile core` |
| **Full Stack (`pipeline`, `monitoring`)** | Core + `airflow` + `dbt` + `great_expectations` + `prometheus` + `grafana` | **6 GB** | `.\scripts\verify-ram.ps1 -Profile full` |

## Documentation
- [Sprint Plan & RAM Profiles](docs/sprint_plan.md)
- [Data Model & ERD](docs/erd.md)
- [Deferred Post-MVP Scope](docs/later_scope.md)
