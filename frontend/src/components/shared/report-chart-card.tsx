import type { ReactNode } from "react";

import { cn } from "../../lib/cn";
import { ChartCard } from "./chart-card";

export function ReportChartCard({
  title,
  description,
  actions,
  children,
  footer,
  className,
  contentClassName,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
  contentClassName?: string;
}) {
  return (
    <ChartCard
      title={title}
      description={description}
      actions={actions}
      footer={footer}
      className={cn("report-chart-card", className)}
      contentClassName={contentClassName}
    >
      {children}
    </ChartCard>
  );
}
