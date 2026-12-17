# FinPath Frontend Improvement Audit

**Date:** 2026-12-17
**Status:** Implementation in progress

## Architecture

- React 19 with TypeScript and Vite 6
- React Router 7 with lazy-loaded protected routes
- TanStack Query 5 for server state and TanStack Table 8 for tables
- Tailwind utility tokens plus the project-owned CSS token/component stylesheets
- Recharts 3 for charts
- Radix primitives for dialogs, menus, tabs, popovers and tooltips
- Lucide React for icons
- Framer Motion for restrained transitions
- React Hook Form and Zod for typed forms

## Existing reusable components

- `PageHeader`, `MetricCard`, `ChartCard`, `DataTable`
- Shared cards, badges, buttons, dialogs, tabs, form fields and loading/error/empty states
- Existing chart containers and dashboard card components

## Identified issues

- Transaction totals were clear but lacked functional income/spending/transfer tabs.
- Account cards used type text only and did not consistently identify account types with icons.
- The dashboard Insights card depended on a large JPG asset.
- Summary cards duplicated markup across Transactions and Reports instead of using `MetricCard`.
- Insights lacked a compact summary row and category filtering.
- Some responsive rules still use 560/900px fixed breakpoints and are not fully fluid.
- Production baseline had a large 947 KB insights image bundle.

## Library decision

No new UI dependency is required. The existing Lucide, Radix, Recharts, TanStack, Recharts and CSS token stack already covers the required improvements.

## Implementation approach

1. Replace duplicated summary markup with existing reusable metric cards.
2. Add transaction tabs that update the existing server-side filters.
3. Improve account-card icon, status and balance hierarchy.
4. Remove the dashboard Insights JPG dependency and use CSS-only visual treatment.
5. Add insight summary metrics and category filtering.
6. Tighten shared responsive table, card and filter styles.
