import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { MetricCard } from "./metric-card";

export function TransactionSummaryCard({
  label,
  value,
  hint,
  icon,
  tone = "default",
  footer,
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  icon?: LucideIcon;
  tone?: "default" | "positive" | "negative" | "warning" | "ai";
  footer?: ReactNode;
}) {
  return (
    <MetricCard
      label={label}
      value={value}
      hint={hint}
      icon={icon}
      tone={tone}
      footer={footer}
      className="transaction-summary-card"
    />
  );
}
