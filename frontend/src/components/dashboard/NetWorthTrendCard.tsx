import { ArrowUpRight, CircleAlert, RefreshCw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { formatMoney, formatMoneyCompact } from "../../lib/format";
import { cn } from "../../lib/cn";
import { ChartSurface } from "../charts/chart-surface";
import { CHART_COLORS } from "../charts/theme";
import type { NetWorthSnapshot } from "../../types";
import { CARD_BASE, FOCUS_RING, ICON_LINK, shortMonth } from "./helpers";

interface NetWorthTrendCardProps {
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  snapshots: NetWorthSnapshot[];
}

const SERIES = [
  { key: "net", label: "Net worth", color: CHART_COLORS.primary },
  { key: "assets", label: "Assets", color: CHART_COLORS.income },
  { key: "liabilities", label: "Liabilities", color: CHART_COLORS.expense },
] as const;

type SeriesKey = (typeof SERIES)[number]["key"];

const PLOT_LEFT = 16;
const PLOT_RIGHT = 464;
const PLOT_TOP = 24;
const PLOT_BOTTOM = 100;

function valueFor(snapshot: NetWorthSnapshot, key: SeriesKey): number {
  if (key === "net") return Number(snapshot.net_worth);
  if (key === "assets") return Number(snapshot.total_assets);
  return Number(snapshot.total_liabilities);
}

function smoothPath(points: Array<{ x: number; y: number }>): string {
  if (points.length === 0) return "";
  if (points.length === 1) return `M ${points[0].x} ${points[0].y}`;
  let d = `M ${points[0].x} ${points[0].y}`;
  for (let i = 0; i < points.length - 1; i += 1) {
    const previous = points[Math.max(0, i - 1)];
    const current = points[i];
    const next = points[i + 1];
    const following = points[Math.min(points.length - 1, i + 2)];
    const cp1x = current.x + (next.x - previous.x) / 6;
    const cp1y = current.y + (next.y - previous.y) / 6;
    const cp2x = next.x - (following.x - current.x) / 6;
    const cp2y = next.y - (following.y - current.y) / 6;
    d += ` C ${cp1x} ${cp1y}, ${cp2x} ${cp2y}, ${next.x} ${next.y}`;
  }
  return d;
}

export function NetWorthTrendCard({
  loading,
  error,
  onRetry,
  snapshots,
}: NetWorthTrendCardProps) {
  const slice = useMemo(() => snapshots.slice(-6), [snapshots]);
  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const [activeSeries, setActiveSeries] = useState<SeriesKey | null>(null);
  const [visibleSeries, setVisibleSeries] = useState<Record<SeriesKey, boolean>>({
    net: true,
    assets: true,
    liabilities: true,
  });

  useEffect(() => {
    setActiveIndex(null);
  }, [slice]);

  const chart = useMemo(() => {
    const count = slice.length;
    const allValues = slice.flatMap((snapshot) =>
      SERIES.map((series) => valueFor(snapshot, series.key)),
    );
    const rawMin = allValues.length ? Math.min(...allValues) : 0;
    const rawMax = allValues.length ? Math.max(...allValues) : 1;
    const span = rawMax - rawMin || Math.max(1, Math.abs(rawMax));
    const min = rawMin - span * 0.08;
    const max = rawMax + span * 0.08;

    const xFor = (index: number) =>
      count === 1 ? 240 : PLOT_LEFT + (index * (PLOT_RIGHT - PLOT_LEFT)) / (count - 1);
    const yFor = (value: number) =>
      PLOT_BOTTOM - ((value - min) / (max - min)) * (PLOT_BOTTOM - PLOT_TOP);

    const seriesPoints = SERIES.map((series) => ({
      ...series,
      points: slice.map((snapshot, index) => ({
        x: xFor(index),
        y: yFor(valueFor(snapshot, series.key)),
        value: valueFor(snapshot, series.key),
      })),
    }));

    return { seriesPoints, xFor };
  }, [slice]);

  const safeIndex =
    activeIndex !== null && activeIndex >= 0 && activeIndex < slice.length
      ? activeIndex
      : slice.length - 1;
  const activeSnapshot = slice[safeIndex] ?? null;
  const visibleCount = Object.values(visibleSeries).filter(Boolean).length;

  const summary = useMemo(() => {
    if (slice.length === 0) return "No net worth snapshots recorded yet";
    const first = slice[0];
    const last = slice[slice.length - 1];
    return `Net worth from ${formatMoneyCompact(first.net_worth)} in ${shortMonth(first.snapshot_month)} to ${formatMoneyCompact(last.net_worth)} in ${shortMonth(last.snapshot_month)}`;
  }, [slice]);

  return (
    <article
      className={cn(
        CARD_BASE,
        "card-fade-rise md:col-span-4 lg:col-span-7 flex flex-col justify-between gap-gutter-md",
      )}
      style={{ animationDelay: "420ms" }}
      aria-labelledby="net-worth-trend-title"
    >
      <header className="flex flex-wrap items-center justify-between gap-gutter-md">
        <h2
          id="net-worth-trend-title"
          className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface"
        >
          Net worth trend
        </h2>
        <div className="flex items-center gap-gutter-sm">
          {activeSnapshot && (
            <span className="inline-flex items-center gap-gutter-xs px-gutter-md py-gutter-xs rounded-full bg-tooltip-surface text-on-tooltip font-label text-label-sm tabular-nums shadow-sm">
              <span className="text-tooltip-highlight font-semibold">
                {formatMoneyCompact(activeSnapshot.net_worth)}
              </span>
              <span>· {shortMonth(activeSnapshot.snapshot_month)}</span>
            </span>
          )}
          <Link to="/net-worth" aria-label="Open net worth" className={cn(ICON_LINK, FOCUS_RING)}>
            <ArrowUpRight size={18} aria-hidden="true" />
          </Link>
        </div>
      </header>

      {loading ? (
        <div
          className="h-[160px] rounded-md skeleton-shimmer"
          role="status"
          aria-label="Loading net worth trend"
        />
      ) : error ? (
        <div className="h-[160px] flex flex-col items-center justify-center text-center gap-gutter-sm">
          <CircleAlert size={28} aria-hidden="true" className="text-light-error dark:text-dark-error" />
          <p className="font-label text-label-md text-light-on-surface dark:text-dark-on-surface">
            Net worth history unavailable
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
      ) : slice.length === 0 ? (
        <div className="h-[160px] flex flex-col items-center justify-center text-center gap-gutter-sm">
          <CircleAlert
            size={28}
            aria-hidden="true"
            className="text-light-on-surface-variant dark:text-dark-on-surface-variant"
          />
          <p className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
            No net worth history yet
          </p>
          <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Monthly snapshots of assets and liabilities will appear here.
          </p>
        </div>
      ) : (
        <ChartSurface
          ariaLabel={`Net worth trend comparing net worth, assets and liabilities. ${summary}`}
          className="net-worth-trend-chart"
        >
          <div className="overflow-x-auto pb-gutter-xs">
            <svg
              viewBox="0 0 520 135"
              className="min-w-[440px] w-full h-[150px] overflow-visible"
              role="img"
              aria-label={`Net worth trend comparing net worth, assets and liabilities. ${summary}`}
            >
              {chart.seriesPoints
                .filter((series) => visibleSeries[series.key])
                .map((series) => (
                  <path
                    key={series.key}
                    d={smoothPath(series.points)}
                    pathLength="1"
                    fill="none"
                    stroke={series.color}
                    strokeWidth={series.key === "net" ? 3 : 2}
                    strokeOpacity={
                      activeSeries && activeSeries !== series.key
                        ? 0.16
                        : series.key === "net"
                          ? 1
                          : 0.7
                    }
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="chart-line-draw"
                    onMouseEnter={() => setActiveSeries(series.key)}
                    onMouseLeave={() => setActiveSeries(null)}
                  />
                ))}

              {chart.seriesPoints
                .filter((series) => visibleSeries[series.key])
                .map((series) => {
                  const point = series.points[safeIndex];
                  if (!point) return null;
                  return (
                    <circle
                      key={`marker-${series.key}`}
                      cx={point.x}
                      cy={point.y}
                      r={series.key === "net" ? 5 : 3.5}
                      fill={series.color}
                      stroke="var(--surface)"
                      strokeWidth="2"
                    />
                  );
                })}

              <g
                className="font-label text-label-sm fill-light-on-surface-variant dark:fill-dark-on-surface-variant"
                fontSize="11"
                textAnchor="middle"
                fontFamily="Inter, sans-serif"
              >
                {slice.map((snapshot, index) => (
                  <text key={snapshot.id} x={chart.xFor(index)} y="124">
                    {shortMonth(snapshot.snapshot_month)}
                  </text>
                ))}
              </g>

              {slice.map((snapshot, index) => (
                <circle
                  key={`hit-${snapshot.id}`}
                  cx={chart.xFor(index)}
                  cy="62"
                  r="14"
                  fill="transparent"
                  tabIndex={0}
                  role="button"
                  aria-label={`${shortMonth(snapshot.snapshot_month)}: net worth ${formatMoney(snapshot.net_worth)}`}
                  onMouseEnter={() => setActiveIndex(index)}
                  onFocus={() => setActiveIndex(index)}
                  onMouseLeave={() => setActiveIndex(null)}
                  onBlur={() => setActiveIndex(null)}
                  className={cn("cursor-pointer outline-none", FOCUS_RING)}
                />
              ))}
            </svg>
          </div>
          <div className="chart-series-legend" role="group" aria-label="Toggle net worth series">
            {SERIES.map((series) => (
              <button
                type="button"
                key={series.key}
                className="chart-series-toggle"
                aria-pressed={visibleSeries[series.key]}
                disabled={visibleSeries[series.key] && visibleCount === 1}
                onClick={() => {
                  if (visibleSeries[series.key] && visibleCount === 1) return;
                  setVisibleSeries((previous) => ({
                    ...previous,
                    [series.key]: !previous[series.key],
                  }));
                }}
                onMouseEnter={() => setActiveSeries(series.key)}
                onMouseLeave={() => setActiveSeries(null)}
                onFocus={() => setActiveSeries(series.key)}
                onBlur={() => setActiveSeries(null)}
              >
                <span className="ui-legend-swatch" style={{ background: series.color }} aria-hidden="true" />
                {series.label}
              </button>
            ))}
          </div>
        </ChartSurface>
      )}
    </article>
  );
}
