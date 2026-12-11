# FinPath Financial Calculation Rules

Consolidated invariants (enforced in DB constraints + services + tests):
accounting model first, market data second. Market prices/FX never alter
historical transaction amounts.

## Ledger & accounts

- Money = `Decimal`/`NUMERIC`, INR today; missing ≠ zero anywhere.
- Balance = opening balance + Σcredits − Σdebits (derived, never stored);
  opening-balance changes require explicit confirmation.
- Credit cards exist **only** in `financial_accounts(account_type=credit_card)`;
  liabilities reject card types. Card debt counted once (account debt in
  net worth via negative derived balance split).
- Transfers (`is_transfer`, shared `transfer_group_id` for card bill
  payments) are excluded from income, expenses, budgets and savings rate;
  they still move derived balances.
- Investment purchases are not consumption expenses in categorisation
  guidance (holdings are valued from prices, not ledger debits).

## Income / expenses / savings

- Income = non-transfer credits; expenses = non-transfer debits (by
  direction, category-aware in cash-flow service).
- Savings rate = (income − expenses) / income × 100 (0 when income is 0).

## Net worth

`total_assets = account cash (positive balances) + non-market assets (latest
valuation per name ≤ as_of) + priced investments (latest price & FX ≤ as_of)`;
`total_liabilities = account debt (abs of negative balances) + term
liabilities (latest principal per name ≤ as_of)`;
`net_worth = total_assets − total_liabilities`.
Unpriced/FX-missing holdings are excluded and counted in
`breakdown.investments_unpriced_count`. Snapshots are forward-only;
backfilled history is `is_estimated=true`. Caveat: a legacy symbol-linked
row in `assets` for the same instrument as a holding would double-count —
holdings are the canonical investment record.

## Investments

- Value = quantity × latest valid price (≤ as_of); INR via as-of FX.
- Unrealised gain = INR market value − INR cost basis (average cost).
- Allocation % = bucket INR value / total valued INR × 100.
- Missing price/FX → `None` + status + coverage counts, never 0 (except a
  genuinely empty portfolio). Cost basis is user-recorded, never overwritten
  by market data. Realised gains: not computed (no sale-lot ledger).

## Budgets & goals

- Utilisation = spent (non-transfer debits in budget categories) / limit.
- Goal progress = current / target × 100 (derived in goals service).

## Currency

- Original amount + currency always preserved alongside converted values.
- `INR value = original × rate(ccy→INR, as_of)`; inverse derivation only
  from stored pairs; no hardcoded rates; missing rate → unavailable.
- Historical valuations use rates/prices on-or-before the valuation date.

## Freshness

Every market figure carries provider, market timestamp, retrieved timestamp
and status. Delayed/EOD/synthetic data is labelled as such; nothing is
presented as real-time unless the provider actually supplies it.
