# FinPath Ingestion Architecture

Status: implemented architecture for statement ingestion, preview, provenance,
synthetic data, and the frontend import flow.

## 1. Principles

1. **Parse before write.** Every statement can be previewed with the exact same
   parser and mapping that a confirmed import will use.
2. **Never discard a row silently.** A row either becomes a transaction, a
   duplicate, or a persisted `import_row_errors` record with its raw values.
3. **Deterministic identity.** Row identity is a SHA-256 fingerprint over
   canonical fields plus an occurrence index; re-importing the same file is
   idempotent.
4. **Provider specifics stop at the parser.** Connectors return canonical
   transactions; ledger rules, categorisation, deduplication, and storage live
   in the service layer.
5. **Decimal only.** No floating-point arithmetic touches money.
6. **Provenance is part of the record.** Parser, mapping, headers, warnings, and
   reconciliation are stored with each batch.

## 2. Component map

```text
Browser (ImportPage)
  │  multipart: account_id, file, parser_name, mapping(JSON)
  ▼
FastAPI /api/v1/imports
  │  preview | upload | retry | parsers | history | row errors
  ▼
app.services.imports
  ├─ parser registry ─────────────► finpath_core.ingestion
  │                                   bank_csv / credit_card / excel
  │                                   schema (mapping, reconciliation)
  │                                   holdings / market_data (library only)
  ├─ fingerprint + occurrence ────► finpath_core.fingerprint
  ├─ categorisation ──────────────► app.services.categorisation
  ├─ reconciliation ──────────────► opening + Σcredit − Σdebit
  └─ persistence
       ├─ PostgreSQL: import_batches, import_row_errors, financial_transactions
       └─ Object storage: raw file + parsed Parquet
```

## 3. Parser registry

`app/services/imports.py` owns a single registry:

| Name | Callable | Statement type | Mapping |
| --- | --- | --- | --- |
| `bank_csv` | `parse_bank_csv` | `bank_statement` | yes |
| `indian_bank_csv` | `parse_bank_csv` | `bank_statement` | yes |
| `credit_card_csv` | `parse_credit_card_csv` | `credit_card_statement` | yes |
| `excel` | `parse_statement_excel` | `excel_statement` | no |

Adding a format means adding one callable that returns a `ParseResult`, one
registry entry, and (when the format needs different mapping/currency handling)
a branch in `_parse`. The callable contract is `bytes -> ParseResult`; mapping
and currency are passed only where the parser supports them. Bank and
credit-card CSVs share the same engine; Excel uses its own converter.

### Canonical parser result

```python
ParseResult(
    total_rows: int,
    transactions: list[ParsedTransaction],
    errors: list[RowError],
    detected_columns: dict[str, str | None],
    delimiter: str,
    header_line_number: int,
    warnings: list[str],
    headers: list[str],
    currency: str,
    statement_opening_balance: Decimal | None,
    statement_closing_balance: Decimal | None,
)
```

`ParsedTransaction` carries `row_number`, date, direction, amount, raw and clean
descriptions, optional reference and `balance_after`, and currency.

## 4. Column mapping

`ColumnMapping` maps canonical fields to source headers:

```
date, description, debit, credit, amount, type, reference, balance
date_format, invert_direction
```

Rules enforced by `ColumnMapping.from_dict` / `validate`:

- Unknown keys are rejected.
- Header values must be strings; blanks become `None`.
- `amount` cannot coexist with `debit` or `credit`.
- `invert_direction` must be a boolean.
- `date_format` is validated against `date(2000, 1, 2).strftime(...)`.
- Mapped headers are resolved case/space/punctuation-insensitively against the
  file header; a missing header fails the whole preview/import with 400.

Unmapped fields still fall back to the alias table, so a user typically corrects
only the column the parser guessed wrong. An explicit mapping adds a warning to
the parsed result, which is stored in provenance.

## 5. Flow: preview

1. Authenticate and load the account scoped to the user (`404` if foreign,
   `409` if inactive).
2. Read at most `max_import_file_bytes + 1`; reject empty and oversize files.
3. Validate the JSON mapping (`400` on malformed input).
4. Parser runs entirely in memory.
5. If no data rows parse, raise `UnsupportedStatementError` (`422`).
6. Build fingerprints with a per-file occurrence counter.
7. Query existing fingerprints in chunks of 5,000 and mark rows
   `ready` or `duplicate`.
8. Detect a prior completed/partial batch with the same SHA-256 and add a warning
   plus `existing_batch_id`.
9. Reconcile statement balances when a closing balance exists.
10. Return the first `row_limit` rows/errors (default 100, max 500). Nothing is
    written.

Preview is a dry run: it does not create a batch, archive a file, or mutate the
ledger.

## 6. Flow: confirmed import

1. Validate parser, mapping, ownership, activity, size.
2. Create `import_batches` row with status `processing` and archive the raw file
   to `raw/{user}/{batch}/<safe_name>`.
3. Parse. A statement-level parse failure marks the batch `failed`, stores
   `error_summary.parse_error` and `source_metadata`, and returns `201` with the
   archived-but-unparsed batch.
4. Build fingerprints, load existing fingerprints, and load category rules.
5. Insert only non-duplicate rows as `financial_transactions`; duplicates are
   counted and skipped.
6. Persist every parser row error in `import_row_errors` with the raw row.
7. Write the canonical rows to
   `parsed/{user}/{batch}/rows.parquet`.
8. Compute duplicate-file warning and reconciliation.
9. Store provenance in `source_metadata`.
10. Set final status:
    - `completed` — no row errors.
    - `partial_failed` — row errors and at least one inserted/duplicate row.
    - `failed` — row errors or parse failure with nothing usable.

The unit of work is the request transaction. Valid rows are inserted together;
a failure rolls the batch back rather than leaving a half-written ledger.

## 7. Flow: retry

`POST /imports/{batch_id}/retry`:

1. Load the original batch for the user (`404` if absent).
2. Read `raw_object_key` from object storage (`409` if missing).
3. Restore the persisted `source_metadata.column_mapping`.
4. Call the normal `process_import` path with `retry_of_batch_id` set.

Retry creates a new batch; the original is never mutated. Because fingerprints
are deterministic, previously inserted rows are reported as duplicates.

## 8. Deduplication

Identity inputs:

```
user_id, account_id, transaction_date, amount, direction,
description_clean, reference_number, occurrence_index, currency
```

- `description_clean` is the normalised text; the raw description is retained
  separately.
- `occurrence_index` counts identical tuples within one file/import scope, so two
  real same-day coffees both import while a re-import of the same file does not.
- The database enforces `uq_financial_tx_user_fingerprint`.
- Manual entry and error correction use `next_free_fingerprint` to allocate the
  lowest unused occurrence index.

## 9. Balance reconciliation

Statement parsing extracts an opening and closing balance when the file has a
balance column:

- Closing balance is the last non-empty balance value.
- Opening balance is derived from the first row:
  `first_balance − signed_first_amount`, unless a mapping inverts directions.
- A credit-card statement ignores the derived opening balance because issuers
  often publish only the amount due.

Comparison:

```
ledger_closing = account.opening_balance + existing_movement + new_row_movement
adjusted_statement_closing = statement_closing × balance_sign
difference = ledger_closing − adjusted_statement_closing
consistent = |difference| <= 0.01
```

`balance_sign` is `1` for deposit/loan/wallet accounts and `-1` for credit
cards. Reconciliation is advisory: a mismatch is surfaced in preview and stored
in provenance, but it does not block an otherwise valid import.

## 10. Object storage layout

```
raw/{user_id}/{batch_id}/{safe_filename}
parsed/{user_id}/{batch_id}/rows.parquet
```

- Filenames are reduced to a safe key segment; the original display name is kept
  in the database.
- Content types are derived from the extension (`.xlsx`, `.xls`, else `text/csv`).
- Storage is abstracted by `ObjectStorage`; tests use the in-memory backend.

## 11. Investments and market data (library only)

These connectors are implemented and tested but not wired to persistence:

- `parse_broker_csv` / `parse_mutual_fund_csv` / `parse_holdings_csv` produce
  `HoldingRecord` values: symbol, ISIN, name, quantity, average cost, market
  value, as-of date, currency, folio, scheme code.
- `AmfiNavProvider` parses AMFI `NAVAll.txt` payloads.
- `parse_price_csv` parses generic symbol/date/close snapshots.

Every market-data result requires a `MarketDataMetadata` record with provider,
dataset, currency, source timestamp, retrieval time, source URL, licence note,
record count, and `is_realtime=False`. The module performs no network access and
makes no claim of real-time or commercial rights. Holdings deliberately do not
write balances; the investment domain remains unavailable in the product.

## 12. Synthetic data generator

`finpath_core.synthetic` produces a deterministic, financially consistent
dataset:

- Configurable users (default 100), months (default 12), seed, end month.
- Accounts include savings, credit card, wallet, and loan-style products.
- Transactions are generated with categories, references, transfers, card
  payments, and wallet activity.
- Assets and liabilities are revalued monthly.
- Optional holdings and monthly market prices use fictional instruments and
  explicit synthetic provenance.
- Optional defect injection:
  - `duplicate_rate` appends exact duplicates (dedup exercise).
  - `missing_value_rate` injects missing amount/description rows.
  - `invalid_row_rate` injects impossible dates.
- Output formats: `csv`, `json`, `parquet` (selectable).
- A `manifest.json` records counts, seed, date range, formats, and injection
  counts.

Synthetic market data is never presented as real; every price row carries
`provider="finpath-synthetic"`, `is_synthetic=true`, and a licence note stating
it is not real market data.

## 13. Failure modes and responses

| Condition | Behaviour |
| --- | --- |
| Foreign account | `404 Account not found` |
| Inactive account | `409`, import blocked |
| Unknown parser | `400` |
| Malformed mapping JSON / unknown field / conflicting amounts | `400` |
| Mapped header absent from file | `400` |
| Undecodable or headerless statement | `422` |
| Empty / oversize file | `400` / `413` |
| Row-level parse failure | row error persisted, batch `partial_failed`/`failed` |
| Missing raw object on retry | `409` |
| Already-resolved row error | `409` |

## 14. Frontend flow

`ImportPage.tsx` implements a three-step experience:

1. Choose account, statement type, and file; run server preview.
2. Review counts, reconciliation, warnings, parsed rows, and errors; adjust the
   column mapping and re-run preview until clean; confirm through a dialog.
3. Review the resulting batch, row errors, and history; retry failed batches.

The mapping editor is rendered only for parsers that report mapping support.
Editing the mapping marks the preview stale and disables confirmation until the
preview is re-run, preventing a confirm against a different mapping than the one
reviewed. Loading, empty, error, and success states use the existing FinPath
design system (`ui.css`, `Card`, `Badge`, `EmptyState`, `ErrorState`,
`LoadingState`, `ConfirmationDialog`, Sonner toasts).
