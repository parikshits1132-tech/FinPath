# FinPath Frontend Dependency Strategy (Stage 2)

## Existing Compatible Libraries (Retain & Reuse)
| Capability | Installed Package | Version | Decision |
|---|---|---|---|
| UI Framework | `react`, `react-dom` | `^19.0.0` | Retain |
| Routing | `react-router-dom` | `^7.1.0` | Retain |
| Server State & Caching | `@tanstack/react-query` | `^5.108.4` | Retain |
| Data Tables | `@tanstack/react-table` | `^8.21.3` | Retain |
| Accessible Primitives | `@radix-ui/react-dialog`, `react-dropdown-menu`, `react-tabs`, `react-tooltip`, `react-slot` | Radix v1/v2 | Retain |
| Styling Utilities | `class-variance-authority`, `clsx`, `tailwind-merge` | Current | Retain |
| Icons | `lucide-react` | `^1.85.0` | Retain (sole icon family) |
| Charts | `recharts` | `^3.11.3` | Retain |
| Motion | `framer-motion` | `^14.14.0` | Retain (sole animation library; no competing libs) |
| Forms & Validation | `react-hook-form`, `@hookform/resolvers`, `zod` | Current | Retain |
| Notifications | `sonner` | `^2.0.8` | Retain |
| Dates | `date-fns` | `^4.4.0` | Retain |

## Minimal Additions Needed
| Package | Purpose | Notes |
|---|---|---|
| `tailwindcss`, `@tailwindcss/vite` | Utility-first styling alongside Arctic Blue CSS variables | Completes the `tailwind-merge` setup already in `package.json` |
| `@radix-ui/react-popover` | Accessible floating popovers (notifications, filter popovers, date-range selector) | Matches installed Radix family |
| `vitest`, `@testing-library/react`, `@testing-library/jest-dom`, `jsdom` (devDependencies) | Component, design-system, accessibility & workflow unit tests | Needed to run `npm test` cleanly without changing runtime bundle |

## Explicitly Excluded
- No Material UI, Ant Design, Chakra UI, or competing UI frameworks.
- No competing animation libraries (`react-spring`, `gsap`, `lottie`).
- No competing chart libraries alongside Recharts.
