# FinPath – Product Requirements Audit (Modules A–H)

> **Stages 3–4** of the FinPath audit. Each requirement lists its status, the source files /
> endpoints / tables that implement it, the tests that exercise it, and what remains.
>
> Status vocabulary: **COMPLETED · PARTIALLY COMPLETED · NOT IMPLEMENTED · FAILING · NOT YET DUE**
> "Not yet due" is used where the capability belongs to a documented post-MVP phase
> (`docs/later_scope.md`) and was never in scope for Sprints 1–5.

Legend for "Tables": physical PostgreSQL tables created by Alembic migrations `0001`–`0003`.

---

## Module A – Financial Data Ingestion

| Requirement | Status | Implementation & evidence | Remaining work |
|---|---|---|---|
| Manual transaction entry | COMPLETED | `POST /transactions`, `DELETE /transactions/{id}`; shared fingerprint allocation; `test_transactions_api.py` | — |
| CSV imports | COMPLETED | `POST /api/v1/imports`; `finpath_core/ingestion/bank_csv.py` | — |
| Excel imports | COMPLETED | `.xlsx` via `finpath_core/ingestion/excel.py` → canonical CSV → same parser; `test_excel_import.py` | Legacy binary `.xls` requires export to `.xlsx`/CSV |
| Bank statement imports | COMPLETED | `parse_bank_csv` (delimiter/encoding/header/date auto-detection) | More bank templates (config-driven) |
| Credit-card statement imports | **PARTIALLY COMPLETED** | Credit cards are a valid `account_type`; the flexible CSV parser can ingest many card CSVs, but there is **no dedicated card parser** or card-specific handling | Dedicated card parser/template |
| Broker transaction imports | **NOT IMPLEMENTED** | — | Depends on investment domain (Module E) |
| Mutual-fund portfolio imports | **NOT IMPLEMENTED** | — | Depends on Module E |
| Investment statement imports | **NOT IMPLEMENTED** | — | Depends on Module E |
| Supported PDF statement imports | **NOT IMPLEMENTED** | Deferred (`docs/later_scope.md`) | PDF text/table extraction |
| API-based integrations | **NOT IMPLEMENTED** | — | Provider abstraction (Part 7) |
| Scheduled data synchronization | **PARTIALLY COMPLETED** | Airflow DAG runs monthly internal jobs (`airflow/dags/finpath_monthly.py`), but no scheduled *external* sync | Ingest workers + schedules |
| Duplicate transaction detection | COMPLETED | SHA-256 fingerprint + `UNIQUE(user_id, fingerprint)`; `test_fingerprint_occurrence.py` | — |
| Column mapping | **PARTIALLY COMPLETED** | Automatic header-alias detection + `detected_columns` in `error_summary`; **no user-supplied mapping UI/API** | Persisted mapping + UI |
| Date and currency standardization | COMPLETED | 16+ date formats; currency pinned `INR` | FX for multi-currency (Part 7) |
| Debit and credit identification | COMPLETED | split columns / signed amount / Dr·Cr suffix | — |
| Account reconciliation | **PARTIALLY COMPLETED** | Per-account derived balances reconcile ledger vs opening balance; no statement-balance reconciliation report | Closing-balance reconciliation |
| Import error reporting | COMPLETED | `import_row_errors`; `GET /imports/{id}/errors`; `error_summary.by_code` | — |
| Manual correction of parsed records | COMPLETED | `POST /imports/{id}/errors/{error_id}/resolve` (`corrected`/`ignored`) | — |
| Account Aggregator (future) | NOT YET DUE | Deferred; must be treated as a regulated ecosystem, not a public API | Consent + compliance design |

**Module A verdict: PARTIALLY COMPLETED** — solid CSV-bank pipeline; manual entry, Excel,
card/broker/MF/PDF and API ingestion absent.

---

## Module B – Transaction Management

| Requirement | Status | Implementation & evidence | Remaining work |
|---|---|---|---|
| Income tracking | COMPLETED | `cash_flow` income buckets; category `kind='income'` | — |
| Expense tracking | COMPLETED | `cash_flow` expense buckets; `kind='expense'` | — |
| Transaction categorization | COMPLETED | manual (`PATCH`) + rule-based (`apply_rules`) | — |
| Custom categories | COMPLETED | `POST/PATCH/DELETE /categories`; system categories protected | — |
| Recurring transactions | **NOT IMPLEMENTED** | Deferred (`recurring_transactions` in `later_scope.md`) | Detection + model |
| Transfers between accounts | COMPLETED | `is_transfer` plus `transfer_group_id` pairing; excluded from income/expense/budget/savings; `test_transfers_api.py` | — |
| Merchant identification | **NOT IMPLEMENTED** | No `merchants` table; keyword matching only | Merchant extraction/normalisation |
| Transaction tagging | **NOT IMPLEMENTED** | No tags model | Tags/m2m |
| Monthly summaries | COMPLETED | `GET /cash-flow?month=`; dashboard | — |
| Annual summaries | **NOT IMPLEMENTED** | Month-only aggregation | Year aggregation / YoY (Module H) |
| Spending pattern analysis | **PARTIALLY COMPLETED** | Category breakdown + trend bars on dashboard | Trend/outlier analytics (Part 9) |

**Module B verdict: PARTIALLY COMPLETED.**

---

## Module C – Budget and Cash-Flow Intelligence

| Requirement | Status | Implementation & evidence | Remaining work |
|---|---|---|---|
| Monthly budgets | COMPLETED | `services/budgets.py`; `test_budgets_api.py` | — |
| Category-based budgets | COMPLETED | one budget per (category, month); expense-only enforced | — |
| Income-versus-expense analysis | COMPLETED | `cash_flow` income/expenses/net | — |
| Monthly cash flow | COMPLETED | `GET /cash-flow` | — |
| Savings rate | COMPLETED | `net/income` when income > 0 | — |
| Recurring expense monitoring | **NOT IMPLEMENTED** | — | Detection of recurring series |
| Subscription tracking | **NOT IMPLEMENTED** | — | Subscription model/detection |
| Spending alerts | **NOT IMPLEMENTED** | — | Threshold/alert engine |
| Budget variance analysis | COMPLETED | `budget_variance` (remaining/variance/%/over-budget) | — |
| Cash-flow forecasting | **NOT IMPLEMENTED** | — | Forecast service (deterministic) |

**Module C verdict: PARTIALLY COMPLETED** (core budgeting/cash-flow done; monitoring, alerts,
forecasting absent).

---

## Module D – Net Worth Management

| Requirement | Status | Implementation & evidence | Remaining work |
|---|---|---|---|
| Assets — bank/cash balances | COMPLETED | derived account balances; `split_account_balances` | — |
| Assets — stocks/MF/ETF | **NOT IMPLEMENTED** | No investment assets | Module E |
| Assets — FD / gold / real estate / other | COMPLETED | `assets.asset_class ∈ {cash, fixed_deposit, epf_ppf, real_estate, gold, other}` | — |
| Liabilities — home/personal/education/auto/other loans | COMPLETED | `liabilities.liability_type` | — |
| Liabilities — credit-card | COMPLETED | Credit cards live only in `financial_accounts`; `liabilities` CHECK forbids `credit_card` (no double count) | — |
| Total assets / total liabilities | COMPLETED | `compose_net_worth` | add investments term |
| Net worth | COMPLETED | `net_worth = (cash + assets) − (debt + liabilities)` | Target formula adds `investments_total` |
| Asset allocation | COMPLETED | `GET /analytics/allocation` slices by class with percentages; `ReportsPage.tsx`; investments term explicitly zero until Module E | — |
| Liability distribution | COMPLETED | `GET /analytics/allocation` slices by liability type and card debt | — |
| Historical net-worth growth | COMPLETED | `net_worth_trend` (change amount/percent); 12-month series | — |

**Module D verdict: PARTIALLY COMPLETED** — fully meets the Sprint-4 scope; the spec's
`investments_total` term and allocation/debt-distribution reports are outstanding.

---

## Module E – Investment Portfolio Intelligence

| Requirement | Status | Implementation & evidence | Remaining work |
|---|---|---|---|
| Equity / MF / ETF tracking | **NOT IMPLEMENTED** | No securities/holdings tables anywhere (grep-confirmed) | Full domain (Part 7) |
| Investment transaction history | **NOT IMPLEMENTED** | — | — |
| Purchase price / current valuation | **NOT IMPLEMENTED** | — | Cost basis + price history |
| Realized / unrealized gains | **NOT IMPLEMENTED** | — | FIFO/weighted-average engine |
| Portfolio allocation / asset-class exposure | **NOT IMPLEMENTED** | — | — |
| Dividend tracking | **NOT IMPLEMENTED** | — | — |
| Investment performance / portfolio comparisons | **NOT IMPLEMENTED** | — | XIRR/CAGR |
| Product boundary (no trade execution / advice) | N/A | No execution features exist | Preserve boundary |

**Module E verdict: NOT IMPLEMENTED.** Note: `backend/app/services/portfolio.py` is **not**
investment logic — it is non-market asset/liability CRUD. This is the single largest product gap.

---

## Module F – Financial Goals

| Requirement | Status | Implementation & evidence |
|---|---|---|
| Emergency fund / savings / retirement / education / home / debt-repayment goals | COMPLETED | `financial_goals` (migration `0005`, forced RLS); `services/goals.py`; `api/v1/goals.py` |
| Goal progress tracking | COMPLETED | Derived `progress_percent`, `remaining_amount`; `finpath_core.goals` |
| Monthly savings targets | COMPLETED | `monthly_contribution` field and projection |
| Projected completion dates | COMPLETED | Deterministic month maths; no date fabricated when contribution is zero |
| Scenario analysis | **PARTIALLY COMPLETED** | Flat-contribution projection only; compound-growth scenarios deferred until return methodology is approved |

**Module F verdict: COMPLETED** for deterministic goal tracking; compound-growth scenarios remain
explicitly out of scope.

---

## Module G – Financial Intelligence and AI

| Requirement | Status | Implementation & evidence |
|---|---|---|
| Monthly financial summaries | **PARTIALLY COMPLETED** | Deterministic cash-flow metrics plus `GET /insights` evidence bundle; no LLM narrative |
| Unusual spending identification | **PARTIALLY COMPLETED** | `spending_concentration_insight` and `spending_change_insight` flag concentration and month-over-month jumps |
| Expense trend analysis | **PARTIALLY COMPLETED** | Month-over-month category change insight; 12-month cash-flow series for charts |
| Budget recommendations | **PARTIALLY COMPLETED** | `budget_insights` flag over-limit and near-limit categories |
| Savings opportunity identification | **PARTIALLY COMPLETED** | `savings_insight` reports strong/thin/deficit savings rate |
| Cash-flow insights | COMPLETED | `savings_insight` plus cash-flow series |
| Portfolio allocation explanations | **PARTIALLY COMPLETED** | Allocation endpoint and report; investment holdings not modelled |
| Net-worth change explanations | COMPLETED | `net_worth_insight` compares the latest two snapshots |
| Natural-language financial queries | **NOT IMPLEMENTED** | Deferred; requires grounded query layer |
| Financial report summarization | **NOT IMPLEMENTED** | Deferred; compute-first narration not yet enabled |

**Module G verdict: PARTIALLY COMPLETED** — deterministic, evidence-backed insights are live and
grounded in the user's own records. No LLM is called; narration remains future work under the
compute-first guardrails in `FINPATH_AI_ARCHITECTURE.md`.

---

## Module H – Reports and Dashboards

| Requirement | Status | Implementation & evidence | Remaining work |
|---|---|---|---|
| Financial health dashboard | COMPLETED | `DashboardPage.tsx` (net worth, spend, budgets, trend, recent tx, exports) | — |
| Income and expense reports | COMPLETED | cash-flow page + `cash-flow` API | annual view |
| Monthly cash flow | COMPLETED | `GET /cash-flow` | — |
| Net-worth trends | COMPLETED | `NetWorthPage.tsx`; 12-month series + `net-worth.csv` | — |
| Portfolio performance | **NOT IMPLEMENTED** | Module E absent | — |
| Asset allocation | COMPLETED | `GET /analytics/allocation` with percentages; `ReportsPage.tsx` | investments term pending Module E |
| Debt analysis | COMPLETED | `GET /analytics/allocation` liability slices incl. card debt | — |
| Savings performance | COMPLETED | savings-rate KPI | — |
| Goal progress | COMPLETED | `GoalsPage.tsx`; `GET /goals` projections | — |
| Year-over-year comparisons | **NOT IMPLEMENTED** | month-only | YoY report |
| CSV export | COMPLETED | 6 CSV endpoints (`services/exports.py`) | — |
| Excel export | **NOT IMPLEMENTED** | CSV only | xlsx export |
| PDF reports | **NOT IMPLEMENTED** | — | report renderer |
| Cross-surface metric consistency | **PARTIALLY COMPLETED** | All money math flows through `finpath_core` + the same services, so API/CSV agree today; needs a guard test once AI/reports are added | Consistency test |

**Module H verdict: PARTIALLY COMPLETED.**

---

# Part 4 – Financial accounting & data-correctness audit

| # | Area | Verdict | Evidence & reasoning |
|---|---|---|---|
| 4.1 | **Account balances** — `opening_balance + Σcredit − Σdebit` | **CORRECT** | `services/accounts._totals_by_account` uses `case(direction=='credit', +amount else −amount)`; `services/networth._account_balances_as_of` uses the same sign convention; `amount > 0` CHECK enforces one signed convention. Covered by `test_accounts_api.py`, `test_mvp_acceptance.py` (derived_balance `126550.5000`). |
| 4.2 | **Credit-card accounting** — single source of truth | **CORRECT** | Cards only in `financial_accounts` (`account_type='credit_card'`); `liabilities` CHECK forbids `credit_card` → a card balance can only reach `accounts_debt_total`, never `liabilities_total`. Purchases/payments/refunds are ordinary debit/credit rows on the card account; outstanding = `opening_balance + Σcredit − Σdebit` (negative ⇒ debt). |
| 4.3 | **Transfers** — balances affected; excluded from income/expense, cash-flow, budget, savings-rate; **source/destination linkage** | **PARTIALLY CORRECT** | Exclusion is correct in all five places (`transactions.list_transactions`, `cash_flow`, `budgets._spent_by_category`, `networth` balance derivation keeps both legs, `savings_rate` uses income/expense only). **Gap**: no source↔destination linkage — transfers carry a boolean only, so there is no counterpart reconciliation. |
| 4.4 | **Deduplication** with occurrence counters; re-import idempotency | **CORRECT** | `fingerprint_occurrence_key` + per-batch `Counter` assign `occurrence_index`; SHA-256 over the canonical tuple; `UNIQUE(user_id, fingerprint)`; re-import re-computes identical fingerprints → all rows skipped. Covered by `test_fingerprint_occurrence.py`. Two genuine ₹200 same-day rows are retained (index 0 and 1). |
| 4.5 | **Net worth** — `(cash + assets + investments) − (debt + liabilities)`; negatives = debt; no CC/investment double count; consistent valuation dates; FX | **PARTIALLY CORRECT** | `split_account_balances` sends negative balances to debt; `compose_net_worth` composes four totals; **no `investments_total` term yet** (Module E absent); assets use latest valuation ≤ month-end and liabilities latest outstanding ≤ month-end (consistent dates); **INR-only, no FX**. Historical snapshots are forward-only from real data — never invented. |
| 4.6 | **Investment accounting** (multiple buys, partial sales, quantity, cost basis FIFO/W-A, realized/unrealized, dividends, fees, corporate actions, price history, valuation, FX) | **NOT IMPLEMENTED** | No investment domain. The cost-basis methodology (recommend weighted-average for Indian MF, FIFO for equity with corporate-action adjustment) must be defined *before* implementation — captured in the roadmap. |

**Cross-cutting**: all authoritative money is `Decimal`/`NUMERIC(18,4)` and quantised via
`quantize_inr`; computations are pure and reproducible in `finpath_core`. No float money paths
were found. No cross-user data access was found (RLS + service filters).

---

# Part 5 – Synthetic data generator audit

| Target | Status | Evidence |
|---|---|---|
| 100–1,000 users; 12–24 months | **PARTIALLY COMPLETED** | `finpath_core/synthetic.py` is deterministic/seeded; `scripts/seed.ps1` defaults to 100 users / 12 months |
| Salary, freelance, rent, groceries, utilities, credit-card tx, EMIs, bank transfers, subscriptions | COMPLETED | Generated transaction categories in `synthetic.py` |
| Mutual-fund investments, stock buys/sells, fixed deposits, insurance, dividends, historical market prices, monthly portfolio valuations | **NOT IMPLEMENTED** | No investment/market data generated (grep-confirmed); FD only as an asset valuation |
| Missing/incorrect/duplicate records, invalid dates/amounts | **PARTIALLY COMPLETED** | Dedup path exists; generator defect-injection (Part 5) not implemented |
| Reproducible scenarios + consistency tests | **PARTIALLY COMPLETED** | Determinism by seed; `test_synthetic.py` exists; no financial-consistency invariants test |

**Part 5 verdict: PARTIALLY COMPLETED.**

---

# Part 6 – Ingestion architecture audit

The recommended pipeline (Source → Upload → Import Batch → Raw Storage → Parser → Normalization →
Validation → Dedup → Standardized Records → PostgreSQL) is **implemented for CSV bank statements**:
`process_import` covers batch creation, raw archive, parse, fingerprint/dedup, classification,
insert, Parquet snapshot and per-row errors. Original files + `file_sha256` are retained
(auditability). Long-running imports are **synchronous** today (no background worker).
Separate workflows for Excel / credit-card / broker / MF / PDF / market-data ingestion are
**missing** (Part 6), consistent with Module A.

---

# Part 7 – Investment & market-data audit

**NOT IMPLEMENTED.** No investment accounts, securities, holdings, prices, exchange rates,
portfolio snapshots, dividends or corporate actions exist. Provider evaluation (Alpha Vantage,
CoinGecko, RBI DBIE, FX providers) has not been performed; provider abstraction and price
provenance (source, timestamp, currency, retrieval time) are roadmap items.
