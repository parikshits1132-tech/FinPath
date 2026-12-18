import { InsightComparison } from "../charts/insight-comparison";
import type { Insight } from "../../types";
import { Badge } from "../ui/badge";

export function InsightCard({
  insight,
  severityLabel,
  severityVariant,
  categoryLabel,
  formatMessage,
  formatValue,
  evidenceLabels,
}: {
  insight: Insight;
  severityLabel: string;
  severityVariant: "warning" | "success" | "info";
  categoryLabel: string;
  formatMessage: (message: string) => string;
  formatValue: (key: string, value: string) => string;
  evidenceLabels?: Record<string, string>;
}) {
  const formattedMessage = formatMessage(insight.message);
  const evidenceEntries = Object.entries(insight.evidence);

  return (
    <article
      className={`ui-insight-card ui-insight-card-${insight.severity}`}
      aria-label={`${insight.title} (${severityLabel})`}
    >
      <div className="ui-insight-card-head">
        <Badge variant={severityVariant}>{severityLabel}</Badge>
        <span className="insight-category">{categoryLabel}</span>
      </div>
      <h3>{insight.title}</h3>
      <p title={formattedMessage}>{formattedMessage}</p>
      <InsightComparison evidence={insight.evidence} formatValue={formatValue} />
      {evidenceEntries.length > 0 && (
        <dl className="evidence">
          {evidenceEntries.map(([key, value]) => (
            <div key={key} className="evidence-row">
              <dt>{evidenceLabels?.[key] ?? key.replace(/_/g, " ")}</dt>
              <dd>{formatValue(key, value)}</dd>
            </div>
          ))}
        </dl>
      )}
    </article>
  );
}
