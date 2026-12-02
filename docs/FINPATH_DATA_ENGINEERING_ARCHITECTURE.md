# FinPath Data Engineering Architecture

Status: describes the implemented batch pipeline and the opt-in path for streaming
and analytical storage on branch `finpath-dev`.

## 1. Principles

1. **The OLTP ledger is the source of truth.** Analytical marts are derived and
   rebuildable. If a mart disagrees with the ledger, the mart is wrong.
2. **Batch before streaming.** Nightly dbt models plus Airflow satisfy current
   volume. Kafka/Debezium/ClickHouse are opt-in, not defaults.
3. **Idempotent, replayable jobs.** Every batch job is safe to re-run for the same
   period and produces the same result.
4. **Raw data is preserved.** Statement uploads are archived byte-for-byte before
   parsing, so a parser fix can replay history.
5. **Data quality is a gate, not a report.** Great Expectations checks run before
   marts are published.

## 2. Ingestion pipeline

```
Upload (CSV / .xlsx)
  │
  ├─ size + emptiness validation (settings.max_import_file_bytes)
  ├─ sanitize filename, compute sha256
  ├─ archive raw bytes → object store (RustFS, S3-compatible)
  │     key: raw/{user_id}/{batch_id}/{safe_name}
  ├─ parse via PARSER_REGISTRY
  │     bank_csv | indian_bank_csv | credit_card_csv → parse_bank_csv
  │     excel → parse_statement_excel → canonical CSV → parse_bank_csv
  ├─ per-row normalisation: date, direction, amount, description clean
  ├─ deduplicate: fingerprint + occurrence index, UNIQUE(user_id, fingerprint)
  ├─ categorise: user rules → system fallback → uncategorised
  ├─ write ImportBatch counters and ImportRowError rows
  └─ write parsed rows to Parquet → object store
```

Design notes:

- **Excel handling.** `.xlsx` is converted to canonical CSV text in memory and
  passed through the exact same parser, so column aliases, date formats, and error
  codes stay identical. Legacy binary `.xls` is rejected with a clear message.
- **Fingerprints.** Deterministic hash of user, account, date, direction, amount,
  and cleaned description. Duplicate identical rows within one statement are
  disambiguated by an occurrence index rather than discarded.
- **Content type.** The archived object's content type is chosen from the filename
  extension (`.xlsx`, `.xls`, otherwise `text/csv`).

## 3. Warehouse / batch layer

### Orchestration — Airflow
`airflow/dags/finpath_monthly.py` runs a monthly DAG that:
1. triggers the net-worth snapshot build in the backend image;
2. runs dbt models;
3. runs Great Expectations checks.

The backend container is reused as the execution image so the snapshot logic has
a single implementation.

### Transformation — dbt
- **Staging** (`dbt/models/staging`): typed, renamed views over OLTP tables —
  accounts, transactions, categories, assets, liabilities, snapshots.
- **Marts** (`dbt/models/marts`):
  - `dim_date`
  - `fact_cash_flow` — monthly income/expense/net from non-transfer rows
  - `fact_net_worth` — monthly composition and net worth

Staging/mart models are declarative SQL; financial rules mirror the application
(cards only from accounts, transfers excluded from cash flow).

### Data quality — Great Expectations
`great_expectations/run_checks.py` validates published marts: non-null keys,
unique grain, non-negative amounts where expected, and balanced net-worth
composition. A failed suite blocks downstream trust in the mart.

## 4. Current deployment

- PostgreSQL 16 is the OLTP and analytical source for dbt.
- RustFS provides local S3-compatible object storage.
- Airflow, dbt, and Great Expectations run as optional Compose profiles/services.
- Prometheus metrics are exported by the backend (`/metrics`).

There is no Kafka, Debezium, ClickHouse, or Kubernetes dependency in the default
path. Local development and the core product run without them.

## 5. Opt-in scale-out path

Introduce each layer only when a measured limit justifies it.

### Kafka + Debezium (CDC demo, R9)
Use case: demonstrate near-real-time propagation of ledger changes into a
read model without changing the OLTP write path.
- Debezium reads the PostgreSQL WAL for `financial_transactions`.
- Kafka carries change events keyed by `user_id`.
- A consumer updates an analytical read model.
- Keep OLTP authoritative; CDC is additive and replayable.
- Must preserve RLS semantics: consumers filter by `user_id` and never join across
  users.

### ClickHouse (analytics at volume)
Use case: sub-second aggregation over tens of millions of rows.
- Load from Parquet/object storage or CDC.
- Partition by month; order by `(user_id, transaction_date)`.
- Rebuild from OLTP, never write back.

### Kubernetes (R10)
Use case: production scheduling, autoscaling, and isolation of batch workloads.
- Stateless API deployment with HPA.
- Managed Postgres and object storage.
- Airflow on Kubernetes executor.
- Secrets via the platform secret manager, not environment files.

## 6. Lineage and replay

- `import_batches.raw_object_key` and `parsed_parquet_key` provide per-upload
  lineage.
- Deterministic fingerprints let a parser fix reprocess archived raw files without
  creating duplicates.
- dbt models are rebuilt from OLTP, so a mart defect is fixed by a re-run, not a
  data migration.

## 7. Security

- Object keys are scoped by `user_id`.
- Analytical extracts must never merge users.
- No raw statement content is sent to third parties.
- Credentials for any future warehouse or streaming system are injected at
  runtime and never committed.
