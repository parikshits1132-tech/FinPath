import { formatMoneyCompact, formatPercent } from "../../lib/format";
import type { Insight } from "../../types";

export type PeriodView = "month" | "year";

export const CARD_BASE =
  "relative bg-light-surface-container-lowest dark:bg-dark-surface-container-lowest rounded-xl border border-light-outline-variant dark:border-dark-outline-variant p-card-pad shadow-[0_4px_20px_-4px_rgba(16,24,40,0.05)] transition-transform duration-card-hover ease-card-hover";

export const CARD_HOVER = "hover:-translate-y-0.5";

export const FOCUS_RING =
  "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-blue focus-visible:ring-offset-2 focus-visible:ring-offset-light-surface dark:focus-visible:ring-offset-dark-surface";

export const ICON_LINK =
  "inline-flex items-center justify-center w-target-min h-target-min rounded-full bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface transition-colors duration-control-tap";

const wholeInr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

/** Prominent numerals: full rupees when short enough to fit, compact otherwise. */
export function formatBigMoney(value: string | number): string {
  const numeric = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(numeric)) return "—";
  const full = wholeInr.format(numeric);
  return full.length <= 9 ? full : formatMoneyCompact(numeric);
}

export function formatPercentWhole(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${Math.round(value)}%`;
}

export function shortMonth(iso: string): string {
  const date = new Date(`${iso.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleDateString("en-IN", { month: "short" });
}

export function pointLabel(iso: string, view: PeriodView): string {
  return view === "year" ? iso.slice(0, 4) : shortMonth(iso);
}

/** Format a timestamp as a short relative freshness label. */
export function formatFreshness(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  const mins = Math.floor((Date.now() - date.getTime()) / 60000);
  if (mins < 1) return "Just now";
  if (mins < 60) return `${mins} min ago`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `${hours} hour${hours > 1 ? "s" : ""} ago`;
  const days = Math.floor(hours / 24);
  return `${days} day${days > 1 ? "s" : ""} ago`;
}

/** Derive a large stat from the grounded evidence attached to a backend insight. */
export function insightStat(insight: Insight): string {
  for (const [key, value] of Object.entries(insight.evidence)) {
    if (!key.toLowerCase().includes("percent")) continue;
    const numeric = Number(value);
    if (Number.isNaN(numeric)) continue;
    const signed = key.toLowerCase().includes("change") && numeric > 0;
    const magnitude = Math.abs(numeric) >= 100 ? numeric.toFixed(0) : numeric.toFixed(1);
    return `${signed ? "+" : ""}${magnitude}%`;
  }
  for (const key of ["change_amount", "amount", "spent", "total_expenses", "current_amount"]) {
    if (!(key in insight.evidence)) continue;
    const numeric = Number(insight.evidence[key]);
    if (!Number.isNaN(numeric)) return formatMoneyCompact(numeric);
  }
  return insight.severity === "warning"
    ? "Alert"
    : insight.severity === "positive"
      ? "On track"
      : "Note";
}

export function formatSignedPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return formatPercent(value, true);
}
