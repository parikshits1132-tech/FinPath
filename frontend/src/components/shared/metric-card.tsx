import { animate, useReducedMotion } from "framer-motion";
import type { LucideIcon } from "lucide-react";
import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { cn } from "../../lib/cn";
import { formatMoney, formatPercent } from "../../lib/format";
import { Tooltip, TooltipContent, TooltipTrigger } from "../ui/tooltip";

/**
 * Direction of change. `null` means "no comparison available", which renders a
 * neutral dash rather than a misleading zero.
 */
export type ChangeDirection = "up" | "down" | "flat" | null;

export function TrendIndicator({
  direction,
  label,
  className,
}: {
  direction: ChangeDirection;
  label?: string;
  className?: string;
}) {
  const Icon = direction === "up" ? ArrowUpRight : direction === "down" ? ArrowDownRight : Minus;
  return (
    <span
      className={cn(
        "ui-trend",
        direction === "up" && "ui-trend-up",
        direction === "down" && "ui-trend-down",
        direction === "flat" && "ui-trend-flat",
        className,
      )}
    >
      <Icon size={14} aria-hidden="true" />
      {label && <span>{label}</span>}
    </span>
  );
}

export function PercentageChange({
  value,
  direction,
  className,
}: {
  value: number | null | undefined;
  direction?: ChangeDirection;
  className?: string;
}) {
  const resolved =
    direction ??
    (value === null || value === undefined || value === 0
      ? value === 0
        ? "flat"
        : null
      : value > 0
        ? "up"
        : "down");
  return (
    <span className={cn("ui-change", className)}>
      <TrendIndicator direction={resolved} label={formatPercent(value, true)} />
    </span>
  );
}

export function CurrencyDisplay({
  value,
  compact = false,
  signed = false,
  animateChanges = false,
  className,
}: {
  value: string | number;
  compact?: boolean;
  signed?: boolean;
  animateChanges?: boolean;
  className?: string;
}) {
  const numeric = typeof value === "number" ? value : Number(value);
  const reducedMotion = useReducedMotion();
  const prevRef = useRef<number>(numeric);
  const [displayed, setDisplayed] = useState<number>(numeric);

  useEffect(() => {
    if (!animateChanges || reducedMotion || Number.isNaN(numeric) || Number.isNaN(prevRef.current)) {
      prevRef.current = numeric;
      setDisplayed(numeric);
      return;
    }
    if (prevRef.current === numeric) {
      setDisplayed(numeric);
      return;
    }
    const from = prevRef.current;
    prevRef.current = numeric;
    const controls = animate(from, numeric, {
      duration: 0.36,
      ease: [0.22, 1, 0.36, 1],
      onUpdate: (latest) => setDisplayed(latest),
      onComplete: () => setDisplayed(numeric),
    });
    return () => controls.stop();
  }, [numeric, animateChanges, reducedMotion]);

  if (Number.isNaN(numeric)) {
    return <span className={cn("ui-currency", className)}>—</span>;
  }

  const formatted = compact
    ? new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        notation: "compact",
        maximumFractionDigits: 1,
      }).format(displayed)
    : formatMoney(displayed);

  return (
    <span
      className={cn(
        "ui-currency",
        numeric < 0 && "ui-currency-negative",
        compact && "ui-currency-compact",
        className,
      )}
    >
      {signed && numeric > 0 ? "+" : ""}
      {formatted}
    </span>
  );
}

export function MetricCard({
  label,
  value,
  hint,
  tooltip,
  icon: Icon,
  change,
  changeLabel,
  invertChange = false,
  tone = "default",
  footer,
  className,
}: {
  label: string;
  value: ReactNode;
  hint?: string;
  tooltip?: string;
  icon?: LucideIcon;
  change?: number | null;
  changeLabel?: string;
  /** Treat a rise as bad (e.g. expenses) so the indicator colour stays honest. */
  invertChange?: boolean;
  tone?: "default" | "positive" | "negative" | "warning" | "ai";
  footer?: ReactNode;
  className?: string;
}) {
  const rawDirection: ChangeDirection =
    change === undefined || change === null ? null : change === 0 ? "flat" : change > 0 ? "up" : "down";
  const direction: ChangeDirection =
    rawDirection === "up" && invertChange
      ? "down"
      : rawDirection === "down" && invertChange
        ? "up"
        : rawDirection;

  const card = (
    <article className={cn("ui-metric", tone !== "default" && `ui-metric-${tone}`, className)}>
      <div className="ui-metric-top">
        <span className="ui-metric-label">{label}</span>
        {Icon && (
          <span className="ui-metric-icon" aria-hidden="true">
            <Icon size={17} />
          </span>
        )}
      </div>
      <div className="ui-metric-value">{value}</div>
      <div className="ui-metric-bottom">
        {change !== undefined && change !== null ? (
          <>
            <PercentageChange value={change} direction={direction} />
            {changeLabel && <span className="ui-metric-hint">{changeLabel}</span>}
          </>
        ) : (
          hint && <span className="ui-metric-hint">{hint}</span>
        )}
      </div>
      {footer}
    </article>
  );

  if (!tooltip) return card;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <div className="ui-tooltip-target">{card}</div>
      </TooltipTrigger>
      <TooltipContent>{tooltip}</TooltipContent>
    </Tooltip>
  );
}
