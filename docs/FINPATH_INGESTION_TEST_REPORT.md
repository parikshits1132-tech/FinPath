# FinPath Ingestion Test Report

Date: 2026-12-02
Branch: `finpath-dev`
Environment: Docker Compose (FastAPI backend image, PostgreSQL, memory object
storage for tests), Node 20 frontend image.

## 1. Result summary

| Gate | Command | Result |
| --- | --- | --- |
| Backend lint | `ruff check backend packages` | Passed |
| Backend types | `mypy --config-file backend/pyproject.toml packages/finpath_core/finpath_core backend/app` | Passed (70 files) |
| Backend tests | `pytest backend/tests -q` | **125 passed** |
| Frontend types + build | `npm run build` (`tsc --noEmit && vite build`) | Passed |
| Migration | Applied to head by the test fixtures against PostgreSQL | Passed |

No test was skipped, xfailed, or reported as an expected failure for the new
ingestion work. No failure was suppressed with a network mock that replaces the
parser under test; parser tests exercise real byte payloads.

## 2. Test environment

```bash
docker compose exec -T -w /app backend \
  ruff check backend packages

docker compose exec -T -w /app backend \
  mypy --config-file backend/pyproject.toml \
  packages/finpath_core/finpath_core backend/app

docker compose exec -T -w /app \
  -e ENV=test -e STORAGE_BACKEND=memory \
  backend pytest backend/tests -q

docker compose exec -T frontend npm run build
```

The test session applies Alembic migrations (including
`0006_import_provenance`) to the live PostgreSQL instance, then removes
`%@example.com` users after each test. Object storage is the in-memory backend,
so raw-file and Parquet writes are exercised without external services.

## 3. New suites

### 3.1 `backend/tests/test_ingestion_core.py` — 11 tests

Parser-level contracts:

1. Explicit mapping overrides ambiguous headers and records detected columns.
2. Missing mapped headers, unknown fields, and amount/debit conflicts are
   rejected before import.
3. Custom date formats and direction inversion behave as declared.
4. Credit-card purchases map to debit and payments/refunds to credit.
5. A running balance produces opening/closing balances and a consistent
   reconciliation.
6. Credit-card reconciliation compares the positive amount due with the negative
   ledger (`balance_sign = -1`).
7. Broker holdings parse valid positions and report
   `INVALID_QUANTITY` / `NEGATIVE_QUANTITY` per row.
8. Mutual-fund holdings surface scheme code, folio, units, NAV, and as-of date.
9. AMFI NAV parsing attaches provider, currency, source URL, timestamp,
   non-realtime flag, and licence note; invalid NAV rows become issues.
10. Non-AMFI payloads raise `MarketDataError` instead of yielding garbage.
11. Generic price CSV records explicit non-realtime provenance and retrieval
    time.

### 3.2 `backend/tests/test_import_preview_api.py` — 7 tests

API and service integration against PostgreSQL:

1. Preview reports rows, detected columns, and reconciliation without writing
   transactions or batches.
2. A mapping used for preview is reused by confirmed upload and stored in
   `source_metadata`.
3. Re-previewing a previously imported file marks every row duplicate, links the
   prior batch, and warns the user.
4. Retry reprocesses the archived file into a new batch, reports duplicates
   instead of re-inserting, and links `retry_of_batch_id`.
5. Credit-card preview reconciles with the opposite balance sign and imports
   purchases/payments correctly.
6. Invalid mapping JSON, unknown parsers, malformed files, and foreign accounts
   return the expected 400/422/404 responses.
7. The parser catalogue exposes credit-card support and Excel's lack of mapping.

### 3.3 `backend/tests/test_synthetic_extensions.py` — 4 tests

Synthetic data:

1. Format selection (`csv`, `json`, `parquet`) writes only the requested files
   and rejects unknown formats.
2. Duplicate/missing/invalid injection is deterministic, is counted in the
   manifest, and produces parseable statement CSVs whose parsed counts match the
   dataset.
3. Investment fixtures are fictional, explicitly synthetic and provenanced, and
   produce holdings/prices in JSON, CSV, and Parquet.
4. Out-of-range injection rates fail fast.

## 4. Scenario coverage

| Scenario | Covered by |
| --- | --- |
| Header drift resolved without editing the file | core mapping, preview mapping |
| Missing mapped header returns 400 for preview and upload | core mapping, preview bad input |
| Conflicting mapping instructions | core mapping, preview bad input |
| Direction inversion / custom dates | core mapping |
| Credit-card sign convention | core credit card, preview credit card |
| Statement balance match and mismatch | core balance, preview reconciliation |
| Duplicate row detection within and across files | preview duplicates, retry |
| Duplicate-file warning without hard block | preview duplicates |
| Row errors preserved before/after import | preview reports, retry |
| Ownership enforcement | preview foreign account |
| Inactive account handling | existing import tests + service guard |
| Oversize/empty upload | existing import API tests |
| Retry lineage and idempotency | preview retry |
| Parser discovery | preview parser catalogue |
| Synthetic duplicates/defects | synthetic extensions |
| Fictional market data provenance | core AMFI/price, synthetic investments |
| Unsafe/invalid dataset options | synthetic invalid rates |

## 5. Regression coverage retained

The pre-existing 103 tests still pass unchanged, including:

- account and transaction CRUD and balance derivation;
- transfer exclusion from cash flow and budgets;
- manual transaction entry and fingerprint allocation;
- Excel ingestion and row-error correction;
- goals, analytics, insights, and net-worth endpoints;
- auth, ownership, and validation regressions.

## 6. Frontend verification

`npm run build` runs `tsc --noEmit` followed by a Vite production build. The new
import page compiles with:

- parser catalogue selection (including credit-card CSV);
- server preview with counts, warnings, reconciliation, and row/error tables;
- a mapping editor limited to mapping-capable parsers;
- stale-preview protection (confirmation disabled until a changed mapping is
  re-previewed);
- confirm dialog, retry action, and success/error toasts;
- TanStack Query invalidation of imports, transactions, accounts, cash flow, and
  analytics after a write.

The build also uncovered and fixed a pre-existing unbalanced brace in
`frontend/src/styles/ui.css` (a large block of shell/header rules had been nested
inside `.ui-collapse-btn`). With the rule closed, Tailwind and Vite build
cleanly.

## 7. Known gaps not covered by automated tests

1. No browser/end-to-end test drives the import UI (Playwright or similar);
   TypeScript and the production build are the current frontend gate.
2. No performance test for very large statements. Preview displays at most 500
   rows but parses the whole file; import is synchronous.
3. Excel mapping is unsupported by design and therefore untested.
4. Holdings and market-data parsers have no persistence/API integration, so no
   integration test covers them.
5. Reconciliation is advisory; there is no test asserting that a mismatch blocks
   import because it intentionally does not.
6. Live object-store backends (S3/MinIO) are not exercised in tests; the
   in-memory backend implements the same interface.

## 8. Reproducibility notes

- Seeds are fixed in all synthetic tests; the same seed produces identical
  transactions, defects, holdings, and prices.
- API tests create unique `@example.com` users per test and clean up afterwards,
  so repeated runs are safe.
- The migration is additive and idempotent at the schema level via Alembic's
  version table; re-running the suite against an already-migrated database does
  not re-apply `0006`.
- If the frontend image reports a missing dependency after `package.json`
  changes, run `npm ci` inside the frontend service before building; a named
  `node_modules` volume otherwise masks the image contents.
