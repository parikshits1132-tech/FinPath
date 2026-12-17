---
name: "Finpath Analytics"
description: "Minimal, calm, high-craft fintech analytics design system built around generous whitespace, soft diffused surfaces, crisp grotesque typography, and expressive gradient data visualizations."
---

## Overview

Finpath is a daily revenue health and anomaly-detection workspace for finance managers. The design system pairs a serene, airy neutral canvas—a soft gray-blue backdrop cradling a 32px-rounded floating application shell—with crisp, high-contrast grotesque typography and tactile, signature data visualizations. Color is used with strict discipline: neutral surfaces carry the structure while four vibrant accents (electric blue, fresh green, hot pink, and warm orange) appear exclusively on data elements, directional delta pills, and a single full-bleed grainy mesh Insight card.

- **Audience:** Finance managers, controllers, and revenue operations leads checking daily cash flow and payment conversion.
- **Design Style:** Minimalist Soft-SaaS with tactile data storytelling (hatched gradient fills, dot-matrix columns, step-line charts, and frosted glass tooltips).

## Colors

Neutral surfaces anchor the hierarchy so the eye lands on the primary action or hero metric first. At most three accent colors appear on any single screen. Gradients are reserved for data visualizations, the hero Insight card, primary gradient-blue buttons, and the Finpath brand mark.

```yaml
colors:
  canvas-backdrop: "#EEF2F6"
  shell-surface: "#F6F8FB"
  accent-blue: "#2F6BFF"
  accent-cyan: "#27D3E6"
  accent-lime: "#7BE35A"
  accent-green: "#22C55E"
  accent-pink: "#FF4D8D"
  accent-orange: "#FF9F43"
  success: "#15803D"
  on-success: "#FFFFFF"
  success-container: "#DCFCE7"
  on-success-container: "#166534"
  warning: "#C2410C"
  on-warning: "#FFFFFF"
  warning-container: "#FFEDD5"
  on-warning-container: "#9A3412"
  tooltip-surface: "#0B0F1A"
  on-tooltip: "#F5F7FA"
  tooltip-highlight: "#7BE35A"
  light:
    primary: "#1F54E0"
    on-primary: "#FFFFFF"
    primary-container: "#2F6BFF"
    on-primary-container: "#060606"
    secondary: "#495C95"
    on-secondary: "#FFFFFF"
    secondary-container: "#E0E7FF"
    on-secondary-container: "#1E3A8A"
    tertiary: "#943700"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#FFEDD5"
    on-tertiary-container: "#7C2D12"
    error: "#DC2626"
    on-error: "#FFFFFF"
    error-container: "#FEE2E2"
    on-error-container: "#991B1B"
    background: "#EEF2F6"
    on-background: "#0B0F1A"
    surface: "#F6F8FB"
    surface-dim: "#E2E8F0"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F8FAFC"
    surface-container: "#F1F5F9"
    surface-container-high: "#E6ECF4"
    surface-container-highest: "#DCE3EE"
    on-surface: "#0B0F1A"
    surface-variant: "#E5E7EB"
    on-surface-variant: "#626875"
    outline: "#9CA3AF"
    outline-variant: "#E2E8F0"
    inverse-surface: "#0B0F1A"
    inverse-on-surface: "#F5F7FA"
    inverse-primary: "#93C5FD"
    shadow: "#101828"
    scrim: "#0B0F1A"
  dark:
    primary: "#60A5FA"
    on-primary: "#070A12"
    primary-container: "#2F6BFF"
    on-primary-container: "#060606"
    secondary: "#93C5FD"
    on-secondary: "#0B0F1A"
    secondary-container: "#1E293B"
    on-secondary-container: "#E2E8F0"
    tertiary: "#FFB596"
    on-tertiary: "#431407"
    tertiary-container: "#9A3412"
    on-tertiary-container: "#FFEDD5"
    error: "#FCA5A5"
    on-error: "#450A0A"
    error-container: "#7F1D1D"
    on-error-container: "#FEE2E2"
    background: "#070A12"
    on-background: "#F5F7FA"
    surface: "#0D111C"
    surface-dim: "#070A12"
    surface-bright: "#1E2436"
    surface-container-lowest: "#111624"
    surface-container-low: "#151B2B"
    surface-container: "#1A2235"
    surface-container-high: "#222C42"
    surface-container-highest: "#2A3650"
    on-surface: "#F5F7FA"
    surface-variant: "#263044"
    on-surface-variant: "#A8B3C7"
    outline: "#64748B"
    outline-variant: "#263044"
    inverse-surface: "#F5F7FA"
    inverse-on-surface: "#0B0F1A"
    inverse-primary: "#2F6BFF"
    shadow: "#000000"
    scrim: "#000000"
```

## Typography

A modern grotesque sans (**Inter**) drives both display metrics and interface copy, using tight `-2%` letter-spacing on large numerals and page titles. **Spline Sans Mono** handles inline AI query chips and OTP/code tokens. All numeric figures, currencies, percentages, and timestamps use `tabular-nums`.

```yaml
typography:
  display-xl:
    fontFamily: "Inter"
    fontSize: 64px
    fontWeight: 700
    lineHeight: 70px
    letterSpacing: -1.28px
  display-xl-mobile:
    fontFamily: "Inter"
    fontSize: 44px
    fontWeight: 700
    lineHeight: 48px
    letterSpacing: -0.88px
  display-lg:
    fontFamily: "Inter"
    fontSize: 48px
    fontWeight: 700
    lineHeight: 53px
    letterSpacing: -0.96px
  display-lg-mobile:
    fontFamily: "Inter"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 36px
    letterSpacing: -0.64px
  display-md:
    fontFamily: "Inter"
    fontSize: 40px
    fontWeight: 700
    lineHeight: 44px
    letterSpacing: -0.8px
  display-md-mobile:
    fontFamily: "Inter"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 32px
    letterSpacing: -0.56px
  headline-md:
    fontFamily: "Inter"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.4px
  title-md:
    fontFamily: "Inter"
    fontSize: 15px
    fontWeight: 500
    lineHeight: 22px
    letterSpacing: -0.15px
  body-md:
    fontFamily: "Inter"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  label-md:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
  caption-xs:
    fontFamily: "Inter"
    fontSize: 11px
    fontWeight: 500
    lineHeight: 15px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Built on an 8px spacing grid (`24px` card padding, `20px` grid gap). Desktop (`1440px`) uses a 12-column grid with top pill navigation; Tablet (`834px`) uses an 8-column grid with a slim left icon rail and 2-up cards; Mobile (`390px`) stacks in 4 columns with a 5-item bottom Liquid Glass tab bar and minimum `44px` touch targets.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 20px
  card-pad: 24px
  shell-pad: 32px
  target-min: 44px
```

## Elevation & Depth (Liquid Glass)

- **Liquid Glass (Floating Nav, Auth Card, Modals, Tooltips, AI Input Bar):** `rgba(255,255,255,0.55)` in light mode (`rgba(255,255,255,0.06)` in dark mode), `backdrop-filter: blur(28px) saturate(160%)`, `1px` top-left light edge highlight (`rgba(255,255,255,0.7)`), subtle bottom-right hairline (`rgba(16,24,40,0.08)`), and soft diffused shadow `0 12px 40px rgba(16,24,40,0.08)` over drifting ambient color orbs.
- **Content Cards:** Solid `#FFFFFF` (`#111624` dark mode) for clear hierarchy beneath glass layers.

## Shapes

Outer app shell `32px`, cards `24px`, inputs and buttons `14px`, pills `9999px`.

```yaml
rounded:
  sm: 8px
  DEFAULT: 14px
  md: 16px
  lg: 20px
  xl: 24px
  2xl: 32px
  full: 9999px
```

## Motion & Micro-interaction

Default easing `cubic-bezier(0.22, 1, 0.36, 1)` with `160ms–320ms` durations. All motion respects `prefers-reduced-motion: reduce`.

```yaml
motion:
  card-hover:
    duration: 240ms
    delay: 0ms
    timingFunction: cubic-bezier(0.22, 1, 0.36, 1)
  control-tap:
    duration: 180ms
    delay: 0ms
    timingFunction: cubic-bezier(0.22, 1, 0.36, 1)
  tooltip-enter:
    duration: 160ms
    delay: 0ms
    timingFunction: cubic-bezier(0.22, 1, 0.36, 1)
```

## Voice & Content Strategy

- **Tone:** Calm, analytical, direct, and actionable. No marketing buzzwords.
- **Capitalisation:** Sentence case for card titles, insights, and button labels (`Gross volume`, `Compare to`, `Export report`).
- **Numbers & Dates:** `tabular-nums` everywhere. Abbreviate high-volume counts cleanly (`65.2k`, `106k`) while preserving exact figures in hover tooltips (`48,620 transactions · 89.2% conversion`).
- **States:** Every data card supports hover inspection and graceful empty/loading/error states.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`

## Shared chart system

Production chart components use a shared dot-matrix `ChartSurface`, semantic theme tokens, and a
glass tooltip style. The chart surface fades its dots at the edges and adapts to both color themes.

- **Income / positive:** green; **expense / negative:** red; **primary / net:** blue;
  **savings:** pink; **inactive:** neutral grey.
- Currency uses the shared `formatCurrency` helper with `en-IN` grouping; INR tooltips show exact
  values while axes may use compact lakh notation. Market quotes retain their source currency.
- Recharts charts provide keyboard-accessible inspection; custom visualizations expose labels and
  values to assistive technology. Animations honor `prefers-reduced-motion`.
- Charts use only stored application data. Account history is not fabricated; market history shows
  an empty state when no observations have been recorded.
