import { ChartSurface } from "./chart-surface";

interface PairDefinition {
  left: string;
  right: string;
  leftColor: string;
  rightColor: string;
}

const COMPARISON_PAIRS: PairDefinition[] = [
  { left: "income", right: "expenses", leftColor: "var(--chart-income)", rightColor: "var(--chart-expense)" },
  { left: "spent", right: "limit", leftColor: "var(--chart-expense)", rightColor: "var(--chart-inactive)" },
  { left: "category_amount", right: "total_expenses", leftColor: "var(--chart-expense)", rightColor: "var(--chart-inactive)" },
  { left: "current_amount", right: "previous_amount", leftColor: "var(--chart-primary)", rightColor: "var(--chart-inactive)" },
  { left: "current_net_worth", right: "previous_net_worth", leftColor: "var(--chart-primary)", rightColor: "var(--chart-inactive)" },
];

function parseEvidenceNumber(value: string): number | null {
  const parsed = Number(value.trim().replace(/,/g, "").replace(/%$/, ""));
  return Number.isFinite(parsed) ? parsed : null;
}

export function InsightComparison({
  evidence,
  formatValue,
}: {
  evidence: Record<string, string>;
  formatValue: (key: string, value: string) => string;
}) {
  const pair = COMPARISON_PAIRS.find(
    ({ left, right }) => evidence[left] !== undefined && evidence[right] !== undefined,
  );
  if (!pair) return null;

  const leftValue = parseEvidenceNumber(evidence[pair.left]);
  const rightValue = parseEvidenceNumber(evidence[pair.right]);
  if (leftValue === null || rightValue === null) return null;

  const maximum = Math.max(Math.abs(leftValue), Math.abs(rightValue), 1);
  const leftLabel = pair.left.replace(/_/g, " ");
  const rightLabel = pair.right.replace(/_/g, " ");

  return (
    <ChartSurface
      ariaLabel={`${leftLabel}: ${formatValue(pair.left, evidence[pair.left])}; ${rightLabel}: ${formatValue(pair.right, evidence[pair.right])}`}
      className="insight-comparison"
    >
      {[{ key: pair.left, value: leftValue, color: pair.leftColor }, { key: pair.right, value: rightValue, color: pair.rightColor }].map(
        (item) => (
          <div className="insight-comparison-row" key={item.key}>
            <div className="insight-comparison-label">
              <span>{item.key.replace(/_/g, " ")}</span>
              <strong>{formatValue(item.key, evidence[item.key])}</strong>
            </div>
            <div
              className="insight-comparison-track"
              role="img"
              aria-label={`${item.key.replace(/_/g, " ")} ${formatValue(item.key, evidence[item.key])}`}
            >
              <span
                style={{
                  width: `${(Math.abs(item.value) / maximum) * 100}%`,
                  background: item.color,
                }}
              />
            </div>
          </div>
        ),
      )}
    </ChartSurface>
  );
}
