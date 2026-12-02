# FinPath Database ERD and Invariants

Status: reflects migrations `0001` through `0005` on branch `finpath-dev`.

## 1. Entity overview

```
users
 ├─< financial_accounts
 │    ├─< financial_transactions
 │    └─< import_batches ──< import_row_errors
├─< categorisation_rules >── transaction_categories
├─< budgets >─────────────── transaction_categories
├─< assets ──< liabilities (secured_asset_id)
├─< financial_goals
└─< net_worth_snapshots

transaction_categories ──< financial_transactions
import_batches ─────────< financial_transactions (SET NULL)
```

`<` denotes a one-to-many foreign key. Every user-owned table carries
`user_id → users.id ON DELETE CASCADE`.

## 2. Tables

### `users`
Identity root. `email` is `CITEXT UNIQUE`; `base_currency` is constrained to
`INR`; `is_active` gates login.

### `financial_accounts`
Bank/credit-card/cash/wallet accounts.
- `account_type ∈ {checking, savings, credit_card, cash, wallet}`.
- `opening_balance` is the only stored balance input; current balance is derived.
- Unique active account per `(user, lower(name), coalesce(lower(institution),''))`.

### `transaction_categories`
System (`is_system = true`, global) or user-defined (`user_id` set) categories.
- `kind ∈ {income, expense, transfer}`.
- Unique per `(coalesce(user_id, zero-uuid), lower(name), kind)`.
- Self-referential `parent_id` for future hierarchy.

### `categorisation_rules`
Deterministic keyword matcher.
- `match_type ∈ {contains, exact}`; lower `priority` wins.
- Points at a category; cascade-deleted with the category.

### `import_batches`
Lineage for each uploaded statement.
- `file_sha256`, `raw_object_key`, optional `parsed_parquet_key`.
- `status ∈ {pending, processing, completed, partial_failed, failed}`.
- Counts: `total_rows`, `inserted_rows`, `duplicate_rows`, `error_rows`.
- `error_summary` is JSONB.

### `import_row_errors`
One row per unparseable statement line.
- `resolution_status ∈ {open, corrected, ignored}`.
- `raw_row` and optional `corrected_payload` are JSONB.

### `financial_transactions`
Canonical ledger.
- `direction ∈ {debit, credit}`, `amount > 0`, `currency = INR`.
- `categorisation_source ∈ {uncategorised, rule, manual}`.
- `is_transfer` plus nullable `transfer_group_id` link the two legs of a transfer.
- `UNIQUE(user_id, fingerprint)` makes statement re-imports idempotent.
- Indexes cover date, account+date, category+date, and transfer group.

### `budgets`
Monthly limit per category.
- `period_month` must be the first day of a month.
- `UNIQUE(user_id, category_id, period_month)`.
- Spend is derived from transactions, never stored.

### `assets`
Non-market assets.
- `asset_class ∈ {cash, fixed_deposit, epf_ppf, real_estate, gold, other}`.
- Latest valuation per name as of a date drives net worth.
- Equity, mutual funds, and crypto are intentionally excluded until the
  investment domain ships.

### `liabilities`
Term liabilities.
- `liability_type ∈ {home_loan, auto_loan, personal_loan, education_loan, other}`.
- **No `credit_card`**: cards live only in `financial_accounts`, preventing
  double counting.
- Optional `secured_asset_id`.

### `financial_goals` (migration `0005`)
Savings and debt-repayment targets.
- `goal_type ∈ {emergency_fund, savings, retirement, education, home_purchase,
  debt_repayment, other}`.
- `target_amount > 0`, `current_amount >= 0`, `monthly_contribution >= 0`.
- `currency = INR`; optional `target_date`, `notes`.
- Progress and completion dates are derived, never stored.
- RLS enabled and forced, policy `financial_goals_user_isolation`.

### `net_worth_snapshots`
Monthly point-in-time composition.
- `snapshot_month` first-of-month; `UNIQUE(user_id, snapshot_month)`.
- Stores all component totals plus a JSONB `breakdown`.
- `is_estimated` marks backfilled months; `is_incremental` marks the incremental
  builder; `computed_at` records build time.

## 3. Invariants

1. **Derived balances.** `balance = opening_balance + Σcredit − Σdebit` up to the
   query instant. No denormalised balance column exists.
2. **Single card source.** Credit-card balances appear only via
   `financial_accounts`; `liabilities` rejects `credit_card`.
3. **Net worth composition.**
   `net_worth = (cash + assets + investments) − (card/overdraft debt + liabilities)`.
4. **Transfer neutrality.** `is_transfer = true` rows are excluded from income,
   expense, budget spend, and savings rate, but included in balances.
5. **Forward-only snapshots.** Truthful snapshots are never overwritten; backfilled
   months are `is_estimated = true`; future months are never written.
6. **Idempotent imports.** `(user_id, fingerprint)` uniqueness plus deterministic
   occurrence indexes prevent duplicate transactions on re-upload.
7. **Decimal money.** All monetary columns are `NUMERIC(18,4)`; application code
   uses `Decimal` and quantises with `quantize_inr` (half-up, 4 dp).
8. **Tenant isolation.** Every user-scoped table has forced RLS keyed on
   `app.current_user_id`.

## 4. Row-level security

Migration `0002_rls_policies` creates the non-superuser `finpath_app` role,
grants it table access, enables and forces RLS on user-scoped tables, and creates
a per-table policy:

```sql
USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
WITH CHECK (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid)
```

`transaction_categories` is covered by a policy that permits global system rows
(`user_id IS NULL`) plus the current user's rows. `0005` adds the same pattern for
`financial_goals`.

## 5. Migration chain

| Revision | Purpose |
| --- | --- |
| `0001_initial_mvp_schema` | Core tables and constraints. |
| `0002_rls_policies` | App role, grants, forced RLS. |
| `0003_seed_system_categories` | Seed system categories. |
| `0004_transfer_linkage` | Nullable `transfer_group_id` plus index. |
| `0005_financial_goals` | Goals table, RLS, index, grants. |

Migrations are additive and backward compatible. No destructive change is
present in the chain. Downgrades drop only objects introduced by their revision.
