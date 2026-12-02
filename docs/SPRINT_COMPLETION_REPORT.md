# FinPath – Sprint Completion Report (Sprints 1–5)

> **Stage 2** of the FinPath audit. Every status below is evidence-based: it cites the source
> file / migration / test module that proves it. A status of COMPLETED means the behaviour was
> verified in code and tests, **not** merely that a class/table/endpoint exists.
>
> Platform note: this audit was performed on branch `finpath-dev` (commit `dd73537`). The Docker
> daemon was **not running** when the audit began, so the DB-backed pytest suite could not be
> re-executed at first; the last recorded run was **77 passed**. The daemon was subsequently
> started and the suite **re-executed in the backend container** — **88 passed** at the R1/R2
> baseline, and **103 passed** after the advanced increments documented at the end of this report,
> with `ruff`/`mypy` clean. See [`FINPATH_TEST_COVERAGE_REPORT.md`](./FINPATH_TEST_COVERAGE_REPORT.md)
> for provenance. The Sprint 1–5 statuses below rest on code inspection + the observed run.

Status vocabulary: **COMPLETED · PARTIALLY COMPLETED · NOT IMPLEMENTED · FAILING · BLOCKED · NOT YET DUE**

---

## Summary matrix

| Sprint | Completed | Partial | Missing | Failing | Blocked |
|---|---:|---:|---:|---:|---:|
| Sprint 1 – Foundation | 12 | 0 | 0 | 0 | 0 |
| Sprint 2 – Accounts & ingestion | 16 | 0 | 0 | 0 | 0 |
| Sprint 3 – Transactions & budgeting | 10 | 1 | 1 | 0 | 0 |
| Sprint 4 – Financial position | 8 | 0 | 1 | 0 | 0 |
| Sprint 5 – Quality & delivery | 8 | 1 | 0 | 0 | 0 |

---

## Sprint 1 – Foundation, Auth & Schema (26 Nov – 2 Dec 2026)

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Project structure | COMPLETED | `backend/`, `packages/finpath_core/`, `frontend/`, `dbt/`, `airflow/`, `great_expectations/`, `monitoring/`, `infra/`, `scripts/` |
| 2 | Docker Compose | COMPLETED | `docker-compose.yml` (core/pipeline/monitoring profiles) |
| 3 | PostgreSQL | COMPLETED | `postgres` service (PG16); `infra/postgres/init/01_roles.sql` |
| 4 | Alembic migrations | COMPLETED | `backend/alembic/versions/0001_initial_mvp_schema.py` |
| 5 | Authentication | COMPLETED | `backend/app/api/v1/auth.py`; `backend/app/api/deps.py` |
| 6 | Argon2 password hashing | COMPLETED | `backend/app/core/security.py` (pwdlib Argon2) |
| 7 | JWT authentication | COMPLETED | access (30 min) + refresh (7 d) tokens; `POST /auth/refresh` |
| 8 | User profile | COMPLETED | `GET/PATCH/DELETE /api/v1/me` in `auth.py` |
| 9 | Workspace isolation | COMPLETED | per-user scoping in every service + `users`-rooted FKs |
| 10 | PostgreSQL RLS | COMPLETED | `0002_rls_policies.py` (FORCE RLS on 9 tables + split category policies) |
| 11 | Cross-user authorization tests | COMPLETED | `backend/tests/test_rls_isolation.py`; also asserted in `test_mvp_acceptance.py` |
| 12 | CI pipeline | COMPLETED | `.github/workflows/ci.yml` (`backend-ci`, `frontend-ci`) |

**Sprint 1 verdict: COMPLETED.**

---

## Sprint 2 – Accounts, Object Storage/Parquet, Synthetic & CSV Import (3–9 Dec)

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Financial account CRUD | COMPLETED | `backend/app/services/accounts.py`; `api/v1/accounts.py` |
| 2 | Account balance derivation | COMPLETED | `_totals_by_account` → `opening_balance + Σcredit − Σdebit` |
| 3 | Account archival | COMPLETED | `is_active` toggle via `PATCH /accounts/{id}` |
| 4 | Safe deletion | COMPLETED | `AccountHasTransactionsError` → 409 unless `confirm_delete_transactions` |
| 5 | MinIO raw storage | COMPLETED | `services/storage.py` (S3 API, RustFS local / MinIO) |
| 6 | Import batch management | COMPLETED | `import_batches` model; `services/imports.py` |
| 7 | CSV parsing | COMPLETED | `finpath_core/ingestion/bank_csv.py` |
| 8 | Synthetic data generation | COMPLETED (MVP shape) | `finpath_core/synthetic.py`; `scripts/seed.ps1` (100 users/12 mo/seed 42) |
| 9 | CSV, JSON and Parquet support | COMPLETED | synthetic emits CSV+JSON; parsed rows → Parquet (`parquet.py`) |
| 10 | Transaction normalization | COMPLETED | `clean_description`, canonical amount/currency/direction |
| 11 | Deterministic fingerprinting | COMPLETED | `finpath_core/fingerprint.py` (SHA-256) |
| 12 | Duplicate detection | COMPLETED | fingerprint pre-check in `process_import` (+ `UNIQUE(user_id, fingerprint)`) |
| 13 | `occurrence_index` | COMPLETED | `fingerprint_occurrence_key` + `Counter` per batch |
| 14 | Re-import idempotency | COMPLETED | `test_fingerprint_occurrence.py`; same file re-imported → 0 inserted |
| 15 | Import row errors | COMPLETED | `import_row_errors` model; `list_row_errors` |
| 16 | Import resolution APIs | COMPLETED | `POST /imports/{id}/errors/{error_id}/resolve` (`corrected`/`ignored`) |

**Sprint 2 verdict: COMPLETED.** Synthetic generator covers the MVP shape only (no investments —
see roadmap).

---

## Sprint 3 – Transactions, Budgeting, Assets/Liabilities & UI Part 1 (10–16 Dec)

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Transaction CRUD | **PARTIALLY COMPLETED** | Read + update exist (`GET/PATCH /transactions/{id}`); **no manual create (POST) and no delete** endpoint → manual entry not available via API |
| 2 | Income and expense classification | COMPLETED | category `kind` + `direction`; `cash_flow` buckets |
| 3 | Categories | COMPLETED | `services/categorisation.py`; 18 system categories (`0003_seed_system_categories.py`) |
| 4 | Merchant identification | **NOT IMPLEMENTED** | No `merchants` table/field; matching is keyword-based only (deferred in `docs/later_scope.md`) |
| 5 | Categorization rules | COMPLETED | `categorisation_rules` + `apply_rules`; `test_categorisation_api.py`, `test_categorisation_core.py` |
| 6 | Transfer identification | COMPLETED (flag only) | `TRANSFER_KEYWORDS` → `is_transfer`; manual override via `PATCH` |
| 7 | Budget creation | COMPLETED | `services/budgets.py`; `test_budgets_api.py` |
| 8 | Category budget allocations | COMPLETED | one budget per (user, category, month) |
| 9 | Actual budget calculations | COMPLETED | `_spent_by_category` (non-transfer, net spend) |
| 10 | Savings-rate calculations | COMPLETED | `cash_flow.savings_rate` = `(income − expenses)/income` |
| 11 | Decimal-based financial calculations | COMPLETED | `Decimal`/`NUMERIC(18,4)`/`quantize_inr` throughout |
| 12 | Initial frontend workflows | COMPLETED | `AccountsPage`, `TransactionsPage`, `ImportPage` |

**Sprint 3 verdict: PARTIALLY COMPLETED.** Two gaps: no manual transaction entry/delete (Module A
"Manual transaction entry"), and no merchant identification.

---

## Sprint 4 – Net Worth, dbt, Airflow & UI Part 2 (17–23 Dec)

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Asset management | COMPLETED | `services/portfolio.py` (assets); `test_portfolio_api.py` |
| 2 | Asset valuations | COMPLETED | `assets.valuation_date`; latest-per-name dated valuation |
| 3 | Liability management | COMPLETED | `services/portfolio.py` (liabilities) |
| 4 | Liability payments | **NOT IMPLEMENTED** | `emi_amount` is stored, but there is no payment ledger / amortisation tracking |
| 5 | Net-worth calculations | COMPLETED | `finpath_core/networth.py`; `services/networth.py`; `test_networth_api.py`, `test_networth_core.py` |
| 6 | Historical snapshots | COMPLETED | `backfill_estimated` builds prior months |
| 7 | Forward-only snapshots | COMPLETED | builder recomputes current month, never writes future months |
| 8 | `is_estimated` | COMPLETED | flagged on backfilled rows; surfaced in API/CSV |
| 9 | dbt transformations | COMPLETED (Sprint-4 scope) | `dbt/models/staging/*`, `dim_date`, `fact_cash_flow`, `fact_net_worth` |
| 10 | Airflow orchestration | COMPLETED | `airflow/dags/finpath_monthly.py` (`monthly_snapshot >> dbt_run >> dq_expectations`) |
| 11 | Data-quality checks | COMPLETED | `great_expectations/run_checks.py` (formalised in Sprint 5) |
| 12 | Financial-position frontend | COMPLETED | `BudgetsPage`, `PortfolioPage`, `NetWorthPage` |

**Sprint 4 verdict: COMPLETED** for its declared scope (one deferred item: liability payments).

---

## Sprint 5 – Quality & Delivery (24–31 Dec)

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Great Expectations (or equivalent) | COMPLETED | `great_expectations/run_checks.py`; `great_expectations/requirements.txt`; DQ gate wired into DAG |
| 2 | Prometheus | COMPLETED | `backend/app/core/metrics.py`; `monitoring/prometheus/prometheus.yml` |
| 3 | Grafana | COMPLETED | `monitoring/grafana/provisioning/*` + "FinPath Overview" dashboard |
| 4 | CSV exports | COMPLETED | `services/exports.py`; `api/v1/exports.py`; `test_exports_api.py` |
| 5 | End-to-end tests | COMPLETED | `backend/tests/test_mvp_acceptance.py` (full journey + RLS isolation) |
| 6 | Documentation | COMPLETED | `README.md`, `docs/erd.md`, `docs/sprint_plan.md`, `docs/later_scope.md` |
| 7 | Frontend/backend integration | COMPLETED | `frontend/src/api.ts` (incl. `download()`), Dashboard wiring |
| 8 | Error handling | COMPLETED | typed service exceptions → HTTP status mapping (409/422/404); batch `error_summary` |
| 9 | Security checks | **PARTIALLY COMPLETED** | RLS isolation tests present; **no** rate limiting / dependency-vuln scanning / audit logging yet |
| 10 | Docker Compose reliability | COMPLETED | profiles + `scripts/verify-ram.ps1` (4 GB / 6 GB budgets) |

**Sprint 5 verdict: COMPLETED** with one partial (security checks beyond RLS are Part-15 work).

### Sprint 5 CI incident (resolved)
The GitHub Actions run failed on
`test_metrics_api.py::test_metrics_gauges_refresh_from_database` (`assert 0.0 >= 1`).
**Root cause**: `refresh_gauges()` connects via `settings.batch_database_url`, whose default host
is the compose network name `postgres`; the CI workflow never overrode it, so the connection
failed and the gauge fell back to its `0.0` default. **Fix**: added
`BATCH_DATABASE_URL: postgresql+asyncpg://finpath:...@localhost:5432/finpath` to the CI pytest
step (`.github/workflows/ci.yml`, commit `dd73537`). Verified locally: **77 passed**. No metric
logic was changed.

---

## Cross-cutting notes

- **Not-yet-due**: none of the five sprints is future-dated relative to their planned windows for
  the audit's purposes — no task is marked FAILING. The only observed failure (CI metrics test)
  was an environment-wiring defect and is fixed.
- **Blocked**: none.
- **Systemic gaps** carried to the roadmap: investments, market data, AI, goals, multi-currency,
  richer ingestion, transfer linkage, liability payments, and merchant identification.

---

## Post-Sprint-5 advanced increments (uncommitted, `finpath-dev`)

These extend the MVP toward the advanced product brief. All are implemented on the working tree
and verified together with the Sprint 1–5 suite.

| Increment | Status | Evidence |
|---|---|---|
| R1 transfer source↔destination linkage | COMPLETED | `0004_transfer_linkage`, `services/transfers.py`, `test_transfers_api.py` |
| R2 manual transaction entry/delete | COMPLETED | `POST`/`DELETE /transactions`, `test_transactions_api.py` |
| R2 Excel ingestion (`.xlsx`) | COMPLETED | `finpath_core/ingestion/excel.py`, registry `excel`, `test_excel_import.py` |
| R3 investment foundation | PARTIAL | allocation exposes `investments_total = 0` with a note; no holdings/cost-basis engine |
| R5 analytics & reports | PARTIAL | `/analytics/cash-flow`, `/analytics/allocation`, `ReportsPage.tsx`; YoY/forecast pending |
| R6 financial goals | COMPLETED | `0005_financial_goals`, `finpath_core/goals.py`, `GoalsPage.tsx`, goal tests |
| R7 deterministic insights | PARTIAL | `finpath_core/insights.py`, `/insights`, `InsightsPage.tsx`; no LLM narration |
| Frontend redesign foundation | COMPLETED | sectioned navigation, Insights/Reports/Goals pages, dashboard insight strip, responsive CSS |
| Architecture docs | COMPLETED | `FINPATH_ADVANCED_ARCHITECTURE.md`, `FINPATH_DATABASE_ERD.md`, `FINPATH_DATA_ENGINEERING_ARCHITECTURE.md`, `FINPATH_AI_ARCHITECTURE.md`, `FINPATH_FRONTEND_DESIGN_SYSTEM.md` |

**Verification:** backend `ruff` clean, `mypy --strict` clean, **103 passed**; frontend
`npm run build` passes in Docker. Nothing was committed or pushed.
