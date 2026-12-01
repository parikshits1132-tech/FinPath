# FinPath Advanced Architecture

Status: Phase 3 working draft, written against branch `finpath-dev` at the
post-Sprint-5 baseline plus the R1/R2/R3 increments described below.
Audience: engineers extending FinPath beyond the MVP.

## 1. Architectural stance

FinPath remains a **modular monolith**. One FastAPI deployable owns the API,
application services, and persistence. Modules are separated by package
boundaries and explicit service functions rather than network hops. Distributed
infrastructure (Kafka, Debezium, ClickHouse, Kubernetes) is **opt-in**: it is only
introduced when a concrete workload cannot be served by PostgreSQL plus the
existing batch jobs.

Guiding principles:

1. **Deterministic money first.** Every financial figure is computed by code from
   stored data. AI narration, if ever added, may only describe those figures.
2. **Decimal everywhere.** Money is `Decimal` end to end; serialised as fixed
   4-decimal strings with the `Money` schema type. No binary float touches money.
3. **Derived, not duplicated.** Account balances are always
   `opening_balance + Σcredit − Σdebit`. No stored running balance.
4. **Forward-only history.** Net-worth snapshots are never rewritten backwards;
   backfilled months are flagged `is_estimated`.
5. **Idempotent ingestion.** Statement re-uploads deduplicate via deterministic
   fingerprints plus occurrence indexes.
6. **Isolation by default.** Every user-scoped table has forced row-level
   security keyed on `app.current_user_id`.

## 2. Layers

| Layer | Package | Responsibility |
| --- | --- | --- |
| Domain (pure) | `packages/finpath_core/finpath_core` | Money precision, cash-flow maths, net-worth composition, goals projection, insight rules, ingestion parsers, fingerprinting. No I/O, no DB, no network. |
| Persistence | `backend/app/db` | SQLAlchemy 2.0 async models and session/RLS plumbing. |
| Services | `backend/app/services` | Orchestration: locate rows, apply domain maths, persist, emit DTOs. |
| API | `backend/app/api/v1` | FastAPI routers, auth dependencies, HTTP validation, status codes. |
| Schemas | `backend/app/schemas` | Pydantic request/response contracts, `Money` serialisation. |
| Analytics data | `analytics/dbt`, `analytics/airflow`, `analytics/great_expectations` | Batch transformations, orchestration, data-quality gates. |
| Frontend | `frontend` | React + TypeScript + Vite dashboard, real API data only. |

The dependency direction is one-way: API → services → core, with schemas shared
by API and services. The domain package never imports backend code.

## 3. Request flow

```
Browser (React SPA)
   │  Bearer access token
   ▼
FastAPI router (backend/app/api/v1/*)
   │  Depends(get_current_user) → User
   │  Depends(get_rls_session)  → AsyncSession scoped to user
   ▼
Service (backend/app/services/*)
   │  Pure maths from finpath_core
   ▼
PostgreSQL (RLS forced on user-scoped tables)
```

`get_rls_session` sets `app.current_user_id` for the transaction so row-level
security filters every query even if a service forgets a `user_id` predicate.

## 4. Module map (current)

| Domain | Service | Router | Core helpers |
| --- | --- | --- | --- |
| Auth & users | `auth` | `auth` | password hashing, JWT |
| Accounts | `accounts` | `accounts` | derived balance |
| Categorisation | `categorisation` | `categories` | rule matching |
| Transactions | `transactions` | `transactions`, `cash-flow` | fingerprint, cash-flow maths |
| Transfers | `transfers` | `transactions` (transfer routes) | transfer pairing |
| Imports | `imports` | `imports` | CSV/Excel parsers, Parquet |
| Budgets | `budgets` | `budgets` | variance maths |
| Portfolio | `portfolio` | `assets`, `liabilities` | valuation selection |
| Net worth | `networth` | `net-worth` | snapshot composition, trend |
| Goals | `goals` | `goals` | completion projection |
| Insights | `insights` | `insights` | deterministic rules |
| Analytics | `analytics` | `analytics` | cash-flow series, allocation |
| Exports | `exports` | `exports` | CSV builders |

## 5. Implemented increments (this cycle)

### R1 — Transfer linkage
- `financial_transactions.transfer_group_id` (nullable UUID) via migration
  `0004_transfer_linkage`.
- Pairing endpoints associate a debit leg and credit leg under one group id.
- Transfers are excluded from income/expense/savings but still move balances.

### R2 — Ingestion completeness
- Manual transaction create/delete (`POST`/`DELETE /transactions`).
- Excel ingestion: `.xlsx` is converted to canonical CSV and fed through the same
  parser pipeline (`finpath_core.ingestion.excel.parse_statement_excel`).
- Parser registry supports `bank_csv`, `indian_bank_csv`, `credit_card_csv`, and
  `excel`; object-store content type follows the upload extension.

### R3 — Investment intelligence (foundation)
- Deterministic goal projections (`finpath_core.goals`).
- Allocation analytics expose an explicit `investments_total = 0` with a note
  until a dedicated holdings domain ships. Investment performance methodology
  (cost basis, FX) is intentionally **not** implemented yet.

### R5 — Analytics & reporting
- `GET /analytics/cash-flow` returns a transfer-aware monthly series.
- `GET /analytics/allocation` returns asset/liability composition and slices.
- `GET /insights` returns evidence-backed observations (R7 foundation).

### R6 — Financial goals
- `financial_goals` table with forced RLS (`0005_financial_goals`).
- CRUD endpoints plus derived progress, months remaining, and projected
  completion date. Zero contribution yields no fabricated completion date.

## 6. Money and accounting rules

These rules are non-negotiable and enforced in code and tests:

- Balances: `opening_balance + Σcredit − Σdebit` over all transactions up to the
  query instant.
- Credit cards exist **only** as `financial_accounts.account_type = 'credit_card'`.
  `liabilities` rejects `credit_card`, so card debt is counted exactly once.
- Transfers: excluded from income, expense, budgets, and savings rates; included
  in balances.
- Budget spend uses expense-kind categories and excludes transfers.
- Net worth = cash + assets + investments − (account debt + term liabilities).
- Snapshots are forward-only; only the current month is recomputed truthfully;
  historical gaps may be filled once as `is_estimated = true`.
- FX: not modelled yet. All amounts are INR; adding multi-currency requires an
  explicit FX rate source and timestamped conversion policy before it is allowed.

## 7. Extension points

| Need | Extension point |
| --- | --- |
| New statement format | Add a parser to `finpath_core.ingestion` and register it in `PARSER_REGISTRY`. |
| New category rule | Existing `categorisation_rules`; no code change. |
| New insight | Add a pure rule to `finpath_core.insights` and compose it in the insight service. |
| New analytics endpoint | Add a read-only service in `services` and a router in `api/v1`. |
| New user-scoped table | Model + migration that enables and forces RLS and grants `finpath_app`. |
| New nightly job | Airflow DAG plus dbt model; reuses the backend image. |

## 8. Non-goals for this phase

- No microservice split.
- No real-time streaming requirement for the core product.
- No investment return calculation until cost basis and FX policy are approved.
- No cross-user benchmarking or shared data.
- No LLM-generated financial figures.

## 9. Verification

Backend: `ruff`, `mypy --strict`, and `pytest` all run inside the backend image.
The full suite currently passes at 103 tests after this cycle's increments.
Frontend: `docker compose run --rm frontend npm run build` type-checks and builds.
Local Windows production builds require Docker because Rollup's native binary is
blocked by Application Control.
