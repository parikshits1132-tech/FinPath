---
name: "Finpath Analytics"
description: "Minimal, calm, high-craft fintech analytics design system built around generous whitespace, soft diffused surfaces, crisp grotesque typography, and expressive gradient data visualizations."
---

## Overview

Finpath is a daily revenue health and anomaly-detection workspace for finance managers. The design system pairs a serene, airy neutral canvas—a soft gray-blue backdrop cradling a 32px-rounded floating application shell—with crisp, high-contrast grotesque typography and tactile, signature data visualizations. Color is used with strict discipline: neutral surfaces carry the structure while four vibrant accents (electric blue, fresh green, hot pink, and warm orange) appear exclusively on data elements, directional delta pills, and a single full-bleed grainy mesh Insight card.

- **Audience:** Finance managers, controllers, and revenue operations leads checking daily cash flow and payment conversion.
- **Design Style:** Minimalist Soft-SaaS with tactile data storytelling (hatched gradient fills, dot-matrix columns, step-line charts, and frosted glass tooltips).

## Colors

Neutral surfaces anchor the hierarchy so the eye lands on the hero metric first, then the trend, then supporting details. Four sparse accent hues—Electric Blue, Fresh Green, Hot Pink, and Warm Orange—are reserved for data encodings and status deltas. Positive and negative deltas always pair color with a directional arrow icon inside a rounded pill.

```yaml
colors:
  canvas-backdrop: "#E8EEF5"
  shell-surface: "#F6F7FA"
  accent-blue: "#2563EB"
  accent-green: "#16A34A"
  accent-pink: "#EC4899"
  accent-orange: "#F97316"
  success: "#15803D"
  on-success: "#FFFFFF"
  success-container: "#DCFCE7"
  on-success-container: "#166534"
  warning: "#C2410C"
  on-warning: "#FFFFFF"
  warning-container: "#FFEDD5"
  on-warning-container: "#9A3412"
  tooltip-surface: "#11131B"
  on-tooltip: "#FFFFFF"
  tooltip-highlight: "#4ADE80"
  light:
    primary: "#004AC6"
    on-primary: "#FFFFFF"
    primary-container: "#2563EB"
    on-primary-container: "#EEEFFF"
    secondary: "#495C95"
    on-secondary: "#FFFFFF"
    secondary-container: "#E0E7FF"
    on-secondary-container: "#1E3A8A"
    tertiary: "#943700"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#FFEDD5"
    on-tertiary-container: "#7C2D12"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#E8EEF5"
    on-background: "#11131B"
    surface: "#F6F7FA"
    surface-dim: "#E1E5EE"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F8F9FC"
    surface-container: "#F1F3F8"
    surface-container-high: "#E7EBF2"
    surface-container-highest: "#DCE1EB"
    on-surface: "#11131B"
    surface-variant: "#E5E7EB"
    on-surface-variant: "#626875"
    outline: "#9CA3AF"
    outline-variant: "#E5E7EB"
    inverse-surface: "#11131B"
    inverse-on-surface: "#F9FAFB"
    inverse-primary: "#B4C5FF"
    shadow: "#0F172A"
    scrim: "#0F172A"
  dark:
    primary: "#B4C5FF"
    on-primary: "#002A78"
    primary-container: "#2563EB"
    on-primary-container: "#EEEFFF"
    secondary: "#B4C5FF"
    on-secondary: "#182D63"
    secondary-container: "#33467E"
    on-secondary-container: "#A4B6F5"
    tertiary: "#FFB596"
    on-tertiary: "#581E00"
    tertiary-container: "#BC4800"
    on-tertiary-container: "#FFEDE6"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#0C0E16"
    on-background: "#E1E2ED"
    surface: "#11131B"
    surface-dim: "#11131B"
    surface-bright: "#373942"
    surface-container-lowest: "#0C0E16"
    surface-container-low: "#191B23"
    surface-container: "#1D1F27"
    surface-container-high: "#282A32"
    surface-container-highest: "#32343D"
    on-surface: "#E1E2ED"
    surface-variant: "#434655"
    on-surface-variant: "#AFB5BE"
    outline: "#8D90A0"
    outline-variant: "#32343D"
    inverse-surface: "#E1E2ED"
    inverse-on-surface: "#191B23"
    inverse-primary: "#0053DB"
    shadow: "#000000"
    scrim: "#000000"
```

## Typography

A modern grotesque sans (**Inter**) drives both display metrics and interface copy, using tight negative letter-spacing on large numerals and page titles for an editorial, high-precision feel. **Spline Sans Mono** handles inline AI query chips and technical tokens. All numeric figures, currencies, percentages, and timestamps use `tabular-nums`. Maximum three type sizes per card.

```yaml
typography:
  display-xl:
    fontFamily: "Inter"
    fontSize: 60px
    fontWeight: 600
    lineHeight: 64px
    letterSpacing: -2.0px
  display-xl-mobile:
    fontFamily: "Inter"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 36px
    letterSpacing: -1.0px
  display-lg:
    fontFamily: "Inter"
    fontSize: 48px
    fontWeight: 600
    lineHeight: 54px
    letterSpacing: -1.5px
  display-lg-mobile:
    fontFamily: "Inter"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 38px
    letterSpacing: -0.8px
  display-md:
    fontFamily: "Inter"
    fontSize: 40px
    fontWeight: 600
    lineHeight: 44px
    letterSpacing: -1.2px
  display-md-mobile:
    fontFamily: "Inter"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.6px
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
    letterSpacing: -0.2px
  body-md:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: -0.1px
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
  mono-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

The desktop experience centers a single floating application shell (`max-w-[1400px]`) over the soft gray-blue canvas backdrop. Inside the shell, a 12-column Bento grid organizes 4–6 cards with consistent 20px–24px gutters and uniform 24px inner card padding. On smaller viewports, the 12-column Bento grid collapses gracefully from 3 columns to 2 to 1. Minimum interactive touch/click target is 40px.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 12px
  gutter-lg: 16px
  gutter-xl: 20px
  card-pad: 24px
  shell-pad: 32px
  target-min: 40px
```

## Elevation & Depth

Depth comes from subtle tonal separation and ultra-soft diffused ambient shadows rather than heavy borders:
- **Floating Shell:** `0 24px 60px -12px rgba(15, 23, 42, 0.08)` with a `1px` hairline white/translucent rim.
- **Bento Cards:** Pure white (`#FFFFFF`) or subtle frosted-glass surfaces (`rgba(255,255,255,0.92)`), `1px` hairline `outline-variant` border, and diffused shadow `0 4px 20px -4px rgba(15, 23, 42, 0.04)`. Hovering lifts the card `-2px` with a slightly richer `0 12px 28px -6px rgba(15, 23, 42, 0.08)` shadow.
- **Tooltips:** High-contrast near-black (`#11131B`) floating pills or frosted white pills with `0 10px 24px -4px rgba(15, 23, 42, 0.18)` shadow.

## Shapes

Generous, pillowy radii soften the analytical rigor of financial data. The outer shell uses `32px`, Bento cards use `24px`, inner nested panels (like the AI prompt bar) step down to `16px`, and navigation items, filter controls, delta badges, and icon buttons use full `9999px` pills.

```yaml
rounded:
  sm: 8px
  DEFAULT: 12px
  md: 16px
  lg: 20px
  xl: 24px
  2xl: 32px
  full: 9999px
```

## Motion & Micro-interaction

Transitions are crisp and calm at `200ms ease` (`cubic-bezier(0.2, 0, 0, 1)`). Cards lift subtly on hover, chart points reveal exact-value tooltips on hover or focus, and filter pills respond immediately on click. Nothing loops continuously or animates layout geometry.

```yaml
motion:
  card-hover:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  control-tap:
    duration: 150ms
    delay: 0ms
    timingFunction: ease-out
  tooltip-enter:
    duration: 160ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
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
