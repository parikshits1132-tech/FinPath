# FinPath Ingestion API

Base path: `/api/v1`. All endpoints require an authenticated user
(`Authorization: Bearer <access_token>`). All reads and writes are scoped to the
authenticated user; foreign resources return `404`.

Money is serialised as a fixed 4-decimal **string** (for example `"1200.0000"`),
never a JSON float. Timestamps are ISO-8601 with timezone. Dates are `YYYY-MM-DD`.

## 1. Endpoint summary

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/imports/parsers` | List parsers and mapping support |
| `POST` | `/imports/preview` | Parse and validate without writing |
| `POST` | `/imports` | Confirm an import |
| `GET` | `/imports` | List import batches |
| `GET` | `/imports/{batch_id}` | Fetch one batch |
| `POST` | `/imports/{batch_id}/retry` | Reprocess the archived file |
| `GET` | `/imports/{batch_id}/errors` | List row errors |
| `POST` | `/imports/{batch_id}/errors/{error_id}/resolve` | Correct or ignore a row |
| `POST` | `/imports/holdings/preview` | Classify holdings rows without writing |
| `POST` | `/imports/holdings` | Merge a holdings file into positions |

## 2. Multipart fields (preview and upload)

| Field | Type | Required | Notes |
| --- | --- | --- | --- |
| `account_id` | UUID | yes | Must belong to the caller and be active |
| `file` | binary | yes | Non-empty, within `MAX_IMPORT_FILE_BYTES` |
| `parser_name` | string | no | Defaults to `bank_csv` |
| `mapping` | JSON string | no | Canonical field → source header, plus options |
| `mapping_profile_id` | UUID | no | Saved profile supplying the base mapping |

Preview also accepts `row_limit` as a query parameter (`1–500`, default `100`).

Unknown multipart fields are ignored by FastAPI. The mapping value must be a JSON
object serialised into a single form string.

When `mapping_profile_id` is sent, the saved profile's mapping is merged with
`mapping`, and the explicit `mapping` values win per field. A profile that is
missing returns `404`; a system template cannot be modified but can be read and
applied. See `GET /mapping-profiles` in
`docs/FINPATH_DATA_INGESTION_ARCHITECTURE.md`.

## 3. `GET /imports/parsers`

Response `200`:

```json
[
  {
    "name": "bank_csv",
    "statement_type": "bank_statement",
    "supports_mapping": true
  },
  {
    "name": "credit_card_csv",
    "statement_type": "credit_card_statement",
    "supports_mapping": true
  },
  {
    "name": "excel",
    "statement_type": "excel_statement",
    "supports_mapping": false
  }
]
```

## 4. `POST /imports/preview`

Parses in memory and reports what a confirmed import would do. Writes nothing:
no batch, no ledger rows, no object-store objects.

### Request

```bash
curl -X POST "$API/imports/preview?row_limit=100" \
  -H "Authorization: Bearer $TOKEN" \
  -F "account_id=$ACCOUNT_ID" \
  -F "parser_name=bank_csv" \
  -F 'mapping={"date":"When","description":"What","debit":"Out","credit":"In"}' \
  -F "file=@statement.csv"
```

### Response `200`

```json
{
  "file_name": "statement.csv",
  "file_sha256": "9f2c...",
  "file_size_bytes": 184,
  "parser_name": "bank_csv",
  "statement_type": "bank_statement",
  "account_id": "3d1f...",
  "currency": "INR",
  "total_rows": 2,
  "ready_rows": 2,
  "duplicate_rows": 0,
  "error_rows": 0,
  "rows": [
    {
      "row_number": 2,
      "transaction_date": "2026-04-01",
      "direction": "credit",
      "amount": "5000.0000",
      "currency": "INR",
      "description_raw": "SALARY CREDIT",
      "description_clean": "salary credit",
      "reference_number": null,
      "fingerprint": "1a2b...",
      "status": "ready"
    }
  ],
  "errors": [],
  "detected_columns": {
    "date": "Date",
    "description": "Description",
    "debit": "Debit",
    "credit": "Credit",
    "amount": null,
    "type": null,
    "reference": null,
    "balance": "Balance"
  },
  "mapping": {},
  "headers": ["Date", "Description", "Debit", "Credit", "Balance"],
  "delimiter": ",",
  "header_line_number": 1,
  "warnings": [],
  "reconciliation": {
    "ledger_opening_balance": "10000.0000",
    "ledger_closing_balance": "14000.0000",
    "statement_opening_balance": "10000.0000",
    "statement_closing_balance": "14000.0000",
    "statement_net_movement": "4000.0000",
    "difference": "0.0000",
    "is_consistent": true,
    "balance_sign": 1,
    "note": null
  },
  "existing_batch_id": null,
  "preview_row_limit": 100
}
```

Notes:

- `rows` contains at most `preview_row_limit` parsed rows, while counts cover the
  whole file. `errors` is capped the same way.
- `mapping` echoes the effective mapping, including `date_format` and
  `invert_direction` when supplied.
- `reconciliation` is `null` when the statement exposes no closing balance.
- `existing_batch_id` is set when a completed/partial batch with the same SHA-256
  already exists. The warning is advisory, not a hard block.

### Errors

| Status | Cause |
| --- | --- |
| `400` | Malformed mapping JSON, unknown mapping field, conflicting amount mapping, mapped header not found |
| `400` | Unknown parser |
| `404` | Account not found or not owned by the caller |
| `409` | Account inactive |
| `413` | File exceeds the configured byte limit |
| `422` | Statement cannot be decoded or has no data rows |

## 5. `POST /imports`

Confirms an import using the same fields as preview. There is intentionally no
separate "commit token": the file and mapping are validated again server-side.

Response `201` with an `ImportBatch`:

```json
{
  "id": "b1c2...",
  "account_id": "3d1f...",
  "parser_name": "bank_csv",
  "file_name": "statement.csv",
  "file_sha256": "9f2c...",
  "raw_object_key": "raw/.../statement.csv",
  "parsed_parquet_key": "parsed/.../rows.parquet",
  "file_size_bytes": 184,
  "status": "completed",
  "total_rows": 2,
  "inserted_rows": 2,
  "duplicate_rows": 0,
  "error_rows": 0,
  "error_summary": null,
  "source_metadata": {
    "parser_name": "bank_csv",
    "statement_type": "bank_statement",
    "column_mapping": {},
    "mapping_supported": true,
    "retry_of_batch_id": null,
    "currency": "INR",
    "detected_columns": {"date": "Date", "...": "..."},
    "headers": ["Date", "Description", "Debit", "Credit", "Balance"],
    "delimiter": ",",
    "header_line_number": 1,
    "warnings": [],
    "reconciliation": {"...": "..."},
    "duplicate_of_batch_id": null,
    "occurrence_scope": "file"
  },
  "created_at": "2026-12-02T09:30:00Z",
  "completed_at": "2026-12-02T09:30:01Z"
}
```

A structurally valid file whose rows all fail parsing still returns `201`; the
batch status is `failed` and `error_summary.parse_error` explains why. A
statement-level parse failure never returns 5xx. By contrast, an invalid
`mapping` (for example a header that is not present in the file) returns `400`
and no batch is persisted, because the mapping is user input rather than a
property of the statement.

Status semantics:

- `completed` — all rows handled, no row errors.
- `partial_failed` — some rows inserted/duplicated and some row errors.
- `failed` — no usable rows.
- `pending` / `processing` — reserved for a future async worker.

## 6. `GET /imports`

Query parameters:

| Name | Type | Default | Notes |
| --- | --- | --- | --- |
| `account_id` | UUID | none | Filter to one account |
| `limit` | int | `50` | `1–200`, newest first |

Response `200`: array of `ImportBatch`.

## 7. `GET /imports/{batch_id}`

Response `200`: one `ImportBatch`; `404` if not owned.

## 8. `POST /imports/{batch_id}/retry`

Reprocesses the archived raw file into a **new** batch. The original batch is
unchanged. The stored `source_metadata.column_mapping` is reapplied.

Response `201`: the new `ImportBatch`, whose
`source_metadata.retry_of_batch_id` points at the original.

Errors:

| Status | Cause |
| --- | --- |
| `404` | Batch not found or not owned |
| `409` | Archived raw object is no longer available |

Because fingerprints are deterministic, rows already imported are reported as
`duplicate_rows` rather than inserted again.

## 9. `GET /imports/{batch_id}/errors`

Response `200`:

```json
[
  {
    "id": "e1...",
    "import_batch_id": "b1c2...",
    "row_number": 4,
    "error_code": "INVALID_DATE",
    "error_message": "Could not parse date '31/02/2026'",
    "raw_row": {"Date": "31/02/2026", "Description": "BAD ROW"},
    "resolution_status": "open",
    "corrected_payload": null,
    "resolved_at": null
  }
]
```

`404` if the batch is not owned. Errors are ordered by original row number.

## 10. `POST /imports/{batch_id}/errors/{error_id}/resolve`

Correct or ignore one row error. A corrected payload is inserted as a ledger
transaction using the next free fingerprint occurrence.

### Correct

```json
{
  "resolution": "corrected",
  "corrected_payload": {
    "transaction_date": "2026-04-03",
    "direction": "debit",
    "amount": "1250.0000",
    "description_raw": "CORRECTED MERCHANT",
    "description_clean": "corrected merchant",
    "reference_number": "REF-1"
  }
}
```

### Ignore

```json
{ "resolution": "ignored" }
```

Response `200`: the updated `ImportRowError`.

Validation:

- `corrected` requires `corrected_payload`.
- `ignored` must omit `corrected_payload`.
- Amount must be `> 0` with at most 18 digits and 4 decimals.
- `description_raw` is required, 1–1000 characters.

Errors:

| Status | Cause |
| --- | --- |
| `404` | Batch or error not found / not owned |
| `409` | Error already resolved |
| `422` | Payload violates schema rules |

## 11. Mapping object

```json
{
  "date": "When",
  "description": "What",
  "debit": "Out",
  "credit": "In",
  "amount": null,
  "type": null,
  "reference": null,
  "balance": "Closing Balance",
  "date_format": "%Y%m%d",
  "invert_direction": false
}
```

Rules:

- Keys are limited to the canonical fields plus `date_format` and
  `invert_direction`; anything else returns `400`.
- `amount` cannot be combined with `debit` or `credit`.
- Mapped header names are matched case/space/punctuation-insensitively.
- Unmapped fields fall back to auto-detection.
- `date_format` accepts `strftime` directives.
- `invert_direction` swaps debit/credit after parsing the amount.

Excel ignores mapping (`supports_mapping=false`); send the file alone.

## 12. Row-error codes

| Code | Meaning |
| --- | --- |
| `INVALID_DATE` | Date does not match any accepted format |
| `MISSING_DESCRIPTION` | Description cell is blank |
| `MISSING_AMOUNT` | Neither debit, credit, nor amount is present |
| `INVALID_AMOUNT` | Amount cannot be parsed |
| `AMBIGUOUS_AMOUNT` | Debit and credit both populated (or equivalent conflict) |
| `MISSING_DIRECTION` | Signed amount exists but direction cannot be inferred |
| `MALFORMED_ROW` | Row shape is unusable |
| `INVALID_QUANTITY` | Holdings quantity is not numeric |
| `NEGATIVE_QUANTITY` | Holdings quantity is negative |
| `MISSING_INSTRUMENT_NAME` | Holdings row has no name/symbol |

Holdings library codes (`INVALID_NAV`, `INVALID_NAV_DATE`, `INVALID_PRICE_ROW`,
`MISSING_SCHEME_NAME`) are library-level and are not yet exposed by an API.
Codes raised by the holdings endpoints are listed in §14.

## 13. Compatibility notes

- `source_metadata` is nullable; existing batches serialize it as `null`.
- The new indexes and column are additive; migration `0006_import_provenance`
  has a matching downgrade.
- Existing clients that post only `account_id`, `parser_name`, and `file` keep
  working; mapping is optional.
- The upload endpoint's success semantics are unchanged: `201` means the batch
  was persisted, not that every row parsed.


## 14. Holdings endpoints (Phase 4)

Both endpoints take multipart form data with `file` (required, `.csv`) and
`parser_name` (optional): `broker_holdings` (default) or
`mutual_fund_holdings`. Neither accepts `account_id` � holdings are portfolio
positions, not ledger rows � and both run through the ingestion pipeline with
`auto_idempotency=False` because the merge itself is idempotent.

### `POST /imports/holdings/preview`

Dry run. No instruments, holdings, or batches are written.

Response `200`:

```json
{
  "file_name": "holdings.csv",
  "file_sha256": "�",
  "file_size_bytes": 1024,
  "parser_name": "broker_holdings",
  "source_code": "broker_holdings",
  "total_rows": 2,
  "ready_rows": 2,
  "create_rows": 2,
  "update_rows": 0,
  "no_change_rows": 0,
  "error_rows": 0,
  "rows": [
    {
      "row_number": 2,
      "action": "create",
      "symbol": "INFY",
      "name": "Infosys Ltd",
      "asset_type": "equity",
      "provider": "alpha_vantage",
      "quantity": "10",
      "current_quantity": null,
      "average_cost_per_unit": "1500.50",
      "current_average_cost_per_unit": null,
      "market_value": "16000",
      "as_of_date": "2026-12-01",
      "isin": "INE009A01021",
      "folio": null
    }
  ],
  "errors": [],
  "warnings": [],
  "detected_columns": {}
}
```

### `POST /imports/holdings`

Confirms the merge. Response `201` with the standard `ImportBatchRead`
(`account_id` is `null`, `dataset_type` is `holdings`, `source_metadata.actions`
records the `create`/`update`/`no_change` counts).

Merge rules:

- Rows never delete holdings; re-importing the same file reports everything as
  `no_change`.
- Cost basis is taken only from the statement's average-cost column; market
  value is never used as a cost, and a missing cost basis is a row error.
- Existing quantities are updated in place when the statement reports a new
  quantity or average cost.

### Row-error codes

| Code | Meaning |
| --- | --- |
| `MISSING_COST_BASIS` | New position without an average-cost column |
| `ZERO_QUANTITY` | Position with zero quantity (would be an empty holding) |
| `MISSING_SYMBOL` | No symbol, scheme code, ISIN, or usable name |
| parser codes (`INVALID_QUANTITY`, `NEGATIVE_QUANTITY`, `MISSING_INSTRUMENT_NAME`, �) | Raised by the `finpath_core` holdings parsers |

### Errors

| Status | Cause |
| --- | --- |
| `400` | Unknown `parser_name` (a statement parser was used) or unknown source |
| `422` | Empty upload or a file the parser cannot read |
