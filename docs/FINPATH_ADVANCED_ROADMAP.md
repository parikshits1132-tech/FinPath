# FinPath – Advanced Roadmap

> **Stage 7** of the FinPath audit. A dependency-aware plan to evolve the current MVP into the
> complete Personal Finance, Net-Worth and Investment-Intelligence platform described in the
> product requirements.
>
> Sequencing follows the spec's priority list, **adjusted by audit findings**: the current
> foundation (auth, RLS, accounts, ledger, budgets, net worth, dbt/Airflow/GE, exports) is solid,
> so the highest-value work is (a) closing the accounting-correctness gap in transfers, then
> (b) expanding ingestion, then (c) building the investment domain, then (d) market data, then
> (e) analytics/AI/goals, and only last the scale/streaming infrastructure.

---

## 1. Missing modules & capabilities (from the audit)

| Area | Current state | Gap |
|---|---|---|
| Transfer linkage | boolean `is_transfer` only | No source↔destination pairing/reconciliation |
| Ingestion | CSV bank only | Excel, credit-card, broker, MF, PDF, API; column-mapping UI |
| Manual entry | none | `POST/DELETE /transactions` |
| Investments | absent | Securities, holdings, transactions, prices, gains, dividends |
| Market data | absent | Provider abstraction + price/FX history |
| Goals | absent | Goals + projections + scenarios |
| AI | absent | Grounded NL queries, summaries, explanations |
| Analytics | month-only | YoY, forecasts, subscriptions, merchant/recurring detection |
| Reports | CSV only | Excel/PDF, allocation, debt distribution, portfolio performance |
| Multi-currency | INR-only | FX conversion |
| Security/ops | RLS + auth | Rate limiting, audit log, OpenTelemetry, vuln scanning |
| Streaming | none | Kafka/Debezium/ClickHouse (advanced demo only) |
| Family edition | single-user | Households, roles, shared resources |

---

## 2. Prioritised implementation sequence

Priority order per Part 18 Stage 7, adjusted:

1. **Accounting correctness** — transfer source/destination linkage. *(done in this audit cycle —
   see §5.)*
2. **Ingestion completeness** — manual entry; Excel parser; credit-card statement parser;
   import column mapping; background import worker.
3. **Investment portfolio intelligence** — data models + cost-basis gains engine + holdings.
4. **Market data integration** — provider abstraction, price history, FX rates.
5. **Advanced analytics & historical reporting** — YoY, forecasts, subscriptions, allocation.
6. **Financial goals & planning.**
7. **Grounded AI financial intelligence** (compute-first).
8. **Family edition & workspace enhancements.**
9. **CDC / real-time demonstration** (Kafka/Redpanda + Debezium + ClickHouse).
10. **Production-scale infrastructure** (K8s/Terraform/Redis/OTel).

Each item follows the Part-18 Stage-8 loop: explain → inspect → design → implement → test → run →
fix → document → report.

---

## 3. Detailed roadmap items

### R1 — Transfer source/destination linkage  *(Priority 1 — implemented)*
- **Requirement**: Part 4.3 — transfers must be linked source↔destination while remaining excluded
  from income/expense/budget/savings.
- **Design**: add a nullable `transfer_group_id UUID` (+ index) to `financial_transactions`; both
  legs of a transfer share one group id; a `link_transfers` service pairs a debit leg with a
  matching credit leg (equal amount, different accounts, within a tolerance window); a
  reconciliation endpoint + surfacing in reads/CSV.
- **Dependencies**: none.
- **Acceptance criteria**: pairing sets both legs' `transfer_group_id`; unpaired transfers remain
  excluded from totals; amounts stay Decimal; existing data untouched; new tests pass.
- **Complexity**: Low–Medium. **Risk**: low (additive, nullable).

### R2 — Ingestion completeness  *(Priority 2 — in progress)*
- Manual transaction entry: `POST /transactions`, `DELETE /transactions/{id}` (respecting
  fingerprint generation for manual rows). *(implemented — see §5.)*
- Excel parser: `.xlsx` is converted to canonical CSV and fed through the same parser, so aliases and
  error codes stay identical (`openpyxl`). *(implemented — see §5.)*
- Credit-card statement parser: card-specific templates (outstanding, purchases, payments,
  refunds) on top of the flexible CSV core. *(registry alias present; dedicated template next)*
- Column-mapping API/UI persisting a mapping per account/institution.
- Background import worker so `POST /imports` returns fast for large files.
- **Dependencies**: R1 (transfer flagging interplay). **Complexity**: Medium. **Risk**: Medium.

### R3 — Investment portfolio intelligence  *(Priority 3 — foundation only)*
- Models: `investment_accounts`, `securities`, `investment_transactions`, `investment_holdings`,
  `market_prices`, `portfolio_snapshots`, `dividends`.
- Cost-basis methodology (define first): **weighted-average for mutual funds, FIFO for equities**
  with corporate-action adjustment; realized vs unrealized gains; Decimal throughout.
- Net-worth integration: add `investments_total` to `compose_net_worth` and snapshots (careful not
  to double-count assets already recorded as `assets`).
- **Current status**: allocation analytics expose `investments_total = 0` with an explicit note;
  goal projections are deterministic. No holdings model, cost basis, or returns engine yet.
- **Dependencies**: R2 (broker/MF imports), R4 (prices). **Complexity**: High. **Risk**: Medium.

### R4 — Market-data integration  *(Priority 4)*
- Provider-abstraction interface + one primary provider (e.g. AMFI NAV for Indian MFs; Alpha
  Vantage / CoinGecko for equity/crypto; RBI/exchange-rate provider for FX).
- **Must verify before selection**: availability, free/paid limits, instrument coverage, request
  limits, freshness, historical depth, **commercial-use licensing**. Free tiers do **not** include
  licensed real-time NSE/BSE data.
- Persist price provenance: source, price timestamp, currency, retrieval timestamp.
- **Dependencies**: R3. **Complexity**: Medium–High. **Risk**: High (licensing/rate limits).

### R5 — Advanced analytics & historical reporting  *(Priority 5 — in progress)*
- YoY comparisons, income/expense trends, cash-flow forecasting, subscription & recurring-expense
  detection, asset-allocation & debt-distribution reports.
- Extend dbt marts: `fact_transactions`, `dim_user`, `dim_account`, `dim_asset`, `dim_category`,
  plus `fact_portfolio_valuation` / `fact_investment_performance` when R3/R4 land; add `dbt test`.
- **Current status**: transfer-aware monthly cash-flow series and asset/liability allocation
  endpoints and Reports page shipped. YoY, forecasts, and recurring detection remain.
- **Dependencies**: R3/R4 for portfolio analytics. **Complexity**: Medium.

### R6 — Financial goals & planning  *(Priority 6 — implemented, no compound growth)*
- `financial_goals` model; progress tracking; monthly savings targets; projected completion dates;
  deterministic scenario analysis (Decimal).
- **Current status**: full CRUD with derived progress and completion projections. Projections assume
  a flat monthly contribution and explicitly report no date when the contribution is zero; compound
  growth is deferred until return methodology is approved.
- **Dependencies**: R5 (savings-rate series). **Complexity**: Medium.

### R7 — Grounded AI financial intelligence  *(Priority 7 — deterministic foundation shipped)*
- FastAPI AI endpoint → auth → workspace authorization → intent detection → **deterministic
  analytics (source of truth)** → verified metrics → LLM → response validation → final answer.
- **Hard constraints**: LLM never computes authoritative values; never invents figures; never
  crosses users; include evidence/assumptions; transparent "data unavailable"; no personalised
  investment advice; store insight metadata + generation timestamp.
- **Current status**: deterministic insight rules, an evidence contract, `GET /insights`, and UI
  attribution are live. No LLM call is made; narration remains future work.
- OpenAI-compatible API + evaluate open-source models. **Complexity**: High. **Risk**: Medium
  (hallucination guardrails).

### R8 — Family edition & workspace  *(Priority 8)*
- Household/membership model, roles/permissions, resource ownership, shared goals.
- **Constraint**: a family workspace must not blindly share every record with every member.
- **Complexity**: High. **Risk**: High (authz redesign).

### R9 — CDC / real-time demonstration  *(Priority 9 — advanced)*
- Kafka/Redpanda + Debezium CDC + ClickHouse sink for the live ₹2,499 purchase demo.
- Stable event ids, idempotent processing, duplicate/retry/replay handling, schema versioning,
  ordering where required, monitoring.
- **Do not** introduce Kafka into ordinary application flows; the batch pipeline remains primary.
- **Complexity**: High. **Risk**: Medium–High.

### R10 — Production-scale infrastructure  *(Priority 10)*
- Kubernetes/Terraform, Redis (where justified), OpenTelemetry, audit logging, rate limiting,
  dependency-vulnerability scanning, backups/restore, retention.
- **Complexity**: High. **Risk**: Medium.

---

## 4. Technology decisions

| Concern | Decision | Justification |
|---|---|---|
| Money | `Decimal` + `NUMERIC(18,4)` + `quantize_inr` (retain) | Deterministic, auditable |
| Migrations | Alembic (retain) | Mandated; preserve existing data |
| Ingestion core | pure `finpath_core` parsers (retain/extend) | Reusable by batch and future streaming |
| Excel parsing | add `openpyxl` (or `python-calamine`) | Required for Excel imports (Part 6) |
| Analytics | dbt Core on PostgreSQL (retain), Postgres marts | Sufficient until scale justifies warehouse |
| Orchestration | Airflow for **scheduled** jobs only (retain) | Never for synchronous API ops |
| DQ | Great Expectations (retain) + `dbt test` | Two complementary gates |
| Market data | provider abstraction (interface first, vendor second) | Avoid vendor lock-in; licensing |
| AI | compute-first, LLM-narrates-only | Never fabricate financial values |
| Streaming | Kafka/Debezium/ClickHouse **only** for the demo | No concrete requirement yet |
| Frontend | add vitest + RTL | Currently untested |

---

## 5. Progress in this audit cycle

- **R1 — Transfer source/destination linkage**: implemented (migration + service + endpoint +
  tests). See [`SPRINT_COMPLETION_REPORT.md`](./SPRINT_COMPLETION_REPORT.md) and the final report
  matrices for evidence.
- **R2 — Ingestion completeness (manual entry)**: implemented `POST /transactions` and
  `DELETE /transactions/{id}`. `create_transaction` validates the owned/active account and optional
  category, derives `description_clean`, and allocates a unique fingerprint via the shared
  `next_free_fingerprint` helper (extracted from the import correction path) so manual rows never
  collide with imported rows. `delete_transaction` unlinks a paired transfer counterpart before
  deletion so no dangling `transfer_group_id` remains. 6 new API tests; full suite **88 passed**,
  ruff/mypy clean.
- **R2 — Excel ingestion**: `.xlsx` workbooks are converted to canonical CSV in
  `finpath_core.ingestion.excel` and parsed by the existing bank-CSV core, so column aliases, date
  formats, and row-error codes are shared. `openpyxl` added; object-store content type follows the
  extension. 1 unit test + 1 API test.
- **R5/R6/R7 foundations**:
  - `GET /analytics/cash-flow` (transfer-aware monthly series) and `GET /analytics/allocation`
    (asset/liability composition with explicit `investments_total = 0`).
  - `financial_goals` table (migration `0005`, forced RLS) plus CRUD and deterministic progress
    projections in `finpath_core.goals`.
  - Deterministic, evidence-backed insights in `finpath_core.insights` exposed via
    `GET /insights`.
  - Frontend: sectioned navigation, Insights, Reports, and Goals pages, dashboard insight strip, all
    driven by real API data with loading/empty/error states.
- **Verification**: full backend suite **103 passed**; `ruff` and `mypy --strict` clean; frontend
  production build passes in Docker.
- **New architecture docs**: `FINPATH_ADVANCED_ARCHITECTURE.md`, `FINPATH_DATABASE_ERD.md`,
  `FINPATH_DATA_ENGINEERING_ARCHITECTURE.md`, `FINPATH_AI_ARCHITECTURE.md`,
  `FINPATH_FRONTEND_DESIGN_SYSTEM.md`.

---

## 6. Risks & blockers (see also Part 19-E of the final report)

- **Data licensing** for market data (real-time NSE/BSE is not free) — must be resolved before R4.
- **Account Aggregator** is a regulated ecosystem; needs partner + consent + compliance, not a
  public API integration.
- **Family-edition authz** is a redesign, not an add-on; do not over-share records.
- **Double-counting** when investments are added to net worth alongside `assets` — needs a clear
  ownership rule (investments tracked in the investment domain only).
- **AI hallucination** — enforce compute-first architecture and response validation.
- **Docker/WSL2 RAM** — advanced infra (Kafka+ClickHouse+K8s) must stay behind opt-in profiles.

---

## 7. Acceptance criteria (roll-up)

- Money correctness: all new calculation paths use `Decimal`, are pure/tested, and reconcile with
  the existing ledger.
- Isolation: no new feature may read another user's rows (RLS + service filters + tests).
- Backward compatibility: additive migrations only; existing data preserved.
- Each feature ships with tests that fail before and pass after, plus doc updates.
- Advanced infra is introduced only behind an explicit profile with a written justification.
