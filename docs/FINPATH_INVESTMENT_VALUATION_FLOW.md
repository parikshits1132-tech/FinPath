# FinPath Investment Valuation Flow

One valuation engine (`app/services/investments.py::_value_rows`) feeds the
portfolio API, allocation, performance, dashboard aggregates, currency
exposure and net-worth snapshots. No other component computes market values.

```mermaid
flowchart TD
    H[InvestmentHolding<br/>qty + avg cost, FinPath-owned] --> VR[_value_rows as_of]
    I[Instrument<br/>symbol/type/provider/ccy] --> VR
    MP[(market_prices latest)] --> LP[_latest_prices as_of]
    HP[(historical_market_prices)] --> LP
    LP --> VR
    FX[(exchange_rates ≤ as_of)] --> VR
    VR --> PV[PortfolioValuation<br/>per-holding + totals]
    VR --> EX[Currency exposure buckets]
    VR --> NW[Net-worth snapshots<br/>investments_total]
    PV --> API1[/investments/portfolio + /dashboard/investments]
    NW --> API2[/net-worth + /dashboard/overview]
```

## Per-holding math (Decimal throughout)

- `cost_basis = quantity × average_cost_per_unit` (+ FX if cost ccy ≠ INR)
- `market_value = quantity × latest price on/before as_of` — from
  `market_prices` when its timestamp ≤ as_of, else latest
  `historical_market_prices` observation ≤ as_of (fixed 2026-12: the history
  query previously ANDed per-instrument conditions and returned nothing for
  multi-holding portfolios).
- `market_value_inr = market_value × rate(price_ccy→INR, as_of)`
- `unrealised_gain_inr = market_value_inr − cost_basis_inr`

## Missing-data semantics (never zero)

| Situation | Result |
| --- | --- |
| No stored price | `market_price=None`, status `unavailable`, excluded from totals, listed in coverage/unpriced |
| Price older than stale threshold (4h) or provider-flagged stale | status `stale`, value still shown with timestamp |
| Price present, no FX rate | status `fx_unavailable`, `market_value_inr=None` |
| No holdings | totals `0` (empty portfolio is a real zero) |

## Historical valuation limits (honest labelling)

`performance` estimates history as **current quantities** × historical
prices/FX and is flagged `is_estimate`. FinPath does not reconstruct
historical holdings from transactions yet, so backtests/rebalance
simulations carry the same caveat. Realised gains are not computed (no
sale-lot ledger); only unrealised gain vs average cost is reported.

Provider freshness: stored prices keep provider + retrieved/market
timestamps end-to-end (HoldingValuation exposes all three plus status);
the refresh job keeps the last valid price on provider failure.
