import { formatMoney, formatPercent } from "../../lib/format";

interface TooltipPayloadItem {
  name?: string | number;
  value?: string | number;
  color?: string;
  payload?: { is_estimated?: boolean };
}

export function ChartTooltip({
  active,
  payload,
  label,
  labelFormatter,
  showBasis = false,
  total,
}: {
  active?: boolean;
  payload?: TooltipPayloadItem[];
  label?: string | number;
  labelFormatter?: (label: string) => string;
  showBasis?: boolean;
  total?: number;
}) {
  if (!active || !payload || payload.length === 0) return null;

  const formattedLabel = labelFormatter ? labelFormatter(String(label ?? "")) : String(label ?? "");
  const isEstimated = Boolean(payload[0]?.payload?.is_estimated);

  return (
    <div className="glass-surface ui-chart-tooltip">
      <div className="ui-chart-tooltip-head">
        <strong>{formattedLabel}</strong>
        {showBasis && (
          <span className={isEstimated ? "ui-badge ui-badge-warning" : "ui-badge ui-badge-success"}>
            {isEstimated ? "Estimated" : "Actual"}
          </span>
        )}
      </div>
      <ul className="ui-chart-tooltip-list">
        {payload.map((entry, idx) => (
          <li key={`${String(entry.name ?? idx)}-${idx}`}>
            <span
              className="ui-chart-tooltip-dot"
              style={{ background: entry.color ?? "var(--primary)" }}
            />
            <span className="ui-chart-tooltip-name">{String(entry.name ?? "Value")}</span>
            {total !== undefined && total > 0 && (
              <span className="ui-chart-tooltip-share">
                {formatPercent((Number(entry.value ?? 0) / total) * 100)}
              </span>
            )}
            <strong className="ui-currency">{formatMoney(Number(entry.value ?? 0))}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}
