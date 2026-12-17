import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export function ChartSurface({
  children,
  ariaLabel,
  className,
}: {
  children: ReactNode;
  ariaLabel: string;
  className?: string;
}) {
  return (
    <div className={cn("chart-surface", className)} role="group" aria-label={ariaLabel}>
      <div className="chart-surface-content">{children}</div>
    </div>
  );
}
