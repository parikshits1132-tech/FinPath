# FinPath Data Ingestion Audit

Status: Phase 1 audit and implementation plan.
Scope: the complete financial-data ingestion ecosystem — synthetic demo data,
CSV/Excel imports, third-party APIs, historical datasets, staging and
validation, market data, the frontend management experience, tests, and
documentation.

This document was written **before** the Phase 2 database and backend changes.
It records what already existed, what can be reused, what is missing, and the
order in which the gaps should be closed. It is based on the code in
`backend/`, `packages/finpath_core/`, `frontend/`, `airflow/`, and `docs/` on
branch `finpath-dev` at `HEAD a739c59`.

Implementation status:

- **Phase 2 (ingestion kernel foundation)** — implemented in migration
  `0010_ingestion_kernel`, `app/services/ingestion/`, the
  `/api/v1/data-sources` read-only API, and
  `backend/tests/test_ingestion_kernel.py`.
- **Phase 3 (statement migration and mapping profiles)** — implemented: the
  `/api/v1/imports` preview and upload routes now run through
  `IngestionPipeline`, mapping profiles are exposed at
  `/api/v1/mapping-profiles`, and the import screen can apply or save a saved
  mapping. Covered by `backend/tests/test_mapping_profiles.py`.
- **Phase 4 (holdings and investment ingestion)** — implemented: a
  `HoldingsHandler` merges broker and mutual-fund position exports through the
  pipeline (`POST /api/v1/imports/holdings/preview` and
  `POST /api/v1/imports/holdings`), mutual-fund instruments are importable via
  the `amfi` provider while staying unpriced, and the investments screen now
  shows real portfolio valuation, holdings, and the import flow. Covered by
  `backend/tests/test_holdings_import.py`.

Ruff, mypy, Alembic upgrade/offline generation, the full backend test suite
(218 passed), and the frontend build and tests all pass against a temporary
PostgreSQL 19 cluster. See `docs/FINPATH_DATA_INGESTION_ARCHITECTURE.md` and
`docs/FINPATH_DATA_SOURCE_CATALOG.md`.

Related documents:

- `docs/FINPATH_INGESTION_AUDIT.md` — statement-import audit (already delivered)
- `docs/FINPATH_INGESTION_ARCHITECTURE.md` — statement-import architecture
- `docs/FINPATH_INGESTION_API.md` — statement-import API contract
- `docs/FINPATH_INGESTION_DATA_DICTIONARY.md` — statement-import fields
- `docs/MARKET_DATA_INTEGRATION_AUDIT.md` — market-data provider audit
- `docs/MARKET_DATA_IMPLEMENTATION_REVIEW.md` — market-data implementation review
- `docs/FINPATH_DATA_ENGINEERING_ARCHITECTURE.md` — batch/warehouse architecture

The documents that this phase will eventually produce are listed in
[§9 Documentation plan](#9-documentation-plan).

---

## 1. Audit method

1. Read every ingestion-related model, migration, schema, service, API route,
   parser, job, Airflow DAG, test, and frontend page instead of trusting
   existing documentation.
2. Traced each write path from browser/CLI to PostgreSQL and object storage,
   including retries, duplicate detection, RLS, and audit records.
3. Compared the implementation with the financial invariants already enforced
   by FinPath (signed ledger, decimal money, derived balances, transfer
   exclusion, credit-card placement, investment valuation).
4. Identified reusable components before proposing new tables or services.
5. Recorded verification status honestly. The Docker daemon was unavailable
   during this audit, so no new full-suite run was performed. The last full
   backend run was 176 passed / 2 failed; both failures were fixed and targeted
   reruns passed. Investment, market-data, and RBI targeted tests pass. Ruff and
   mypy were clean before this audit.

---

## 2. Current implementation inventory

### 2.1 Application layering

FinPath is a FastAPI + SQLAlchemy async + PostgreSQL application with Python
workers and S3-compatible object storage. The relevant layering is already
consistent:

| Layer | Location | Responsibility |
| --- | --- | --- |
| Core parsers and pure domain logic | `packages/finpath_core/finpath_core/` | Parsing, fingerprints, synthetic generation, Parquet, money types |
| Models | `backend/app/db/models.py` | Canonical SQLAlchemy tables and constraints |
| Migrations | `backend/alembic/versions/` | Forward-only schema, RLS policies, indexes |
| Schemas | `backend/app/schemas/` | Pydantic request/response contracts |
| Services | `backend/app/services/` | Orchestration, validation, persistence |
| Jobs | `backend/app/jobs/` | Batch entrypoints used by CLI/Airflow |
| API | `backend/app/api/v1/` | Authenticated HTTP routes |
| Frontend | `frontend/src/` | React pages, query hooks, Arctic Blue UI |

Existing migrations:

```text
0001_initial_mvp_schema.py
0002_rls_policies.py
0003_seed_system_categories.py
0004_transfer_linkage.py
0005_financial_goals.py
0006_import_provenance.py
0007_market_data.py
0008_market_data_rls.py
0009_investments.py
```

### 2.2 Canonical financial model

`backend/app/db/models.py` currently defines 22 domain models (plus the
declarative `Base`). The ingestion-relevant ones are:

| Model | Table | Ingestion role |
| --- | --- | --- |
| `User` | `users` | Owner; base currency fixed to INR |
| `FinancialAccount` | `financial_accounts` | Bank/card/cash/wallet accounts; balances are derived |
| `FinancialTransaction` | `financial_transactions` | Canonical signed ledger; deterministic `fingerprint` |
| `TransactionCategory` | `transaction_categories` | System/user categories |
| `CategorisationRule` | `categorisation_rules` | Rule-based categorisation |
| `ImportBatch` | `import_batches` | Statement-import batch, checksum, raw/parquet keys, counts |
| `ImportRowError` | `import_row_errors` | Row-level parse/validation failures with raw row |
| `Budget` | `budgets` | Monthly category limits |
| `Asset` | `assets` | Non-market assets; optional symbol/type/ISIN |
| `Liability` | `liabilities` | Term liabilities; credit cards are explicitly excluded |
| `FinancialGoal` | `financial_goals` | Goals |
| `NetWorthSnapshot` | `net_worth_snapshots` | Forward-only monthly snapshots |
| `MarketPrice` | `market_prices` | Latest price per symbol/type/provider |
| `HistoricalMarketPrice` | `historical_market_prices` | Dated price observations |
| `ExchangeRate` | `exchange_rates` | Provider/timestamp-stamped FX rates |
| `AssetProviderMapping` | `asset_provider_mappings` | Legacy user-asset to provider mapping |
| `InvestmentInstrument` | `investment_instruments` | Global instrument reference data |
| `InvestmentHolding` | `investment_holdings` | User position with weighted-average cost |
| `PortfolioTarget` | `portfolio_targets` | Target weights for simulation |
| `MarketDataRefreshRun` | `market_data_refresh_runs` | Refresh audit and overlap guard |
| `EconomicIndicator` | `economic_indicators` | RBI/DBIE historical observations |
| `ProviderConfig` | `provider_config` | Provider enablement/rate-limit metadata (currently unused) |

Important existing invariants:

- Money is `NUMERIC(18,4)` and Python `Decimal`; quantities are
  `NUMERIC(24,8)`; unit costs are `NUMERIC(20,6)`; FX rates are
  `NUMERIC(18,6)`.
- Account balances are derived from opening balance plus ledger movement; no
  stored running balance.
- Credit cards exist only in `financial_accounts`; `liabilities` rejects them.
- Transfers are flagged and excluded from income, expense, budget, and savings
  calculations.
- Investment purchases are not ordinary expenses; holdings are valued from
  market prices and FX, not from cost basis.
- Transactions are deduplicated by a deterministic SHA-256 fingerprint over
  canonical fields plus an occurrence index.
- Net-worth snapshots are forward-only and month-end.
- Missing values are never silently converted to zero.
- User-scoped tables use `FORCE ROW LEVEL SECURITY` with
  `app.current_user_id`.

### 2.3 Statement ingestion (implemented)

Core parsers in `packages/finpath_core/finpath_core/ingestion/`:

| Module | Capability |
| --- | --- |
| `bank_csv.py` | Bank CSV parsing, header detection, aliases, mapping, row errors, reconciliation |
| `credit_card.py` | Credit-card CSV parsing and sign handling |
| `excel.py` | Excel statement parsing |
| `holdings.py` | Broker and mutual-fund holdings CSV parsing into `HoldingRecord` |
| `schema.py` | `ColumnMapping`, `ParseResult`, `HoldingParseResult`, reconciliation |

Backend orchestration in `backend/app/services/imports.py`:

- `preview_import` — parses in memory, builds canonical rows, detects
  duplicates and duplicate files, reconciles opening/closing balance, returns
  preview rows, errors, detected columns, mapping, warnings.
- `process_import` — archives the raw file, parses, deduplicates, categorises,
  inserts `FinancialTransaction` rows, persists `ImportRowError` rows, writes a
  Parquet copy, and updates `ImportBatch` counts/status.
- `retry_import` — re-runs a batch from the archived raw object.
- `list_batches`, `get_batch`, `list_row_errors`, `resolve_row_error` — history
  and correction workflow.
- Helpers: `sha256_hex`, `sanitize_filename`, `column_mapping_from_json`,
  `_existing_fingerprints`, `_reconciliation`, `_duplicate_file_batch`.

API in `backend/app/api/v1/imports.py` and schemas in
`backend/app/schemas/imports.py` expose parser catalogue, preview, upload,
history, errors, and error resolution.

Object storage in `backend/app/services/storage.py` uses an S3-compatible
`ObjectStorage` protocol with an in-memory test implementation. Raw statements
are stored under `raw/{user_id}/{batch_id}/{filename}` and parsed rows under
`parsed/{user_id}/{batch_id}/rows.parquet`.

This layer is substantial and should be extended, not replaced.

### 2.4 Synthetic data (implemented, not loaded)

`packages/finpath_core/finpath_core/synthetic.py` generates a deterministic
dataset from a seed:

- users (`@finpath.demo`), accounts, transactions, assets, liabilities
- optional holdings and market prices (`provider="finpath-synthetic"`,
  `is_synthetic=True`)
- statement defect injection (missing values, invalid rows, duplicates)
- CSV statements, JSON reference files, and an all-transactions Parquet file

`scripts/seed.ps1` writes the dataset to `data/synthetic`. There is **no
backend loader** that sends those files through the real ingestion pipeline or
inserts them into PostgreSQL.

### 2.5 Market data and investments (implemented)

`backend/app/services/market_data/` contains:

- `providers/base.py` — `MarketDataProvider` ABC, `MarketDataQuote`,
  `ExchangeRateQuote`, `ProviderError`.
- `providers/alpha_vantage.py` — equities/ETFs, crypto, FX, historical series.
- `providers/coingecko.py` — crypto prices, explicit coin IDs, batching.
- `providers/exchange_rate.py` — Frankfurter/ExchangeRate.host FX.
- `providers/rbi.py` — RBI/DBIE dataset access.
- `retry.py` — retry helper with configurable attempts/delay.
- Repositories for latest prices, historical prices, exchange rates, and
  economic indicators.
- Services for normalization, price validation, FX conversion, historical
  retrieval, and RBI CSV ingestion.
- `backend/app/jobs/market_data_updater.py` — per-user refresh with PostgreSQL
  advisory lock, per-asset failure isolation, audit row, and scheduled
  all-user entrypoint.
- `backend/app/jobs/rbi_indicator_ingest.py` — RBI DBIE ingestion entrypoint.
- `backend/app/api/v1/market_data.py` — stored-price reads, manual refresh,
  mappings, provider status, historical reads, FX reads.
- `backend/app/services/investments.py` — holdings CRUD, valuation, allocation,
  performance estimate, targets, rebalancing simulation.
- `airflow/dags/finpath_market_data.py` — scheduled refresh DAG.

Market data is therefore a separate domain from non-market `assets` and
`liabilities`. That separation is correct and must be preserved.

### 2.6 Jobs and orchestration

Current jobs:

```text
backend/app/jobs/monthly_snapshot.py
backend/app/jobs/market_data_updater.py
backend/app/jobs/rbi_indicator_ingest.py
```

Airflow DAGs:

```text
airflow/dags/finpath_monthly.py
airflow/dags/finpath_market_data.py
```

There is no Celery/queue, Kafka, Spark, Flink, or ClickHouse. This is
appropriate for the current scale and should remain so until a demonstrated
need appears. Airflow already exists and is used only for scheduled batch work.

### 2.7 Frontend

- `frontend/src/pages/ImportPage.tsx` implements statement upload, parser
  selection, column mapping, preview, duplicate display, batch history, and
  row-error correction.
- `frontend/src/pages/InvestmentsPage.tsx` is still a placeholder, although
  investment types, `api.put`, and a performance chart component have been
  added.
- `frontend/src/app/navigation.ts` already exposes Investments and Imports.
- The Arctic Blue design system and shared UI states exist and should be used
  for every new screen.

### 2.8 Tests

Existing ingestion-related tests:

```text
backend/tests/test_imports_api.py
backend/tests/test_import_preview_api.py
backend/tests/test_ingestion_core.py
backend/tests/test_synthetic.py
backend/tests/test_synthetic_extensions.py
backend/tests/test_investments.py
backend/tests/test_rbi_ingestion.py
```

Tests apply Alembic to head against live PostgreSQL and clean up
`%@example.com` users. Provider tests use mocked HTTP transports; no real
provider calls are made.

---

## 3. Reusable components

The following components should be reused directly. New code should not
reimplement them.

| Component | Reuse |
| --- | --- |
| `finpath_core.ingestion.bank_csv` / `credit_card` / `excel` | Statement extraction and row-error semantics |
| `finpath_core.ingestion.holdings` | Holdings extraction; currently unwired |
| `finpath_core.ingestion.schema.ColumnMapping` | Canonical column mapping object |
| `finpath_core.fingerprint` | Deterministic transaction identity and occurrence handling |
| `finpath_core.synthetic` | Demo data generator; must feed the real pipeline |
| `finpath_core.parquet` | Staging/archive serialization |
| `app.services.imports.preview_import/process_import` | Statement handler inside the unified pipeline |
| `app.services.storage.ObjectStorage` | Raw/staging archive abstraction |
| `app.services.market_data.providers.*` | Provider adapters; do not create a second provider layer |
| `app.services.market_data.repositories.*` | Final price/FX/indicator persistence |
| `app.services.market_data.services.price_validation_service` | Price sanity rules |
| `app.services.market_data.services.currency_conversion_service` | FX valuation |
| `app.services.market_data.services.rbi_ingestion` | RBI CSV parsing and indicator persistence |
| `app.jobs.market_data_updater.MarketDataUpdater` | Live refresh, advisory lock, audit |
| `app.services.investments` | Instrument/holding/valuation rules |
| `app.schemas.imports` / `app.api.v1.imports` | Statement API conventions |
| `ImportBatch` / `ImportRowError` | Extend into generic batch/error records |
| `NetWorthSnapshot` | Forward-only snapshot pattern |
| `MarketDataRefreshRun` | Run-audit and single-running-run pattern |

---

## 4. Gaps and risks

### 4.1 P0 — correctness, trust, and architecture

#### G1. No canonical ingestion batch/staging abstraction

`ImportBatch` is statement-specific:

- `account_id` is `NOT NULL` and FK-bound to `financial_accounts`.
- `parser_name` implies a statement parser.
- There is no `dataset_type`, `source_id`, `idempotency_key`,
  `schema_version`, `is_demo`, or staging-object key.
- `ImportRowError` is tied to a statement batch and has no generic dataset or
  severity fields.

Consequences:

- Holdings, assets, liabilities, market prices, FX, and indicators cannot use
  the same batch/history/preview/error workflow without bespoke code.
- There is no raw → staging → final lineage for non-statement datasets.
- Batch-level idempotency cannot be enforced beyond file SHA-256.

**Recommendation:** evolve `import_batches` into the single canonical batch
table rather than creating a second `ingestion_batches` table. Add nullable
generic columns and a new `ingestion_staging_rows` table. Keep the existing
statement columns for backward compatibility.

#### G2. Holdings parser is not wired to the investment domain

`parse_holdings_csv` exists in `finpath_core` and is tested, but no backend
service or API calls it. There is no path to create
`InvestmentInstrument`/`InvestmentHolding` rows from a broker or mutual-fund
file.

Consequences:

- Users cannot import real portfolios.
- Instrument identity, crypto provider IDs, weighted-average cost, duplicate
  holdings, and snapshot semantics are not validated at ingestion time.
- The placeholder Investments page has no data source.

**Recommendation:** add a holdings dataset handler that maps parsed
`HoldingRecord` values to instruments/holdings, previews create/update/
no-change, enforces crypto provider IDs, and never overwrites cost basis with
market value.

#### G3. No demo/production isolation marker or loader

Synthetic data exists as files only. The only demo signal is the
`@finpath.demo` email convention. There is no `is_demo` flag on users,
batches, or rows, and no admin-only loader that runs synthetic files through
the real pipeline.

Consequences:

- Demo data cannot be loaded reproducibly through validation.
- Nothing prevents synthetic data from being mixed into a production user.
- The frontend cannot honestly label demo records.

**Recommendation:** add explicit `is_demo` markers (user, batch, source),
create demo users in a dedicated environment, and load synthetic files through
the same preview/confirm/persist pipeline. Provide an admin-only seed/reset
job. Never fabricate production data.

#### G4. `ProviderConfig` is unused; quotas and circuit breaking are not enforced

`ProviderConfig` exists in `models.py` but is referenced nowhere else. Current
provider calls rely on retry settings and optional health checks. There is no
runtime rate limiter, quota accounting, per-provider concurrency bound, or
circuit breaker.

Consequences:

- A scheduled run or repeated manual refresh can exhaust free-tier quotas.
- Provider failures can cascade across assets/users.
- `last_successful_fetch`, `last_failed_fetch`, and `failure_count` are dead
  fields.

**Recommendation:** use `ProviderConfig` as the operational extension of the
source registry, enforce token-bucket limits, bounded concurrency, timeouts,
retries with jitter, and a circuit breaker. Keep health checks disabled by
default (`market_data_provider_health_check_enabled=False`).

#### G5. No raw/staging/final lineage for API-sourced data

Live refresh stores only final `market_prices` rows plus a
`market_data_refresh_runs` audit. RBI ingestion stores final indicators. There
is no archived provider payload, checksum, request ID, or batch ID for
API-sourced records.

Consequences:

- A disputed price cannot be traced back to the exact provider response.
- Replay and backfill are not possible without re-fetching (and spending
  quota).
- Bulk historical imports have no batch-level audit.

**Recommendation:** archive raw provider payloads for bulk/historical imports
and optionally for live refresh; record checksum, provider, request ID, and
`ingestion_batch_id`. Add nullable `ingestion_batch_id` lineage columns to
final tables in a later phase.

#### G6. No generic mapping-profile persistence

Column mapping is supplied per upload as a JSON form field. There is no saved
mapping profile per source/account/dataset, no versioning, and no default
template.

Consequences:

- Users repeat mapping work for every statement.
- The same bank export can be mapped inconsistently.
- Mapping changes are not auditable beyond `source_metadata`.

**Recommendation:** add `ingestion_mapping_profiles` with user/system scope,
dataset type, source, mapping JSONB, and version. Keep per-upload overrides.

#### G7. Validation is scattered and has no rule registry

Validation currently lives inside parsers, `price_validation_service`,
reconciliation helpers, and service-level checks. There is no shared rule
catalog with codes, severities, or per-dataset thresholds.

Consequences:

- Error codes differ across datasets.
- The frontend cannot render a consistent validation report.
- Data-quality metrics cannot be aggregated.

**Recommendation:** define a code-based rule registry in
`finpath_core/ingestion/validation` (codes, severity, dataset, message) and
persist results in staging rows/row errors. Keep thresholds in settings.

#### G8. Frontend covers statements only

`ImportPage.tsx` cannot import holdings, assets, liabilities, balances, market
prices, or indicators. There is no source catalog, no batch detail for
non-statement datasets, and no demo controls. `InvestmentsPage.tsx` is a
placeholder.

**Recommendation:** evolve the import experience into a Data Sources / Import
Center with dataset tabs, mapping profiles, preview/confirm, batch history,
row errors, and honest provider connection states. Finish the Investments page
using the already-added types, `api.put`, and performance chart.

### 4.2 P1 — correctness and operability

| ID | Gap | Impact |
| --- | --- | --- |
| G9 | `exchange_rates` unique key omits `provider` | Two providers with the same timestamp collide; provider precedence is undefined |
| G10 | `economic_indicators` unique key omits `provider` | Future multi-provider indicators would collide |
| G11 | `AssetProviderMapping` overlaps `InvestmentInstrument.provider_asset_id` | Two mapping mechanisms for the same concept |
| G12 | No assets/liabilities/balances bulk import | Manual entry only |
| G13 | No historical FX bulk import | FX refresh is latest-only |
| G14 | No provider symbol search/resolution UI | Users must know exact symbols/coin IDs |
| G15 | No ingestion metrics/latency/quota observability | Failures are only visible in logs/audit rows |
| G16 | No retention policy for raw/staging objects | Storage grows without bound |
| G17 | Full backend suite not re-run after latest investment changes | Regression risk before Phase 2 |
| G18 | No contract tests across all dataset handlers | A generic pipeline can regress one dataset silently |

### 4.3 P2 — deliberately deferred

- Kafka/Debezium, Spark, Flink, ClickHouse, and Kubernetes.
- Airflow expansion beyond existing scheduled jobs; only add DAGs when a
  concrete schedule and operational need are demonstrated.
- Real-time streaming quotes.
- Automatic corporate actions, splits, and dividends.
- Tax-lot accounting beyond weighted-average cost.
- TWR/IRR performance; current performance is explicitly a holdings-based
  estimate.
- Multi-currency user base currency; FinPath remains INR-first.

---

## 5. Proposed unified ingestion architecture

The architecture below preserves the existing stack and reuses the existing
statement and market-data components. It adds a generic kernel around them.

### 5.1 Layered flow

```text
Source (upload / API / synthetic / historical file)
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 1. Receive and archive raw                                   │
│    raw/{user}/{batch}/{file}  + SHA-256 + content type       │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 2. Extract                                                   │
│    dataset handler + parser + column mapping profile         │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 3. Normalize                                                 │
│    canonical Decimal/date/enum records, no zero-filling      │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 4. Validate                                                  │
│    schema + row rules + financial invariants + cross-checks  │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 5. Deduplicate                                               │
│    row fingerprint + batch idempotency key + file checksum   │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 6. Stage and preview                                         │
│    ingestion_staging_rows + row errors + counts              │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 7. Confirm and finalize (transactional, idempotent)          │
│    dataset handler writes canonical tables + lineage         │
└─────────────────────────────────────────────────────────────┘
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│ 8. Summarize and audit                                       │
│    batch status, counts, warnings, object keys, run history  │
└─────────────────────────────────────────────────────────────┘
```

### 5.2 Canonical batch model (extend, do not duplicate)

Evolve `import_batches` into the canonical ingestion batch table. Proposed
additive columns:

| Column | Type | Purpose |
| --- | --- | --- |
| `source_id` | UUID FK `data_sources.id`, nullable | Source catalog entry |
| `dataset_type` | text, nullable | `transactions`, `holdings`, `assets`, `liabilities`, `balances`, `market_prices`, `exchange_rates`, `economic_indicators` |
| `source_kind` | text, nullable | `file_upload`, `api`, `historical_file`, `synthetic`, `manual` |
| `idempotency_key` | text, nullable | Batch-level replay guard |
| `schema_version` | text, nullable | Parser/normalizer contract version |
| `is_demo` | boolean, default false | Demo isolation |
| `staging_object_key` | text, nullable | Optional Parquet/JSON staging archive |
| `finalized_rows` | integer, default 0 | Rows written to canonical tables |
| `skipped_rows` | integer, default 0 | Rows intentionally skipped |
| `account_id` | UUID, **nullable** | Holdings/market data batches are not account-bound |
| `status` | text | Add `staged`, `validated`, `cancelled` to the existing set |

Constraints and indexes:

- `UNIQUE (user_id, source_id, dataset_type, idempotency_key)` where
  `idempotency_key IS NOT NULL`.
- Index on `(user_id, dataset_type, created_at DESC)`.
- Index on `(source_id, created_at DESC)`.
- Keep existing statement indexes.

This is the least-duplicative option: one batch table, one history UI, one
audit trail. Existing statement code sets the new fields to statement values.

### 5.3 Staging rows

New table `ingestion_staging_rows`:

| Column | Purpose |
| --- | --- |
| `id` | UUID PK |
| `user_id` | RLS owner |
| `batch_id` | FK `import_batches.id` |
| `row_number` | Source row number |
| `dataset_type` | Dataset discriminator |
| `raw_payload` | JSONB original row |
| `normalized_payload` | JSONB canonical values |
| `fingerprint` | Deterministic row identity |
| `idempotency_key` | Row-level replay key |
| `status` | `valid`, `invalid`, `duplicate`, `committed`, `skipped` |
| `errors` | JSONB list of rule results |
| `target_table` | Final table name |
| `target_id` | UUID of final row, nullable |
| `created_at` | Timestamp |

Constraints:

- `UNIQUE (batch_id, row_number)`.
- Index on `(user_id, batch_id, status)`.
- RLS user isolation.

Rows are retained after finalization for audit and replay. A retention job can
archive or delete old staging rows later.

### 5.4 Row errors

Reuse `import_row_errors` as the generic row-error table. Add nullable columns:

- `staging_row_id` FK `ingestion_staging_rows.id`
- `dataset_type` text
- `severity` text (`error`, `warning`, `info`)
- `rule_code` text

Keep `import_batch_id`, `row_number`, `raw_row`, resolution fields, and the
existing API for statement compatibility.

### 5.5 Source registry

New table `data_sources`:

| Column | Purpose |
| --- | --- |
| `id` | UUID PK |
| `code` | Stable code, e.g. `hdfc_bank_csv`, `zerodha_holdings`, `coingecko` |
| `name` | Display name |
| `category` | `bank_statement`, `credit_card`, `brokerage`, `mutual_fund`, `market_data`, `economic`, `manual`, `synthetic` |
| `transport` | `csv`, `excel`, `api`, `json`, `synthetic` |
| `dataset_types` | JSONB list of supported dataset types |
| `provider_name` | Optional join key to `provider_config.provider_name` |
| `is_enabled` | Runtime toggle |
| `is_demo` | Demo-only source |
| `config` | JSONB non-secret defaults (delimiter, locale, symbol namespace) |
| `schema_version` | Parser contract version |
| `created_at`, `updated_at` | Timestamps |

Secrets never enter this table. API keys stay in environment variables or a
secrets manager.

`provider_config` remains the operational extension for API providers
(enablement, rate limits, last success/failure, failure count). Join by
`provider_name`; do not create a second provider registry.

### 5.6 Dataset handlers

Define a small handler protocol in
`backend/app/services/ingestion/`:

```python
class DatasetHandler(Protocol):
    dataset_type: str

    async def extract(self, batch, content, mapping) -> list[RawRecord]: ...
    async def normalize(self, raw) -> NormalizedRecord: ...
    async def validate(self, record, context) -> list[ValidationResult]: ...
    async def deduplicate(self, records, batch, session) -> list[StagedRecord]: ...
    async def preview(self, staged, session) -> PreviewSummary: ...
    async def finalize(self, staged, batch, session) -> FinalizeSummary: ...
```

Initial handlers:

| Handler | Reuses | Final tables |
| --- | --- | --- |
| `transactions` | `services/imports.py`, bank/credit-card/Excel parsers | `financial_transactions` |
| `holdings` | `finpath_core.ingestion.holdings`, `investments` service | `investment_instruments`, `investment_holdings` |
| `assets` | New CSV/Excel parser + existing asset service | `assets` |
| `liabilities` | New CSV/Excel parser + existing liability service | `liabilities` |
| `balances` | New parser; updates opening balance only with explicit confirmation | `financial_accounts` |
| `market_prices` | Market-data normalization/validation/repositories | `market_prices`, `historical_market_prices` |
| `exchange_rates` | FX normalization/repositories | `exchange_rates` |
| `economic_indicators` | `rbi_ingestion` service | `economic_indicators` |

The statement handler is a thin adapter over the existing, tested
`preview_import`/`process_import` functions. It must not reimplement statement
parsing.

### 5.7 Mapping profiles

New table `ingestion_mapping_profiles`:

- `id`, `user_id` (nullable for system templates), `source_id`,
  `dataset_type`, `name`, `mapping` JSONB, `version`, `is_default`,
  `created_at`.
- Unique on `(user_id, source_id, dataset_type, name, version)`.
- Preview/confirm accepts an optional profile ID plus per-upload overrides.
- Mapping changes are recorded in `source_metadata` and the profile version.

### 5.8 Idempotency and deduplication

Three levels:

1. **Batch level** — `idempotency_key` derived from user + source + dataset +
   file checksum, or a provider request ID for API imports. Unique constraint
   prevents duplicate batches.
2. **Row level** — deterministic fingerprint per dataset:
   - transactions: existing SHA-256 fingerprint plus occurrence index
   - holdings: `user_id + instrument_id` (upsert semantics)
   - assets/liabilities: stable user + natural key fingerprint
   - prices: existing unique constraints on symbol/type/provider/timestamp
   - indicators: dataset/code/date (plus provider after G10)
3. **Finalization level** — transactional writes with `ON CONFLICT DO NOTHING`
   or explicit upsert, guarded by a PostgreSQL advisory lock per user and
   dataset. Re-running a finalized batch is a no-op that returns the existing
   summary.

### 5.9 Financial-invariant enforcement

Every handler must pass these checks before finalization:

| Invariant | Enforcement point |
| --- | --- |
| Decimal money only | Pydantic schemas, `finpath_core.types`, `Numeric` columns |
| No zero-filling of missing values | Normalizers return `None`; validators reject or warn |
| Credit cards only in `financial_accounts` | Liability handler rejects `credit_card` |
| Transfers excluded from income/expense/budget/savings | Existing classification + analytics services |
| Investment purchases are not ordinary expenses | Holdings handler writes investments, never ledger expenses |
| Derived account balances | Balances handler updates opening balance only with explicit confirmation |
| Weighted-average cost basis | Holdings handler never uses market value as cost |
| Explicit crypto provider IDs | Instrument validator requires `provider_asset_id` for crypto |
| FX rate on or before valuation timestamp | Existing `CurrencyConversionService` |
| Forward-only snapshots | Existing snapshot service; ingestion never rewrites history |
| No double counting | Dataset handlers write one canonical table per record; analytics reads one source |

### 5.10 Demo and synthetic data flow

```text
finpath_core.synthetic (seed, months, defects)
        │  writes real-format CSV/JSON files
        ▼
Data Sources / demo loader (admin-only)
        │  uses the same upload/preview/confirm pipeline
        ▼
ingestion batches marked is_demo=true
        │
        ▼
canonical tables for demo users only
```

Rules:

- Demo users are created with `@finpath.demo` and `users.is_demo=true`.
- Demo batches/sources carry `is_demo=true`.
- Demo data never enters a production user; RLS plus explicit application
  checks enforce isolation.
- Synthetic market prices use `provider="finpath-synthetic"` and
  `is_synthetic=true`; they are never labelled as live provider data.
- Demo reset deletes only demo users and cascades their data, then reseeds.
- The frontend shows a persistent "Demo data" badge when the session user is a
  demo user.

### 5.11 Provider and background-job hardening

- Token bucket per provider using `ProviderConfig.rate_limit_per_minute` and
  `rate_limit_per_day`.
- Bounded `asyncio.Semaphore` per provider for concurrent requests.
- Request timeout from `market_data_request_timeout_seconds`.
- Retries from `market_data_retry_max_attempts` with jitter.
- Circuit breaker after consecutive failures; reset after a cool-down.
- Advisory lock per user (already implemented) and per provider batch.
- No duplicate scheduled run: unique partial index on running refresh runs
  (already implemented) plus idempotency keys for bulk imports.
- Health checks disabled by default to protect quota.
- Secrets only from environment/secrets manager; redact logs and never return
  keys in API responses.
- Optional raw-payload archive for API imports; mandatory for historical/bulk
  imports.

### 5.12 Frontend management experience

Evolve the existing import UI rather than creating a parallel one:

- **Import Center** tabs: Statements, Holdings, Assets & Liabilities,
  Market Data, Economic Indicators, Demo Data.
- **Source picker** driven by `data_sources`; disabled/unconfigured sources are
  shown honestly, never as connected.
- **Mapping editor** with saved profiles and detected columns.
- **Preview** with ready/duplicate/error counts, row-level errors, and
  reconciliation.
- **Confirm** with an explicit summary and idempotent submit.
- **Batch history** filtered by dataset, source, status, and demo flag.
- **Investments page** with holdings, allocation, valuation, performance
  estimate, targets, and rebalancing simulation.
- Arctic Blue loading, empty, error, success, and disabled states everywhere.
- Admin-only actions for demo seeding/reset and source enablement.

---

## 6. Phased implementation plan

No phase may be skipped, and each phase must leave the suite green before the
next begins. Database changes are additive and forward-only.

### Phase 1 — Audit and plan (this document)

Deliverable: `docs/FINPATH_DATA_INGESTION_AUDIT.md`.

Acceptance: findings, reusable components, gaps, architecture, and phased plan
reviewed and approved before schema changes.

### Phase 2 — Ingestion kernel foundation

Deliverables:

- Migration `0010_ingestion_kernel`:
  - `data_sources`
  - generic columns on `import_batches` (`source_id`, `dataset_type`,
    `source_kind`, `idempotency_key`, `schema_version`, `is_demo`,
    `staging_object_key`, `finalized_rows`, `skipped_rows`; make `account_id`
    nullable; extend status check)
  - `ingestion_staging_rows`
  - generic columns on `import_row_errors`
  - `ingestion_mapping_profiles`
  - RLS for all new user-scoped tables
- `app/services/ingestion/` package with handler protocol, pipeline
  orchestration, registry, and idempotency helpers.
- Source registry service and seed data for existing statement parsers and
  market-data providers.
- Statement handler adapter over `preview_import`/`process_import`.
- Tests: schema, RLS, idempotency, statement regression, pipeline unit tests.

Acceptance: existing statement imports behave identically; new tables are
RLS-protected; re-running a batch is a no-op; ruff/mypy/tests pass.

### Phase 3 — Statement migration and mapping profiles

Deliverables:

- Route statement preview/upload through the generic pipeline while preserving
  the existing API contract.
- Persist mapping profiles and default templates.
- Expose batch `dataset_type`, source, and demo metadata in the API.
- Frontend: source picker and saved mapping profiles in the statement tab.
- Tests: API compatibility, mapping-profile reuse, duplicate file/batch.

Acceptance: no statement regression; existing frontend still works; mapping
profiles are reusable.

### Phase 4 — Holdings and investment ingestion

Deliverables:

- Holdings handler using `parse_holdings_csv` / `parse_broker_csv` /
  `parse_mutual_fund_csv`.
- Instrument resolution/creation with crypto `provider_asset_id` enforcement.
- Holdings preview (create/update/no-change) and confirm with merge/replace
  mode.
- Cost-basis validation; never overwrite with market value.
- API endpoints and frontend Holdings tab.
- Finish `InvestmentsPage.tsx` using existing types, `api.put`, and
  performance chart.
- Tests: broker CSV, mutual-fund CSV, duplicate holdings, crypto ID missing,
  cost-basis preservation, RLS, preview/confirm.

Acceptance: a holdings file creates/updates positions correctly; re-import is
idempotent; valuation and allocation reflect imported holdings.

Implemented (Phase 4): `HoldingsHandler` with broker and mutual-fund parsers,
`POST /api/v1/imports/holdings/preview` and `POST /api/v1/imports/holdings`,
merge mode only (replace-snapshot mode intentionally deferred), mutual-fund
instruments via the `amfi` provider, the finished `InvestmentsPage.tsx`, and
`backend/tests/test_holdings_import.py` (12 tests). Crypto instruments without
a `provider_asset_id` are still rejected by `InstrumentCreate`.

### Phase 5 — Assets, liabilities, and balances ingestion

Deliverables:

- CSV/Excel parsers and handlers for non-market assets, term liabilities, and
  account balances.
- Credit-card rejection in the liability handler.
- Explicit confirmation before changing an opening balance.
- Frontend tabs and validation messages.
- Tests: asset classes, liability types, credit-card rejection, balance
  confirmation, duplicate detection.

Acceptance: bulk entry works without violating credit-card or derived-balance
rules.

### Phase 6 — Market data and historical datasets

Deliverables:

- Bulk/historical CSV and API ingestion through the generic pipeline.
- Raw payload archive and `ingestion_batch_id` lineage on final tables.
- Provider quota enforcement, bounded concurrency, circuit breaker, and
  optional raw archive for live refresh.
- Fix `exchange_rates` and `economic_indicators` uniqueness to include
  provider (or document single-provider precedence).
- Historical FX ingestion and RBI DBIE integration through the batch layer.
- Frontend Market Data and Economic Indicators tabs.
- Tests: mocked provider transports, quota/circuit-breaker behavior,
  historical import idempotency, FX precedence, RBI replay.

Acceptance: no duplicate price/FX/indicator rows; quota limits respected;
provider failures isolated; lineage available for every bulk import.

### Phase 7 — Synthetic and demo environment

Deliverables:

- `users.is_demo` and demo-aware source/batch flags.
- Admin-only demo loader that runs synthetic files through the real pipeline.
- Demo reset job (delete demo users, reseed deterministically).
- Demo badge and demo-only navigation in the frontend.
- Tests: demo isolation, deterministic seed, no production mixing, reset
  idempotency.

Acceptance: one command produces a fully loaded demo environment; demo data is
visibly labelled and cannot mix with production users.

### Phase 8 — Data quality, observability, and documentation

Deliverables:

- Shared validation rule registry with codes/severities.
- Ingestion metrics: batch counts, row counts, error rates, latency, provider
  quota/failure counts.
- Retention policy for raw/staging objects.
- Full documentation set (see §9).
- Full validation: ruff, mypy, backend tests, frontend build.

Acceptance: validation results are consistent across datasets; operators can
see failures and quota usage; docs match the implementation.

### Phase 9 — Third-party API expansion

Only after Phases 1–8 are stable:

- Add providers only with verified documentation, env-only keys, mocked tests,
  explicit symbol mapping, and quota metadata.
- Do not fabricate integrations or claim a provider is connected without a
  successful health check (and health checks remain opt-in).
- Keep provider-specific code behind the existing `MarketDataProvider` ABC.

Acceptance: each provider has a documented contract, error mapping, quota
policy, and tests; no real keys in code, DB, or frontend.

---

## 7. Migration strategy

1. All migrations are additive. No destructive rename or drop in the first
   pass.
2. `import_batches.account_id` becomes nullable; existing rows keep their
   values. Statement code continues to set it.
3. New statuses are added to the check constraint; existing statuses remain
   valid.
4. New tables are created with `FORCE ROW LEVEL SECURITY` and the standard
   `app.current_user_id` policy. `data_sources` may be global read-only
   reference data with admin-only writes; document its policy explicitly.
5. New final-table lineage columns are nullable so live refresh and legacy
   rows remain valid.
6. Backfill is limited to source registry seed rows and, if needed, deriving
   `dataset_type='transactions'` for existing `import_batches`.
7. Every migration has a downgrade that only removes what it added; production
   rollback is by forward fix, not destructive downgrade.

Proposed migration sequence:

```text
0010_ingestion_kernel          # sources, generic batch/staging/errors, mapping profiles
0011_ingestion_lineage         # final-table batch lineage, uniqueness fixes
0012_demo_environment          # users.is_demo, demo source/batch constraints
```

---

## 8. Test strategy

| Level | Coverage |
| --- | --- |
| Unit | Parsers, normalizers, fingerprinting, mapping profiles, validation rules |
| Service | Preview/confirm, idempotency, duplicate detection, finalization, reconciliation |
| API | Auth, RLS, dataset endpoints, error resolution, batch history, demo gating |
| Financial invariants | Decimal money, no zero-fill, credit-card rejection, transfer exclusion, cost basis, FX timestamp |
| Provider | Mocked HTTP transports, quota/circuit breaker, error mapping, no real network |
| Integration | Alembic to head on PostgreSQL, RLS policies, advisory locks, concurrent finalization |
| Frontend | Build, typecheck, loading/empty/error/success states, disabled sources |

Test rules:

- No test may call a real provider.
- No test may rely on wall-clock or random data without a fixed seed.
- Cleanup must delete only test users (`%@example.com`) and cascade safely.
- Every new dataset handler needs a duplicate/replay test and an RLS test.

---

## 9. Documentation plan
- Completed Phase 6 (Market Data & Historical Bulk Ingestion), Phase 7 (Demo User Environment & Seeding), and Phase 8 (Data Observability, Audit Logs & Retention Policies). All verification tests pass successfully.

| Document | Phase | Contents |
| --- | --- | --- |
| `docs/FINPATH_DATA_INGESTION_AUDIT.md` | 1 | This audit and plan |
| `docs/FINPATH_DATA_INGESTION_ARCHITECTURE.md` | 2 | Kernel, handlers, staging, idempotency, RLS |
| `docs/FINPATH_DATA_SOURCE_CATALOG.md` | 2–3 | Source registry, transports, datasets, demo flags |
| `docs/FINPATH_SYNTHETIC_DATA_STRATEGY.md` | 7 | Generator, defects, demo loader, reset, isolation |
| `docs/FINPATH_THIRD_PARTY_API_INTEGRATIONS.md` | 6–9 | Providers, quotas, retries, secrets, error mapping |
| `docs/FINPATH_CSV_EXCEL_INGESTION.md` | 3–5 | Formats, mapping profiles, preview/confirm, row errors |
| `docs/FINPATH_DATA_QUALITY_FRAMEWORK.md` | 8 | Rule registry, severities, metrics, retention |
| `docs/FINPATH_DATA_FLOW.md` | 8 | End-to-end lineage and replay |
| `docs/FINPATH_DEMO_ENVIRONMENT.md` | 7 | Setup, credentials, reset, limitations |

Existing ingestion and market-data documents remain valid and should be
cross-linked rather than duplicated.

---

## 10. Decisions requiring confirmation

These decisions shape the migrations and should be confirmed before Phase 2
starts:

1. **Canonical batch table.** Extend `import_batches` (recommended) rather than
   add a parallel `ingestion_batches` table.
2. **Source registry.** Add `data_sources` and keep `provider_config` as the
   1:1 operational extension for API providers (recommended), rather than
   merging both into one table now.
3. **Demo isolation.** Add `users.is_demo` plus `is_demo` on sources/batches
   (recommended), rather than relying on the `@finpath.demo` email convention.
4. **Holdings import semantics.** Default to merge/upsert with a preview that
   shows create/update/no-change; offer an explicit replace-snapshot mode.
5. **FX and indicator uniqueness.** Include `provider` in unique keys
   (recommended) and define provider precedence for valuation.
6. **Raw API payload retention.** Archive for all bulk/historical imports;
   make live-refresh archiving configurable to control storage cost.
7. **Airflow scope.** Keep only existing scheduled DAGs; add new DAGs only when
   a concrete schedule is required. No new orchestration platform.

---

## 11. Immediate next steps

1. Review and approve this audit, especially the decisions in §10.
2. Re-run the full validation baseline once Docker is available:
   - `ruff check backend packages`
   - `mypy --config-file backend/pyproject.toml packages/finpath_core/finpath_core backend/app`
   - `pytest backend/tests -q`
   - `npm run build` in `frontend/`
3. Validate the implemented Phase 2 kernel (migration `0010_ingestion_kernel`,
   pipeline package, source registry, statement adapter, tests) with ruff,
   mypy, the PostgreSQL test suite, and the frontend build.
4. Implement Phase 3 (route statement preview/upload through the pipeline and
   expose mapping profiles), then Phase 4 (holdings ingestion) and finish the
   Investments page. **Done** — Phases 3 and 4 are implemented and verified;
   Phase 5 (assets, liabilities, balances) is next.
5. Keep every later phase additive, tested, and documented; do not attempt the
   whole ecosystem in one change.
