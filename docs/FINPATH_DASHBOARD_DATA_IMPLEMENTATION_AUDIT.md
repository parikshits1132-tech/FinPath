# FinPath — Dashboard / User Data / Market Data Implementation Audit

Status: **Phase 1 (repository audit) + Phase 2 (financial-data foundation)**, written
against branch `finpath-dev` (HEAD `42d313f` plus this change set). It inventories what
already exists so later phases extend it instead of duplicating it. Companion docs:
`FINPATH_DATA_INGESTION_AUDIT.md` (ingestion), `FINPATH_DATA_INGESTION_ARCHITECTURE.md`,
`FINPATH_DATA_SOURCE_CATALOG.md`, `MARKET_DATA_INTEGRATION_AUDIT.md`.

## 1. What was broken for the user, and the fix in this change

`column users.is_demo does not exist` on login/refresh in Docker:

- **Root cause:** migration `0010_ingestion_kernel` adds `users.is_demo`
  (models.py already exposes it), but neither the Dockerfile nor compose ran
  Alembic on startup. The existing `pgdata` volume was created by a pre-0010
  image, so the schema stayed behind the code.
- **Fix:** `backend/docker-entrypoint.sh` runs `alembic upgrade head`
  (idempotent; `RUN_MIGRATIONS=false` opts out) before uvicorn. Existing
  volumes upgrade in place — no data loss, no manual step. Manual equivalent:
  `scripts/migrate.ps1` or
  `docker compose run --rm backend alembic -c /app/backend/alembic.ini upgrade head`.
- Also fixed: probe `GET /health` returned 404 (route is `/api/v1/health`);
  a root `/health` alias was added. And the demo loader only created an empty
  `User` row with a literal fake password hash — replaced by a real loader
  (next section).

## 2. How to get data onto the platform (operator guide)

```powershell
# 1. Start (auto-migrates an old volume), seed demo users, open the app:
powershell -File scripts\seed-demo.ps1            # 1 user, 12 months, seed 42
powershell -File scripts\seed-demo.ps1 -Users 10  # more users
# 2. Log in at http://localhost:5173 with the printed credentials, e.g.
#    aarav.iyer.000@finpath.demo / FinPath@1234   (demo-only, is_demo=true)
```

`scripts/seed.ps1` only writes synthetic *files* to `data/synthetic` (statement
CSVs for the import UI). `seed-demo.ps1` loads the database: users, accounts,
fingerprinted+categorised transactions, latest asset/liability snapshots,
final-month budgets, income-derived goals, snapshot history and — by default —
synthetic holdings/prices (`provider=finpath-synthetic`, labelled stale/synthetic,
never live). Re-running is a reset for those demo emails only; it refuses to run
with `ENV=production`.

Without Docker (temp PG, see tests): `python -m app.jobs.seed_demo --users 2 --months 6`.

## 3. Inventory: implemented / partial / missing (vs the end-to-end spec)

| Area | Implemented (reuse) | Partial | Missing / later phase |
| --- | --- | --- | --- |
| Auth & isolation | Register/login/refresh, Argon2, JWT, RLS (`finpath_app`, `app.current_user_id`), per-user API scoping | — | Role model beyond demo-flag (admin endpoints don't exist yet) |
| Accounts | savings/checking/credit_card/cash/wallet, derived balance (opening + credits − debits), opening-balance confirmation gate | Fixed deposits are `assets`, not accounts | Current-account persona variety is generator-side |
| Transactions | Ledger + fingerprint dedup, transfer flag/group, categories+rules, CSV/Excel import via ingestion pipeline, preview/retry/row-errors | Rules are user-created via API; no system default rules | Recurring-payments detection API |
| Budgets / goals | CRUD + monthly budgets, goals with contributions | Demo seed derives both from data | Auto budget rollover |
| Assets / liabilities | Non-market assets, term liabilities (no credit cards), CSV record imports | — | — |
| Investments | Instruments, holdings (weighted-avg cost), valuation/allocation/performance, targets/rebalance sim, holdings CSV import | AMFI funds importable but unpriced | Realised-gain reporting is partial |
| Net worth | Snapshots (forward-only + estimated backfill), series API, CSV export | — | — |
| Market data | `MarketDataProvider` ABC; Alpha Vantage, CoinGecko, Frankfurter adapters; RBI DBIE CSV → `economic_indicators`; latest+historical prices, FX conversion, retry/backoff, refresh job with advisory lock + audit runs | Provider failover is try-each, no quota/circuit-breaker ledger; `provider_config` table exists but is unused | NSE/BSE/broker feeds, FMP/Polygon/EODHD/FRED adapters |
| Market data (Phase 6/7, this change) | Twelve Data + Finnhub adapters (key-gated, mocked tests), AMFI NAV file adapter (opt-in, EOD-labelled), OHLCV columns (`0012`) plumbed quote→repo→API, `/market/*` stored-data namespace, dynamic provider rotation by configuration | No live-key verification possible without credentials; AMFI historical = latest NAV only (daily file) | Licensed index/commodity feeds (endpoints return labelled empty lists until configured) |
| Dashboard APIs | No `/dashboard/*` namespace — equivalents exist: `/analytics/cash-flow`, `/analytics/allocation`, `/net-worth`, `/investments/portfolio|allocation|performance`, `/budgets`, `/goals`, `/accounts`, `/transactions` | Frontend must compose these | Spec's `/dashboard/overview` aggregate + `/market/*` namespace (alias or new router in Phase 4/5) |
| Synthetic data | Deterministic generator (`finpath_core.synthetic`): users/accounts/transactions/assets/liabilities + optional investments & defects; file writer | Budgets/goals are loader-derived, not generator-native | Bulk loaders for 1k/10k users (batch inserts), perf testing |
| Dashboard APIs | `/dashboard/overview|cash-flow|net-worth|investments|budgets|goals` aggregate endpoints composing existing services (Phase 4); frontend DashboardPage now consumes `/dashboard/cash-flow` + `/dashboard/net-worth` (Phase 5) | — | — |
| Jobs | `monthly_snapshot`, `market_data_updater`, `rbi_indicator_ingest`, `seed_demo`; Airflow DAGs; `market_data_refresh_runs` audit; admin demo-data HTTP endpoints with tracked background jobs (`POST /admin/demo-data/generate`, `GET /admin/demo-data/jobs/{id}`, `POST /admin/demo-data/reset`, non-production only) | Job registry is in-process (single backend instance); seed jobs have no generic persisted job table | Persisted job_runs table if multi-instance execution is ever needed |
| Frontend | Arctic Blue React app; accounts/transactions/budgets/net-worth/investments/insights pages consuming APIs | Market overview page exists w/ stored-price reads | Spec §10 sections not yet unified behind dashboard aggregates (Phase 5) |

## 4. Database / migrations

Alembic `0001…0011` (head `0011_portfolio_record_sources`). All spec-critical
entities already exist; **no new tables are needed for Phase 2**. Possible later
additions (Phase 6/8, only if justified): raw-payload archive for provider
responses, `ingestion_batch_id` lineage on `historical_market_prices`/
`exchange_rates`/`economic_indicators`, provider in FX/indicator uniqueness,
generic job-run tracking. Constraints already enforce: Decimal money,
credit-cards-only-in-accounts, transfers excluded downstream, fingerprint
uniqueness per user, forward-only snapshots.

## 5. Risks / breakage watch-list

- Startup migration adds ~seconds on first boot against old volumes; it is
  idempotent and now **required** — do not bypass with `RUN_MIGRATIONS=false`
  unless migrations are managed externally.
- Seeded prices are synthetic (`finpath-synthetic`, `data_status=stale`):
  frontend must label them, never as realtime.
- Demo loader deletes only `@finpath.demo` + `is_demo=true` rows; a real user
  with such an email is impossible via registration checks in dev, but the
  job's production refusal is the guardrail.
- Wallet top-ups in the generator have no debit leg; the loader flags them
  transfers (excluded from income) while balances still derive from the ledger.

## 6. Verified in this change

- `backend/tests/test_phase7_demo.py`: seed → real login via API, derived
  balances, credit-card placement, transfer pairing, re-seed = reset.
- Live run: `seed_demo --users 2 --months 6` → 172 transactions, 8 holdings;
  login + `/accounts`, `/analytics/cash-flow`, `/net-worth`,
  `/investments/portfolio` all 200 with seeded figures.
- Migration replay: downgrade to `0009` → entrypoint upgrade path to head
  restores `users.is_demo` (see `0010`).

Next: licensed index/commodity feeds, persisted job-run tracking if the backend
ever runs multi-instance, and 1,000-user performance runs (100 users seeded in
~37s locally; 1,000 ≈ 6 min extrapolated, not yet measured).

Phase 6/7/8 update: Twelve Data, Finnhub and AMFI adapters added behind env
configuration with mocked-transport tests (no paid calls in CI); OHLCV columns
(migration `0012`) flow quote → repositories → API; `/market/*` stored-data
namespace added (overview/instruments/quotes/historical/indices/commodities/
crypto/mutual-funds/forex/providers/health — indices/commodities honestly
empty without a licensed feed); admin demo-data background-job endpoints
added. Set keys in `.env` (never `.env.example` — it is the committed
template and now scrubbed): `TWELVE_DATA_API_KEY` / `FINNHUB_API_KEY` /
`AMFI_NAV_ENABLED=true`, forwarded by compose.

Live-key verification (2026-12-10, via `app.jobs.market_provider_check`):
Alpha Vantage ✓, Finnhub ✓ (both AAPL $352.27, cross-checked), CoinGecko ✓
(BTC/INR), Frankfurter ✓ (USD/INR 92.5 — provider fixed to
`api.frankfurter.dev/v1` after their host move), AMFI ✓ (portal host +
header-driven NAV columns; scheme 119528 NAV ₹616.83 EOD-labelled).
Twelve Data ✗ with the supplied key: their quota backend returns HTTP 500
"Quota API is not available"/timeouts, while the public demo key answers in
~0.5s from the same network — adapter verified, key needs regeneration/
plan check at twelvedata.com. EOD quotes (Alpha/Finnhub/AMFI) are labelled
stale by the price validator and not persisted as "live" latest prices;
the live CoinGecko BTC quote persisted successfully.

Phase 3/4 update: the generator now cycles five personas (salaried, freelancer
with irregular per-invoice income, family with education/insurance/EMI debits,
investor with dividend/stock-sale credits, young professional with a personal
loan and extra subscriptions). Verified live after reseeding 10 users:
salaried income flat monthly, freelancer income varies ₹66k–₹376k/month,
family school fees categorise to Education, investor dividends to
Interest & Dividends. Dashboard aggregate endpoints verified via
`backend/tests/test_dashboard_api.py` and live Docker API calls.
