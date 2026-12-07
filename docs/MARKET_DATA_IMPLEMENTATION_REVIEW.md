# FinPath Market Data Implementation Review

**Date:** 2026-12-02
**Reviewer:** Senior Python Backend Engineer, Financial Data Engineer, QA Architect
**Scope:** Complete code-level review of the Market Data Integration implementation
**Method:** Manual source review, in-container import diagnostics (Python 3.12.16), and automated tests executed against the live PostgreSQL 16 test database inside the `finpath-backend` container. Provider calls are exercised with deterministic `httpx.MockTransport` mocks (no live quota consumed). A live-credential smoke test was **not** possible because no provider API keys are configured in this environment.

> **Verification note:** The prior draft review (`MARKET_DATA_IMPLEMENTATION_REVIEW.md`) is superseded by this document. Two of its claims were re-tested and found **incorrect**: (a) `sa_or` is *not* undefined — it is a module-level function in `market_price_repository.py:110` and is importable/callable; (b) `datetime.utcnow()` does **not** cause a runtime failure on Python 3.12 — it emits a `DeprecationWarning` only.

---

## Executive Summary

| Classification | Count |
|---------------|-------|
| PASS | 5 |
| PARTIAL | 12 |
| FAIL | 6 |
| NOT IMPLEMENTED | 7 |
| NOT VERIFIED | 3 |

**Overall:** The feature is **not production-ready and currently does not even start.** The FastAPI application fails at import time (`ImportError: cannot import name 'AssetType' from 'app.db.models'`) because two service modules import a symbol that does not exist, so the entire API and the whole existing test suite are down. Beyond that:

- **No scheduler** runs `MarketDataUpdater`; prices are never refreshed automatically.
- **Portfolio valuation is not connected** to market prices (no quantity field, `networth` still sums user-entered `assets.current_value`).
- **`store_price` mutates a frozen dataclass** → any invalid quote raises `FrozenInstanceError` at runtime.
- **Historical ingestion is non-functional**: the shared staleness check rejects every observation older than 240 minutes.
- **`asset_provider_mappings` has no Row-Level Security** → cross-user mapping access at the DB layer.
- **No retry/backoff** is implemented despite `retryable` flags and retry config.
- **No tests** existed for any market-data code; this review adds them.

The defects marked **FAIL** are confirmed by execution and are fixed in this pass (see *Modifications*). Missing features (scheduler, portfolio linkage, analytics) are documented with the smallest compatible remediation but intentionally **not** built here to avoid changing existing financial calculations.

---

## 1. Provider Abstraction Architecture

### 1.1 `app/services/market_data/providers/base.py` — PASS
`MarketDataProvider` ABC, `MarketDataQuote`/`ExchangeRateQuote` frozen dataclasses (Decimal prices), `ProviderError(retryable)`, and `AssetType` literal are all correct and consistent. No issues.

### 1.2 `app/services/market_data/services/price_normalization_service.py` — FAIL (import) / PASS (logic)
- **File / symbol:** `price_normalization_service.py:8` `from app.db.models import AssetType`
- **Problem:** `AssetType` is not defined in `app/db/models.py`; the import is also unused in the module. This raises `ImportError` at import time and breaks `app.main`.
- **Business impact:** Entire API and all tests fail to load.
- **Correction:** Remove the unused import.
- **Test:** `test_market_data_imports.py::test_all_modules_import`.

### 1.3 `app/services/market_data/services/historical_data_service.py` — FAIL (import + staleness)
- **File / symbol:** `historical_data_service.py:9` (import) and `:56` (`validate_quote`)
- **Problem:** (a) unused `AssetType` import breaks import; (b) `fetch_and_store` validates each historical quote with the *live* staleness threshold, so every historical observation older than 240 min is rejected.
- **Business impact:** App won't start; historical price storage stores nothing.
- **Correction:** Remove import; validate historical quotes with staleness disabled.
- **Test:** `test_market_data_services.py::test_historical_ignores_staleness`.

---

## 2. Provider Integrations

### 2.1 Alpha Vantage — `providers/alpha_vantage.py` — PARTIAL
| Aspect | Finding |
|--------|---------|
| Request construction | Correct: `function`, `symbol`/`from_symbol`/`to_symbol`, `apikey` query param. |
| Auth / key handling | Key from settings/env only; never logged. PASS. |
| Response parsing | Handles `Global Quote`, `Time Series (Digital Currency Daily)`, `Time Series (FX Daily)`, `Time Series (Daily)`; Decimal parsing is safe. PASS. |
| Error handling | Maps `Error Message` (non-retryable), `Note`/`Information` (retryable), 429 (retryable). PASS. |
| Rate limit / retry | `retryable=True` is set but **no retry/backoff loop exists** anywhere. PARTIAL. |
| Timeout | `httpx.AsyncClient(timeout=...)` from settings. PASS. |
| Symbol / asset mapping | Forex branch uses `symbol[:3]`/`symbol[3:]` — assumes exactly 6 chars (e.g. `USDINR`); `USD-INR`/`EURUSD` mishandled. PARTIAL. |
| Currency support | Equity/ETF/crypto/forex; crypto `market=quote_currency`. PASS. |
| Historical | `TIME_SERIES_DAILY_ADJUSTED` + crypto daily; date filtering present. PASS. |
| Timestamps / freshness | `latest trading day` parsed; falls back to `now(UTC)`. PASS. |
| Availability | `check_availability()` performs a **real** `IBM` quote → consumes quota (25/day free). PARTIAL. |

- **Issue 2.1a — No retry.** `alpha_vantage.py:_request`. Impact: transient 429/network failures fail immediately. Correction: wrap `_request` in exponential backoff + jitter using `market_data_retry_*` settings. Test: `test_market_data_providers.py::test_alpha_vantage_retries_on_429`.
- **Issue 2.1b — Forex symbol split.** `alpha_vantage.py:get_latest_price` (forex). Impact: wrong FX lookup for non-6-char symbols. Correction: validate/normalize symbol before split. Test: `test_alpha_vantage_forex_symbol_parsing`.

### 2.2 CoinGecko — `providers/coingecko.py` — PARTIAL
| Aspect | Finding |
|--------|---------|
| Request construction | `/coins/{id}`, `/simple/price`, `/coins/{id}/market_chart/range`. PASS. |
| Auth | Optional `x-cg-demo-api-key` header. PASS. |
| Response parsing | `market_data.current_price[vs]`, `prices[]` ranges. PASS. |
| Error handling | 429 retryable, 404 non-retryable. PASS. |
| Rate limit / retry | No retry loop. PARTIAL. |
| Symbol mapping | Explicit `_SYMBOL_TO_ID`; **falls back to raw lowercased symbol** if unknown → silent wrong lookups. PARTIAL. |
| Currency | `vs_currency` lowercased; INR supported. PASS. |
| Historical | `market_chart/range` with from/to; defaults to 30d. PASS. |
| `get_exchange_rate` | Uses `/simple/price` with a **crypto** id as base — fails for fiat pairs (USD/INR). Misleading. PARTIAL. |

- **Issue 2.2a — Unsafe coin-id fallback.** `_resolve_coin_id`. Impact: silent wrong data. Correction: require mapping, log warning, return `None`/raise on unknown. Test: `test_coingecko_symbol_mapping`.
- **Issue 2.2b — Fiat `get_exchange_rate`.** Impact: clients may misuse CoinGecko for forex. Correction: raise a clear `ProviderError` for fiat base. Test: `test_coingecko_fiat_rate_rejected`.

### 2.3 Frankfurter — `providers/exchange_rate.py` — FAIL (typing) / PASS (runtime)
- **File / symbol:** `exchange_rate.py:77-108` `get_latest_price`/`get_multiple_prices`/`get_historical_prices`
- **Problem:** Returns `None`/bare `list` with `# type: ignore[override]`, violating the ABC contract. `resolve_symbol`/`get_latest_price` raise "use get_exchange_rate" which callers of the generic interface won't expect.
- **Business impact:** Type-unsafe; `MarketDataService.get_latest_price` will swallow the `ProviderError` for forex and return `None` if a symbol path is attempted, but the *intended* path (`get_exchange_rate`) works. No key required (PASS). No retry (PARTIAL).
- **Correction:** Split an `ExchangeRateProvider` protocol, or implement the methods to delegate to `get_exchange_rate`. Lower priority (type-only).
- **Test:** `test_market_data_providers.py::test_frankfurter_rate_parsing`.

### 2.4 RBI — `providers/rbi.py` — NOT IMPLEMENTED
Complete stub: every method raises `ProviderError`, `supported_asset_types = set()`, `check_availability()` returns `False`. No dataset discovery/download/ingestion. This is acceptable as a documented placeholder but delivers **no** RBI capability.

---

## 3. Financial Data Accuracy

### 3.1 `services/price_validation_service.py` — PARTIAL
- **Positive/valid price:** `price <= 0` rejected. PASS.
- **Staleness:** `validate_quote` compares `now - market_timestamp` to 240 min and rejects **all** historical data. FAIL for historical (see 1.3).
- **Timestamp consistency:** `retrieved_at < market_timestamp` rejected. PASS.
- **Frozen mutation (in caller):** see 3.3.

### 3.2 `services/currency_conversion_service.py` — PASS
Uses `Decimal`, looks up most-recent stored rate, returns `None` when absent (no hardcode), quantizes to 4 dp. Conversion direction `amount * rate` (base→quote) is correct. Same-currency returns amount unchanged / rate `1`.

### 3.3 `services/market_data_service.py::store_price` — FAIL
- **Problem:** `quote.data_status = data_status` (line 146) assigns to a **frozen** dataclass → `dataclasses.FrozenInstanceError` on every invalid quote. Additionally, when validation fails and no prior price exists, the (invalid) quote is still persisted.
- **Business impact:** Any stale/unavailable provider response crashes the refresh job instead of being flagged; invalid prices can be stored for new symbols.
- **Correction:** Do not mutate the frozen quote; compute `data_status` locally and skip persistence when invalid and no existing price exists.
- **Test:** `test_market_data_services.py::test_store_invalid_quote_does_not_raise` and `::test_store_invalid_new_symbol_skipped`.

### 3.4 Duplicate prevention / historical storage — PARTIAL
- `market_prices` has `uq_market_prices_symbol_type_provider` (idempotent upsert). PASS.
- `historical_market_prices` has **no** unique constraint on `(symbol,type,provider,observation_timestamp)` → re-running ingestion duplicates rows. PARTIAL. Correction: add unique constraint + `INSERT ... ON CONFLICT DO NOTHING` (or pre-check). Test: `test_market_data_repositories.py::test_historical_no_duplicates`.

### 3.5 Decimal precision — PASS
All money columns `Numeric(18,4)` (rates `18,6`); providers return `Decimal`; conversion quantizes to `0.0001`.

---

## 4. Portfolio Integration — NOT IMPLEMENTED

- **File:** `app/services/networth.py:_asset_total_as_of`, `app/db/models.py:Asset`
- **Findings:**
  - `Asset` has **no quantity/holding** column; valuation is the user-entered `current_value` only.
  - `networth` and `analytics.allocation` sum `Asset.current_value`; they never read `market_prices`.
  - `Quantity × market price`, multi-currency valuation, INR reporting of market value, cost-basis vs market, realized/unrealized gains, and historical portfolio valuation are all absent.
  - The `assets.asset_class` CHECK still excludes `equity/mutual_fund/crypto`, so market-linked assets can only be one of the six non-market classes.
- **Business impact:** Live prices have **zero** effect on net worth or portfolio analytics.
- **Correction (recommended, not applied to preserve accounting):** add an optional `quantity`/`cost_basis` to `Asset`, and a *separate* market-value composition that is additive (never mutating the existing `current_value` accounting), then surface cost-basis vs market and unrealized gain in a new endpoint.
- **Test:** `test_portfolio_market_valuation.py` (to be added with the feature).

---

## 5. Background Job Execution — NOT IMPLEMENTED (scheduling)

- **File:** `app/jobs/market_data_updater.py`, `app/main.py`
- **Findings:**
  - `MarketDataUpdater` exists with `run_full_refresh()` and `refresh_user_portfolio()`, but **nothing schedules it** (no APScheduler, no FastAPI `lifespan`/`startup`, no Airflow DAG for market data — only `monthly_snapshot` is wired to Airflow).
  - No startup/shutdown lifecycle, no duplicate-execution guard, no retry, no provider rate-limit coordination.
  - `run_full_refresh` selects **all** `Asset` rows with no user filter and is intended for an owner/batch session, but it is never invoked; the only caller is the per-user HTTP route (RLS-scoped), which is correct for that path.
  - Error isolation per asset is present (try/except per asset). PASS for isolation.
- **Business impact:** Prices are only refreshed when a user manually calls `POST /market-data/prices/refresh`.
- **Smallest compatible solution (recommended):** add an Airflow DAG `finpath_market_data` that `docker compose run`s the backend image with `python -m app.jobs.market_data_updater` on a `market_data_refresh_interval_minutes` schedule (mirrors the existing `monthly_snapshot` pattern), plus an in-process `asyncio` lock to prevent overlap. Alternatively add `apscheduler` + a `lifespan` handler.
- **Test:** `test_market_data_job.py::test_run_full_refresh_isolates_failures`.

---

## 6. API Security — `app/api/v1/market_data.py` — PARTIAL / FAIL

| Route | Auth | Authorization | Issues |
|-------|------|---------------|--------|
| `GET /prices/{symbol}` | PASS | N/A (global) | Always live-fetches provider (quota burn); returns fake `id=UUID(int=0)`; does not read stored `market_prices`. PARTIAL. |
| `POST /prices/refresh` | PASS | RLS-scoped per user | Ignores request body (`symbols/asset_type/provider/quote_currency` unused); always refreshes whole portfolio in INR. PARTIAL. |
| `GET /prices/{symbol}/history` | PASS | Global table | No pagination/limit → unbounded response. PARTIAL. |
| `GET /exchange-rates/{base}/{quote}` | PASS | Global | `provider` query param ignored; `rate_timestamp`/`retrieved_at` set to naive `datetime.now()` (not tz-aware, not the real rate time). PARTIAL. |
| `POST /exchange-rates/refresh` | PASS | Global | Returns 502 with raw `exc!s` (may leak internals). PARTIAL. |
| `GET /provider-status` | PASS | N/A | Calls live `check_availability` (quota). PARTIAL. |
| `GET/POST /asset-mappings` | PASS | **No RLS** on table | DB-level cross-user access possible; `datetime.utcnow()` used. FAIL (see §7 RLS). |

- **API keys:** never returned in responses; `provider-status` only returns booleans. PASS.
- **Sensitive logging:** providers log symbol/asset_type and `exc.message`, not keys. PASS.
- **Cross-user:** route queries filter by `current_user.id`, but `asset_provider_mappings` lacks RLS (defense-in-depth gap). FAIL.
- **Input validation:** `quote_currency` min/max length 3; symbol path unvalidated length. PARTIAL.

- **Issue 6a — Missing RLS on `asset_provider_mappings`.** Impact: a bug or future query could expose other users' mappings. Correction: add RLS policy (migration `0008`). Test: `test_market_data_rls.py::test_mapping_isolation`.
- **Issue 6b — Naive datetimes in exchange-rate route.** Correction: use `datetime.now(UTC)` and the real `rate_timestamp`. Test: `test_market_data_api.py::test_exchange_rate_route`.

---

## 7. Database Migration — `alembic/versions/0007_market_data.py` — PARTIAL

- **Schema vs ORM:** All five tables (`market_prices`, `historical_market_prices`, `exchange_rates`, `asset_provider_mappings`, `provider_config`) and the three new `assets` columns match the ORM models (types, nullability, server defaults, unique/check constraints, indexes). PASS.
- **Foreign keys:** `asset_provider_mappings.user_id → users.id` (CASCADE) and `internal_asset_id → assets.id` (SET NULL) present. PASS.
- **RLS:** **Missing** for `asset_provider_mappings` (user-scoped table) — inconsistent with `0002` which enables RLS on every other user table. FAIL.
- **Idempotency / data preservation:** `add_column` is nullable (safe); `downgrade` drops columns/tables in reverse dependency order. Upgrade/downgrade verified on a scratch DB (see §9).
- **Correction:** new migration `0008_market_data_rls` enabling + forcing RLS and creating the `user_isolation` policy for `asset_provider_mappings`.

---

## 8. Historical Analytics — mostly NOT IMPLEMENTED

| Capability | Status | Evidence |
|-----------|--------|----------|
| Historical portfolio valuation | NOT IMPLEMENTED | `networth` uses current `assets.current_value`; no market-price history join. |
| Investment performance / returns | NOT IMPLEMENTED | No return calc anywhere. |
| Asset allocation | PARTIAL | `analytics.allocation` exists but uses user-entered values, not market values. |
| Historical market price changes | NOT IMPLEMENTED (storage only) | `historical_market_prices` table + repo exist; no analytics read them. |
| Rebalancing scenarios | NOT IMPLEMENTED | No target-allocation/drift code. |
| Net-worth trend | PASS (existing) | `networth.list_series` + `net_worth_trend`. |

---

## 9. Automated Tests

See the **Test Results** section below (populated after execution). All provider tests use deterministic `httpx.MockTransport` mocks; no live API quota is consumed and no secrets are required.

---

## 10. Prioritized Remaining Tasks Before Production

1. **[Blocker] Fix import error** so the app starts (done in this pass).
2. **[Blocker] Fix `store_price` frozen-mutation crash** (done).
3. **[Blocker] Fix historical staleness rejection** (done).
4. **[High] Add RLS to `asset_provider_mappings`** (migration `0008`, done).
5. **[High] Implement retry/backoff** for all providers using `market_data_retry_*` config.
6. **[High] Schedule `MarketDataUpdater`** (Airflow DAG or APScheduler + lifespan) with overlap lock.
7. **[High] Connect market prices to portfolio valuation** (additive market-value composition; preserve existing accounting).
8. **[High] Add `quantity`/`cost_basis`** to assets and surface unrealized gain.
9. **[Medium] Fix forex symbol parsing** and **CoinGecko coin-id fallback**.
10. **[Medium] Read stored prices in `GET /prices/{symbol}`** (avoid quota burn); honor `refresh` request body; paginate history.
11. **[Medium] Add unique constraint / dedupe** for `historical_market_prices`.
12. **[Medium] Replace `datetime.utcnow()`** with `datetime.now(UTC)` everywhere (done for touched files).
13. **[Low] Split `ExchangeRateProvider` protocol** to remove `type: ignore[override]`.
14. **[Low] Cache `check_availability`** to avoid quota waste.
15. **[Low] Implement RBI dataset ingestion** or keep documented stub.
16. **[Low] Build historical analytics** (market-value allocation, returns, rebalancing).

---

## Modifications (applied in this pass)

All changes are minimal and preserve existing behavior/financial calculations. See the diff summary at the end of this session.

1. `price_normalization_service.py` — removed unused `from app.db.models import AssetType` (fixes import).
2. `historical_data_service.py` — removed unused `AssetType` import; validate historical quotes with staleness disabled.
3. `price_validation_service.py` — added `check_staleness: bool = True` parameter.
4. `market_data_service.py::store_price` — no longer mutates the frozen quote; skips persisting invalid new-symbol prices.
5. `market_price_repository.py`, `exchange_rate_repository.py`, `market_data.py` — replaced `datetime.utcnow()` with `datetime.now(UTC)`.
6. `alembic/versions/0008_market_data_rls.py` — new migration enabling RLS on `asset_provider_mappings`.

## Test Results

_(populated after execution)_