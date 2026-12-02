import { forwardRef } from "react";

import { cn } from "../../lib/cn";

export function Skeleton({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("ui-skeleton", className)} aria-hidden="true" {...props} />;
}

export const Progress = forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement> & {
    value: number;
    tone?: "primary" | "danger" | "success";
  }
>(function Progress({ value, tone = "primary", className, ...props }, ref) {
  const clamped = Math.max(0, Math.min(100, value));
  return (
    <div
      ref={ref}
      className={cn("ui-progress", className)}
      role="progressbar"
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(clamped)}
      {...props}
    >
      <div
        className={cn("ui-progress-fill", `ui-progress-${tone}`)}
        style={{ width: `${clamped}%` }}
      />
    </div>
  );
});
