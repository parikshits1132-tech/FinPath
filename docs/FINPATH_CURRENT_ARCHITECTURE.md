# FinPath – Current Architecture (Baseline)

> Generated as **Stage 1** of the FinPath product-requirements audit.
> Scope: describes what exists in the repository as of branch `finpath-dev` (commit `dd73537`).
> This document is descriptive, not prescriptive. Roadmap and gap analysis live in
> [`FINPATH_ADVANCED_ROADMAP.md`](./FINPATH_ADVANCED_ROADMAP.md).

---

## 1. System overview

FinPath is an India-first personal finance, net-worth and (planned) investment-intelligence
platform. The current implementation is a **batch-oriented MVP** built on four core
runtime services plus an on-demand analytics/monitoring stack:

```
Browser (React SPA)
      │  HTTPS/JSON (Bearer JWT)
      ▼
FastAPI backend  ───────────────►  PostgreSQL 16 (OLTP, Row-Level Security)
      │  (async SQLAlchemy 2.0)          │
      │                                  │  owner role (RLS bypass)
      ├──► S3-compatible object store ───┼──► dbt Core (analytics schema)
      │    (RustFS / MinIO API)          │
      │                                  └──► Great Expectations (DQ gate)
      └──► /metrics (Prometheus)               ▲
                                               │
                              Airflow (LocalExecutor) orchestrates:
                              monthly_snapshot → dbt_run → dq_expectations
```

- **Money** is `Decimal` end-to-end, persisted as `NUMERIC(18,4)`, serialised as fixed
  four-decimal strings (`quantize_inr`, `packages/finpath_core/finpath_core/types.py`).
- **Isolation** is enforced in the database via PostgreSQL Row-Level Security, not only in
  application code.
- **Currency** is INR-only today (`users.base_currency` CHECK = `'INR'`).

---

## 2. Repository layout

```
FinPath/
├── backend/                     FastAPI service (Python 3.12)
│   ├── app/
│   │   ├── api/v1/              HTTP routers (accounts, auth, budgets, categories,
│   │   │                        exports, health, imports, networth, portfolio, transactions)
│   │   ├── api/deps.py          Auth + RLS session dependencies
│   │   ├── core/                config.py, logging.py, metrics.py, security.py
│   │   ├── db/                  models.py (ORM), session.py
│   │   ├── jobs/                monthly_snapshot.py (batch entrypoint)
│   │   ├── schemas/             Pydantic request/response models
│   │   └── services/            Domain services (accounts, budgets, categorisation,
│   │                            exports, imports, networth, portfolio, storage, transactions)
│   ├── alembic/versions/        4 migrations (schema → RLS → seed categories → transfer linkage)
│   ├── tests/                   20 test modules (pytest, asyncio)
│   └── pyproject.toml           ruff + mypy + pytest config
├── packages/finpath_core/       Pure, dependency-light domain library (no FastAPI/DB imports)
│   └── finpath_core/            types, fingerprint, parquet, synthetic, categorisation,
│                                cashflow, networth, ingestion/bank_csv
├── frontend/                    React 19 + TypeScript + Vite 6 SPA
│   └── src/                     App.tsx, auth.tsx, api.ts, pages/, components/, styles.css
├── dbt/                         dbt Core project (staging views + mart tables)
├── airflow/                     Airflow 2.10.5 (LocalExecutor) + DockerOperator DAG
├── great_expectations/          GE 1.x data-quality runner (run_checks.py)
├── monitoring/                  Prometheus scrape config + Grafana provisioning
├── infra/postgres/init/         01_roles.sql (roles + RLS), 02_airflow_database.sql
├── scripts/                     setup.ps1, migrate.ps1, dev.ps1, seed.ps1, test.ps1, verify-ram.ps1
├── docs/                        erd.md, sprint_plan.md, later_scope.md (+ this audit set)
├── docker-compose.yml           9 services across core / pipeline / monitoring profiles
├── .github/workflows/ci.yml     backend-ci + frontend-ci
└── README.md
```

---

## 3. Backend architecture

### 3.1 Application entrypoint
- `backend/app/main.py` builds the app via `create_app()`:
  - `CORSMiddleware` limited to configured origins.
  - An HTTP middleware records `REQUEST_COUNT` / `REQUEST_LATENCY` Prometheus metrics keyed
    by **route template** (low cardinality) and status.
  - `GET /metrics` refreshes DB-backed gauges best-effort, then renders Prometheus text.
  - Registers 12 routers under the `/api/v1` prefix.

### 3.2 API surface (51 routes; 7 public, 44 authenticated)

| Router | Prefix | Representative endpoints |
|---|---|---|
| health | `/api/v1` | `GET /health` |
| auth | `/api/v1` | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `GET/PATCH/DELETE /me` |
| accounts | `/api/v1/accounts` | `GET/POST`, `GET/PATCH/DELETE /{id}` |
| imports | `/api/v1/imports` | `POST /`, `GET /`, `GET /{id}`, `GET /{id}/errors`, `POST /{id}/errors/{error_id}/resolve` |
| categories | `/api/v1` | `GET/POST /categories`, `PATCH/DELETE /categories/{id}`, `GET/POST /rules`, `PATCH/DELETE /rules/{id}`, `POST /categorisation/apply` |
| transactions | `/api/v1` | `GET /cash-flow`, `GET /transactions`, `GET/PATCH /transactions/{id}` |
| budgets | `/api/v1/budgets` | `GET/POST`, `PATCH/DELETE /{id}` |
| portfolio | `/api/v1` | `GET/POST/PATCH/DELETE /assets`, `/liabilities` |
| networth | `/api/v1/net-worth` | `GET /`, `POST /build` |
| exports | `/api/v1/exports` | `transactions.csv`, `net-worth.csv`, `budgets.csv`, `accounts.csv`, `assets.csv`, `liabilities.csv` |

### 3.3 Authentication & isolation
- **Passwords**: Argon2 via `pwdlib` (`app/core/security.py`).
- **Tokens**: JWT access token (30 min) + refresh token (7 days); `decode_token` enforces the
  expected token type.
- **Dependencies** (`app/api/deps.py`):
  - `get_current_user` — validates the bearer token, loads the `User`, checks `is_active`.
  - `get_db_session` — **unscoped** session (public auth/health routes only).
  - `get_rls_session` — opens a transaction and sets `app.current_user_id`, so every query is
    filtered by the PostgreSQL RLS policies. All data routes depend on this.
- **Defence in depth**: services additionally filter by `user_id`, and RLS is the second layer.

### 3.4 Domain services
| Service | Responsibility |
|---|---|
| `accounts.py` | Account CRUD; **derived** balances (`opening_balance + Σcredit − Σdebit`); duplicate-name 409; safe-delete policy (refuses to cascade transactions unless confirmed) |
| `imports.py` | Orchestrates parse → fingerprint/dedup → insert → row-error capture → archive raw file + parsed Parquet |
| `categorisation.py` | Categories (system + user), keyword `CategorisationRule` CRUD, retroactive `apply_rules` (never overrides `manual`) |
| `transactions.py` | Ledger browsing/filtering/pagination, manual categorisation & transfer flag, monthly `cash_flow` with transfers excluded |
| `budgets.py` | Monthly budget CRUD; actual spend derived from non-transfer ledger; variance via `finpath_core.cashflow.budget_variance` |
| `networth.py` | **Forward-only** snapshot builder; estimated backfill; trend |
| `portfolio.py` | Non-market **assets** and **term liabilities** CRUD (**not** investments) |
| `exports.py` | CSV builders for ledger, net worth, budgets, accounts, assets, liabilities |
| `storage.py` | S3-compatible object storage abstraction (`auto`/memory/minio/RustFS) |

### 3.5 Pure domain library (`finpath_core`)
- `types.py` — `INR`, `MONEY_QUANT`, `quantize_inr` (ROUND_HALF_UP, 4 dp).
- `fingerprint.py` — `clean_description` (NFKC, idempotent), `canonical_amount`,
  `compute_fingerprint(... occurrence_index)` (SHA-256), `fingerprint_occurrence_key`.
- `cashflow.py` — `first_of_month`, `month_bounds`, `previous_month`, `budget_variance`.
- `networth.py` — `split_account_balances`, `compose_net_worth`, `net_worth_trend`.
- `categorisation.py` — `CategoryRule`, `Classification`, `classify` (deterministic priority
  + self-transfer keyword detection).
- `ingestion/bank_csv.py` — flexible Indian bank CSV parser (delimiter/encoding/header
  auto-detection, 16+ date formats, split debit/credit or signed amount or Dr/Cr suffix;
  emits typed `ParseResult` with per-row error codes).
- `parquet.py` — PyArrow helpers (`records_to_parquet_bytes`, `write_parquet_file`).
- `synthetic.py` — deterministic, seeded synthetic dataset generator (JSON + per-account CSV +
  `transactions.parquet`; **no investments/market data**).

---

## 4. Database architecture

### 4.1 Engine & sessions
- `backend/app/db/session.py` builds the async engine from `Settings.database_url`
  (`finpath_app`, asyncpg) for requests and a batch/owner engine for jobs.
- **Two roles**:
  - `finpath_app` — `NOBYPASSRLS`, used by the running API.
  - `finpath` (owner, superuser-like) — used by Alembic, dbt, Great Expectations, and the
    `monthly_snapshot` batch job (via `batch_database_url` / `migration_database_url`).

### 4.2 Schema (11 MVP tables)
`users`, `financial_accounts`, `transaction_categories`, `categorisation_rules`,
`import_batches`, `import_row_errors`, `financial_transactions`, `budgets`, `assets`,
`liabilities`, `net_worth_snapshots`.

Key invariants (also in `docs/erd.md`):
- Account balances are **derived**, never stored.
- `financial_transactions` has `UNIQUE(user_id, fingerprint)`; `amount > 0`;
  `direction IN ('debit','credit')`; `categorisation_source IN ('uncategorised','rule','manual')`.
- Credit cards live **only** in `financial_accounts` (`account_type='credit_card'`); the
  `liabilities` CHECK constraint forbids `credit_card`, so no double counting.
- `net_worth_snapshots` is `UNIQUE(user_id, snapshot_month)`, month must be first-of-month,
  carries `is_estimated` / `is_incremental` / `computed_at`.

### 4.3 Migrations
| Revision | Purpose |
|---|---|
| `0001_initial_mvp_schema` | Creates the 11 tables, indexes, CHECK constraints, `citext` extension |
| `0002_rls_policies` | Creates `finpath_app`, enables FORCE RLS on 9 user tables + special category policies |
| `0003_seed_system_categories` | Seeds 18 system categories (4 income, 13 expense, 1 transfer) |
| `0004_transfer_linkage` | Adds nullable `transfer_group_id` + `(user_id, transfer_group_id)` index for source↔destination transfer linkage (R1) |

**RLS policy pattern**: `user_id = NULLIF(current_setting('app.current_user_id', true),'')::uuid`.
`transaction_categories` uses split policies so system rows (`user_id IS NULL`) are SELECT-only
to all users and mutations are restricted to own, non-system rows.

---

## 5. Ingestion architecture (current)

```
Browser upload (multipart CSV)
   │
   ▼
POST /api/v1/imports  ──►  ImportBatch (status=processing)
   │
   ├─ archive raw bytes ─────────► object store  (raw/{user}/{batch}/{file})
   │
   ├─ parser registry: bank_csv | indian_bank_csv
   │       └─ finpath_core.ingestion.parse_bank_csv  (delimiter/encoding/header/date detection)
   │
   ├─ per-row occurrence index + SHA-256 fingerprint
   │       └─ skip rows whose fingerprint already exists for the user (re-import idempotency)
   │
   ├─ classify_transaction(...) via user keyword rules
   │
   ├─ INSERT FinancialTransaction rows
   │       └─ parsed rows also written as Parquet → object store
   │
   ├─ ImportRowError rows for unparseable lines (resolution_status=open)
   │
   └─ batch.status ∈ {completed, partial_failed, failed}; error_summary (by_code/warnings/columns)
```

Manual correction: `POST /imports/{batch}/errors/{error}/resolve` with `resolution=corrected`
(allocates the next free `occurrence_index`, inserts a clean transaction, marks the error
resolved) or `ignored`.

**Current parser coverage**: CSV bank statements only. Excel, credit-card, broker,
mutual-fund and PDF statements are **not** implemented (see roadmap).

---

## 6. Analytics architecture (dbt + Airflow + GE)

- **dbt Core** (`dbt/`), profiles target schema `analytics`:
  - Staging views: `stg_financial_accounts`, `stg_financial_transactions`, `stg_assets`,
    `stg_liabilities`, `stg_net_worth_snapshots`, `stg_transaction_categories`.
  - Marts: `dim_date` (2015–2035 spine), `fact_cash_flow` (non-transfer tx by user/month/category),
    `fact_net_worth` (snapshots enriched with calendar attributes).
  - **Not yet modelled**: `fact_transactions`, `fact_investment_performance`,
    `fact_portfolio_valuation`, `dim_user`, `dim_account`, `dim_asset`, `dim_category`.
- **Airflow** (`airflow/dags/finpath_monthly.py`), cron `0 2 1 * *`, LocalExecutor, all work via
  `DockerOperator` (isolated runner images):
  `monthly_snapshot (backend image) >> dbt_run (dbt image) >> dq_expectations (GE image)`.
- **Great Expectations** (`great_expectations/run_checks.py`), GE 1.x fluent API against the
  owner-role DB URL:
  - `financial_transactions`: not-null keys, `direction ∈ {debit,credit}`, `currency = INR`,
    `categorisation_source ∈ {uncategorised,rule,manual}`, `amount > 0`,
    compound uniqueness `(user_id, fingerprint)`.
  - `net_worth_snapshots`: not-null keys, `currency = INR`, compound uniqueness
    `(user_id, snapshot_month)`, **math identity** `net_worth == total_assets − total_liabilities`
    (±0.0001). Non-zero exit halts the DAG.

---

## 7. AI architecture

**Not implemented.** There is no AI/LLM module, endpoint, table or dependency. The only
reference is the deferred-scope note in `docs/later_scope.md` (compute-first grounded summaries
with citations and non-advice disclaimers).

---

## 8. Frontend architecture

- Stack: React 19, TypeScript 5.7, Vite 6, `react-router-dom` 7. Plain `styles.css` (no CSS
  framework). **No frontend test framework configured.**
- Routing (`src/App.tsx`): `BrowserRouter` → `Layout` → `RequireAuth` guard → pages.
  - `/login` (public), `/` and `/dashboard` (Dashboard), `/accounts`, `/transactions`,
    `/budgets`, `/portfolio`, `/net-worth`, `/imports`; `*` → redirect.
- Auth (`src/auth.tsx`): context provider; tokens in `localStorage`
  (`finpath.access_token` / `finpath.refresh_token`); restores session via `GET /me`.
- API client (`src/api.ts`): `get/post/patch/delete/upload/download`, Bearer injection,
  401 → single refresh + retry, `ApiError`, and a `download()` helper for CSV blobs.
- Pages call the API directly and render KPIs, charts (CSS bars) and tables.

---

## 9. Infrastructure & delivery

### 9.1 Docker Compose (9 services, 3 profiles)
| Service | Profile | Image | Memory limit | Ports |
|---|---|---|---:|---|
| postgres | core/default | postgres 16 | 512 M | 5432 |
| objectstore | core/default | RustFS (S3 API) | 256 M | 9000/9001 |
| backend | core/default | finpath-backend | 512 M | 8000 |
| frontend | core/default | finpath-frontend | 256 M | 5173 |
| dbt | pipeline | finpath-dbt | 512 M | — |
| airflow | pipeline | airflow 2.10.5 | 1024 M | 8080 |
| great_expectations | pipeline | finpath-ge | 512 M | — |
| prometheus | monitoring | prometheus | 256 M | 9090 |
| grafana | monitoring | grafana 11.3 | 256 M | 3000 |

Targets: core ≈ 650–950 MB within a 4 GB budget; full stack ≈ 2.0–2.8 GB within 6 GB
(`scripts/verify-ram.ps1`).

### 9.2 CI (`.github/workflows/ci.yml`)
- `backend-ci`: postgres 16 service → uv install → `ruff check packages backend` →
  `mypy` → `alembic upgrade head` → `pytest backend/tests -v`
  (env: `MIGRATION_DATABASE_URL`, `DATABASE_URL`, `BATCH_DATABASE_URL`, `STORAGE_BACKEND=memory`,
  `JWT_SECRET_KEY`).
- `frontend-ci`: Node 22 → `npm ci` → `npm run build` (tsc + vite).

### 9.3 Observability
- Prometheus scrapes `backend:8000/metrics` every 15 s.
- Metrics: `finpath_http_requests_total`, `finpath_http_request_duration_seconds`,
  `finpath_import_failures_total`, `finpath_open_import_errors_total`,
  `finpath_transactions_total`, `finpath_net_worth_snapshots_total`,
  `finpath_last_snapshot_timestamp_seconds`.
- Grafana auto-provisions the Prometheus datasource and a "FinPath Overview" dashboard
  (request rate, p95 latency, import failures, open errors, snapshot age, transaction count).

---

## 10. Known technical debt & limitations (baseline)

| # | Item | Impact |
|---|---|---|
| 1 | Transfer **linkage** (source/destination pairing) not implemented — transfers carry only a boolean `is_transfer` | Cannot reconcile the two legs of a transfer; no counterpart view |
| 2 | `portfolio` service = assets/liabilities only; **no investment domain** (holdings, securities, gains, prices) | Core product pillar missing |
| 3 | `net_worth` has no `investments_total` term | Formula differs from the target spec (Part 4.5) |
| 4 | Ingestion is CSV-bank only (no Excel/credit-card/broker/MF/PDF; no column-mapping UI) | Module A incomplete |
| 5 | No AI module, no financial goals, no market data, no multi-currency/FX | Modules E/F/G and Part 7/10 absent |
| 6 | dbt marts incomplete (`fact_transactions`, `dim_*`, `fact_portfolio_valuation` missing) | Part 8 partially met |
| 7 | Frontend has no automated tests; no lint config | Regression risk on UI |
| 8 | `/metrics` gauge refresh depends on `batch_database_url` reachability (CI had to set it) | Observability fragility |
| 9 | No rate limiting, audit logging, OpenTelemetry, secrets manager, or dependency-vuln scanning | Part 15 gaps |
| 10 | Currency hard-coded INR; no FX-aware reporting | Part 4.5 / Part 8 gap |
| 11 | `occurrence_index` dedup heuristic is "next free index" on manual correction | Acceptable but worth documenting |

---

## 11. Key design decisions preserved

- **Derived balances** (never store `current_balance`) — avoids drift between ledger and balance.
- **Single source of truth for credit cards** — cards in `financial_accounts` only; `liabilities`
  forbids `credit_card`.
- **Forward-only snapshots** — the builder never invents history; optional backfill rows are
  explicitly flagged `is_estimated=true`.
- **Deterministic fingerprinting with `occurrence_index`** — preserves genuine same-day
  duplicates while making re-imports idempotent.
- **Pure `finpath_core`** — stateless, importable identically by batch jobs and future consumers.
- **RLS as the isolation floor** — application filters are defence in depth, not the only guard.
