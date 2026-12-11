# FinPath Market Data Usage Map

Every provider FinPath consumes, mapped to the feature it powers.
Rule: providers supply **market values only**; FinPath owns holdings,
quantities and cost basis. No provider call originates from React.

| Provider | Data | Backend consumer | Stored in | Calculation | API | Dashboard surface | Refresh | Freshness / missing-data behaviour |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Alpha Vantage (`ALPHA_VANTAGE_API_KEY`) | Global quote (OHLCV), daily time series, crypto daily, FX daily | `AlphaVantageProvider` → `MarketDataService` | `market_prices`, `historical_market_prices` | qty×price (×FX) in valuation | `/market-data/prices/*`, `/investments/portfolio`, `/dashboard/investments` | Investments page prices/gain-loss, portfolio chart tooltips | Market refresh job (manual/scheduled, advisory-locked) | Validator labels >4h `stale`; EOD bars are not persisted as "live" latest; last valid price kept |
| Twelve Data (`TWELVE_DATA_API_KEY`) | Quote, time series, FX | `TwelveDataProvider` (key-gated rotation) | same | same valuation path | same | same (when key works) | same job | **2026-12-10: supplied key gets quota-backend HTTP 500/timeouts; public demo key returns 200 in 0.5s → regenerate key at twelvedata.com** |
| Finnhub (`FINNHUB_API_KEY`) | Quote, daily candles | `FinnhubProvider` (key-gated) | same | same | same | same | same job | Unix-ts candles; EOD labelled stale by validator |
| CoinGecko (`COINGECKO_API_KEY` optional) | Crypto spot by coin ID (never bare ticker) | `CoinGeckoProvider` | same | crypto leg of portfolio + net worth | `/investments/*`, `/market/crypto` | Investments crypto section, allocation | Refresh job | Unknown ticker rejected with guidance to record explicit coin ID; live status when fresh |
| Frankfurter (no key; optional `EXCHANGE_RATE_API_KEY`) | Daily reference FX vs EUR base → any pair via `from/to` | `ExchangeRateProvider` → `CurrencyConversionService` | `exchange_rates` | INR conversion of foreign holdings/assets (as-of rate) | `/market-data/exchange-rates/*`, `/dashboard/currency-exposure` | Currency exposure widget, investment INR equivalents | FX refresh endpoint/job | Missing pair → `fx_unavailable`, value excluded from INR totals, never invented. Host: `api.frankfurter.dev/v1` (old `.app` host 301→404, fixed) |
| AMFI (`AMFI_NAV_ENABLED=true`) | Daily NAV file (all schemes) | `AmfiProvider` (opt-in, downloads ~1.5 MB once/refresh) | `historical_market_prices` (daily obs) | Mutual-fund holdings valuation when priced | `/market/mutual-funds/{code}/nav`, portfolio | Investments mutual-fund section | Daily NAV sync window | NAV is EOD: `data_status=stale`, `daily` frequency — never "live". Portal host + header-driven columns |
| RBI DBIE (CSV download) | Economic indicators | `rbi_indicator_ingest` job / CSV ingestion service | `economic_indicators` | Context only — never personal balances | `/market-data/economic-indicators` | Economic insights/reports | Manual/scheduled file ingest | Dataset/unit/frequency/provenance stored per row; not a price feed |
| finpath-synthetic (generator) | Fictional instruments incl. USD ETF, monthly series | Demo loader (`seed_demo`) | same price tables, `provider=finpath-synthetic` | Demo valuations | same APIs, provider labelled | Demo dashboard | Re-seed | Always synthetic-labelled; `stale` latest status; never mixed with real provider rows (separate provider key) |

## Freshness contract (all widgets)

Every market-dependent figure carries: provider, market timestamp, retrieved
timestamp, currency, and status (`live|stale|unavailable|fx_unavailable`).
Reads never call providers and never fabricate: missing stored price → 404
with "refresh prices first"; unpriced holding → excluded from totals with
coverage counts (`priced_percent`, `unpriced_symbols`).
