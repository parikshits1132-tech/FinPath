import { motion, useReducedMotion } from "framer-motion";
import { forwardRef } from "react";

import { cn } from "../../lib/cn";
import { MOTION_TRANSITION } from "../../lib/motion";

export function Skeleton({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("ui-skeleton", className)} aria-hidden="true" {...props} />;
}

export const Progress = forwardRef<
  HTMLDivElement,
  React.HTMLAttributes<HTMLDivElement> & {
    value: number;
    tone?: "primary" | "danger" | "success" | "warning" | "ai";
  }
>(function Progress({ value, tone = "primary", className, ...props }, ref) {
  const clamped = Math.max(0, Math.min(100, value));
  const reducedMotion = useReducedMotion();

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
      <motion.div
        className={cn("ui-progress-fill", `ui-progress-${tone}`)}
        initial={reducedMotion ? false : { width: 0 }}
        animate={{ width: `${clamped}%` }}
        transition={reducedMotion ? { duration: 0 } : MOTION_TRANSITION.standard}
      />
    </div>
  );
});
