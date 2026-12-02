import { formatMoney } from "../lib/format";

export {
  formatDate,
  formatMoney,
  formatMoneyCompact,
  formatMonth,
  formatPercent,
  formatSignedMoney,
} from "../lib/format";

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
