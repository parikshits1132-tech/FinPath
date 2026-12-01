# FinPath AI Architecture

Status: deterministic insights are implemented; LLM narration is a future,
strictly bounded layer. No LLM figures are ever authoritative.

## 1. Position

FinPath is **compute-first**. Financial facts are produced by deterministic code
from the user's own ledgers, budgets, and snapshots. Any language model is a
presentation layer that may rewrite already-computed facts into friendlier prose.
It must never calculate, guess, or invent a balance, return, or projection.

This ordering is a safety property, not a preference:

```
stored data → deterministic metrics → insight rules → (optional) narration → UI
                                   ▲
                     the only place numbers are born
```

## 2. Implemented: deterministic insights

### Pure rules — `finpath_core.insights`
Pure functions with no I/O:
- `savings_insight(income, expenses, savings_rate)`
- `budget_insights([BudgetSnapshot])`
- `spending_concentration_insight(category_totals, total_expenses)`
- `spending_change_insight(current, previous, minimum_delta)`
- `net_worth_insight(current, previous, change, percent)`

Each returns an `Insight` with:
- stable `key` (e.g. `budget.over.Groceries`),
- `category`, `severity` (`positive` / `info` / `warning`),
- `title`, human-readable `message`,
- `evidence`: a map of the exact numbers used.

### Composition — `backend/app/services/insights.py`
`build_insights(session, user_id, period_month)`:
1. Reads the month's cash flow and the previous month's cash flow.
2. Reads budgets for the month.
3. Reads the last two net-worth snapshots.
4. Runs the pure rules.
5. Sorts warnings first, then positive, then info; ties by key.
6. Returns a bundle with `provider = "finpath-deterministic"`,
   `data_sources`, and `generated_at`.

### API — `GET /api/v1/insights?month=YYYY-MM-01`
- Month must be the first day of a month (422 otherwise).
- Scoped by the authenticated user and RLS.
- Returns an empty-insight bundle with a `savings.no-income` observation when the
  user has no activity, rather than inventing data.

## 3. Evidence contract

Every insight must carry enough evidence to verify it independently. Examples:

```json
{
  "key": "budget.over.Groceries",
  "severity": "warning",
  "title": "Groceries is over budget",
  "message": "Spending is 138% of the monthly limit. Review transactions in this category before adding more spend.",
  "evidence": {
    "category": "Groceries",
    "limit": "40000.0000",
    "spent": "55000.0000",
    "percent_used": "137.50"
  }
}
```

Rules for evidence:
- Values are strings derived from `Decimal` or deterministic counts.
- No value may be produced by a model.
- Keys are stable so the UI can label them and tests can assert them.

## 4. Grounding requirements for future narration

If an LLM narration layer is added, it must satisfy all of the following:

1. **Input is a closed evidence set.** The model receives only the computed
   insight objects and their evidence, plus neutral tone instructions. It does
   not receive raw statements unless explicitly approved.
2. **No new numbers.** The output is rejected if it contains a numeric token that
   is not present in the supplied evidence.
3. **No advice beyond scope.** The model may not recommend specific securities,
   promise returns, or provide tax/legal advice.
4. **Deterministic fallback.** If validation fails or the model is unavailable,
   the deterministic `message` is shown unchanged.
5. **Attribution.** The UI always names the provider and marks narrated text as a
   summary of computed facts.
6. **Per-user isolation.** Prompts contain one user's data only; no cross-user
   context, no shared cache keyed without `user_id`.

A validator should parse numbers from the candidate text and confirm each is a
substring/normalised match of an allowed evidence value. Any mismatch discards the
narration.

## 5. Not permitted

- LLM-generated balances, net worth, returns, or projections.
- Cross-user benchmarking or pooled prompts.
- Sending raw bank statements or PII to a third-party model without explicit,
  informed consent and a data-processing agreement.
- Using a model as the source of truth for any figure displayed in the UI.

## 6. Current AI surface in the product

- `GET /api/v1/insights` — deterministic bundle.
- Frontend `InsightsPage` and the dashboard "What stands out" panel — display
  provider, sources, and per-insight evidence.
- No chat, no model calls, no external AI dependency.

## 7. Verification

- Unit tests assert rule thresholds and evidence values.
- API tests assert isolation (a second user sees only their own/empty metrics)
  and month validation.
- All monetary values remain `Decimal`; insight evidence is serialised as strings.
