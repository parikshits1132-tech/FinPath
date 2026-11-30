const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
  minimumFractionDigits: 2,
});

export function formatMoney(value: string | number): string {
  const numeric = typeof value === "number" ? value : Number(value);
  if (Number.isNaN(numeric)) return "—";
  return inr.format(numeric);
}

export function Money({
  value,
  className = "",
}: {
  value: string | number;
  className?: string;
}) {
  const numeric = typeof value === "number" ? value : Number(value);
  return (
    <span className={`money ${numeric < 0 ? "money-negative" : ""} ${className}`.trim()}>
      {formatMoney(numeric)}
    </span>
  );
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
