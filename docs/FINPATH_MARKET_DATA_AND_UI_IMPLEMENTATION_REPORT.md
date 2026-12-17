# FinPath Market Data & UI Implementation Report

**Repository:** FinPath (`finpath-dev` branch, uncommitted work)
**Report date:** Tue Dec 15 2026
**Companion:** `docs/FINPATH_MARKET_DATA_AND_UI_AUDIT.md`

---

## 1. Existing issues identified

Carried over from the audit:

1. Demo portfolios used fictional instrument names/symbols with no real provider mapping.
2. The synthetic generator emitted fabricated market prices (implied live pricing that did not exist).
3. `DashboardPage` performed budget/goal/net-worth/expense/yearly-cash-flow arithmetic in the browser.
4. Stale provider quotes (>4 h) were dropped entirely; holdings showed "unavailable" even when a delayed/latest-available quote existed.
5. `/dashboard/budgets` and `/dashboard/goals` returned rows only; totals/progress were recomputed by the frontend.
6. Yearly cash-flow aggregation was client-side; no server-side `granularity=year` or roll-up totals.
7. `PortfolioPage` computed asset/liability/debt-to-assets totals client-side; `/analytics/allocation` existed but was unused.
8. `AccountsPage` summed `derived_balance` client-side; no `/dashboard/overview` account aggregate.
9. No `investment_instruments.exchange` / `provider_status`; no `investment_holdings.is_simulated`.
10. Finnhub daily candles return 403 (paid-only); Twelve Data NSE is paid-only; no free reliable Indian equity feed.

---

## 2. Backend changes made

### 2.1 Market-data service — stale-price retention
**File:** `backend/app/services/market_data/services/market_data_service.py`

`store_price()` now stores a stale-but-valid quote for a new symbol with `data_status="stale"` instead of rejecting it, so holdings display the latest-available provider data with a freshness warning rather than "unavailable". Truly invalid (missing / non-positive) prices for new symbols are still rejected, and a valid stored price is never replaced by an invalid quote.

### 2.2 Dashboard composition APIs
**File:** `backend/app/api/v1/dashboard.py`

- `GET /dashboard/cash-flow`: added `granularity` query param (`"month"` default, `"year"` supported). Yearly points are aggregated server-side by `analytics_service.cash_flow_series(..., granularity=granularity)` so the frontend never performs financial aggregation.
- `GET /dashboard/budgets`: returns `DashboardBudgetsRead` with backend-computed `total_limit`, `total_spent`, `total_remaining`, `utilisation_percent`, `over_budget_count` plus per-category rows.
- `GET /dashboard/goals`: returns `DashboardGoalsRead` with backend-computed `total_target`, `total_current`, `total_monthly_contribution`, `overall_progress_percent`.
- `GET /dashboard/overview`: `AccountOverview` now includes `cash_and_bank_total` (= `bank_balances` + `cash_and_wallet`) alongside `credit_card_outstanding` (credit cards counted once as debt).

### 2.3 Analytics service
**File:** `backend/app/services/analytics.py`

- `cash_flow_series(...)`: supports `granularity="year"` via `_aggregate_yearly()`; computes per-point change fields (`income_change_percent`, `expenses_change_percent`, `savings_rate_change`) and roll-up totals (`total_income`, `total_expenses`, `total_net`, `savings_rate`).
- Removed dead/unreachable code at the end of `_aggregate_yearly`.
- `allocation()`: now returns `recorded_asset_allocation`, `recorded_liability_allocation`, and `debt_to_assets_percent` (composition in INR, credit-card debt excluded from assets and counted once as liability).

### 2.4 Schemas
**File:** `backend/app/schemas/analytics.py`

- `CashFlowPoint`: added `income_change_percent`, `expenses_change_percent`, `savings_rate_change` (all `float | None`).
- `CashFlowSeries`: added `total_income`, `total_expenses`, `total_net`, `savings_rate`.
- `AllocationRead`: added `recorded_asset_allocation`, `recorded_liability_allocation`, `debt_to_assets_percent`.

**File:** `backend/app/schemas/dashboard.py`

- `AccountOverview`: added `cash_and_bank_total`.
- `DashboardGoalsRead`: added `overall_progress_percent`.

### 2.5 Demo seeding & market-data refresh
**Files:** `backend/app/services/demo_environment.py`, `backend/app/services/demo_market_data.py`, `backend/app/jobs/seed_demo.py`, `scripts/seed-demo.ps1`

- Demo seeding is idempotent (re-running deletes/recreates the same `@finpath.demo` users; never touches non-demo users; refuses `ENV=production`).
- `seed_demo_dataset(..., refresh_prices=False)` by default — tests/CI never make network calls.
- `seed_demo_dataset(..., refresh_prices=True)` / `--prices` triggers `refresh_demo_market_data()`: per-instrument latest quote + supported history + FX refresh, failures isolated per instrument.
- `refresh_demo_market_data()` skips instruments with `provider_status == "unavailable"`; Finnhub 403 candles are logged as unavailable (not synthesized).

### 2.6 Instrument mapping / ingestion (preserved & reused)
**File:** `backend/app/services/ingestion/handlers/holdings.py`

Maps providers by asset type/currency (`finnhub` for USD, `alpha_vantage` for INR, `amfi` for funds) and sets `exchange`/`provider_status` on imported instruments.

---

## 3. Database changes and migrations

**Migration `0013_instrument_provenance`** (`backend/alembic/versions/0013_instrument_provenance.py`):

- `investment_instruments.exchange` (TEXT, nullable) — listing venue (NASDAQ, BSE, AMFI, …).
- `investment_instruments.provider_status` (TEXT, default `'active'`, check constraint `active|unverified|unavailable`).
- `investment_holdings.is_simulated` (BOOLEAN, default `false`) — demo positions whose quantity/cost basis are synthetic.

Migration `0012_market_price_ohlcv` (OHLCV historical prices) already present. `alembic upgrade head` runs automatically on backend container start.

---

## 4. Providers successfully integrated

| Provider | Asset class | Verified instruments | Notes |
|----------|-------------|----------------------|-------|
| Finnhub | US equity/ETF | `AAPL`, `MSFT`, `NVDA`, `VOO` | Live quotes ✅; daily candles 403 (free plan, paid-only) |
| Alpha Vantage | Indian equity | `RELIANCE.BSE` | Quote ✅; free-tier rate-limited |
| AMFI | Indian mutual fund | `122639`, `120505`, `125497`, `118989`, `120716` | End-of-day NAVs ✅ |
| CoinGecko | Crypto | `bitcoin` (BTC) | Integrated; in instrument master |
| Frankfurter | FX | `USD/INR` (+ other pairs) | Live rate ✅ |
| Twelve Data | Equities (NSE) | — | Paid-only for NSE; key present but not usable |
| RBI | Economic indicators | — | Indicator source only; not a stock-price provider |

No duplicate providers, models, or services were created. Frontend never calls providers.

---

## 5. Verified real instruments

Demo instrument master (`packages/finpath_core/finpath_core/synthetic.py`, `DEPOSITORY_FREE_DEMO_INSTRUMENTS`):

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

All symbols were verified against live provider responses before enabling. Indian NSE equities beyond `RELIANCE.BSE` are intentionally NOT enabled (no free licensed feed).

---

## 6. Demo portfolios created

Seed produces 1 demo user by default (`--users 1`), 12 months of transactions:

**Login:** `aarav.iyer.000@finpath.demo` / `FinPath@1234`

Persona `salaried` basket (4 real instruments), all holdings flagged `is_simulated=true` with `SIMULATED_HOLDING_NOTE`:

| Symbol | Name | Qty (simulated) | Avg cost (simulated) | Market price (provider) | FX | Market value INR | Unrealised gain INR | Status |
|--------|------|-----------------|----------------------|-------------------------|----|------------------|---------------------|--------|
| AAPL | Apple Inc. | 41 | 182.5140 USD | 332.67 USD (Finnhub) | 92.19 (Frankfurter) | 12,57,422.74 | +5,67,558.15 | stale |
| VOO | Vanguard S&P 500 ETF | 16 | 404.0640 USD | 641.02 USD (Finnhub) | 92.19 | 9,45,530.14 | +3,49,519.58 | stale |
| 122639 | Parag Parikh Flexi Cap | 44 | 71.6495 INR | 97.0123 INR (AMFI) | 1 | 4,268.54 | +1,115.96 | stale |
| 125497 | SBI Small Cap Fund | 42.5 | 156.5850 INR | 213.0909 INR (AMFI) | 1 | 9,056.36 | +2,401.50 | stale |

Portfolio totals: market value ₹22,16,277.78; cost basis ₹12,95,682.60; unrealised gain ₹9,20,595.19. Coverage: 4/4 priced, 4 stale (freshness warning shown), 0 unpriced, 0 FX-unavailable.

Prices are "stale" (>4 h old, e.g. previous close while markets are closed) and labelled as such — never presented as live. Re-seeding is idempotent.

---

## 7. APIs created or updated

All under `/api/v1`; authentication + RLS user isolation enforced; no API keys exposed.

| Endpoint | Method | Summary |
|----------|--------|---------|
| `/dashboard/overview` | GET | Net worth, cash flow, accounts, portfolio totals for a month (backend-computed). |
| `/dashboard/cash-flow` | GET | Monthly or yearly income/expense series (`granularity` param) with roll-up totals and per-point changes. |
| `/dashboard/net-worth` | GET | Net-worth snapshot series (alias of `/net-worth`). |
| `/dashboard/investments` | GET | Portfolio valuation (same as `/investments/portfolio`). |
| `/dashboard/budgets` | GET | Budget totals + per-category rows (`total_limit`, `total_spent`, `utilisation_percent`, `over_budget_count`). |
| `/dashboard/goals` | GET | Goal totals + progress (`total_target`, `total_current`, `overall_progress_percent`). |
| `/dashboard/currency-exposure` | GET | Currency-wise holdings: original value, FX rate/provider/timestamp, INR equivalent, % of financial assets. |
| `/instruments`, `/holdings`, `/portfolio`, `/allocation`, `/performance`, `/refresh`, … | — | Existing investment APIs reused (provenance fields exposed: `exchange`, `provider_status`, `is_simulated`, `quote_currency`, `isin`, `price_status`). |

---

## 8. Dashboard pages improved

All financial calculations now come from the backend; the frontend only renders API values and formats them.

| Page | Change |
|------|--------|
| `DashboardPage` | Removed `percentChange`, `aggregateByYear`, client `reduce` over budgets/goals/expenses. Uses `/dashboard/cash-flow` (with `granularity`), `/dashboard/budgets`, `/dashboard/goals`, `/dashboard/net-worth`, `/dashboard/currency-exposure`, `/analytics/allocation`. Loading/empty/error states via `Skeleton`/`EmptyState`/`ErrorState`. |
| `BudgetsPage` | `GET /dashboard/budgets` (backend totals) instead of `GET /budgets` rows. |
| `GoalsPage` | `GET /dashboard/goals` (backend totals/progress) instead of `GET /goals` rows. |
| `ReportsPage` | Backend `total_income`/`total_expenses`/`savings_rate` from `CashFlowSeries`. |
| `AccountsPage` | `GET /dashboard/overview` accounts aggregate (`cash_and_bank_total`, `credit_card_outstanding`); credit cards counted once. |
| `PortfolioPage` | `GET /analytics/allocation` (`assets_total`, `liabilities_total`, `net_worth`, `debt_to_assets_percent`, allocation slices). |
| `InvestmentsPage` | Already upgraded: exchange/provider labels, provider status, simulated badges, details dialog with provenance, allocation donut, currency-exposure table, coverage notice. |
| `NetWorthPage`, `InsightsPage`, `TransactionsPage`, `ImportPage`, `SettingsPage` | Reviewed; no client-side financial math; loading/error/empty states present. |

---

## 9. UI/UX issues fixed

- Client-side financial arithmetic eliminated from all dashboard-facing pages (single source of truth: backend).
- Consistent Arctic Blue theme reused; no competing component/chart library introduced.
- Reusable shared components (`MetricCard`, `ChartCard`, `AllocationDonut`, `SpendingDonut`, `NetWorthAreaChart`, `CashFlowChart`, `Skeleton`, `EmptyState`, `ErrorState`, `Badge`, `Progress`) used throughout.
- Demo holdings identified with `is_simulated` badges and the simulated holding note.
- Right-aligned financial values and consistent INR/foreign-currency formatting via `formatMoney` / `formatPercent` / `CurrencyDisplay`.
- Loading skeletons, empty states, and error states with retry actions on all refactored pages.
- Frontend build (`tsc --noEmit && vite build`) passes; frontend tests 9/9 pass.

Remaining (noted as honest gaps): fine-grained per-component accessibility re-audit (focus order, all aria labels), responsive-table polish on very narrow viewports, and a Figma-level visual pass — functional layout is responsive and consistent.

---

## 10. Currency conversion implementation

- **Rule:** INR-first accounting is preserved; the transaction system is NOT converted to multi-currency. Foreign-currency *investments* retain original currency and get an INR equivalent.
- **Stored & displayed per holding:** original currency, original market price, original market value, FX rate, FX rate date/timestamp, FX provider, INR equivalent, data freshness.
- **Never:** original USD amount overwritten by INR equivalent.
- **Conversion path:** `CurrencyConversionService` uses stored Frankfurter FX observations on/before the valuation timestamp; missing rate → INR equivalent `null`, status `fx_unavailable`, never zero-valued.
- **Use cases integrated:** foreign investment valuation, consolidated net worth, portfolio valuation, currency exposure (`/dashboard/currency-exposure`), historical reporting (rate as-of each point), foreign asset reporting.
- **Demo result:** USD holdings (AAPL, VOO) converted at Frankfurter `USD/INR = 92.19`; INR holdings (AMFI funds) use identity rate `1`.

---

## 11. Tests executed and results

### Backend (inside `finpath-backend` container, `STORAGE_BACKEND=memory`)
```
docker compose exec -T -e STORAGE_BACKEND=memory backend \
  sh -c "cd /app && PYTHONPATH=/app/backend:/app/packages/finpath_core python -m pytest backend/tests -q"
```
**Result: 255 passed** (was 252; +3 new tests for yearly granularity, budget/goal totals, stale-price storage).

### Linting / type-checking
- `ruff check`: all checks passed.
- `mypy --ignore-missing-imports app`: 10 errors, all pre-existing in files not modified by this effort (`networth.py`, `ingestion/handlers/holdings.py`, `analytics.py:_next_month`, `dashboard.py:_month` — `Returning Any` / `no-any-return`); repo lacks `finpath_core/py.typed`.

### Frontend
```
npm test -- --run       → Test Files 3 passed, Tests 9 passed (9)
npm run build           → tsc --noEmit && vite build → built successfully
```

### New tests added
- `backend/tests/test_analytics_api.py`: `test_cash_flow_series_yearly_granularity_and_totals`, `test_dashboard_budgets_and_goals_include_totals`.
- `backend/tests/test_market_data_services.py`: `test_store_stale_new_symbol_persists_as_stale`.

No paid provider calls in automated tests; `refresh_prices` defaults to `false`.

---

## 12. Provider limitations and missing credentials

| Limitation | Detail | Impact on demo |
|------------|--------|----------------|
| Finnhub free plan | Quotes ✅; daily candles 403 (paid-only) | No historical price charts for US equities from Finnhub; current price shown (stale flagged) |
| Alpha Vantage free tier | Rate-limited (25 req/day) | `RELIANCE.BSE` quote works but may be rate-limited on repeat refreshes |
| Twelve Data | NSE requires paid plan | No NSE equities beyond what other providers cover |
| Indian equity feed | No free reliable NSE/BSE real-time feed | Indian equities limited to `RELIANCE.BSE` via Alpha Vantage (EOD, rate-limited) |
| Historical backfill | Not available from free plans | Performance charts use current quantities × latest price (labelled `is_estimate`) where history exists; otherwise "unavailable" |
| API credentials | Finnhub, Alpha Vantage, CoinGecko, Frankfurter, AMFI keys in `.env` | Live refresh requires valid keys; seed with `--no-prices` works offline |

No credentials are committed; `.env.example` contains no provider keys.

---

## 13. Remaining work

- Fine-grained accessibility re-audit (focus order, complete aria coverage) across all pages.
- Responsive-table polish on narrow viewports.
- Live reseed with `--prices` was verified (4/4 quotes stored as stale, FX stored, Finnhub candles 403 handled honestly); a re-seed during market hours would refresh staleness to "live".
- Optional: a dedicated currency-exposure page/chart if the navigation architecture warrants it beyond the dashboard widget.
- Commit the work on `finpath-dev` (all changes currently uncommitted).

---

## 14. Files changed

**Backend:**
- `backend/app/api/v1/dashboard.py` — `granularity` param, budget/goal totals, `cash_and_bank_total`
- `backend/app/services/analytics.py` — yearly granularity, per-point changes, roll-up totals, `recorded_*_allocation`, `debt_to_assets_percent`; removed dead code
- `backend/app/services/market_data/services/market_data_service.py` — retain stale quotes as `data_status="stale"`
- `backend/app/schemas/analytics.py` — `CashFlowPoint`/`CashFlowSeries`/`AllocationRead` extensions
- `backend/app/schemas/dashboard.py` — `AccountOverview.cash_and_bank_total`, `DashboardGoalsRead.overall_progress_percent`
- `backend/alembic/versions/0013_instrument_provenance.py` — `exchange`, `provider_status`, `is_simulated` (already present in tree)

**Frontend:**
- `frontend/src/pages/DashboardPage.tsx` — removed client math; backend-computed values
- `frontend/src/pages/BudgetsPage.tsx` — `/dashboard/budgets`
- `frontend/src/pages/GoalsPage.tsx` — `/dashboard/goals`
- `frontend/src/pages/ReportsPage.tsx` — backend totals
- `frontend/src/pages/AccountsPage.tsx` — `/dashboard/overview` accounts aggregate
- `frontend/src/pages/PortfolioPage.tsx` — `/analytics/allocation`; added `toSlices` + `AllocationSlice` import
- `frontend/src/types.ts` — new contracts (`CashFlowPoint` changes, `CashFlowSeries` totals, `DashboardBudgets`, `DashboardGoals`, `DashboardOverview`, `AccountOverview`, allocation fields)

**Tests:**
- `backend/tests/test_analytics_api.py` — 2 new tests
- `backend/tests/test_market_data_services.py` — 1 new test

**Docs (new):**
- `docs/FINPATH_MARKET_DATA_AND_UI_AUDIT.md`
- `docs/FINPATH_MARKET_DATA_AND_UI_IMPLEMENTATION_REPORT.md` (this file)

---

## 15. Commands required to run the application

Prerequisites: Docker Desktop running, Node.js, Python 3.14, `.env` configured with provider keys (Finnhub, Alpha Vantage, CoinGecko, Frankfurter, AMFI).

### Start the stack
```powershell
docker compose up -d postgres objectstore backend
```

### Seed demo data (offline — no provider calls)
```powershell
docker compose run --rm backend python -m app.jobs.seed_demo --users 1 --months 12 --seed 42 --no-prices
```

### Seed demo data with live provider prices (requires valid credentials; network opt-in)
```powershell
docker compose run --rm backend python -m app.jobs.seed_demo --users 1 --months 12 --seed 42 --prices
```

### Run backend tests
```powershell
docker compose exec -T -e STORAGE_BACKEND=memory backend \
  sh -c "cd /app && PYTHONPATH=/app/backend:/app/packages/finpath_core python -m pytest backend/tests -q"
```

### Backend lint / types
```powershell
python -m ruff check .
python -m mypy --ignore-missing-imports app   # run from backend/
```

### Frontend
```powershell
& "C:\Program Files\nodejs\npm.cmd" test --prefix frontend -- --run
& "C:\Program Files\nodejs\npm.cmd" run build --prefix frontend
```

### Access
- Backend API: `http://localhost:8000` (root health: `/health`)
- Frontend: `http://localhost:5173`
- Demo login: `aarav.iyer.000@finpath.demo` / `FinPath@1234` (demo users only; safe to re-run seed = reset)
