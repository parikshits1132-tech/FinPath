# FinPath Market Data Integration Audit

**Date:** 2026-12-02  
**Author:** Senior Financial Data Engineer  
**Status:** Draft — Pre-implementation audit

---

## 1. Existing Investment Architecture

### 1.1 Backend Framework
- **FastAPI** (0.115+) with async SQLAlchemy 2.0 ORM
- **PostgreSQL 16** with Row-Level Security (RLS) via `app.current_user_id` GUC
- **Alembic** for schema migrations (6 existing revisions)
- **Pydantic v2** for request/response validation
- **Python 3.12+**, `Decimal` for all money math (4-decimal fixed precision via `quantize_inr`)
- **JWT** access + refresh tokens (pwdlib Argon2id password hashing)
- **uvicorn** ASGI server

### 1.2 Project Structure (Backend)
```
backend/
├── app/
│   ├── api/v1/          # REST route modules (accounts, transactions, net-worth, etc.)
│   ├── core/            # config, security, metrics
│   ├── db/              # SQLAlchemy models, async session, RLS helpers
│   ├── jobs/            # (empty — no background jobs exist yet)
│   ├── schemas/         # Pydantic schemas
│   ├── services/        # Business logic services
│   └── main.py          # FastAPI app factory
├── alembic/
│   └── versions/        # 6 migration revisions
└── tests/               # pytest + httpx integration tests
```

### 1.3 Investment-Related Existing Modules

| Module | File | Purpose |
|--------|------|---------|
| Non-market assets | `app/api/v1/portfolio.py` (assets_router) | CRUD for real estate, gold, FDs, EPF/PPF, cash, other |
| Term liabilities | `app/api/v1/portfolio.py` (liabilities_router) | Home/auto/personal/education loans, excludes credit cards |
| Asset service | `app/services/portfolio.py` | CRUD operations for assets and liabilities |
| Asset schema | `app/schemas/portfolio.py` | `AssetClass` (cash, fixed_deposit, epf_ppf, real_estate, gold, other) |
| Net worth | `app/api/v1/networth.py`, `app/services/networth.py` | Monthly snapshots, trend analysis |
| Net worth core | `packages/finpath_core/finpath_core/networth.py` | Decimal-safe net worth composition |
| Market data (core) | `packages/finpath_core/finpath_core/market_data.py` | **Parsing-only** protocols and AMFI NAV parser; no network access |
| Holdings ingestion | `packages/finpath_core/finpath_core/ingestion/holdings.py` | CSV parsing for broker/mutual-fund holdings |

### 1.4 Current Investment Storage Model

**`assets` table** — user-entered valuations only (no live market prices):
- `id`, `user_id`, `name`, `asset_class` (cash/fixed_deposit/epf_ppf/real_estate/gold/other), `current_value` (Numeric 18,4), `currency` (INR only), `valuation_date`, `notes`, `created_at`, `updated_at`

**`liabilities` table** — term loans only:
- `id`, `user_id`, `secured_asset_id` (FK → assets), `name`, `liability_type`, `principal_outstanding`, `interest_rate_annual`, `emi_amount`, `currency` (INR only), `as_of_date`, `created_at`, `updated_at`

**`financial_accounts` table** — bank accounts, credit cards, cash, wallets:
- Balances are **derived** from transactions (never stored). Credit-card debt lives here.

### 1.5 Currency Handling (Current State)

- **All money columns are INR-only** (`CheckConstraint("currency = 'INR'")` on users, financial_accounts, transactions, budgets, assets, liabilities, net_worth_snapshots, financial_goals)
- `users.base_currency` is constrained to `'INR'`
- `Money` type in `app/schemas/common.py` serialises `Decimal` as fixed 4-decimal string
- No exchange-rate infrastructure exists yet

---

## 2. Existing Database Entities and Relationships

```
users (1) ──┬─ financial_accounts (*)
            ├─ financial_transactions (*)
            ├─ transaction_categories (*)
            ├─ categorisation_rules (*)
            ├─ import_batches (*)
            ├─ import_row_errors (*)
            ├─ budgets (*)
            ├─ assets (*)              ← non-market assets only
            ├─ liabilities (*)         ← term loans only
            ├─ financial_goals (*)
            └─ net_worth_snapshots (*)
```

All tables are owned by `users.id` via `user_id` foreign key with `ON DELETE CASCADE`. RLS policies restrict rows to `app.current_user_id`.

**Key constraint:** No tables exist for market prices, exchange rates, historical market data, or asset-provider mappings. The `assets.asset_class` check constraint explicitly excludes `equity`, `mutual_fund`, `crypto` (comment in model: *"excludes equity, mutual_fund, crypto in MVP"*).

---

## 3. Missing Market Data Capabilities

| Capability | Status | Gap |
|------------|--------|-----|
| Live stock/ETF prices | ❌ Missing | No provider integration, no price storage |
| Cryptocurrency prices | ❌ Missing | No CoinGecko or other crypto provider |
| Forex / exchange rates | ❌ Missing | INR-only constraint blocks multi-currency |
| Historical price storage | ❌ Missing | No `historical_market_prices` table |
| Asset-provider mapping | ❌ Missing | No mapping from internal assets to provider IDs (ISIN, ticker, CoinGecko ID, etc.) |
| Price update pipeline | ❌ Missing | No background job, no scheduled refresh |
| Portfolio valuation from live prices | ❌ Missing | Assets use user-entered `current_value` only |
| Multi-currency net worth | ❌ Missing | No exchange-rate service, no currency conversion |
| Rebalancing simulation | ❌ Missing | No target allocation or drift analysis |
| Asset allocation analysis | ❌ Missing | No market-value-based grouping |
| RBI economic indicators | ❌ Missing | No ingestion pipeline for RBI datasets |

---

## 4. Required Backend Changes

### 4.1 New Database Tables

1. **`market_prices`** — latest price per asset (symbol + provider unique)
2. **`historical_market_prices`** — time-series price observations
3. **`exchange_rates`** — currency conversion rates
4. **`asset_provider_mappings`** — maps internal assets to provider IDs
5. **`provider_config`** — provider enablement metadata (no plaintext secrets)

### 4.2 Model Changes

- **`Asset` model**: Add optional `asset_symbol`, `asset_type`, `isin` fields
- **`User` model**: Consider relaxing `base_currency = 'INR'` constraint

### 4.3 Provider Abstraction Layer

New package: `app/services/market_data/` with providers (base, alpha_vantage, coingecko, exchange_rate, rbi), services (market_data, price_normalization, price_validation, currency_conversion, historical_data), repositories (market_price, exchange_rate, historical_data), schemas, and tasks.

### 4.4 Configuration Changes

Add to `app/core/config.py`: `alpha_vantage_api_key`, `coingecko_api_key`, `exchange_rate_api_key`, `market_data_refresh_interval_minutes`, retry/timeout settings. API keys from environment variables only — never in database.

### 4.5 API Routes (New)

`app/api/v1/market_data.py`: price lookup, refresh, history, exchange rates, provider status, asset mappings.

### 4.6 Background Jobs

`app/jobs/market_data_updater.py`: scheduled price refresh using existing async framework (no new infrastructure).

---

## 5. Required Frontend Changes

The frontend (`frontend/`) is a React + TypeScript (Vite) app. Changes needed:

1. **New `/market-data` route** — view live prices, refresh prices, view exchange rates
2. **Asset creation/edit form** — add optional `symbol`, `asset_type` (equity/etf/crypto), `provider_asset_id` fields
3. **Portfolio page enhancements** — show live market values alongside user-entered valuations
4. **Multi-currency support** — currency selector, conversion display
5. **Price staleness indicators** — show when prices were last retrieved
6. **Provider status dashboard** — admin view of provider health

Frontend changes should use the existing API patterns (Axios/fetch with JWT auth, TypeScript interfaces matching Pydantic schemas).

---

## 6. External API Dependencies

| Provider | Purpose | Endpoint | Auth | Rate Limits (Free Tier) | Notes |
|----------|---------|----------|------|------------------------|-------|
| **Alpha Vantage** | Stocks, ETFs, Forex, Crypto | `https://www.alphavantage.co/query` | API key (query param) | 25 req/day, 5 req/min | Good for Indian stocks (NSE/BSE with `.BSE`/`.NSE` suffix) |
| **CoinGecko** | Cryptocurrency prices | `https://api.coingecko.com/api/v3` | Optional API key | 10-30 req/min (no key), higher with key | Prefer coin IDs over tickers |
| **ExchangeRate.host / Frankfurter** | Forex rates | `https://api.exchangerate.host/` or `https://api.frankfurter.app/` | No key (open) | Varies | INR as quote currency supported |
| **RBI DBIE** | Indian economic indicators | `https://data.rbi.org.in/` | Investigation needed | N/A | No general real-time price API; historical datasets available |

**Important:** Do not hardcode exchange rates. Always fetch from a provider.

---

## 7. Potential Risks and Limitations

| Risk | Severity | Mitigation |
|------|----------|------------|
| Alpha Vantage free tier: 25 requests/day | High | Batch symbols, cache aggressively, prioritise user holdings |
| CoinGecko rate limiting | Medium | Use coin IDs, cache prices, implement exponential backoff |
| INR-only database constraints | High | Must either relax constraints or add currency conversion layer before multi-currency |
| Provider downtime | Medium | Maintain last known valid price, flag stale data, never replace valid with invalid |
| Symbol ambiguity (e.g., "RELIANCE" on NSE vs BSE) | Medium | Require explicit provider asset ID mapping per user |
| API key exposure | Critical | Environment variables only, never in logs/responses/source control |
| Stale prices used for valuation | Medium | Track `retrieved_at`, flag prices older than threshold as stale |
| Decimal vs float precision | Medium | Use `Decimal` throughout, never float for financial values |
| Overlapping scheduled updates | Low | Use distributed lock or in-process mutex to prevent concurrent runs |

---

## 8. Recommended Implementation Sequence

### Phase 1: Foundation (Week 1)
1. Create audit document (`docs/MARKET_DATA_INTEGRATION_AUDIT.md`)
2. Add market data config to `app/core/config.py`
3. Create Alembic migration `0007_market_data` with new tables
4. Add new models to `app/db/models.py`

### Phase 2: Provider Abstraction (Week 2)
5. Create `app/services/market_data/providers/base.py` — common interface
6. Implement `alpha_vantage.py` provider
7. Implement `coingecko.py` provider
8. Implement `exchange_rate.py` provider
9. Create normalisation and validation services

### Phase 3: Storage & Services (Week 3)
10. Create repositories for market prices, exchange rates, historical data
11. Implement `market_data_service.py` — orchestration pipeline
12. Implement `currency_conversion_service.py`
13. Implement `historical_data_service.py`

### Phase 4: API & Background Jobs (Week 4)
14. Create `app/api/v1/market_data.py` routes
15. Register routes in `app/main.py`
16. Create `app/jobs/market_data_updater.py` background task
17. Integrate price updates into net worth calculation

### Phase 5: Testing & Frontend (Week 5)
18. Write unit tests for providers, normalisation, validation
19. Write integration tests for API routes
20. Frontend: market data views, asset symbol mapping, price display

### Phase 6: Advanced Features (Week 6+)
21. Portfolio performance calculations
22. Asset allocation analysis
23. Rebalancing simulations
24. Historical price movement analysis
25. RBI economic indicator ingestion