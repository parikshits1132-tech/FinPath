# FinPath Frontend Audit & Conversion Status

**Repository:** `D:\Parikshit\FinPath/frontend`
**Last updated:** 17 Dec 2026
**Status:** Stitch prototype conversion complete for the auth screens, application shell and Overview dashboard; remaining module pages run inside the new shell using the shared token set (legacy `ui-*` component styles retained and mapped onto the prototype tokens).

---

## 1. Technology Stack (verified from `package.json`)

| Layer | Dependency | Version | Notes |
|-------|-----------|---------|-------|
| Framework | React / React DOM | 19.0.0 | Strict mode entry in `src/main.tsx` |
| Build | Vite | 6.0.0 | ESM `postcss.config.js` (Tailwind v3 + autoprefixer) |
| Styling | Tailwind CSS | 3.4.19 | `tailwind.config.ts` mirrors prototype tokens; `@tailwind` directives live in `src/styles/ui.css` |
| Tokens | CSS variables | — | `src/styles/tokens.css` (prototype palette + legacy aliases) |
| Glass & motion | CSS keyframes/utilities | — | `src/styles/glass.css` (`.liquid-glass`, `.glass-surface`, `.glass-dark-preview`, hatching, sweeps, reduced-motion) |
| Routing | react-router-dom | 7.1.0 | Lazy routes in `src/App.tsx` |
| Data fetching | @tanstack/react-query | 5.108.4 | Shared `AppProviders` query client |
| Forms | react-hook-form + zod | 7.92.0 / 4.6.7 | Auth forms fully validated |
| Animation | framer-motion | 14.14.0 | Route transitions, active pill `layoutId`, reduced-motion aware |
| Icons | lucide-react | 1.85.0 | No icon font / Material Symbols |
| Fonts | @fontsource/inter, @fontsource/spline-sans-mono | 5.x | Self-hosted via `src/main.tsx`; no runtime Google Fonts |
| Primitives | Radix UI | — | dialog, dropdown-menu, popover, slot, tabs, tooltip |
| Notifications | sonner | 2.0.8 | Toasts styled for the app |
| Testing | vitest + @testing-library/react + jsdom | 5.1.2 | 4 test files, 13 tests |

**API client:** `src/api.ts` — thin `fetch` wrapper with bearer token, 401 refresh, `ApiError`, typed helpers, base `/api/v1`.
**Auth:** `src/auth.tsx` — `useAuth()` provider backed by backend `/auth/login` and `/auth/register`.
**Theme:** `src/lib/theme.ts` — shared `useTheme()` toggling the `dark` class on `<html>` and persisting `finpath.theme`.

---

## 2. Pages & Routes

| Route | Page | Status |
|-------|------|--------|
| `/login` | `pages/auth/LoginPage.tsx` | Prototype-faithful; real login, 401 shake, 423 locked, network/offline banner, preview state pills |
| `/create-account` | `pages/auth/CreateAccountPage.tsx` | Prototype-faithful; real register, duplicate-email handling, client-side OTP step, onboarding preferences |
| `/reset-password` | `pages/auth/ResetPasswordPage.tsx` | Prototype-faithful; email validation, sent state, expired-preview state |
| `/` → `/dashboard` | `pages/DashboardPage.tsx` | Rewritten to prototype bento layout mapped to real backend data |
| `/accounts` | `pages/AccountsPage.tsx` | Existing module inside new shell |
| `/transactions` | `pages/TransactionsPage.tsx` | Existing module inside new shell |
| `/budgets` | `pages/BudgetsPage.tsx` | Existing module inside new shell |
| `/investments` | `pages/InvestmentsPage.tsx` | Existing module inside new shell |
| `/market` | `pages/MarketOverviewPage.tsx` | Market overview backed by `/market/*` endpoints |
| `/portfolio` | `pages/PortfolioPage.tsx` | Existing module inside new shell |
| `/net-worth` | `pages/NetWorthPage.tsx` | Existing module inside new shell |
| `/goals` | `pages/GoalsPage.tsx` | Existing module inside new shell |
| `/insights` | `pages/InsightsPage.tsx` | Deterministic backend observations |
| `/reports` | `pages/ReportsPage.tsx` | Existing module inside new shell |
| `/imports` | `pages/ImportPage.tsx` | Existing module inside new shell |
| `/settings` | `pages/SettingsPage.tsx` | Existing module inside new shell |

Not present in the prototype-driven app: conversational AI chat, CSV export module, user profile editor (only notification/preferences entry points exist).

---

## 3. Design Tokens & Shared Foundation

- **Palette:** canvas `#EEF2F6`, shell `#F6F8FB`, primary `#1F54E0`, accent blue `#2F6BFF`, cyan `#27D3E6`, lime `#7BE35A`, green `#22C55E`, pink `#FF4D8D`, orange `#FF9F43`, tooltip surface `#0B0F1A` with lime highlight, plus light/dark surface, outline, error, warning and success roles from the prototype Tailwind config.
- **Radii:** `sm=8px`, base `14px`, `md=16px`, `lg=20px`, `xl=24px`, `2xl=32px`, `full`.
- **Spacing:** `gutter-xs=4px`, `gutter-sm=8px`, `gutter-md=12px`, `gutter-lg=16px`, `gutter-xl=20px`, `card-pad=24px`, `shell-pad=32px`, `target-min=44px`.
- **Typography:** Inter display/headline/title/body/label, Spline Sans Mono for code chips; tabular numerals on all figures; INR via `src/lib/format.ts`.
- **Motion:** `control-tap=180ms`, `card-hover=240ms`, `tooltip-enter=160ms`, easing `cubic-bezier(0.22, 1, 0.36, 1)`; reduced-motion fallbacks in `glass.css` and via `useReducedMotion`.
- **Glass surfaces:** canonical `.liquid-glass` and `.glass-surface` in `glass.css`; dark variants; `.hatched-green/blue/pink`; shimmer skeletons; `card-fade-rise` / `.card-enter`.
- **Legacy compatibility:** `tokens.css` aliases legacy `ui-*` variables (`--text`, `--muted`, `--border`, `--surface`, `--glass-*`, etc.) onto the token set so existing form, dialog, dropdown, command palette and table components remain legible in light and dark modes. Undefined-variable audit over `ui.css` returns zero unresolved `var(--…)` references.
- **Assets:** login and insight-card mesh backgrounds self-hosted under `src/assets/` (`login-mesh.jpg`, `insight-mesh.jpg`); no runtime image/CDN dependency for styling.

---

## 4. Application Shell (`src/app/layouts/AppLayout.tsx`)

- Prototype floating shell: drifting ambient orbs behind a centered `max-w-[1360px]` 32px-radius surface on the canvas backdrop.
- **Tablet rail** (`md`–`lg`): slim liquid-glass icon rail with Finpath symbol, five primary destinations, and sign-out.
- **Desktop pill nav** (`lg+`): liquid-glass horizontal pill bar (Overview, Transactions, Accounts, Budgets, Investments, Market, Insights, Reports) with animated active pill and `aria-current`.
- **Header:** Finpath lockup link, theme toggle, search button opening the Ctrl+K palette, notifications popover showing real backend insights and warning count, profile dropdown (name/email, Settings, Import, Net worth, Financial goals, Assets & liabilities, Sign out).
- **Mobile:** fixed bottom liquid-glass tab bar (Overview, Transactions, Accounts, Budgets, Insights) with 44px targets and extra bottom padding on the shell.
- Route transitions via `AnimatePresence` + `MotionConfig`/`useReducedMotion`; document title derived from `ROUTE_TITLES` (including `/market`).
- Navigation definitions (`DESKTOP_PILLS`, `TABLET_RAIL`, `MOBILE_TABS`, `SECONDARY_NAV`) live in `src/app/navigation.ts` and are derived from the shared `NAV_SECTIONS` list.

---

## 5. Overview Dashboard (`src/pages/DashboardPage.tsx` + `src/components/dashboard/*`)

Bento grid: 12 columns desktop (`lg`), 8 columns tablet (`md`), single column mobile.

| Card | Span | Real data source | Prototype mapping |
|------|------|------------------|-------------------|
| Cash flow (funnel) + Liquid Glass explore bar | 8 | `/dashboard/cash-flow`, `/dashboard/budgets`, `/dashboard/goals`, `/insights` | Five hatched SVG stages: Income, Expenses, Net cash flow, Budgeted, Goals saved; black tooltip with green value; loading skeleton, empty, error + retry; analyze bar surfaces top backend insight |
| Net worth | 4 | `/dashboard/net-worth?months=12` | Large net-worth figure, trend delta pill, hatched Assets / Liabilities / Credit cards bars (card debt shown once, from `accounts_debt_total`) |
| Savings rate | 3 | `/dashboard/cash-flow` points | Pink step-line for last 6 points with tooltip pill and focusable points |
| Transactions (compact) | 5 (stack) | `/transactions?limit=6` + cash-flow points | Ledger total, green dot matrix of last 9 periods' absolute net flow, vs-prior income change |
| Budgets (compact) | 5 (stack) | `/dashboard/budgets` | Total utilisation %, blue dot matrix of top budgets by `percent_used`, highest category pill, remaining, over-limit count |
| Insights | 4 | `/insights?month=…` | Grainy mesh image card, rotating real observations with slide dots, stat derived from evidence keys, empty/loading/error states |
| Budget gauge (signature row) | 5 | `/dashboard/budgets` | Semicircle gauge from `utilisation_percent`, spent total, % of limit, highest category callout, remaining, over-limit count; toggled by Add/Hide widget |
| Net worth trend (signature row) | 7 | `/dashboard/net-worth` snapshots | Three SVG curves (Net worth, Assets, Liabilities) across last 6 snapshots, hover/focus tooltip pill with month values |
| Recent transactions | 12 | `/transactions?limit=6[&account_id]`, `/accounts?include_inactive=false` | Account filter select (`aria-label="Filter recent transactions by account"`), six ledger rows with credit/debit styling and transfer labels, View ledger link, loading/error/empty states |

Header controls: `input type=month` reporting month, "compared to" label + Monthly/Yearly granularity dropdown, Add/Hide widget toggle for the signature row, copy-link button (clipboard + toast). All formatting uses `src/lib/format.ts`; no client-side financial math beyond presentation ratios already returned by the API.

Deliberate omissions from the prototype dashboard: count-up number animation (deterministic rendering), fake widget "preview state" menus, retention/customers mock copy, and drag-reorder (no non-functional controls; signature row is toggled by Add widget).

---

## 6. Auth Prototype Fidelity

- **Login** (`docs/finpath_login.html`): split visual panel with self-hosted mesh image, real backend login, 401 wrong-credential shake, 423 locked message, offline banner for network errors, preview pills for idle/loading/error/locked, social + biometric buttons announce "not configured" instead of faking success, demo prefill retained.
- **Create account** (`docs/finpath_create_account.html`): real `/auth/register`, 409 duplicate email surfaced, client-only OTP step (no backend OTP endpoint exists yet), onboarding preferences saved to localStorage.
- **Reset password** (`docs/finpath_reset_password.html`): validated email step, sent confirmation, expired-link preview state; no backend reset endpoint exists yet.

---

## 7. Testing & Verification

Last run (17 Dec 2026):

| Command | Result |
|---------|--------|
| `npm run typecheck` | Pass (`tsc --noEmit`, 0 errors) |
| `npm run test` | Pass — 4 files, 13 tests |
| `npm run build` | Pass — Vite production build, exit 0 |

Test coverage:
- `src/tests/dashboard.test.tsx` — grounded KPI figures from mocked endpoints, account filter query, signature-row Add/Hide widget toggle.
- `src/tests/navigation.test.tsx` — pill nav active state, tablet rail + mobile tab bar present (no collapsible sidebar), dark-mode toggle persistence, Ctrl+K command palette navigation, notifications popover with backend insights.
- `src/tests/design-system.test.tsx` — MetricCard/CurrencyDisplay, GlassSurface/Dropdown glass classes, Badge variants and clamped Progress, Empty/Error states, DataTable search.
- `src/tests/market.test.tsx` — market overview states/freshness.

**Gaps:** no tests for Accounts/Transactions/Budgets/Investments/Net Worth/Goals/Reports/Settings; no visual regression or browser E2E run in this pass (dev servers were offline); backend suite was not re-run in this pass.

---

## 8. Known Gaps & Notes

1. **Auth backend limits:** no OTP verification or password-reset endpoints exist; OTP and reset flows are explicitly client-side previews.
2. **Legacy module pages:** Accounts, Transactions, Budgets, Investments, Net Worth, Goals, Insights, Reports, Import, Settings and Market still rely on legacy `ui-*` CSS classes rather than the redesigned bento components. They render inside the new shell and share tokens via legacy variable aliases, but visual parity with Stitch layouts for those modules is not yet done.
3. **Dashboard interactions intentionally not mocked:** preview-state menus, drag-reorder, and count-up animations from the static prototype were omitted instead of shipping dead controls.
4. **CSS architecture:** `src/styles/ui.css` contains both Tailwind directives and a large legacy component stylesheet; future work should split legacy styles per module or migrate components to Tailwind utilities. `glass.css`/`tokens.css` now define `.glass-surface` and legacy aliases.
5. **Conversational AI / exports / profile:** not implemented; Insights remains deterministic and evidence-backed, insights card consumes only those observations.
6. **Fonts and images:** self-hosted (Inter + Spline Sans Mono via Fontsource; mesh JPGs in `src/assets`), so no Google Fonts or remote image fetches at runtime.

---

## 9. Accounting & Data Honesty Constraints

- All financial figures come from backend endpoints; no fabricated prices or demo figures in the Overview dashboard.
- Transfers are excluded by backend cash-flow aggregation and labelled where ledger rows are transfers.
- Credit-card debt appears once via `accounts_debt_total`; it is not added on top of `total_liabilities`.
- Demo quantities/cost bases labelled simulated wherever displayed (investments/market views).
- Provider keys remain server-side only; frontend consumes backend market endpoints.

---

## 10. Refinement Pass Audit — Transactions, Accounts, Insights & Reports (17 Dec 2026)

This section records the pre-implementation audit for the responsive refinement pass. No new
libraries or palette are introduced; existing FinPath tokens and prototype primitives are extended.

### 10.1 Architecture & constraints confirmed

| Area | Finding |
|------|---------|
| Entry & styling | `src/main.tsx` imports `tokens.css` → `glass.css` → `ui.css`. Tailwind directives live in `tokens.css`; `ui.css` is unlayered legacy CSS that follows Tailwind, so new shared component rules belong in `ui.css` (or need explicit overrides). |
| Unused legacy sheet | `src/styles.css` is not imported. Its old `.account-card`, `.stat-card`, `.ui-tabs-*` and similar rules are not available at runtime; the target pages reference several classes that are missing from `ui.css`. |
| Data layer | TanStack Query + `api.get/post/patch/delete/download`. Existing endpoints are sufficient: `/transactions`, `/accounts`, `/categories`, `/insights`, `/dashboard/overview`, `/dashboard/cash-flow`, `/dashboard/budgets`, `/dashboard/net-worth`, `/analytics/cash-flow`, `/analytics/allocation` and `/exports/*`. |
| Accounting rules | Backend list totals exclude transfers from credits/debits/net (`transfers` reported separately). Transfers must stay excluded from income/spending summaries; credit-card debt is reported once. |
| Reusable foundation | `PageHeader`, `SectionHeader`, `MetricCard`/`CurrencyDisplay`, `ChartCard`, `ChartTooltip`, `CashFlowChart`, `AllocationDonut`/`SpendingDonut`, `DataTable`, `EmptyState`/`ErrorState`/`LoadingState`/`MetricSkeleton`, Radix `Tabs`/`Dialog`/`DropdownMenu`, `Badge`, `Button`, `Progress`, and shared utilities in `src/lib/format.ts` already exist. |
| Gaps | No reusable `AccountCard`, `InsightCard`, `TransactionSummaryCard`, `TransactionTabs`, `DateRangeFilter`/filter bar, `ChartContainer` or `ReportChartCard`; `ChartCard` exists and can be extended. Missing page CSS leaves Insights/Accounts/Reports largely unstyled beyond basic cards. |

### 10.2 Backend data availability (no fabrication)

- **Transactions:** `TransactionList` returns `credits`, `debits`, `net`, `transfers` for the active
  filter set; `/cash-flow?month=YYYY-MM-01` returns period income, expenses, net, savings rate,
  transfers excluded, and category breakdown. Totals with tab/filter changes are backend-computed.
- **Accounts:** `Account` exposes `name`, `account_type`, `institution_name`,
  `masked_account_number`, `derived_balance`, `transaction_count`, `is_active`,
  `opening_balance_date`, `currency`, `created_at`, `updated_at`. There are **no** per-account
  credit-limit or outstanding fields; those must not be invented. Account aggregates come from
  `/dashboard/overview` (`cash_and_bank_total`, `credit_card_outstanding`).
- **Insights:** `/insights?month=` returns `period_month`, `generated_at`, `provider`,
  `data_sources`, and deterministic observations with `key`, `category` (`savings`, `budget`,
  `spending`, `net_worth`), `severity` (`positive`, `info`, `warning`), `title`, `message` and
  typed `evidence` values. No priority field exists beyond severity; filters will use real
  category, severity/priority, and evidence values only.
- **Reports:** report summary and charts can be built from existing backend responses only:
  overview (`income`, `expenses`, `net_cash_flow`, `savings_rate`, `total_assets`,
  `total_liabilities`, `net_worth`), cash-flow series (monthly points; `/dashboard/cash-flow`
  supports `granularity=month|year` and month windows), budgets (`percent_used`, `is_over_budget`),
  net-worth snapshots/trend, cash-flow `by_category`, and allocation slices. Investment valuation
  may be unavailable (unpriced holdings) and must show a no-data/unavailable state, not zero or
  fake values.

### 10.3 UI/UX issues to resolve

| Page | Current issue |
|------|---------------|
| Transactions | Raw four-stat strip lacks savings rate, transaction counts, period framing and consistent card styling; no `All / Income / Spending / Transfers` tabs; legacy filter/table spacing and cramped cells at tablet/mobile; missing table fallback styling and responsive horizontal overflow handling; long descriptions/accounts need truncation/wrapping bounds. |
| Accounts | Legacy grid/card selectors do not exist in imported CSS; only three icon types; no structured provider/type/status/masked-number/updated metadata; no View Details dialog or action menu; long names/UPI numbers can overflow; no "Not available" fallback; credit-limit/outstanding unavailable from API and must be stated honestly. |
| Insights | Legacy attribution/list/card classes are unstyled; only severity tabs (all/warning/positive), no category/priority filters, grouping, summary cards, View Details dialog, category icons, generated date or readable evidence presentation; missing empty/no-match differentiation is partial; `insight-mesh.jpg` asset exists and is used by the dashboard `InsightsCard`, to be verified in-browser. |
| Reports | Only cash-flow/allocation tabs with four legacy stat tiles and one chart; no overview summary cards (net cash flow, savings rate, assets, liabilities, net worth), no income-vs-expenses / net-worth trend / spending-by-category / budget-performance / investment-allocation charts, no granularity control, and "Average savings rate" labels the backend window ratio incorrectly as average. |
| Shared | Inconsistent page max-widths/gaps and card padding; raw `<input type="month">` styling in headers; no consistent responsive metric grid; some page-level actions wrap poorly on 360px/390px; focus/hover states need verification in both themes. |

### 10.4 Library evaluation

No new dependency is required. Recharts already covers bar/line/composed/pie charts; Radix covers
tabs, dialogs, dropdowns and tooltips; TanStack Query handles all report/insight queries; TanStack
Table handles the ledger; lucide-react supplies all requested icons; existing Tailwind tokens,
glass utilities and `format.ts` cover styling and INR/percent/date formatting. Adding another chart,
table, date-picker or icon library would overlap and is rejected.

### 10.5 Implementation plan

1. Add scoped, token-based shared styles in `ui.css` for page metric grids, summary cards, tabs,
   filter bars, account cards, insight cards, evidence lists, chart grids/containers, responsive
   table cells and empty/loading states; keep 4/8/12/16/20/24/32/40/48 spacing and existing radii.
2. Add/refine reusable components: `TransactionSummaryCard`, `TransactionTabs`, `AccountCard`,
   `InsightCard`, `DateRangeFilter`, `ChartContainer` / report chart wrappers, reusing
   `MetricCard`, `ChartCard`, states and UI primitives.
3. Rebuild `TransactionsPage`: backend-grounded summary cards, category-ledger tabs
   (`All/Income/Spending/Transfers`) mapped to existing API filters, preserved month/account/
   category/direction/transfer/search filters, sorting, pagination, CRUD, category/transfer
   updates, CSV export, loading/error/empty states, responsive table.
4. Rebuild `AccountsPage`: summary metrics from overview, structured `AccountCard` grid with
   type icons, provider/type/status/masked number/derived balance/metadata/updated date, View
   Details dialog, Edit/Archive/Delete actions, accessible labels, truncation and "Not available"
   fallbacks; preserve opening-balance confirmation and imports.
5. Rebuild `InsightsPage`: month selector, attribution/period info, summary cards, category and
   severity(priority) filters + grouping, structured `InsightCard` with category icons,
   evidence formatting and View Details dialog, loading/error/empty/no-match states; keep
   deterministic/guardrail messaging without non-functional AI controls presented as working.
6. Rebuild `ReportsPage`: reporting month + granularity (monthly/yearly) + window selector mapped
   to supported endpoints, overview summary cards, overview charts (income vs expenses, cash-flow
   trend, spending by category, budget performance, net-worth trend, investment/allocation where
   data exists), detailed tables, loading/error/no-data states, INR/percent formatting, tooltips,
   responsive layout, and fix savings-rate labelling.
7. Add Vitest/RTL tests for page interactions and shared components, run typecheck/test/build,
   then inspect target viewports in a browser against the running Docker stack; fix overflows,
   unstyled classes, broken image or console errors.

Verification of this pass will be appended to this document when complete.

## 11. Implementation & verification report

### 11.1 Root cause: Light Mode button/text visibility

`cn()` used plain `twMerge` from `tailwind-merge` v3.7. That version did not know FinPath's custom
font-size utilities (`text-display-xl`, `text-title-md`, `text-label-sm`, `text-body-md`, etc.), so
it classified them as text-colour utilities. When a component combined a size class with a semantic
colour class (e.g. `text-label-md text-light-on-primary`), `twMerge` dropped the colour as a
conflicting `text-*` class, leaving raw text colour to be inherited from the light surface. Buttons
and labels then rendered light text on a light background.

- Fixed globally in `frontend/src/lib/cn.ts` with `extendTailwindMerge`, registering every custom
  `theme.text` font size so sizes and colours are merged independently.
- Corrected `--light-on-primary-container` / `--dark-on-primary-container` to `#FFFFFF` in
  `tokens.css` and `tailwind.config.ts`.
- `.ui-btn:disabled` now reduces opacity only (never overrides text colour); `.ui-btn-primary` in
  Dark Mode uses solid `var(--primary)` with dark text and a lighter hover surface; `.ui-btn-link`
  keeps its primary colour under hover and adds underline.
- Contrast token fixes found by the final audit: light `--info` / `--ai` now map to
  `--light-primary` (badge contrast ≥ 4.5:1), and dark `--credit` maps to `--text-success` so credit
  amounts stay legible on dark cards.

### 11.2 Shared components added / preserved

Added under `frontend/src/components/shared/`: `date-range-filter.tsx`,
`transaction-summary-card.tsx`, `transaction-tabs.tsx`, `account-card.tsx`, `insight-card.tsx`,
`report-chart-card.tsx`, `chart-container.tsx`, `responsive-table.tsx`, `loading-skeleton.tsx`.
Existing `PageHeader`, `SectionHeader`, `MetricCard`, `ChartCard`, `EmptyState`, `ErrorState` and
the Radix/TanStack primitives remain the building blocks; `reports` charts reuse `CashFlowChart`,
`SpendingDonut`, `AllocationDonut` and `NetWorthAreaChart`. No new dependency was added.

`frontend/src/styles/ui.css` received only scoped, token-based additions (compact date filter,
transaction tabs, account meta grid, report budget rows, insight-card message de-clamping, chart
containers, responsive stacking). `budget-progress-*` styles implement the Overview Budget widget
summary row plus full-width top-5 progress tracks; activity-heatmap rules constrain columns and
ellipsize labels instead of overflowing.

### 11.3 Pages improved

- **Overview (`DashboardPage`)**: aligned header/logo/pill nav/tablet rail/mobile tab bar, kept the
  responsive bento grid, fixed the Budget widget overflow with readable progress rows, made
  Savings Rate default to the selected reporting month (not the peak), balanced Net Worth
  bars/snapshot, and made the Cash Flow chart/tooltip and Transactions labels fit their cards.
  Paired the Insights card with Recent Transactions (8 + 4 columns on desktop, full-width rows on
  tablet/mobile) so no orphaned 4-column card leaves an empty grid row; the Insights card's slide
  indicator anchors to the bottom when stretched to match its row partner.
- **Transactions**: shared summary cards, `All transactions / Income / Spending / Transfers` tabs,
  styled month filter, section headings and ledger card; preserved every filter, sorting,
  pagination/heatmap paging, inline category/transfer updates, CRUD dialog, CSV export and test
  strings.
- **Accounts**: summary `MetricCard`s, structured `AccountCard` grid with lucide type icons,
  institution/identifier "Not available" fallbacks, opening balance, transaction count and opened
  date; preserved tabs, add/edit/archive/restore/delete flows, balance split, import and source
  preview. No credit limit/outstanding values are fabricated.
- **Insights**: month `DateRangeFilter`, summary cards, existing severity tabs and category filter,
  shared `InsightCard` with comparison bar, evidence grid and full (non-clamped) message; kept
  `formatInsightValue`/`formatInsightMessage` behaviour and all deterministic copy/tests.
- **Reports**: month `DateRangeFilter`, 12-month summary cards, Cash Flow and Allocation tabs,
  Income vs Expenses, Spending by Category, Budget Performance, Net Worth Trend, Investment
  Allocation (honest empty state for unpriced holdings; never valued at zero), allocation notes,
  month-by-month `ResponsiveTable` with savings rate explicitly described as net cash flow ÷
  income, and all CSV exports preserved.

### 11.4 Verification

- **Headless Chrome audit** (CDP with authenticated demo session): 5 routes × 8 viewports × 2
  themes = 80 page loads at 1280×720, 1366×768, 1440×900, 1920×1080, 2560×1440, 768×1024, 390×844
  and 360×800. Result: **0 horizontal page overflows, 0 real clipping/overflow elements, 0 loading
  stalls, 0 alerts, 0 theme mismatches**. All real contrast violations resolved; the only remaining
  flagged elements are the active nav pill (`relative z-10` span over a sibling motion background)
  and the gradient AI card label, both false positives because the audit samples the parent surface
  rather than the overlaid background layer.
- **Visual review**: screenshots captured and inspected for Reports (Light 1440), Accounts (Light
  1440), Transactions (Light 1440 and 390), Insights (Light 1440), Dashboard (Light 1440) and
  Insights (Dark 1440) — cards, charts, legends, evidence grids and mobile stacking render cleanly.
- **Frontend checks** (from `frontend/`): `npm run typecheck` passed; `npm run test -- --run` passed
  8 files / 27 tests; `npm run build` passed (`vite build` 3570 modules, warnings only from zod
  comment annotations in dependencies).

All changes remain uncommitted on `finpath-dev`; nothing has been committed, pushed or reset.
