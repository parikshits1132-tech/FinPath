import { ArrowUpRight, CircleAlert, RefreshCw } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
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
  selectedMonth?: string;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}

const PLOT_MARGIN = 16;
const BASELINE = 166;

function mapY(rate: number): number {
  const clamped = Math.min(100, Math.max(0, rate));
  return BASELINE - (clamped / 100) * 108;
}

export function SavingsRateCard({ points, selectedMonth, loading, error, onRetry }: SavingsRateCardProps) {
  const glowId = `savingsGlow-${useId().replace(/:/g, "")}`;
  const chartPoints = useMemo(() => points.slice(-6), [points]);
  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const [chartWidth, setChartWidth] = useState(240);
  const chartRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const element = chartRef.current;
    if (!element) return;

    const updateWidth = (width: number) => {
      const nextWidth = Math.round(width);
      if (nextWidth > 0) {
        setChartWidth((current) => (current === nextWidth ? current : nextWidth));
      }
    };

    if (typeof ResizeObserver === "undefined") {
      const updateFromElement = () => updateWidth(element.getBoundingClientRect().width);
      updateFromElement();
      window.addEventListener("resize", updateFromElement);
      return () => window.removeEventListener("resize", updateFromElement);
    }

    const observer = new ResizeObserver(([entry]) => {
      updateWidth(entry.contentRect.width);
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    setActiveIndex(null);
  }, [chartPoints]);

  const series = useMemo(() => {
    const count = chartPoints.length;
    return chartPoints.map((point, index) => {
      const x = count === 1
        ? chartWidth / 2
        : PLOT_MARGIN + (index * (chartWidth - PLOT_MARGIN * 2)) / (count - 1);
      const y = mapY(point.savings_rate);
      return {
        x,
        y,
        rate: point.savings_rate,
        label: shortMonth(point.month),
        fullLabel: formatMonth(point.month),
      };
    });
  }, [chartPoints, chartWidth]);

  const defaultIndex = useMemo(() => {
    if (chartPoints.length === 0) return 0;
    if (selectedMonth) {
      for (let index = chartPoints.length - 1; index >= 0; index -= 1) {
        if (chartPoints[index].month.startsWith(selectedMonth)) return index;
      }
    }
    return chartPoints.length - 1;
  }, [chartPoints, selectedMonth]);

  const safeIndex =
    activeIndex !== null && activeIndex >= 0 && activeIndex < series.length ? activeIndex : defaultIndex;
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
      className={cn(
        CARD_BASE,
        CARD_HOVER,
        "card-fade-rise md:col-span-4 lg:col-span-4 flex min-h-[300px] flex-col gap-gutter-md lg:min-h-[320px] 2xl:min-h-[360px]",
      )}
      style={{ animationDelay: "120ms" }}
    >
      <header className="flex items-center justify-between gap-gutter-md">
        <h2 className="font-title text-title-md text-primary">
          Savings rate
        </h2>
        <Link to="/reports" aria-label="Open reports" className={cn(ICON_LINK, FOCUS_RING)}>
          <ArrowUpRight size={18} aria-hidden="true" />
        </Link>
      </header>

      {loading ? (
        <div className="min-h-[220px] flex-1 rounded-md skeleton-shimmer" role="status" aria-label="Loading savings rate" />
      ) : error ? (
        <div className="min-h-[220px] flex flex-1 flex-col items-center justify-center text-center gap-gutter-sm">
          <CircleAlert size={28} aria-hidden="true" className="text-danger" />
          <p className="font-label text-label-md text-primary">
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
        <div className="min-h-[220px] flex flex-1 flex-col items-center justify-center text-center gap-gutter-xs">
          <CircleAlert
            size={28}
            aria-hidden="true"
            className="text-secondary"
          />
          <p className="font-label text-label-md text-primary">
            No savings history yet
          </p>
          <p className="font-body text-label-sm text-secondary">
            Add income and expenses to see your monthly savings rate.
          </p>
        </div>
      ) : (
        <ChartSurface
          ariaLabel={`Monthly savings rate chart, showing ${formatPercent(active.rate)} in ${active.fullLabel}`}
          className="savings-rate-chart"
        >
          <div ref={chartRef} className="relative flex flex-1 flex-col gap-gutter-xs">
            <div className="flex items-end justify-between gap-gutter-sm">
              <span className="font-display text-display-md-mobile xl:text-display-md text-primary tabular-nums">
                {formatPercentWhole(active.rate)}
              </span>
              <span className="mb-1 font-label text-label-md text-secondary">
                {active.fullLabel}
              </span>
            </div>

            <svg
              viewBox={`0 0 ${chartWidth} 210`}
              className="w-full h-[210px] flex-none overflow-visible"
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
                className="font-label text-label-sm fill-muted"
                fontSize="12"
                textAnchor="middle"
              >
                {series.map((point) => (
                  <text key={`label-${point.label}-${point.x}`} x={point.x} y="202">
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
