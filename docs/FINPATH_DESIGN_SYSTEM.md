# FinPath Design System — Arctic Blue (Stage 3)

## 1. Official Palette — Arctic Blue
| Token | Hex | Role |
|---|---|---|
| `--color-navy` | `#101B35` | Deep Navy — primary headings, key KPI numerals, sidebar surface, high-contrast ink |
| `--color-primary` | `#254B91` | Primary Blue — primary CTAs, active navigation, active tabs, primary chart series |
| `--color-accent` | `#4D8DF7` | Accent Blue — hover highlights, active indicators, progress accents, secondary chart highlights |
| `--color-soft` | `#DCEAFF` | Soft Blue — subtle highlights, active pill fills, informational panels, secondary cards |
| `--color-bg` | `#F5F8FF` | Application Background — clean cool-tinted canvas |
| `--color-surface` | `#FFFFFF` | Card Surface — solid 75%+ primary data containers for maximum readability |

## 2. Financial Color Semantics (Never Color Alone)
Every status pairs color with an icon, label, or directional sign:
- **Positive (`--success: #059669`, `--success-soft: #E6F7F0`)**: Income, gains, savings, healthy budget utilization.
- **Negative (`--danger: #DC2626`, `--danger-soft: #FDECEC`)**: Expenses, losses, debt warnings, over-budget alerts.
- **Warning (`--warning: #D97706`, `--warning-soft: #FEF3DC`)**: Near-limit budgets (`>= 80%`), pending import errors, estimated backfill indicators.
- **Information (`--info: #2563EB`, `--info-soft: #E8F0FE`)**: Neutral analytics, credit-card type badges, informational states.
- **AI (`--ai: #6366F1`, `--ai-soft: #EEF0FF`)**: Restrained indigo/violet reserved strictly for AI Insights surfaces & badges.

## 3. Surface Composition Rule (~75 / 15 / 10)
- **~75% Clean Solid Surfaces**: Dashboard cards, tables, transaction rows, forms, and page content remain crisp `#FFFFFF` on `#F5F8FF`.
- **~15% Subtle Depth & Shadows**: Soft Arctic-tinted shadows (`rgba(16, 27, 53, 0.06)`), subtle borders (`#DCE4F2`), and gentle highlight radials.
- **~10% Translucent Liquid Glass (`.glass-surface`)**: Applied selectively to floating elements only:
  - Header sticky bar, dropdown menus, Radix popovers (notifications, filters, period selector), command palette (`Ctrl+K`), floating action toolbars, and modal overlays.
  - Fallback via `@supports not ((backdrop-filter: blur(1px)) or (-webkit-backdrop-filter: blur(1px)))` renders `rgba(255, 255, 255, 0.97)`.

## 4. Motion Timing Tokens (`src/lib/motion.ts`)
- **Fast (`140ms`)**: Button press (`scale: 0.985`), hover elevation, dropdown/popover entry (`opacity: 0->1, scale: 0.97->1, y: -4->0`).
- **Standard (`220ms`)**: Page transitions (`opacity: 0->1, y: 8->0`), sidebar collapse, progress fills, tab switches.
- **Panel (`280ms`)**: Dialogs, mobile navigation drawer, command palette.
- **Reduced Motion**: App wrapped in `<MotionConfig reducedMotion="user">`; CSS `@media (prefers-reduced-motion: reduce)` disables nonessential transitions & keyframes.
