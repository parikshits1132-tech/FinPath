# FinPath Ingestion Audit

Status: implementation audit of the statement-import layer.
Scope: backend statement ingestion (CSV/Excel), import orchestration, preview,
deduplication, reconciliation, provenance, synthetic data, and the frontend
import experience.

This document records what existed before this work, what was missing, what was
added, and what is deliberately still out of scope. It is written against the
code in `backend/`, `packages/finpath_core/`, and `frontend/` on branch
`finpath-dev`.

## 1. Audit method

- Read every ingestion-related model, schema, service, API route, parser, and
  test rather than relying on documentation.
- Compared behaviour with the financial invariants already enforced elsewhere in
  FinPath (signed ledger, decimal money, transfer exclusion, credit-card rules).
- Ran the existing backend test suite, ruff, mypy, and the frontend production
  build before and after changes.
- Treated the previous ingestion layer as untrusted: verified ownership checks,
  duplicate handling, transactional behaviour, and error preservation.

## 2. Baseline before this change

| Area | Existing capability | Limitation found |
| --- | --- | --- |
| Upload | `POST /imports` accepted `account_id`, `file`, `parser_name` | No column mapping; parser guessed headers only |
| Parsers | Bank CSV, Indian bank CSV, Excel | No credit-card connector; no holdings or market-data parsers |
| Headers | Alias-based detection in `bank_csv.py` | Ambiguous/renamed headers produced row errors with no recovery path |
| Amounts | Debit/credit columns or a single signed amount | No explicit control for providers that invert signs |
| Balances | Transaction-level `balance_after` parsed | No statement opening/closing balance, no reconciliation |
| Duplicates | SHA-256 file hash, deterministic row fingerprints | Repeated files silently skipped; no pre-import warning |
| Row errors | Persisted in `import_row_errors`, correctable/ignorable | Only discoverable after a committed import |
| Provenance | `parser_name`, `file_sha256`, `error_summary` | No mapping, headers, delimiter, warnings, reconciliation, or retry lineage |
| Retry | None | A failed parse required re-uploading the same file |
| Preview | None | Users could not see ready/duplicate/error counts before writing |
| Storage | Raw file + parsed Parquet in S3-compatible object store | Correct, retained |
| Synthetic data | 100 users, 12 months, CSV + JSON + Parquet, deterministic seed | No formats switch, defect injection, holdings, or market prices |
| Frontend | Import page with raw CSV preview, parser select, upload, history | No server preview, mapping editor, confirm step, reconciliation, or retry |

The baseline already respected the core financial rules: money is `Decimal`,
balances are derived from signed transactions, credit cards live only in
`financial_accounts`, transfers are excluded from income/expense analytics, and
fingerprints include an occurrence index so genuine same-day duplicates survive.

## 3. Gaps, prioritised

### P0 — correctness and trust

1. **No pre-import preview.** A structurally valid but wrong mapping wrote rows
   before the user could inspect them.
2. **No recovery from header drift.** A renamed column forced manual correction
   of every row after import.
3. **No statement reconciliation.** A truncated or filtered export produced a
   plausible but incomplete ledger with no visible mismatch.
4. **No credit-card statement support.** Card CSVs use the opposite amount sign
   convention and could be imported as inverted cash flow.
5. **Invalid rows could be silently lost** if a parse failure occurred outside
   the per-row error path (e.g. unsupported statement).

### P1 — operability

6. **No retry.** Reprocessing an archived file required a fresh upload.
7. **Weak provenance.** Auditors could not see which headers, mapping, or
   warnings produced an import.
8. **No parser discovery.** The UI hard-coded parser names.
9. **Synthetic data could not exercise failures.** No duplicates, missing
   values, or invalid dates were injectable on demand.
10. **No investment/market-data ingestion contract.** Holdings and NAV/price
    files had no parser, so any future investment work would invent one ad hoc.

### P2 — deliberately deferred

- Persisting broker/mutual-fund holdings and market prices (investments domain is
  still explicitly unavailable; parsers exist without API/persistence).
- Live provider connectors, Account Aggregator, or any credential collection.
- Real-time or commercially licensed market data.
- Column mapping for Excel workbooks.
- Background/async import workers (current import remains synchronous).

## 4. Changes delivered

| Gap | Change | Evidence |
| --- | --- | --- |
| Header drift | `ColumnMapping` contract with validated overrides, `date_format`, `invert_direction`, and header resolution | `packages/finpath_core/finpath_core/ingestion/schema.py`, `bank_csv.py` |
| Preview | `POST /imports/preview` parses in memory, reports ready/duplicate/error rows, detected columns, warnings, reconciliation | `backend/app/api/v1/imports.py`, `backend/app/services/imports.py` |
| Reconciliation | Statement opening/closing balance parsing plus `reconcile_statement` with signed tolerance and credit-card sign handling | `schema.py`, `bank_csv.py`, `imports.py` |
| Credit cards | `parse_credit_card_csv` delegates to the shared engine with positive-is-debit convention | `ingestion/credit_card.py` |
| Provenance | `source_metadata` JSONB plus headers, delimiter, mapping, warnings, reconciliation, retry lineage | `models.py`, migration `0006_import_provenance`, `imports.py` |
| Retry | `POST /imports/{batch_id}/retry` reprocesses the archived raw object into a new batch | `imports.py` |
| Parser discovery | `GET /imports/parsers` returns name, statement type, and mapping support | `imports.py` |
| Investments contract | Broker and mutual-fund holdings parsers; AMFI NAV and generic price parsers with mandatory provenance | `holdings.py`, `market_data.py` |
| Synthetic coverage | Format selection, duplicate/missing/invalid injection, fictional holdings and prices, CLI flags | `synthetic.py` |
| Frontend UX | Server preview, mapping editor, balance reconciliation, duplicate warning, confirm dialog, retry action | `frontend/src/pages/ImportPage.tsx`, `types.ts` |

## 5. Financial-rule conformance

- **Decimal money:** all parser and service arithmetic uses `Decimal`; money
  serialises as fixed 4-decimal strings, never floats.
- **Derived balances:** reconciliation uses
  `opening_balance + Σcredit − Σdebit` and never mutates stored balances.
- **Credit cards:** card rows remain signed ledger rows; reconciliation compares
  the positive amount due using `balance_sign = -1`. No card is duplicated into
  another table.
- **Transfers:** unchanged; ingestion does not reclassify transfers, and the
  existing analytics exclusions still apply.
- **Fingerprints:** unchanged algorithm, now documented with a per-file
  occurrence scope. Duplicate detection remains deterministic and idempotent.
- **Raw descriptions:** preserved in `description_raw`; only
  `description_clean` is normalised for category matching.
- **Ownership:** every preview, upload, retry, list, and error query is scoped to
  the authenticated user; foreign accounts return 404.

## 6. Known limitations (honest list)

1. Import is synchronous. Large files hold a request open; there is no queue.
2. Excel uses its own converter and does not accept `ColumnMapping`; the registry
   reports `mapping_supported=false` for it.
3. Preview reads at most 100 rows (configurable 1–500) for display, but counts
   cover the whole parsed file.
4. Duplicate-file detection is advisory: it warns and links the prior batch but
   still imports genuinely new rows from the same file.
5. Holdings and market-data parsers are library-only; there is no persistence,
   API, or UI for investments yet.
6. Market-data parsers do not fetch anything and make no licensing claims beyond
   the recorded note; callers must supply lawfully obtained payloads.
7. `source_metadata` stores a bounded summary, not every rejected row; full row
   errors remain in `import_row_errors`.
8. No automated browser test exercises the import UI; the production build and
   TypeScript check are the current frontend gate.

## 7. Verification performed

```text
ruff check backend packages                          -> clean
mypy packages/finpath_core/finpath_core backend/app  -> clean
pytest backend/tests -q                              -> 125 passed
docker compose exec frontend npm run build           -> build succeeded
```

The full test report, including the new suites and scenario coverage, is in
`docs/FINPATH_INGESTION_TEST_REPORT.md`.
