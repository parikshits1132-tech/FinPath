import type { ReactNode } from "react";

import { cn } from "../../lib/cn";

export function ResponsiveTable({
  children,
  ariaLabel,
  className,
}: {
  children: ReactNode;
  ariaLabel?: string;
  className?: string;
}) {
  return (
    <div className={cn("ui-table-wrap", className)}>
      <table className="ui-table" aria-label={ariaLabel}>
        {children}
      </table>
    </div>
  );
}
