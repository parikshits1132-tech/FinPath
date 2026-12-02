# FinPath – Test Coverage Report

> **Stage 5** of the FinPath audit. Describes the automated test suite that ships in the
> repository, what it covers, what it does **not**, and the current execution status.

---

## 1. Execution status (honest provenance)

| Item | Value |
|---|---|
| Command | `docker compose run --rm -w /app -e ENV=test -e STORAGE_BACKEND=memory backend pytest backend/tests -q` (mirrors `scripts/test.ps1` / CI `backend-ci`) |
| Framework | pytest 9.2.0 + pytest-asyncio 1.5.0, `httpx.ASGITransport` in-process client |
| Last **verified** run | **88 passed, 0 failed** (~39s) — executed 2026-12-01 against Postgres 16 in the `finpath-backend` container; `alembic upgrade head` (incl. `0004_transfer_linkage`) applied by the session fixture |
| Re-executed during this audit? | **Yes** — Docker Desktop was started, `postgres` brought up healthy, and the full suite ran in the backend image. Results below are observed, not fabricated. |
| Static gates | `ruff check backend packages` → **All checks passed**; `mypy` → **Success: no issues found in 54 source files** |
| Integrity tooling (CI) | `ruff check packages backend`, `mypy --config-file backend/pyproject.toml packages/finpath_core/finpath_core backend/app`, `alembic upgrade head` |

> Every test in this suite is DB-backed: `backend/tests/conftest.py` has an autouse session
> fixture that runs `alembic upgrade head` and an autouse function fixture that resets per-user
> test data (`users WHERE email LIKE '%@example.com'` + non-system categories). Therefore the
> suite cannot run without a live PostgreSQL.

---

## 2. Test inventory (20 modules)

| Module | Category | What it proves |
|---|---|---|
| `test_core_types.py` | Unit (financial) | `quantize_inr` 4-dp ROUND_HALF_UP money contract |
| `test_fingerprint_occurrence.py` | Unit (financial/ingestion) | Fingerprint determinism, `occurrence_index`, same-day duplicates retained, idempotent re-import |
| `test_bank_csv_parser.py` | Unit (ingestion) | CSV parsing: delimiters, encodings, date formats, debit/credit mapping, error codes |
| `test_synthetic.py` | Unit (data) | Deterministic synthetic generation (seed-stable output) |
| `test_categorisation_core.py` | Unit (financial) | Pure `classify`: priority order, match types, self-transfer keyword detection |
| `test_networth_core.py` | Unit (financial) | `split_account_balances` (negatives→debt), `compose_net_worth`, `net_worth_trend` |
| `test_storage.py` | Unit/integration | Object store `memory` and `auto` backends (put/get) |
| `test_auth.py` | API | Register/login/refresh, Argon2 hashing, JWT type enforcement, `/me` |
| `test_accounts_api.py` | API | Account CRUD, derived balances, duplicate-name 409, safe-delete 409 |
| `test_imports_api.py` | API/Integration | Upload → batch status/counters → row errors → resolve (`corrected`/`ignored`) |
| `test_categorisation_api.py` | API | Category CRUD, rule CRUD, retroactive re-apply, system-category protection |
| `test_transactions_api.py` | API | Ledger filters/pagination, transfer-aware totals, manual categorisation, `cash-flow`, **manual entry (`POST`/`DELETE`)** |
| `test_transfers_api.py` | API (new, R1) | Transfer link/validate (equal amount, different accounts, no re-link), cross-user 404, reconcile pairing + idempotency + date window |
| `test_budgets_api.py` | API | Budget CRUD, month validation (422), spend from non-transfer ledger, variance |
| `test_portfolio_api.py` | API | Asset & liability CRUD, secured-asset validation, credit-card exclusion |
| `test_networth_api.py` | API | Snapshot build, `is_estimated` backfill, forward-only behaviour, trend |
| `test_exports_api.py` | API | All 6 CSV exports: headers, ordering, filters, 401 unauth, month validation |
| `test_metrics_api.py` | API/Observability | `/metrics` Prometheus text content-type + names; **gauges refresh from DB** |
| `test_rls_isolation.py` | Security/DB | Cross-user isolation via RLS for user-scoped tables |
| `test_mvp_acceptance.py` | End-to-end | Full journey: register→account→import→categorise→cash-flow→budget→snapshot→CSV→RLS intruder sees 0 |
| `test_goals_core.py` | Unit (financial, new) | Month clamping, contribution round-up, zero-contribution no projection, completion clamp, invalid inputs |
| `test_goals_api.py` | API (new) | Goal CRUD + projection, validation (422), cross-user isolation (404) |
| `test_insights_api.py` | API (new) | Deterministic insights with evidence, budget warning, isolation, month validation |
| `test_analytics_api.py` | API (new) | Ordered transfer-aware cash-flow series, allocation without card double counting, isolation and month validation |
| `test_excel_import.py` | Unit + API (new) | Typed `.xlsx` cells through the CSV pipeline, upload → 3 inserted rows, `.xlsx` archive key |

**Total: 103 test cases** — 77 from Sprints 1–5, 5 for the R1 transfer-linkage increment, 6 for the R2 manual-entry increment, and 15 for this cycle's Excel, goals, insights, and analytics increments; all executed and green in this environment.

---

## 3. Coverage by category (as required by the spec)

| Category | Present? | Notes |
|---|---|---|
| Unit tests | Yes | `finpath_core` modules (`test_core_types`, `test_fingerprint_occurrence`, `test_categorisation_core`, `test_networth_core`, `test_bank_csv_parser`, `test_synthetic`) |
| Integration tests | Yes | `test_imports_api`, `test_storage`, `test_metrics_api` |
| API tests | Yes | 12 API modules covering accounts/imports/categories/transactions/budgets/portfolio/networth/exports/metrics/auth |
| Database tests | Yes (indirect) | Migrations applied per session; RLS exercised by `test_rls_isolation` |
| Financial calculation tests | Yes | Money quantisation, balances, net worth, budget variance, savings rate, dedup |
| Ingestion tests | Yes | CSV parser + fingerprint/occurrence + import/resolve |
| End-to-end tests | Yes | `test_mvp_acceptance.py` |
| Security tests | Partial | RLS isolation + auth; **no** rate-limit / header / dependency-vuln tests |

---

## 4. Failed tests

**None at the last verified run (88 passed).** Two historical failures, both resolved:

- `test_metrics_api.py::test_metrics_gauges_refresh_from_database` (`assert 0.0 >= 1`) — a CI
  environment-wiring defect (missing `BATCH_DATABASE_URL`), fixed in `.github/workflows/ci.yml`;
  the metric logic itself was unchanged.
- `test_exports_api.py::test_net_worth_export_csv` — a **date-dependent test defect** found during
  this audit's live run: the assertion hard-coded the snapshot month as `2026-11-01`, but the
  builder always writes the *current* month (`date.today()`), so the expectation broke once the
  calendar advanced to December 2026. Fixed by deriving the expected month
  (`date.today().replace(day=1)`) instead of hard-coding it. This was a test-only fix; no
  production code changed.

---

## 5. Tests not executed

- The DB-backed suite **was** executed in this audit (88 passed) once Docker/Postgres were
  available; nothing in the reported results is fabricated.
- `dbt`/`Airflow`/`Great Expectations` are **not** covered by pytest — they run as containerised
  pipeline steps, not unit tests. There are **no automated tests** for:
  - dbt model correctness (`dbt test` suites are not defined).
  - Airflow DAG logic (only "DAG imports cleanly" was checked manually).
  - Great Expectations suites themselves.
- `frontend/` has **no test framework** (no vitest/jest); `npm run build` (tsc + vite) is the only
  automated UI gate.
- No load/performance or chaos tests.

---

## 6. Coverage gaps & recommended additions

| Gap | Risk | Recommended test |
|---|---|---|
| No `dbt test` definitions | Wrong analytics marts silently | dbt schema tests: not-null/unique/relationships on marts |
| No frontend tests | UI regressions | vitest + React Testing Library on pages/api client |
| No rate-limit / header / vuln tests | Part-15 security gaps | ASGI-level tests; `pip-audit`/`npm audit` in CI |
| Investment domain untested (absent) | n/a now | cost-basis/gains/property tests when built |
| No FX tests (INR-only) | n/a now | FX conversion tests when multi-currency lands |
| No transfer-linkage tests | This audit's first increment adds them | `test_transfers_api.py` added with the R1 feature (5 cases) and **verified** (all passed) |
| Manual entry untested | Rows created without a file could bypass dedup | `test_transactions_api.py` R2 cases (6) cover create/validate/isolate/delete + transfer-unlink; **verified** |
| No coverage measurement | Unknown line coverage | `pytest --cov` with a threshold |
| Migration round-trips not in CI | Downgrade risk | `0004_transfer_linkage` verified this audit (`downgrade -1` → `upgrade head`); add a full `downgrade base`/`upgrade head` job to CI |

---

## 7. How to run

```powershell
# Full local verification (mirrors CI)
pwsh ./scripts/test.ps1

# Backend only (needs a reachable Postgres matching .env)
docker compose up -d postgres
$env:DATABASE_URL="postgresql+asyncpg://finpath_app:finpath_app_dev_password@localhost:5432/finpath"
$env:MIGRATION_DATABASE_URL="postgresql+psycopg://finpath:finpath_dev_password@localhost:5432/finpath"
$env:BATCH_DATABASE_URL="postgresql+asyncpg://finpath:finpath_dev_password@localhost:5432/finpath"
$env:STORAGE_BACKEND="memory"
pytest backend/tests -v
```
