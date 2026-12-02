# FinPath Ingestion Data Dictionary

This dictionary defines the canonical ingestion contracts, the persisted import
records, provenance metadata, investment/market-data records, and synthetic
dataset outputs.

## 1. Canonical transaction fields

| Field | Type | Required | Rules |
| --- | --- | --- | --- |
| `row_number` | integer | yes | 1-based source line number, preserved for audit |
| `transaction_date` | date | yes | Parsed from provider layouts |
| `direction` | enum `debit` \| `credit` | yes | Signed ledger direction |
| `amount` | decimal > 0 | yes | Absolute amount, quantised to 4 dp |
| `description_raw` | string | yes | Exactly as exported, never rewritten |
| `description_clean` | string | yes | Normalised for categorisation/fingerprinting |
| `reference_number` | string \| null | no | Provider reference when present |
| `balance_after` | decimal \| null | no | Running balance when the file provides one |
| `currency` | ISO 4217 string | yes | Defaults to account currency / INR |

Derived balance rule used everywhere:

```
balance = opening_balance + Σ(credit amounts) − Σ(debit amounts)
```

For credit cards, purchases are `debit` (amount owed increases) and
payments/refunds are `credit` (amount owed decreases). The ledger balance is
therefore zero or negative.

## 2. Parser contracts

### `ParsedTransaction` (bank/credit-card CSV)

```text
row_number: int
transaction_date: date
direction: str              # "debit" | "credit"
amount: Decimal             # > 0
description_raw: str
description_clean: str
reference_number: str | None
balance_after: Decimal | None
currency: str               # default "INR"
```

### `RowError`

```text
row_number: int
error_code: str
error_message: str
raw_row: dict[str, str]
```

### `ParseResult`

```text
total_rows: int
transactions: list[ParsedTransaction]
errors: list[RowError]
detected_columns: dict[str, str | None]
delimiter: str
header_line_number: int
warnings: list[str]
headers: list[str]
currency: str
statement_opening_balance: Decimal | None
statement_closing_balance: Decimal | None
```

## 3. Column mapping

`ColumnMapping` fields:

| Field | Type | Notes |
| --- | --- | --- |
| `date` | header name | required in practice |
| `description` | header name | required in practice |
| `debit` | header name | mutually exclusive with `amount` for the pair |
| `credit` | header name | mutually exclusive with `amount` for the pair |
| `amount` | header name | single signed amount column |
| `type` | header name | DR/CR indicator |
| `reference` | header name | reference / cheque number |
| `balance` | header name | running or closing balance |
| `date_format` | `strftime` string | validated before use |
| `invert_direction` | boolean | swap debit/credit after parsing |

Validation rules:

1. Unknown keys raise `MappingError`.
2. `amount` + (`debit` or `credit`) is invalid.
3. Mapped headers must exist in the file (case/space/punctuation-insensitive).
4. `invert_direction` must be boolean.
5. `date_format` must be accepted by `strftime`.

## 4. Reconciliation record

```text
ledger_opening_balance: decimal
ledger_closing_balance: decimal
statement_opening_balance: decimal | null
statement_closing_balance: decimal | null
statement_net_movement: decimal | null
difference: decimal | null
is_consistent: boolean | null
balance_sign: 1 | -1
note: string | null
```

Rules:

- Returned only when the statement exposes a closing balance.
- `difference = ledger_closing − (statement_closing × balance_sign)`.
- Consistent when `|difference| ≤ 0.01`.
- `balance_sign = -1` for credit cards, `1` otherwise.
- Credit-card statement opening balances are ignored.

## 5. Database: `import_batches`

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | uuid | no | PK |
| `user_id` | uuid | no | FK users, cascade |
| `account_id` | uuid | no | FK financial_accounts, cascade |
| `parser_name` | text | no | Registry key |
| `file_name` | text | no | Sanitised display name |
| `file_sha256` | char(64) | no | Raw-file digest |
| `raw_object_key` | text | no | Object-store key |
| `parsed_parquet_key` | text | yes | Canonical-rows Parquet key |
| `file_size_bytes` | bigint | no | `> 0` |
| `status` | text | no | `pending`, `processing`, `completed`, `partial_failed`, `failed` |
| `total_rows` | integer | no | Parsed data rows |
| `inserted_rows` | integer | no | New ledger rows |
| `duplicate_rows` | integer | no | Fingerprint duplicates skipped |
| `error_rows` | integer | no | Persisted row errors |
| `error_summary` | jsonb | yes | Error-code counts, warnings, detected columns |
| `source_metadata` | jsonb | yes | Provenance (see below) |
| `created_at` | timestamptz | no | Server default `now()` |
| `completed_at` | timestamptz | yes | Set on terminal status |

Indexes:

- `ix_import_batches_user_sha` — `(user_id, file_sha256)` duplicate-file lookup
- `ix_import_batches_user_created` — `(user_id, created_at DESC)` history
- `ix_import_batches_account_created` — `(account_id, created_at DESC)` account filter

`source_metadata` shape:

```json
{
  "parser_name": "bank_csv",
  "statement_type": "bank_statement",
  "column_mapping": {"date": "When", "debit": "Out"},
  "mapping_supported": true,
  "retry_of_batch_id": null,
  "currency": "INR",
  "detected_columns": {"date": "When", "balance": null},
  "headers": ["When", "What", "Out", "In"],
  "delimiter": ",",
  "header_line_number": 1,
  "warnings": ["Explicit column mapping applied"],
  "reconciliation": {"...": "..."},
  "duplicate_of_batch_id": null,
  "occurrence_scope": "file"
}
```

`error_summary` shape (only when errors or warnings exist):

```json
{
  "by_code": {"INVALID_DATE": 2},
  "warnings": ["..."],
  "detected_columns": {"date": "Date"}
}
```

## 6. Database: `import_row_errors`

| Column | Type | Null | Notes |
| --- | --- | --- | --- |
| `id` | uuid | no | PK |
| `user_id` | uuid | no | FK users, cascade |
| `import_batch_id` | uuid | no | FK import_batches, cascade |
| `row_number` | integer | no | Source line |
| `error_code` | text | no | Stable machine code |
| `error_message` | text | no | Human-readable reason |
| `raw_row` | jsonb | no | Original cells, never discarded |
| `resolution_status` | text | no | `open`, `corrected`, `ignored` |
| `corrected_payload` | jsonb | yes | Validated replacement row |
| `resolved_at` | timestamptz | yes | Resolution time |

Indexes:

- `ix_import_row_errors_batch_status` — `(user_id, import_batch_id, resolution_status)`
- `ix_import_row_errors_batch_row` — `(user_id, import_batch_id, row_number)`

## 7. Database: `financial_transactions` (ingestion-relevant columns)

| Column | Type | Notes |
| --- | --- | --- |
| `user_id` | uuid | Owner |
| `account_id` | uuid | Ledger account |
| `import_batch_id` | uuid \| null | Provenance link |
| `transaction_date` | date | Canonical date |
| `direction` | text | `debit` / `credit` |
| `amount` | numeric(18,4) | `> 0` |
| `currency` | char(3) | ISO code |
| `description_raw` | text | Original narration |
| `description_clean` | text | Normalised narration |
| `reference_number` | text \| null | Provider reference |
| `category_id` | uuid \| null | From categorisation rules |
| `categorisation_source` | text | Rule / manual / uncategorised |
| `is_transfer` | boolean | Excluded from income/expense analytics |
| `fingerprint` | char(64) | Deterministic identity |

Indexes added for ingestion:

- `ix_financial_tx_user_batch` — `(user_id, import_batch_id)`
- Unique `uq_financial_tx_user_fingerprint` — `(user_id, fingerprint)`

## 8. Fingerprint inputs

```text
user_id
account_id
transaction_date
amount
direction
description_clean
reference_number
occurrence_index
currency
```

- Occurrence scope is per imported file; the same tuple appearing twice in one
  file receives indexes 0 and 1.
- Retry and repeated upload reuse the same inputs, so previously imported rows
  produce the same fingerprints and are skipped.

## 9. Holdings record (library only)

```text
row_number: int
symbol: str | null
isin: str | null
name: str
quantity: Decimal        # >= 0
average_cost: Decimal | null
market_value: Decimal | null
as_of_date: date | null
currency: str            # default "INR"
folio: str | null
scheme_code: str | null
```

Holdings are not persisted and do not affect the cash-flow ledger.

## 10. Market-data metadata (library only)

```text
provider: str
dataset: str
currency: str
source_timestamp: date | null
retrieved_at: datetime
source_url: str | null
license_note: str
record_count: int
is_realtime: bool        # always false
```

`NavRecord` fields: `scheme_code`, `scheme_name`, `nav`, `nav_date`,
`isin_growth`, `isin_reinvestment`, `currency`, `provider`, `source_url`,
`retrieved_at`.

`PriceRecord` fields: `symbol`, `price`, `price_date`, `currency`, `provider`,
`retrieved_at`.

No market-data parser performs network access or asserts redistribution rights.
AMFI data carries a prompt to confirm current terms before commercial or
real-time use.

## 11. Synthetic dataset outputs

`generate_dataset(...)` returns a `SyntheticDataset` with:

| Collection | Contents |
| --- | --- |
| `users` | `user_key`, `email`, `full_name`, `base_currency`, `demo_password` |
| `accounts` | savings, credit card, wallet: key, user, name, type, institution, masked number, currency, opening balance/date |
| `transactions` | user/account keys, date, direction, amount, currency, raw/clean description, reference |
| `assets` | monthly fixed-deposit and gold valuations |
| `liabilities` | monthly home/auto loan valuations with rate and EMI |
| `holdings` | fictional equity and mutual-fund positions (optional) |
| `market_prices` | monthly fictional close/NAV observations (optional) |
| `statement_defects` | injected unparseable statement rows |
| `injected` | counts for duplicates, missing amount/description, invalid date |

`summary()` / `manifest.json`:

```json
{
  "seed": 42,
  "start_month": "2026-01-01",
  "end_month": "2026-12-01",
  "users": 100,
  "accounts": 300,
  "transactions": 12345,
  "asset_valuations": 2400,
  "liability_valuations": 1200,
  "statement_rows": 12400,
  "holdings": 0,
  "market_prices": 0,
  "injected": {
    "missing_amount": 0,
    "missing_description": 0,
    "invalid_date": 0,
    "duplicates": 0
  },
  "formats": ["csv", "json", "parquet"]
}
```

When CSV output is selected, the manifest also records `statement_files` (the number
of per-account statement CSVs).

Files written:

| Format | Files |
| --- | --- |
| CSV | `statements/<account_key>.csv`, `users.csv`, `accounts.csv`, `transactions.csv`, `holdings.csv`, `market_prices.csv` |
| JSON | `users.json`, `accounts.json`, `assets.json`, `liabilities.json`, `holdings.json`, `market_prices.json` |
| Parquet | `transactions.parquet`, optional `holdings.parquet`, `market_prices.parquet` |
| Always | `manifest.json` |

Statement CSV columns: `Date, Description, Debit, Credit, Reference`.

Synthetic market prices include:

```text
symbol, name, asset_class, price_date, close, currency,
provider="finpath-synthetic", source_timestamp, retrieved_at,
license_note, is_synthetic=true
```

## 12. Enumerations

| Enum | Values |
| --- | --- |
| Import status | `pending`, `processing`, `completed`, `partial_failed`, `failed` |
| Direction | `debit`, `credit` |
| Preview row status | `ready`, `duplicate` |
| Row-error resolution | `open`, `corrected`, `ignored` |
| Account types (ingestion-relevant) | `savings`, `credit_card`, `wallet`, `loan` |
| Market asset classes | `equity`, `mutual_fund`, `fixed_deposit`, `gold`, `real_estate` |

## 13. CSV conventions understood by the bank parser

- Header aliases: date/transaction date/value date, description/narration/
  particulars/details/remarks, debit/withdrawal/spend/paid out, credit/deposit/
  payment/paid in, amount, dr-cr/type, reference/cheque/UTR, balance.
- Amount cleaning strips currency symbols, commas, and surrounding whitespace;
  parenthesised values are treated as negative.
- Dates accept ISO, `DD/MM/YYYY`, `DD-MM-YYYY`, `DD-MMM-YYYY`, and common
  variants; an explicit `date_format` overrides detection.
- Delimiters: comma, semicolon, tab, pipe.
- Signed amounts infer direction from the sign, or from a DR/CR indicator when
  present. `invert_direction` flips the final direction.
