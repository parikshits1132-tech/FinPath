# FinPath Data Source Catalog

Status: Phase 2 catalog. Describes every source registered by migration
`0010_ingestion_kernel`, plus providers that are deliberately **not**
integrated yet.

The catalog is reference data in the `data_sources` table. The application role
can read it; only administrators should change enablement in a future phase.
No API key or secret is stored in this table or returned by the API.

## 1. Registered sources

| Code | Name | Category | Transport | Datasets | Provider | Enabled | Demo |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `bank_csv` | Bank CSV statement | bank_statement | csv | transactions | — | yes | no |
| `indian_bank_csv` | Indian bank CSV statement | bank_statement | csv | transactions | — | yes | no |
| `credit_card_csv` | Credit card CSV statement | credit_card | csv | transactions | — | yes | no |
| `excel` | Excel statement | bank_statement | excel | transactions | — | yes | no |
| `broker_holdings` | Broker holdings CSV | brokerage | csv | holdings | — | yes | no |
| `mutual_fund_holdings` | Mutual fund holdings CSV | mutual_fund | csv | holdings | — | yes | no |
| `alpha_vantage` | Alpha Vantage | market_data | api | market_prices, exchange_rates | `alpha_vantage` | yes | no |
| `coingecko` | CoinGecko | market_data | api | market_prices | `coingecko` | yes | no |
| `frankfurter` | Frankfurter FX | market_data | api | exchange_rates | `frankfurter` | yes | no |
| `rbi_dbie` | RBI Database on Indian Economy | economic | csv | economic_indicators | `rbi` | yes | no |
| `finpath_synthetic` | FinPath synthetic demo data | synthetic | synthetic | transactions, holdings, assets, liabilities, market_prices | `finpath-synthetic` | yes | yes |

`is_enabled` means the source is allowed to be selected. It does **not** mean a
live connection has been verified. Provider connection status is reported
separately by the market-data API and must never be inferred from this table.

## 2. Dataset types

| Dataset type | Canonical destination | Handler status |
| --- | --- | --- |
| `transactions` | `financial_transactions` | Implemented adapter (Phase 2) |
| `holdings` | `investment_instruments`, `investment_holdings` | Implemented (Phase 4) |
| `assets` | `assets` | Implemented (Phase 5) |
| `liabilities` | `liabilities` | Implemented (Phase 5) |
| `balances` | `financial_accounts.opening_balance` | Implemented (Phase 5) |
| `market_prices` | `market_prices`, `historical_market_prices` | Existing live service; bulk ingestion planned (Phase 6) |
| `exchange_rates` | `exchange_rates` | Existing live service; bulk ingestion planned (Phase 6) |
| `economic_indicators` | `economic_indicators` | Existing RBI service; batch integration planned (Phase 6) |

## 3. Provider details

### 3.1 Alpha Vantage

- Documentation: <https://www.alphavantage.co/documentation/>
- Authentication: API key from `ALPHA_VANTAGE_API_KEY`.
- Existing adapter: `backend/app/services/market_data/providers/alpha_vantage.py`.
- Supports equities, ETFs, FX, crypto, and historical series within the
  provider's documented plan limits.
- Free-tier quotas are limited and plan-dependent. FinPath must respect them;
  health checks are disabled by default to avoid spending quota.
- No API key is stored in PostgreSQL or exposed to the frontend.
- Licensing and redistribution terms must be reviewed before production use.

### 3.2 CoinGecko

- Documentation: <https://docs.coingecko.com/>
- Authentication: optional demo key from `COINGECKO_API_KEY`; keyless demo
  access exists with stricter limits.
- Existing adapter: `backend/app/services/market_data/providers/coingecko.py`.
- Crypto holdings require an explicit provider coin ID (for example `bitcoin`)
  rather than a bare ticker. The database enforces this for crypto instruments.
- Batched price requests are supported by the adapter where the provider
  allows them.
- Free/demo plan limits apply. Do not assume unlimited historical access.

### 3.3 Frankfurter

- Documentation: <https://frankfurter.dev/>
- Authentication: none required for the public API.
- Existing adapter: `backend/app/services/market_data/providers/exchange_rate.py`.
- Provides reference exchange rates, not tradable real-time quotes. Rates
  update a few times per day.
- Historical daily rates are available from the provider; bulk FX ingestion is
  planned for Phase 6.
- Used by `CurrencyConversionService` to value foreign-currency holdings in INR.

### 3.4 RBI Database on Indian Economy (DBIE)

- Portal: <https://data.rbi.org.in/>
- Existing adapter/service: `providers/rbi.py`,
  `services/rbi_ingestion.py`, `jobs/rbi_indicator_ingest.py`.
- Used for historical economic indicators from published datasets.
- **Not** a real-time stock-price API. Values are stored in
  `economic_indicators` with dataset ID, unit, frequency, observation date, and
  provider so they cannot be mistaken for market quotes.
- Ingestion is CSV/dataset based; it is not a general bank-account connection.

### 3.5 FinPath synthetic

- Generator: `packages/finpath_core/finpath_core/synthetic.py`.
- Produces deterministic users, accounts, transactions, assets, liabilities,
  optional holdings, and synthetic market prices.
- Synthetic market prices use `provider="finpath-synthetic"` and
  `is_synthetic=True`. They are never labelled as live provider data.
- Demo users use `@finpath.demo`; Phase 7 adds explicit `is_demo` database
  markers and an admin-only loader/reset workflow.
- The generator is pure: no network, database, or wall-clock reads.

## 4. Not integrated

The following are **not** connected and must not be shown as connected in the
frontend:

| Provider / ecosystem | Status | Notes |
| --- | --- | --- |
| Plaid sandbox | Not integrated | Would require provider agreement, credentials, and a sandbox test plan |
| Indian Account Aggregator (AA) | Not integrated | Requires RBI-regulated ecosystem participation, consent artefacts, and authorized participant arrangements |
| Direct bank APIs | Not integrated | No bank has authorized FinPath; do not scrape bank websites or collect real credentials |
| NSE/BSE real-time licensed data | Not integrated | Public endpoints are not a licence for redistribution; commercial licensing required |
| Mutual fund NAV history | Not integrated | Candidate for a future documented provider; do not fabricate NAV history |
| Broker APIs | Not integrated | Broker CSV parsing is wired to the backend via `POST /imports/holdings`; live broker APIs are a Phase 9 candidate |

## 5. Secret and configuration policy

- Secrets live only in environment variables or a secrets manager.
- `data_sources.config` is for non-secret defaults (delimiter, locale, symbol
  namespace, demo flags).
- `provider_config` is the operational extension for API providers (enablement,
  rate limits, last success/failure). It never stores API keys.
- Logs must redact authorization headers, query-string keys, and provider
  tokens.
- API responses must never include credentials.

## 6. Status semantics

| Status | Meaning |
| --- | --- |
| Catalog enabled | The source may be selected in an import flow |
| Provider configured | Required environment variables are present |
| Provider reachable | A health check succeeded; checks are opt-in because they consume quota |
| Data fresh | The latest stored observation is within the configured stale threshold |
| Demo | The source/records are synthetic and must be labelled as such |

A source is only "connected" when the provider is configured **and** a health
check or successful ingestion has been recorded. A catalog row alone is not a
connection.
