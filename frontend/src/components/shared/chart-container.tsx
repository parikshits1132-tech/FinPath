import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export function ChartContainer({
  children,
  ariaLabel,
  className,
}: {
  children: ReactNode;
  ariaLabel?: string;
  className?: string;
}) {
  return (
    <div
      className={cn("ui-chart-container", className)}
      role={ariaLabel ? "group" : undefined}
      aria-label={ariaLabel}
    >
      {children}
    </div>
  );
}
