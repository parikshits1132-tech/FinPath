import { formatPercent } from "../../lib/format";
import { cn } from "../../lib/cn";

export function DotMatrixProgress({
  value,
  label,
  dots = 20,
  className,
}: {
  value: number;
  label: string;
  dots?: number;
  className?: string;
}) {
  const actual = Number.isFinite(value) ? Math.max(0, value) : 0;
  const filled = Math.round((Math.min(100, actual) / 100) * dots);
  const tone = actual > 100 ? "danger" : actual > 80 ? "warning" : "positive";

  return (
    <div
      className={cn("dot-matrix-progress", `dot-matrix-progress-${tone}`, className)}
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.min(100, Math.round(actual))}
      aria-valuetext={`${formatPercent(actual)} used${actual > 100 ? "; over budget" : ""}`}
      title={`${label}: ${formatPercent(actual)} used`}
    >
      {Array.from({ length: dots }, (_, index) => (
        <span
          key={index}
          className={index < filled ? "dot-matrix-dot dot-matrix-dot-filled" : "dot-matrix-dot"}
          aria-hidden="true"
        />
      ))}
    </div>
  );
}
