/** Semantic chart colors resolve against the active light or dark theme. */
export const CHART_COLORS = {
  navy: "var(--chart-neutral)",
  primary: "var(--chart-primary)",
  accent: "var(--chart-primary)",
  soft: "var(--chart-inactive)",
  income: "var(--chart-income)",
  incomeSoft: "var(--chart-income-soft)",
  expense: "var(--chart-expense)",
  expenseSoft: "var(--chart-expense-soft)",
  net: "var(--chart-primary)",
  savings: "var(--chart-savings)",
  neutral: "var(--chart-neutral)",
  positive: "var(--chart-income)",
  warning: "var(--chart-warning)",
  negative: "var(--chart-expense)",
  ai: "var(--chart-primary)",
} as const;

export const CATEGORY_COLORS = [
  "var(--chart-primary)",
  "var(--chart-income)",
  "var(--chart-expense)",
  "var(--chart-savings)",
  "var(--chart-neutral)",
  "var(--chart-inactive)",
] as const;

export const GRID_STROKE = "transparent";
export const AXIS_STROKE = "var(--chart-axis)";
