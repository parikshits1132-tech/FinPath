# FinPath Currency Conversion Architecture

Reporting currency is **INR** (enforced today by DB checks on users,
accounts, transactions, budgets, assets, liabilities, goals). The conversion
layer is currency-generic so additional reporting currencies need no rewrite
of the valuation engine — only the "INR" targets become parameters.

## Flow

```mermaid
flowchart LR
    P[Frankfurter / TwelveData FX] -->|store_exchange_rate| DB[(exchange_rates)]
    H[FinPath holdings<br/>original ccy preserved] --> V[Investment valuation<br/>qty × price]
    V --> C{FX rate on/before as_of?}
    C -->|direct stored pair| R[rate]
    C -->|inverse pair only| R2[1 / inverse]
    C -->|none| X[fx_unavailable<br/>excluded, counted]
    R --> INR[INR market value]
    R2 --> INR
```

## Rules (implemented in `CurrencyConversionService` + `investments._value_rows`)

- **Preserve originals**: holdings keep `cost_currency`; instruments keep
  `quote_currency`; prices keep their currency. Conversion never overwrites.
- **Direction**: `value_inr = quantity × price × rate(ccy→INR)`.
  E.g. USD 2,000 at USD/INR 85 → ₹1,70,000 (illustrative).
- **As-of semantics**: rates are eligible only when `rate_timestamp ≤ as_of`
  (latest such rate wins). Today's rate is never applied to historical
  valuations. Inverse pairs are derived only from stored observations.
- **Missing rate**: `market_value_inr = None`, status `fx_unavailable`,
  excluded from INR totals and counted — never zero, never a hardcoded rate.
- **Cost basis** converts with the same as-of rate when cost currency ≠ INR.

## Currency exposure (`GET /dashboard/currency-exposure`)

Groups holdings by price currency (instrument currency when unpriced):

| Field | Meaning |
| --- | --- |
| `original_value` | Σ qty×price in original currency (priced rows only) |
| `exchange_rate` / `rate_provider` / `rate_timestamp` | Stored rate used (or `derived`/`reporting_currency`) |
| `reporting_value_inr` | Σ INR equivalents (FX-available rows) |
| `percent_of_financial_assets` | share of latest snapshot total assets (incl. investments) |
| `unpriced_count`, `fx_unavailable_count` | Transparency counters |

Widget shows a meaningful empty state with no holdings, "FX unavailable"
per bucket when no rate is stored, and never mixes currency-driven changes
into income/expense analytics (transactions are INR-only today; original
amounts will be preserved the same way when multi-currency ledger lands).
