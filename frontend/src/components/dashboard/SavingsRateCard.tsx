import { ArrowUpRight, CircleAlert, RefreshCw } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { formatMonth, formatPercent } from "../../lib/format";
import { cn } from "../../lib/cn";
import type { CashFlowPoint } from "../../types";
import { ChartSurface } from "../charts/chart-surface";
import {
  CARD_BASE,
  CARD_HOVER,
  FOCUS_RING,
  ICON_LINK,
  formatPercentWhole,
  shortMonth,
} from "./helpers";

interface SavingsRateCardProps {
  points: CashFlowPoint[];
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}

const PLOT_LEFT = 16;
const PLOT_RIGHT = 216;
const BASELINE = 112;

function mapY(rate: number): number {
  const clamped = Math.min(100, Math.max(0, rate));
  return BASELINE - (clamped / 100) * 84;
}

export function SavingsRateCard({ points, loading, error, onRetry }: SavingsRateCardProps) {
  const glowId = `savingsGlow-${useId().replace(/:/g, "")}`;
  const chartPoints = useMemo(() => points.slice(-6), [points]);
  const [activeIndex, setActiveIndex] = useState<number | null>(null);

  useEffect(() => {
    setActiveIndex(null);
  }, [chartPoints]);

  const series = useMemo(() => {
    const count = chartPoints.length;
    return chartPoints.map((point, index) => {
      const x = count === 1 ? 120 : PLOT_LEFT + (index * (PLOT_RIGHT - PLOT_LEFT)) / (count - 1);
      const y = mapY(point.savings_rate);
      return {
        x,
        y,
        rate: point.savings_rate,
        label: shortMonth(point.month),
        fullLabel: formatMonth(point.month),
      };
    });
  }, [chartPoints]);

  const peakIndex = useMemo(() => {
    if (series.length === 0) return 0;
    return series.reduce((best, item, index) => (item.rate > series[best].rate ? index : best), 0);
  }, [series]);

  const safeIndex =
    activeIndex !== null && activeIndex >= 0 && activeIndex < series.length ? activeIndex : peakIndex;
  const active = series[safeIndex] ?? null;

  const path = useMemo(() => {
    if (series.length === 0) return "";
    let d = `M ${series[0].x} ${series[0].y}`;
    for (let i = 1; i < series.length; i += 1) {
      const previous = series[i - 1];
      const current = series[i];
      const midX = (previous.x + current.x) / 2;
      d += ` H ${midX} V ${current.y} H ${current.x}`;
    }
    return d;
  }, [series]);

  return (
    <article
      className={cn(CARD_BASE, CARD_HOVER, "card-fade-rise md:col-span-4 lg:col-span-3 flex flex-col gap-gutter-md")}
      style={{ animationDelay: "120ms" }}
    >
      <header className="flex items-center justify-between gap-gutter-md">
        <h2 className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
          Savings rate
        </h2>
        <Link to="/reports" aria-label="Open reports" className={cn(ICON_LINK, FOCUS_RING)}>
          <ArrowUpRight size={18} aria-hidden="true" />
        </Link>
      </header>

      {loading ? (
        <div className="h-[190px] rounded-md skeleton-shimmer" role="status" aria-label="Loading savings rate" />
      ) : error ? (
        <div className="h-[190px] flex flex-col items-center justify-center text-center gap-gutter-sm">
          <CircleAlert size={28} aria-hidden="true" className="text-light-error dark:text-dark-error" />
          <p className="font-label text-label-md text-light-on-surface dark:text-dark-on-surface">
            Savings history unavailable
          </p>
          <button
            type="button"
            onClick={onRetry}
            className={cn(
              "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
              FOCUS_RING,
            )}
          >
            <RefreshCw size={14} aria-hidden="true" /> Retry
          </button>
        </div>
      ) : series.length === 0 || !active ? (
        <div className="h-[190px] flex flex-col items-center justify-center text-center gap-gutter-xs">
          <CircleAlert
            size={28}
            aria-hidden="true"
            className="text-light-on-surface-variant dark:text-dark-on-surface-variant"
          />
          <p className="font-label text-label-md text-light-on-surface dark:text-dark-on-surface">
            No savings history yet
          </p>
          <p className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Add income and expenses to see your monthly savings rate.
          </p>
        </div>
      ) : (
        <ChartSurface
          ariaLabel={`Monthly savings rate chart, showing ${formatPercent(active.rate)} in ${active.fullLabel}`}
          className="savings-rate-chart"
        >
          <div className="relative flex-1 flex flex-col justify-end min-h-[190px]">
            <div className="flex justify-center mb-gutter-sm">
              <span className="inline-flex items-center gap-gutter-xs px-gutter-md py-gutter-xs rounded-full bg-tooltip-surface text-on-tooltip font-label text-label-sm tabular-nums shadow-[0_8px_20px_-4px_rgba(15,23,42,0.28)] transition-all duration-tooltip-enter">
                <span className="text-tooltip-highlight font-semibold">
                  {formatPercentWhole(active.rate)}
                </span>
                <span>· {active.label}</span>
              </span>
            </div>

            <svg
              viewBox="0 0 240 135"
              className="w-full h-[135px] overflow-visible"
              role="img"
              aria-label={`Monthly savings rate step-line chart, showing ${formatPercent(active.rate)} in ${active.fullLabel}`}
            >
              <defs>
                <filter id={glowId} x="-20%" y="-20%" width="140%" height="140%">
                  <feDropShadow dx="0" dy="4" stdDeviation="4" floodColor="var(--chart-savings)" floodOpacity="0.35" />
                </filter>
              </defs>

              <g stroke="var(--chart-savings)" strokeOpacity="0.28" strokeWidth="1.5">
                {series.map((point) => (
                  <line
                    key={`stem-${point.label}-${point.x}`}
                    x1={point.x}
                    y1={point.y}
                    x2={point.x}
                    y2={BASELINE}
                  />
                ))}
              </g>

              <path
                d={path}
                pathLength="1"
                fill="none"
                stroke="var(--chart-savings)"
                strokeWidth="2.5"
                strokeLinejoin="round"
                strokeLinecap="round"
                filter={`url(#${glowId})`}
                className="chart-line-draw"
              />

              <circle
                cx={active.x}
                cy={active.y}
                r="5"
                fill="var(--chart-savings)"
                stroke="var(--surface)"
                strokeWidth="2"
              />

              {series.map((point, index) => (
                <circle
                  key={`hit-${point.label}-${point.x}`}
                  cx={point.x}
                  cy={point.y}
                  r="10"
                  fill="transparent"
                  tabIndex={0}
                  role="button"
                  aria-label={`${point.fullLabel}: ${formatPercent(point.rate)} savings rate`}
                  onMouseEnter={() => setActiveIndex(index)}
                  onFocus={() => setActiveIndex(index)}
                  onMouseLeave={() => setActiveIndex(null)}
                  onBlur={() => setActiveIndex(null)}
                  className={cn("cursor-pointer outline-none", FOCUS_RING)}
                />
              ))}

              <g
                className="font-label text-label-sm fill-light-on-surface-variant dark:fill-dark-on-surface-variant"
                fontSize="11"
                textAnchor="middle"
              >
                {series.map((point) => (
                  <text key={`label-${point.label}-${point.x}`} x={point.x} y="130">
                    {point.label}
                  </text>
                ))}
              </g>
            </svg>
          </div>
        </ChartSurface>
      )}
    </article>
  );
}
