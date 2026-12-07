# FinPath Frontend Audit Report (Stage 1)

**Branch:** `finpath-dev`  
**Stack:** React `19.0.0`, TypeScript `~5.7.2`, Vite `^6.0.0`

## 1. Current Architecture Summary
- **Routing (`src/App.tsx`)**: Route-level `React.lazy()` code splitting across 13 routes (`/login`, `/dashboard`, `/accounts`, `/transactions`, `/budgets`, `/investments`, `/portfolio`, `/net-worth`, `/goals`, `/insights`, `/reports`, `/imports`, `/settings`) wrapped in `RequireAuth` and `AppLayout`.
- **Vendor Chunking (`vite.config.ts`)**: Manual chunks split `vendor-charts` (Recharts/D3), `vendor-radix`, `vendor-motion` (`framer-motion`), `vendor-query` (`@tanstack`), and `vendor-react`.
- **API & Auth (`src/api.ts`, `src/auth.tsx`)**: Centralized `fetch` wrapper with JWT Bearer auth, automatic refresh-token retry (`finpath:logout` broadcast on expiry), `ApiError` normalization, and authenticated CSV blob download (`api.download`).
- **State (`src/app/providers.tsx`)**: `@tanstack/react-query` (`staleTime: 30s`, `gcTime: 5m`, `retry: 1`) + Radix `TooltipProvider` + `sonner` `Toaster`.
- **Reusable Primitives**:
  - `components/ui/`: `badge`, `button` (CVA), `card`, `dialog`, `dropdown-menu`, `feedback` (`Skeleton`, `Progress`), `form-field`, `input` (`Input`, `Select`, `Textarea`), `states` (`EmptyState`, `ErrorState`, `LoadingState`, `MetricSkeleton`), `tabs`, `tooltip`.
  - `components/shared/`: `chart-card`, `confirmation-dialog`, `metric-card`, `page-header`.
  - `components/tables/`: `data-table` (TanStack Table v8 with sorting, search, column visibility, pagination).
  - `components/charts/`: `cash-flow-chart`, `net-worth-chart`, `donut-charts`, `theme.ts`.

## 2. Reusable vs. Needs Improvement vs. Replace
- **Keep & Reuse**: `api.ts`, `auth.tsx`, `types.ts`, `lib/format.ts`, `lib/cn.ts`, `App.tsx` routing, `DataTable`, all 13 page modules' real TanStack Query hooks & Zod/React Hook Form logic.
- **Enhance / Refactor**:
  - `styles.css` (1,587 lines) + `styles/ui.css` (3,213 lines): Currently duplicates legacy selectors (`.panel`, `.button`, `.stat-card`, `.account-card`) and uses an Emerald/Teal theme (`#0f766e`, `#0c211c`) instead of **Arctic Blue**. Consolidate into centralized Arctic Blue design tokens + Tailwind CSS + clean component styles.
  - `AppLayout.tsx` & `navigation.ts`: Add smooth sidebar `layoutId` active indicator, `MotionConfig reducedMotion="user"`, a Liquid Glass Notification popover on the header Bell icon, a Liquid Glass Command Palette (`Ctrl+K` / `Cmd+K`), and replace the duplicate `ArrowLeftRight` icon on `Import` with `UploadCloud`.
  - `MetricCard`, `CurrencyDisplay`, `Button`, `Card`, `Dialog`, `DropdownMenu`, `Progress`, `Tooltip`: Upgrade with Arctic Blue tokens, animated numeric transitions (when values actually change), Apple-inspired Liquid Glass on floating overlays (menus, popovers, command palette, modal overlays), and centralized Framer Motion variants.
  - `charts/*`: Switch `theme.ts` from hardcoded teal/grey to Arctic Blue + semantic CSS tokens; upgrade chart tooltips to glass-styled custom tooltips; render estimated vs. actual net-worth segments clearly (`is_estimated`).
  - `AccountsPage`, `BudgetsPage`, `GoalsPage`, `TransactionsPage`, `ReportsPage`: Replace raw `<article className="ui-metric">` / `.stat-card` blocks with unified `<MetricCard>` and replace `window.confirm` in `AccountsPage` with an accessible React dialog.
- **Remove Legacy Dead Code**: `components/Layout.tsx` (replaced by `app/layouts/AppLayout.tsx`) and redundant pre-redesign rules in `styles.css`.

## 3. UI & Technical Limitations Identified
1. **Inconsistent Theme Identity**: Legacy teal (`#0f766e`) conflicts with the approved Arctic Blue palette (`#101B35`, `#254B91`, `#4D8DF7`, `#DCEAFF`, `#F5F8FF`, `#FFFFFF`).
2. **Zero Frontend Tests**: No `vitest` or Testing Library test runner is configured in `package.json`.
3. **No Centralized Motion Tokens**: Only `AppLayout.tsx` uses `framer-motion` inline; dropdowns/dialogs/cards/progress bars use uncoordinated CSS keyframes or lack reduced-motion guards.
4. **No Liquid Glass Primitives**: Floating menus, popovers, and command palette overlays lack `.glass-surface` translucency and `@supports` fallbacks.
5. **No Tailwind CSS Configured**: `tailwind-merge` is installed, yet Tailwind CSS itself is not configured.
6. **Chart Tooltip & Legend Consistency**: `CashFlowChart` and `NetWorthAreaChart` hardcode `#e6ebe7` borders and omit unified glass tooltips.

## 4. Backend API Coverage (Verified)
All screens are backed by existing `/api/v1` endpoints: `/auth/*`, `/me`, `/accounts`, `/transactions`, `/categories`, `/categorisation-rules`, `/imports`, `/budgets`, `/assets`, `/liabilities`, `/net-worth`, `/goals`, `/insights`, `/analytics/cash-flow`, `/analytics/allocation`, `/exports/*`.  
Honest deferred modules (`InvestmentsPage` placeholder and disabled `InsightsPage` chat box) must remain explicitly labelled without fabricated numbers.
