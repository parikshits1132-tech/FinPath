/** Shared chart palette so the same semantic colour means the same thing everywhere. */
export const CHART_COLORS = {
  income: "#0f766e",
  incomeSoft: "#5eead4",
  expense: "#e11d48",
  expenseSoft: "#fda4af",
  net: "#2563eb",
  neutral: "#94a3b8",
  positive: "#059669",
  warning: "#d97706",
  negative: "#dc2626",
} as const;

export const CATEGORY_COLORS = [
  "#0f766e",
  "#0ea5e9",
  "#6366f1",
  "#8b5cf6",
  "#f59e0b",
  "#ef4444",
  "#14b8a6",
  "#84cc16",
  "#ec4899",
  "#64748b",
] as const;

export const GRID_STROKE = "#e6ebe7";
export const AXIS_STROKE = "#8a9a92";
