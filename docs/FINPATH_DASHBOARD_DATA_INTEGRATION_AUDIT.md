# FinPath Dashboard Data Integration Audit

Phase 1 audit for the master dashboard/market-data/FX integration spec.
Companions: `FINPATH_MARKET_DATA_USAGE_MAP.md`,
`FINPATH_CURRENCY_CONVERSION_ARCHITECTURE.md`,
`FINPATH_INVESTMENT_VALUATION_FLOW.md`, `FINPATH_DASHBOARD_DATA_FLOW.md`,
`FINPATH_FINANCIAL_CALCULATION_RULES.md`, and the earlier
`FINPATH_DASHBOARD_DATA_IMPLEMENTATION_AUDIT.md`.

## Backend inventory (verified in code)

| Area | Exists | Notes |
| --- | --- | --- |
| Accounts/transactions | Derived balances, fingerprint dedup, transfers flagged/grouped, categories+rules, budgets, goals | Credit cards only in `financial_accounts`; INR-only today (DB check) |
| Assets/liabilities | Non-market assets, term liabilities, CSV record imports | Legacy symbol-linked `assets` can double-count if a user also holds the same instrument — documented caveat, holdings are the canonical path |
| Investments | Instruments/holdings (weighted-avg cost), valuation qty×price×FX(as_of), allocation, performance, targets, refresh job | Missing price → `None`+status, never 0; FX-missing → `fx_unavailable` |
| Net worth | Snapshots cash+assets+liabilities | **Gap fixed this change:** priced investments now included (breakdown carries counts); estimated backfill flagged |
| Market data | Alpha Vantage, CoinGecko, Frankfurter, Twelve Data, Finnhub, AMFI, RBI CSV; latest+historical storage; OHLCV (0012); retry/backoff; refresh audit runs | Live-verified 2026-12-10: AV ✓ Finnhub ✓ CoinGecko ✓ Frankfurter ✓ (host moved to `api.frankfurter.dev/v1`) AMFI ✓ (portal host, header-driven columns) Twelve Data ✗ key-side quota 500 (demo key works) |
| Ingestion | Pipeline + statement/holdings/records handlers, mapping profiles, demo loader with 5 personas | Synthetic investments priced `finpath-synthetic`; investor persona also holds a USD synthetic ETF |

## Frontend inventory

Arctic Blue React app; DashboardPage composing per-domain endpoints (now
`/dashboard/cash-flow`, `/dashboard/net-worth`), Investments/Portfolio/
NetWorth/Accounts/Budgets/Goals/Reports/Insights pages, shared MetricCard/
ChartCard/EmptyState/Skeleton primitives, ₹ formatting via `lib/format`.
This change adds a **Currency exposure** card consuming
`GET /dashboard/currency-exposure` (empty state when no holdings).

## Gaps found by this audit (and disposition)

1. **Net worth excluded investments** → fixed: `_components_as_of` adds priced
   holdings (as-of price+FX), breakdown counts priced/unpriced.
2. **No currency-exposure API/widget** → added (see currency doc).
3. **Historical price lookup bug**: `_latest_prices` history query ANDed
   per-instrument conditions (impossible for >1 holding), so as-of valuations
   before the latest stored price returned nothing → fixed to `OR`.
4. **No foreign-currency synthetic holding** → investor persona now holds
   USD synthetic ETF; loader preserves instrument/holding/price currencies.
5. **Indices/commodities**: no licensed feed configured → `/market/indices`
   and `/market/commodities` return labelled empty lists (no invented data).
6. **Twelve Data key**: quota-backend 500s for the supplied key (demo key
   works) — user action: regenerate at twelvedata.com (see usage map).
7. **Historical performance** uses current quantities × historical
   prices/FX (no historical holdings reconstruction) — labelled
   `is_estimate` in API; documented limitation, not silently "true" history.
8. **Realised gains**: holdings are positions with average cost; sale
   transactions can exist in the ledger but there is no realised-gain
   ledger — unrealised only. Stated in UI/API methodology.

## Reuse map (no duplicates created)

Providers → `MarketDataService.store_price/store_historical_price` →
repositories → `investments._value_rows` (single valuation engine) →
`/investments/portfolio`, `/dashboard/*`, net-worth snapshots, reports.
FX → `CurrencyConversionService` (stored observations only, inverse-derived
allowed, never hardcoded).
