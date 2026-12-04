# FinPath Data Ingestion Architecture

Status: Phase 2 (ingestion kernel foundation) implemented.
Scope: the generic ingestion kernel that sits around the existing statement
import and market-data layers. It does not replace the financial business logic
in `backend/app/services/`.

This document describes what exists in the repository now. Planned handlers are
marked explicitly as planned so the implementation is never confused with a
finished integration.

## 1. Principles

1. **One batch table.** `import_batches` is the canonical ingestion batch for
   every dataset. There is no parallel `ingestion_batches` table.
2. **Parse before write.** Preview and confirmation use the same handler and
   parser.
3. **Raw, staging, final.** Raw payloads are archived in object storage;
   normalized rows are staged in `ingestion_staging_rows`; only confirmed rows
   reach canonical financial tables.
4. **Deterministic identity.** Batch idempotency keys and row fingerprints are
   SHA-256 values. Replaying the same payload is a no-op.
5. **Provider specifics stop at the handler.** Parsers and provider adapters
   return canonical records; financial rules live in services.
6. **Decimal only.** No floating-point arithmetic touches money.
7. **No zero-filling.** Missing values remain null or become validation errors.
8. **Demo is explicit.** Sources and batches carry `is_demo`; synthetic data is
   never presented as provider data.
9. **Secrets stay outside the database.** API keys come from environment
   variables or a secrets manager.

## 2. Component map

```text
Browser / CLI / Airflow
        │
        ▼
IngestionPipeline (app/services/ingestion/pipeline.py)
        │  resolves source + idempotency key
        ▼
DatasetHandler registry (app/services/ingestion/registry.py)
        │
        ├── TransactionsHandler  (implemented)
        ├── HoldingsHandler      (planned, Phase 4)
        ├── AssetsHandler        (planned, Phase 5)
        ├── LiabilitiesHandler   (planned, Phase 5)
        ├── MarketPricesHandler  (planned, Phase 6)
        └── EconomicHandler      (planned, Phase 6)
        │
        ▼
Existing services / parsers
  app/services/imports.py
  finpath_core.ingestion.*
  app/services/market_data.*
  app/services/investments.py
        │
        ▼
PostgreSQL canonical tables + object storage
```

## 3. Database additions (migration `0010_ingestion_kernel`)

### 3.1 `data_sources`

Global reference data for every source:

| Column | Meaning |
| --- | --- |
| `code` | Stable identifier, e.g. `bank_csv`, `coingecko`, `finpath_synthetic` |
| `name` | Human-readable name |
| `category` | `bank_statement`, `credit_card`, `brokerage`, `mutual_fund`, `market_data`, `economic`, `manual`, `synthetic` |
| `transport` | `csv`, `excel`, `api`, `json`, `synthetic` |
| `dataset_types` | JSONB list of supported dataset types |
| `provider_name` | Join key to the operational provider layer, if any |
| `is_enabled` | Runtime toggle |
| `is_demo` | Demo-only source |
| `config` | Non-secret defaults |
| `schema_version` | Parser/normalizer contract version |

The application role has `SELECT` only. Admin write endpoints are not part of
Phase 2.

### 3.2 `users.is_demo`

Users gained an explicit `is_demo` boolean (default `false`). Synthetic personas
are marked here as well as on their sources and batches, so demo isolation does
not depend on the `@finpath.demo` email convention alone.

### 3.3 `import_batches` extensions

The existing statement batch table gained:

- `source_id` (nullable FK to `data_sources`)
- `dataset_type` (default `transactions`)
- `source_kind` (`file_upload`, `api`, `historical_file`, `synthetic`, `manual`)
- `idempotency_key`
- `schema_version`
- `is_demo`
- `staging_object_key`
- `finalized_rows`
- `skipped_rows`

`account_id` is now nullable so holdings and market-data batches do not need a
financial account. Statement imports continue to set it. The status check
accepts `staged` and `validated` in addition to the original values, plus
`cancelled`.

A partial unique index enforces one batch per
`(user_id, source_id, dataset_type, idempotency_key)` when the key is present.

### 3.4 `ingestion_staging_rows`

One row per normalized source record:

- `raw_payload` — original row/provider payload
- `normalized_payload` — canonical values
- `fingerprint` — deterministic row identity
- `idempotency_key` — optional row replay key
- `status` — `valid`, `invalid`, `duplicate`, `committed`, `skipped`
- `errors` — JSONB list of validation findings
- `target_table`, `target_id` — canonical destination after finalization

Rows are retained after finalization for audit and replay. RLS isolates them by
`user_id`.

### 3.5 `import_row_errors` extensions

The existing row-error table gained `staging_row_id`, `dataset_type`,
`severity`, and `rule_code`. Statement errors keep their existing resolution
workflow.

### 3.6 `ingestion_mapping_profiles`

Reusable column mappings:

- `user_id` null means a system template visible to everyone.
- User profiles are private under RLS.
- `mapping` is JSONB, `version` supports evolution, `is_default` marks the
  preferred template for a source/dataset.

## 4. Source registry

`app/services/ingestion/sources.py` provides:

- `list_sources(session, enabled_only=True)`
- `get_source_by_code(session, code)`
- `get_source_by_id(session, source_id)`
- `source_code_for_parser(parser_name)`

The migration seeds the statement parsers, holdings sources, market-data
providers, RBI DBIE, and the synthetic source. See
`docs/FINPATH_DATA_SOURCE_CATALOG.md`.

API: `GET /api/v1/data-sources` and `GET /api/v1/data-sources/{code}`.
Both require authentication. No secrets are returned.

## 5. Pipeline

`app/services/ingestion/pipeline.py`:

```python
pipeline = IngestionPipeline(session, storage)
preview = await pipeline.preview(request)
result = await pipeline.process(request)
```

`IngestionPipeline._resolve`:

1. Resolves `source_code` to a `data_sources` row when `source_id` is absent.
2. Copies the source schema version and demo flag.
3. Computes a batch idempotency key from user, source, dataset, and payload
   SHA-256 when the caller did not supply one.

`process` checks for an existing batch with the same key before invoking the
handler. Replaying a finalized import returns the original batch and counts.

`IngestionRequest` carries:

- `user_id`, `dataset_type`, `source_code`/`source_id`
- `source_kind`, `account_id`
- `file_name`, `content`
- `parser_name`, `mapping`
- `idempotency_key`, `is_demo`, `schema_version`
- optional handler metadata

`PreviewResult` reports total/ready/duplicate/error counts, warnings, issues,
rows, and handler metadata. `ProcessResult` reports the batch, finalized rows,
skipped rows, and issues.

## 6. Implemented handler: transactions

`app/services/ingestion/handlers/transactions.py` is a thin adapter over the
existing, tested statement service:

- `preview` calls `preview_import` and maps parser errors to `ValidationIssue`.
- `process` calls `process_import` with source metadata and idempotency key.
- No statement parsing, categorisation, reconciliation, or duplicate logic is
  reimplemented.

Existing `/api/v1/imports` routes still call the statement service directly, so
Phase 2 does not change their contract. Phase 3 will route them through the
pipeline.

## 7. Idempotency

`app/services/ingestion/idempotency.py`:

- `compute_batch_idempotency_key(user_id, source_code, dataset_type, checksum)`
- `compute_row_idempotency_key(*parts)`

Levels:

1. **Batch** — unique partial index on `import_batches`.
2. **Row** — handler-defined fingerprint in staging and canonical tables.
3. **Finalization** — handlers must use unique constraints/upserts; statement
   transactions already use `uq_financial_tx_user_fingerprint`.

`process_import` also checks the batch key before writing, so a replay does not
create a second batch or duplicate ledger rows.

## 8. RLS and ownership

- `ingestion_staging_rows` uses the standard `FORCE ROW LEVEL SECURITY` policy
  on `user_id`.
- `ingestion_mapping_profiles` allows `SELECT` of system templates
  (`user_id IS NULL`) and restricts writes to the current user.
- `data_sources` is global read-only reference data for the application role.
- Existing statement and financial tables keep their policies.

## 9. Object storage

Existing `ObjectStorage` abstraction is reused:

- raw statements: `raw/{user_id}/{batch_id}/{filename}`
- parsed statement rows: `parsed/{user_id}/{batch_id}/rows.parquet`
- future raw provider payloads: `raw/providers/{provider}/{date}/{request_id}.json`
- future staging archives: `staging/{user_id}/{batch_id}/rows.parquet`

Raw data is never overwritten by normalization.

## 10. What is intentionally not implemented yet

- Holdings handler and investment import (Phase 4).
- Assets/liabilities/balances handlers (Phase 5).
- Bulk/historical market-data ingestion and provider quota enforcement
  (Phase 6).
- Demo loader and reset job (Phase 7).
- Validation rule registry and metrics (Phase 8).
- New third-party sandbox integrations (Phase 9).
- Admin write APIs for `data_sources`.

These are tracked in `docs/FINPATH_DATA_INGESTION_AUDIT.md` and must not be
described as connected until implemented and tested.

## 11. Verification status

Phase 2 has been verified end to end against a temporary PostgreSQL 19 cluster
(the Docker daemon was unavailable in the implementation environment):

- `ruff check backend packages` — passed.
- `mypy --config-file backend/pyproject.toml packages/finpath_core/finpath_core backend/app`
  — passed (108 source files).
- Alembic `upgrade head` against PostgreSQL 19 — applied through
  `0010_ingestion_kernel` successfully.
- Alembic offline generation (`upgrade head --sql` and the `0010:0009`
  downgrade) — passed, including the seeded source INSERTs.
- `pytest backend/tests -q` — 200 passed, including the 6 new ingestion-kernel
  tests.
- `npm run build` in `frontend/` — passed.

Re-run the same commands in the normal Docker environment before merging:

```bash
ruff check backend packages
mypy --config-file backend/pyproject.toml packages/finpath_core/finpath_core backend/app
pytest backend/tests -q
cd frontend && npm run build
```
