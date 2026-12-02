# FinPath Frontend Design System

Status: describes the React + TypeScript + Vite frontend as extended in this
cycle. All figures come from the API; there are no hard-coded financial values.

## 1. Stack and constraints

- React 19, TypeScript, Vite 6, React Router 7.
- No UI framework, chart library, or state library is required; the design system
  is plain CSS with design tokens.
- Production builds run through Docker because local Windows builds are blocked
  by Application Control on Rollup's native binary.
- API base defaults to `/api/v1` behind the Vite proxy; override with
  `VITE_API_BASE`.

## 2. Design tokens (`src/styles.css`)

| Token | Meaning |
| --- | --- |
| `--bg` | App background |
| `--surface`, `--surface-muted` | Cards and inset surfaces |
| `--border` | Hairline borders |
| `--text`, `--muted` | Primary and secondary text |
| `--primary`, `--primary-dark`, `--primary-soft` | Brand teal |
| `--danger`, `--danger-soft` | Errors, over-budget, negative |
| `--warning`, `--warning-soft` | Attention states |
| `--success`, `--success-soft` | Positive states |
| `--credit`, `--debit` | Money direction |
| `--shadow` | Elevated card shadow |

Typography: Segoe UI / Inter / system stack, 15px base, tight heading tracking.

## 3. Layout

- `.shell` is a two-column grid: a dark sticky sidebar and a scrollable content
  area.
- The sidebar groups navigation into sections: **Overview**, **Plan & grow**,
  **Money**, **Data**.
- At `max-width: 900px` the shell collapses to one column and the sidebar becomes
  a horizontal, wrapping header; navigation remains reachable without a
  hamburger dependency.
- `.page` caps content at 1180px and stacks sections with consistent spacing.

## 4. Core components

| Class | Purpose |
| --- | --- |
| `.page-header` | Title, eyebrow, subtitle, page-level action |
| `.panel` | Bordered card with optional `.panel-header` |
| `.kpi-grid` / `.kpi-card` | Top-line metrics |
| `.stat-grid` / `.stat-card` | Compact metric summaries |
| `.account-grid` / `.account-card` | Account tiles |
| `.table` | Data tables with sticky-looking headers |
| `.badge` variants | Status pills (`badge-success`, `badge-warning`, `badge-danger`, `badge-neutral`) |
| `.progress` / `.progress-fill` | Budget and goal progress bars |
| `.empty-state` | Dashed empty container with a call to action |
| `.spinner` / `.centered` | Loading state |
| `.alert-error` | Page-level error banner |

### Money
`components/Money.tsx` renders INR with `Intl.NumberFormat("en-IN")`, negative
styling, and helpers `formatDate` / `formatMonth`. API money arrives as fixed
4-decimal strings and is formatted without re-parsing to float for display.

## 5. Pages

| Route | Page | Data |
| --- | --- | --- |
| `/dashboard` | Dashboard | accounts, transactions, cash flow, budgets, net worth, insights |
| `/net-worth` | Net worth | snapshots, trend, build action |
| `/reports` | Reports | `/analytics/cash-flow`, `/analytics/allocation` |
| `/goals` | Goals | `/goals` CRUD with derived projections |
| `/insights` | Insights | `/insights?month=…` with evidence |
| `/budgets` | Budgets | `/budgets` CRUD |
| `/accounts` | Accounts | `/accounts` CRUD |
| `/transactions` | Transactions | ledger browse, categorise, manual entry |
| `/portfolio` | Assets & liabilities | `/assets`, `/liabilities` |
| `/imports` | Import | multipart upload, batches, row-error resolution |
| `/login` | Login / register | `/auth/*` |

Every page follows the same lifecycle:
1. **Loading** — spinner in `.centered`.
2. **Error** — `.alert-error` with the API message.
3. **Empty** — `.empty-state` explaining what to do next.
4. **Data** — real values only.

## 6. Data honesty rules

- No demo or placeholder financial figures are rendered. Absent data shows an
  em-dash or an empty state, never a fabricated number.
- Derived values (progress, projections, insights) are labelled as estimates
  where relevant and never promise investment returns.
- The insights page always shows the provider (`finpath-deterministic`) and the
  data sources so users can see where observations came from.
- The allocation card states that investments are not yet modelled rather than
  showing a fake zero as if it were real.

## 7. Accessibility

- Semantic landmarks: `<aside>`, `<nav aria-label="Primary">`, `<main>`.
- Active navigation is conveyed by `NavLink` and the `nav-link-active` class.
- Form controls are wrapped in `<label>` with visible `<span>` labels.
- Progress bars expose `role="progressbar"` and `aria-valuenow`.
- Loading spinners carry `aria-label="Loading"` in the auth guard.
- Colour is never the only signal: badges include text, and amounts include
  `+`/`−`.
- Focus states use a visible outline on inputs; buttons remain keyboard reachable.

## 8. Responsiveness

- Sidebar collapses at 900px.
- KPI and panel grids fall to a single column at 900px; stat grids to two columns
  at 560px.
- Tables live in `.table-wrap` for horizontal scrolling on narrow screens.
- Charts are CSS bar charts sized with percentages, so they scale without a
  rendering library.

## 9. Extension guidance

- Add a page by creating `pages/XPage.tsx`, adding the route in `App.tsx`, and
  adding a section entry in `components/Layout.tsx`.
- Prefer existing tokens and classes; add new CSS at the end of `styles.css` in a
  clearly commented block.
- Keep all money as strings from the API and render through `Money`.
- Never introduce a fake default value to make a screen look populated.
