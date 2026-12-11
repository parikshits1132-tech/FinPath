# FinPath Dashboard Data Flow

```mermaid
flowchart TD
    subgraph Providers
        AV[Alpha Vantage] & TD[Twelve Data] & FH[Finnhub] & CG[CoinGecko] & AMFI[AMFI NAV] & FX[Frankfurter FX] & RBI[RBI DBIE CSV]
    end
    subgraph Ingestion
        AD[Provider adapters] --> N[Normalise + validate]
        N --> MP[(market_prices / historical<br/>exchange_rates / indicators)]
        SYN[Synthetic generator + loader] --> LED[(FinPath ledger<br/>accounts, tx, holdings)]
        IMP[Statement/holdings imports] --> LED
    end
    Providers --> AD
    LED --> VAL[Valuation engine<br/>investments._value_rows]
    MP --> VAL
    VAL --> NW[Net-worth snapshots<br/>cash + assets + investments − liabilities]
    VAL --> API[FastAPI<br/>/dashboard/* /investments/* /net-worth /market/*]
    NW --> API
    LED --> API
    API --> FE[React dashboard<br/>Arctic Blue]
```

## Endpoint → component map

| Endpoint | Consumer | Notes |
| --- | --- | --- |
| `GET /dashboard/overview?month=` | Dashboard KPI cards | income/expense/net (transfers excluded), latest snapshot totals, invested/unrealised, account totals (card outstanding separate) |
| `GET /dashboard/cash-flow` | Cash-flow chart | Monthly series, backend-computed |
| `GET /dashboard/net-worth` | Net-worth chart | Snapshot series incl. investments; estimated flags preserved |
| `GET /dashboard/investments` | Investment summary | Same payload as `/investments/portfolio` |
| `GET /dashboard/budgets?month=` | Budget card | Totals + per-category variance |
| `GET /dashboard/goals` | Goals card | Progress derived in goals service |
| `GET /dashboard/currency-exposure` | Currency exposure card | Original + INR values, rate provenance, % of financial assets |
| `/investments/portfolio|allocation|performance`, `/investments/holdings` | Investments page | Per-holding price/source/timestamp/status |
| `/market/overview|instruments|quotes|historical/{id}|mutual-funds|forex|crypto|providers/health` | Market views | Stored-data reads only; no provider calls |
| `/market-data/prices/refresh`, `/exchange-rates/refresh` | Refresh actions | Only write paths that call providers (quota-aware, retry/backoff) |

Frontend rule: components render backend numbers only — no client-side
financial accounting (formatting/percentages of already-computed values
excepted). Loading skeletons, empty states and stale/unavailable badges are
shared primitives (`ui/states`, `Badge`). Glass effects stay in navigation/
overlays per design system, not on data tables.
