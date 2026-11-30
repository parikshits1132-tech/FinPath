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

## Implemented API (Sprints 1–3)

| Area | Endpoints |
|---|---|
| Auth | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `GET/PATCH/DELETE /api/v1/me` |
| Accounts | `GET/POST /api/v1/accounts`, `GET/PATCH/DELETE /api/v1/accounts/{id}` (derived balances; `409` unless `confirm_delete_transactions=true`) |
| Imports | `POST/GET /api/v1/imports`, `GET /api/v1/imports/{id}`, `GET /api/v1/imports/{id}/errors`, `POST /api/v1/imports/{id}/errors/{error_id}/resolve` |
| Categories & rules | `GET/POST /api/v1/categories`, `PATCH/DELETE /api/v1/categories/{id}`, `GET/POST /api/v1/rules`, `PATCH/DELETE /api/v1/rules/{id}`, `POST /api/v1/categorisation/apply` |
| Transactions | `GET /api/v1/transactions` (filters + pagination), `GET/PATCH /api/v1/transactions/{id}`, `GET /api/v1/cash-flow?month=YYYY-MM-01` |
| Budgets | `GET/POST /api/v1/budgets?month=YYYY-MM-01`, `PATCH/DELETE /api/v1/budgets/{id}` (spend, remaining, variance) |
| Assets & liabilities | `GET/POST/PATCH/DELETE /api/v1/assets/{id}`, `GET/POST/PATCH/DELETE /api/v1/liabilities/{id}` |

Money is always serialised as a fixed 4-decimal string (for example `"12000.2500"`) to avoid floating-point loss. Raw uploads and parsed `rows.parquet` files are archived in S3-compatible object storage (RustFS locally) under `raw/{user_id}/{batch_id}/` and `parsed/{user_id}/{batch_id}/`.

Imported transactions are categorised deterministically by the user's keyword rules. Rows that look like own-account or credit-card bill payments are flagged `is_transfer` and excluded from cash flow and budget spend, while still being reported separately.

## Web UI (Sprint 3)

The React + TypeScript app lives in `frontend/` and runs on Vite at `http://localhost:5173`:

| Route | Purpose |
|---|---|
| `/login` | Sign in or create an account (JWT access + refresh tokens) |
| `/accounts` | Create, edit, archive, and safely delete accounts; derived balances and credit-card totals |
| `/transactions` | Month/account/category/direction/transfer filters, search, pagination, inline categorisation, and transfer toggling |
| `/imports` | Upload bank CSVs, review batch history, and correct or ignore row-level errors |

The Vite dev server proxies `/api` to the backend container, so the UI needs no CORS configuration. The `frontend` Compose service installs dependencies and starts the dev server; `npm run build` (typecheck + production bundle) runs in CI and can be executed locally with:

```powershell
docker compose build frontend
docker compose run --rm frontend npm run build
```

## Documentation
- [Sprint Plan & RAM Profiles](docs/sprint_plan.md)
- [Data Model & ERD](docs/erd.md)
- [Deferred Post-MVP Scope](docs/later_scope.md)
