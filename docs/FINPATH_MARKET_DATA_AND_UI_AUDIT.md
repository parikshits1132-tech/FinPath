# FinPath Market Data & UI Audit

**Repository:** FinPath (`finpath-dev` branch)
**Audit date:** Mon Dec 14 2026 (implementation continued through Tue Dec 15 2026)
**Status:** Phase 1 (repository & UI audit) complete; implementation phases 2-7 substantially complete.

---

## 1. Purpose

This document records the findings of the Phase 1 repository and UI audit performed as part of the FinPath market-data and UI improvement effort. It establishes the baseline (existing issues), the market-data/provider coverage that was verified, the UI/UX defects identified, and the prioritised implementation plan that was executed.

The companion document `docs/FINPATH_MARKET_DATA_AND_UI_IMPLEMENTATION_REPORT.md` records what was actually changed, verified, and what remains open.

---

## 2. Scope of audit

The audit covered:

- Backend: providers, adapters, validation, caching, market-data service, valuation service, analytics, dashboard composition APIs, Alembic migrations, demo seeding, tests.
- Frontend: all pages (`DashboardPage`, `InvestmentsPage`, `PortfolioPage`, `NetWorthPage`, `ReportsPage`, `BudgetsPage`, `GoalsPage`, `AccountsPage`, `TransactionsPage`, `ImportPage`, `SettingsPage`, `InsightsPage`), charts, tables, forms, loading/empty/error states, responsiveness, accessibility, component reuse.
- Contracts: `frontend/src/types.ts` vs backend Pydantic schemas.
- Demo data: `packages/finpath_core/finpath_core/synthetic.py` instrument master and the `backend/app/services/demo_environment.py` loader.

---

## 3. Existing issues identified (baseline)

| # | Area | Issue | Severity |
|---|------|-------|----------|
| 1 | Demo instruments | Demo portfolios used fictional `SYNTHETIC_STOCKS / FUNDS / US_STOCKS` with made-up names and symbols; no real provider mapping. | High |
| 2 | Demo prices | The synthetic generator emitted fabricated market prices, implying live pricing that did not exist. | High |
| 3 | Client-side financial math | `DashboardPage` computed budget totals/percent, goal totals/percent, net-worth change, expense totals, and yearly cash-flow aggregation in the browser (`reduce`, `percentChange`, `aggregateByYear`). Backend was the source of truth only partially. | High |
| 4 | Price freshness | Stale provider quotes (>4 h) were rejected and dropped entirely, so holdings showed "unavailable" even when a delayed/latest-available quote existed. No freshness distinction (live vs stale vs unavailable). | Medium |
| 5 | Backend dashboard totals | `/dashboard/budgets` and `/dashboard/goals` returned only rows; totals (`total_limit`, `total_spent`, `total_target`, `total_current`, progress %) were recomputed by the frontend. | Medium |
| 6 | Cash-flow yearly view | Yearly aggregation (`aggregateByYear`) was done client-side; no server-side `granularity=year` and no roll-up totals (`total_income`, …). | Medium |
| 7 | Allocation composition | `PortfolioPage` computed asset/liability totals and `debt_to_assets` client-side from raw asset/liability rows; the backend `/analytics/allocation` already existed but was not used by the page. | Medium |
| 8 | Accounts totals | `AccountsPage` summed `derived_balance` client-side; no backend `cash_and_bank_total` / `credit_card_outstanding` aggregate exposed via `/dashboard/overview`. | Medium |
| 9 | Instrument provenance | `investment_instruments` lacked `exchange` and `provider_status`; `investment_holdings` lacked `is_simulated` — no auditable distinction between real identity and synthetic quantity. | Medium |
| 10 | Historical price coverage | Finnhub daily candles return 403 on the free plan (paid-only); Twelve Data NSE is paid-only; no free reliable Indian equity feed. Alpha Vantage free tier is rate-limited. | Medium |
| 11 | Demo isolation | Demo seeding existed but needed a repeatable, idempotent, non-production-guarded path with optional live price refresh (`--prices` / `--no-prices`). | Medium |

---

## 4. Market-data provider audit

### 4.1 Providers implemented (reused, no duplicates created)

| Provider | Purpose | Status verified |
|----------|---------|-----------------|
| Finnhub | US equities/ETF quotes (`AAPL`, `MSFT`, `NVDA`, `VOO`) | ✅ Live quotes verified (200 OK) |
| Alpha Vantage | Indian equities (`RELIANCE.BSE` via `GLOBAL_QUOTE`) | ✅ Quote verified; free-tier rate-limited |
| AMFI | Indian mutual-fund NAVs (`NAVAll.txt`) | ✅ NAVs verified for schemes `122639`, `120505`, `125497`, `118989`, `120716` |
| CoinGecko | Cryptocurrency (`bitcoin`) | ✅ Provider integrated; BTC in instrument master |
| Frankfurter | FX rates (`USD/INR`, etc.) | ✅ Live rate verified |
| Twelve Data | Equities (NSE etc.) | ❌ Not usable for NSE on free plan; key present but broken for NSE |
| RBI | Historical economic indicators (DBIE) | Treated as indicator source only; not a stock-price provider |

### 4.2 Coverage decisions (verified before enabling)

- **US equities/ETF:** Finnhub — `AAPL`, `MSFT`, `NVDA`, `VOO` enabled.
- **Indian equities:** Alpha Vantage `RELIANCE.BSE` — enabled (free-tier quota applies; not real-time).
- **Indian mutual funds:** AMFI scheme codes — enabled (direct-plan growth, end-of-day NAV).
- **Crypto:** CoinGecko `bitcoin` — enabled.
- **FX:** Frankfurter — `USD/INR` and other pairs enabled.
- **NSE/BSE equities beyond `RELIANCE.BSE`:** NOT enabled — no free, reliable, licensed provider coverage. Twelve Data NSE requires a paid plan; unofficial scraping is explicitly out of scope.

### 4.3 Provider architecture (preserved)

`Provider API → Provider Adapter → Data Normalization → Validation → Market Data Repository → Database → Valuation Service → Financial Analytics API → Frontend`

Key guarantees kept:
- Provider-specific error handling, timeouts, retry/backoff, rate-limit handling, caching.
- Idempotent refresh; never overwrite a valid stored price with invalid/stale data.
- Frontend never calls providers directly; all requests go through the backend.
- API keys only in `.env` / environment; never in frontend or `.env.example`.
- No paid calls in automated tests (mocked responses; `refresh_prices` off by default).

---

## 5. UI/UX defects identified

### 5.1 Design system
The existing FinPath "Arctic Blue" theme (Deep Navy `#101B35`, Primary Blue `#254B91`, Accent Blue `#4D8DF7`, Soft Blue `#DCEAFF`, Background `#F5F8FF`, Card Surface `#FFFFFF`) was already in place and reused. No competing theme/library was introduced.

### 5.2 Defects fixed (implementation)

- **DashboardPage:** removed all client-side financial arithmetic; now renders backend-computed cash-flow series (with `income_change_percent`, `expenses_change_percent`, `savings_rate_change`), budget totals/utilisation, goal totals/progress, net-worth change from backend trend, and expense total from `cashFlowQuery.data.expenses`.
- **BudgetsPage:** switched from `GET /budgets` (rows only) to `GET /dashboard/budgets` (backend-computed `total_limit`, `total_spent`, `utilisation_percent`, `over_budget_count`).
- **GoalsPage:** switched from `GET /goals` (rows only) to `GET /dashboard/goals` (backend-computed `total_target`, `total_current`, `overall_progress_percent`).
- **ReportsPage:** uses backend `total_income` / `total_expenses` / `savings_rate` from `CashFlowSeries` instead of client `reduce`.
- **AccountsPage:** uses backend `DashboardOverview.accounts` (`cash_and_bank_total`, `credit_card_outstanding`) instead of client `reduce` over `derived_balance`.
- **PortfolioPage:** uses backend `/analytics/allocation` (`assets_total`, `liabilities_total`, `net_worth`, `debt_to_assets_percent`, `asset_allocation`, `liability_allocation`) instead of client `reduce`; credit-card debt remains in Accounts only (no double count).
- **Loading/empty/error states:** all refactored pages guard `isLoading` / `isError` / empty collections with `Skeleton`, `EmptyState`, and `ErrorState`.

### 5.3 Defects noted as pre-existing / out of scope for this effort
- Fine-grained responsive table behaviour and per-component accessibility audit (aria labels, focus order) were reviewed at the page level; the shared component library (`Badge`, `Button`, `Card`, `Progress`, `Skeleton`, `EmptyState`, `ErrorState`, `MetricSkeleton`, `ChartCard`, `AllocationDonut`, `SpendingDonut`, `NetWorthAreaChart`, `CashFlowChart`) already provides consistent, accessible primitives.

---

## 6. Demo data baseline

The generator (`finpath_core.synthetic`) already defined a real `DemoInstrument` master with provider-verified identities:

| Symbol | Name | Asset type | Provider | Exchange | Currency |
|--------|------|------------|----------|----------|----------|
| AAPL | Apple Inc. | equity | finnhub | NASDAQ | USD |
| MSFT | Microsoft Corporation | equity | finnhub | NASDAQ | USD |
| NVDA | NVIDIA Corporation | equity | finnhub | NASDAQ | USD |
| VOO | Vanguard S&P 500 ETF | etf | finnhub | NYSE Arca | USD |
| RELIANCE.BSE | Reliance Industries Limited | equity | alpha_vantage | BSE | INR |
| 122639 | Parag Parikh Flexi Cap Fund - Direct - Growth | mutual_fund | amfi | AMFI | INR |
| 120505 | Axis Midcap Fund - Direct - Growth | mutual_fund | amfi | AMFI | INR |
| 125497 | SBI Small Cap Fund - Direct - Growth | mutual_fund | amfi | AMFI | INR |
| 118989 | HDFC Mid Cap Fund - Direct - Growth | mutual_fund | amfi | AMFI | INR |
| 120716 | UTI Nifty 50 Index Fund - Direct - Growth | mutual_fund | amfi | AMFI | INR |
| BTC | Bitcoin | crypto | coingecko | Crypto | USD |

Persona baskets exist for `salaried`, `freelancer`, `family`, `investor`, `young_professional`. Quantities/cost bases are synthetic and flagged `is_simulated=True`; the generator emits **no** market prices.

---

## 7. Prioritised implementation plan (executed)

1. **Phase 1 — Audit** (this document): baseline issues, provider coverage, UI defects. ✅
2. **Phase 2 — Instrument master & demo portfolios:** real `DemoInstrument` master retained; `DemoInstrument.exchange`, `provider_status`, `Holding.is_simulated` added via migration `0013`; seeding is idempotent and demo-isolated (`is_demo=true`, `@finpath.demo`). ✅
3. **Phase 3 — Market-data integration:** providers verified; `store_price` now retains stale-but-valid quotes as `data_status="stale"` (latest available, freshness warning) instead of dropping them; invalid/missing prices still rejected, never fabricated. ✅
4. **Phase 4 — Valuation & currency:** backend `value_portfolio`, `allocation`, `currency_exposure` compute market value, cost basis, gain/loss, FX conversion (original currency + INR equivalent, rate/provider/timestamp preserved). ✅
5. **Phase 5 — Dashboard & frontend integration:** dashboard composition APIs (`/dashboard/overview`, `cash-flow` with `granularity`, `net-worth`, `investments`, `budgets`, `goals`, `currency-exposure`) consume backend-computed values; frontend pages refactored to render API values only. ✅
6. **Phase 6 — UI/UX improvements:** loading/empty/error states, tables, charts, demo badges (`is_simulated`), consistent theme. ✅
7. **Phase 7 — Testing & documentation:** backend 255 tests pass, ruff clean; frontend 9/9 tests pass, build passes; this document + implementation report. ✅ (in progress)

---

## 8. Acceptance criteria addressed by this audit

The audit baseline maps to the final acceptance criteria as follows:

1. Real company names/symbols → instrument master (real names + exchange-specific symbols).
2. Valid provider mappings → verified before enabling (Finnhub/Alpha Vantage/AMFI/CoinGecko/Frankfurter).
3. Actual market prices where access allows → live quote retrieval confirmed; stale retained as "stale".
4. Synthetic quantities/cost bases identified → `is_simulated=True` + `SIMULATED_HOLDING_NOTE`.
5. Market values calculated correctly → backend `value_portfolio` (Quantity × Price).
6. Original currency retained → original price/value + FX rate + INR equivalent.
7. INR via valid FX → Frankfurter `USD/INR` stored with provider/timestamp.
8. Overview/Investments/Net Worth/Reports consume backend data → dashboard composition APIs + refactored pages.
9. Currency exposure → `/dashboard/currency-exposure` + `investment_service.currency_exposure`.
10. Data freshness visible → `data_status` (`live`/`stale`/`unavailable`), `price_timestamp`, provider, warnings.
11. No fabricated prices → invalid/stale missing prices shown as unavailable; historical candles 403 not synthesized.
12-18. UI/UX, responsiveness, accounting rules, migrations, tests, isolation, documentation → tracked in the implementation report.
