const currencyFormatters = new Map<string, Intl.NumberFormat>();

function currencyFormatter(currency: string, compact: boolean): Intl.NumberFormat {
  const key = `${currency}:${compact ? "compact" : "exact"}`;
  const cached = currencyFormatters.get(key);
  if (cached) return cached;

  const formatter = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    ...(compact
      ? { notation: "compact" as const, maximumFractionDigits: 1 }
      : { maximumFractionDigits: 2, minimumFractionDigits: 2 }),
  });
  currencyFormatters.set(key, formatter);
  return formatter;
}

/** Format any ISO currency in en-IN grouping, returning an em dash for invalid input. */
export function formatCurrency(
  value: string | number,
  currency = "INR",
  compact = false,
): string {
  const numeric = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(numeric)) return "—";
  return currencyFormatter(currency, compact).format(numeric);
}

/** Format a money string/number as INR, returning an em dash for invalid input. */
export function formatMoney(value: string | number): string {
  return formatCurrency(value);
}

/** Compact INR formatting for axis labels and dense tiles. */
export function formatMoneyCompact(value: string | number): string {
  return formatCurrency(value, "INR", true);
}

/** Format a percentage with an explicit sign when `signed` is true. */
export function formatPercent(value: number | null | undefined, signed = false): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const rounded = Math.abs(value) >= 100 ? value.toFixed(0) : value.toFixed(1);
  return `${signed && value > 0 ? "+" : ""}${rounded}%`;
}

/** Format a numeric money delta with an explicit sign. */
export function formatSignedMoney(value: string | number): string {
  const numeric = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(numeric)) return "—";
  const formatted = formatMoney(Math.abs(numeric));
  return `${numeric >= 0 ? "+" : "−"}${formatted}`;
}

export function formatDate(value: string): string {
  if (!value) return "—";
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function formatMonth(value: string): string {
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-IN", { month: "long", year: "numeric" });
}

export function formatMonthShort(value: string): string {
  const date = new Date(`${value.slice(0, 10)}T00:00:00`);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString("en-IN", { month: "short", year: "2-digit" });
}

/** First day of the month as `YYYY-MM-01`. */
export function monthStart(month: string): string {
  return `${month}-01`;
}

/** Last day of a `YYYY-MM` month as `YYYY-MM-DD`. */
export function monthEnd(month: string): string {
  const [year, monthNumber] = month.split("-").map(Number);
  const lastDay = new Date(year, monthNumber, 0).getDate();
  return `${month}-${String(lastDay).padStart(2, "0")}`;
}

/** Current month as `YYYY-MM`. */
export function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

/** Previous calendar month as `YYYY-MM`. */
export function previousMonth(month: string): string {
  const [year, monthNumber] = month.split("-").map(Number);
  const date = new Date(year, monthNumber - 2, 1);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
}
