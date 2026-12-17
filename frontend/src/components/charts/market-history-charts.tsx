import { useEffect, useId, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { api } from "../../api";
import { formatCurrency, formatDate } from "../../lib/format";
import type { MarketQuote } from "../../types";
import { ErrorState, LoadingState } from "../ui/states";
import { ChartSurface } from "./chart-surface";
import { AXIS_STROKE, CHART_COLORS } from "./theme";
import { useChartAnimation } from "./use-chart-animation";

interface PriceHistoryPoint {
  asset_symbol: string;
  price: string;
  quote_currency: string;
  market_timestamp: string;
}

interface ChartPoint extends Omit<PriceHistoryPoint, "price"> {
  price: number;
  change_percent: number | null;
}

function usePriceHistory(quote: MarketQuote, limit: number, enabled = true) {
  const params = new URLSearchParams({
    asset_type: quote.asset_type,
    provider: quote.provider,
    limit: String(limit),
  });

  return useQuery({
    queryKey: [
      "market",
      "price-history",
      quote.asset_symbol,
      quote.asset_type,
      quote.provider,
      limit,
    ],
    queryFn: () =>
      api.get<PriceHistoryPoint[]>(
        `/market-data/prices/${encodeURIComponent(quote.asset_symbol)}/history?${params.toString()}`,
      ),
    enabled,
    staleTime: 5 * 60 * 1000,
  });
}

function chartPoints(points: PriceHistoryPoint[]): ChartPoint[] {
  const ordered = [...points].sort(
    (left, right) => Date.parse(left.market_timestamp) - Date.parse(right.market_timestamp),
  );
  return ordered.map((point, index) => {
    const previous = index > 0 ? Number(ordered[index - 1].price) : 0;
    const current = Number(point.price);
    return {
      ...point,
      price: current,
      change_percent: previous > 0 ? ((current - previous) / previous) * 100 : null,
    };
  });
}

function HistoryTooltip({
  active,
  payload,
  label,
  currency,
}: {
  active?: boolean;
  payload?: Array<{ payload?: ChartPoint }>;
  label?: string | number;
  currency: string;
}) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;

  const timestamp = String(label ?? point.market_timestamp);
  const parsedDate = new Date(timestamp);
  const formattedDate = Number.isNaN(parsedDate.getTime())
    ? formatDate(timestamp)
    : parsedDate.toLocaleString("en-IN", {
        day: "2-digit",
        month: "short",
        year: "numeric",
      });

  return (
    <div className="glass-surface ui-chart-tooltip">
      <div className="ui-chart-tooltip-head">
        <strong>{formattedDate}</strong>
      </div>
      <ul className="ui-chart-tooltip-list">
        <li>
          <span className="ui-chart-tooltip-dot" style={{ background: CHART_COLORS.primary }} />
          <span className="ui-chart-tooltip-name">Price</span>
          <strong>{formatCurrency(point.price, currency)}</strong>
        </li>
        <li className="ui-chart-tooltip-change">
          <span className="ui-chart-tooltip-name">Change since prior observation</span>
          <strong>
            {point.change_percent === null
              ? "—"
              : `${point.change_percent > 0 ? "+" : ""}${point.change_percent.toFixed(2)}%`}
          </strong>
        </li>
      </ul>
    </div>
  );
}

export function MarketHistoryChart({ quote }: { quote: MarketQuote }) {
  const animate = useChartAnimation();
  const gradientId = `marketHistory-${useId().replace(/:/g, "")}`;
  const historyQuery = usePriceHistory(quote, 200);
  const data = chartPoints(historyQuery.data ?? []);

  if (historyQuery.isLoading) return <LoadingState label={`Loading ${quote.asset_symbol} price history`} rows={1} />;
  if (historyQuery.isError) {
    return (
      <ErrorState
        message={`Price history for ${quote.asset_symbol} could not be loaded.`}
        onRetry={() => void historyQuery.refetch()}
      />
    );
  }
  if (data.length === 0) {
    return (
      <div className="chart-empty-state" role="status">
        No stored historical prices are available for {quote.asset_symbol} yet.
      </div>
    );
  }

  return (
    <ChartSurface
      ariaLabel={`${quote.asset_symbol} price history in ${quote.quote_currency}`}
      className="ui-chart market-history-chart"
    >
      <div className="chart-plot">
        <ResponsiveContainer width="100%" height={280}>
          <AreaChart data={data} accessibilityLayer margin={{ top: 10, right: 12, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={CHART_COLORS.primary} stopOpacity={0.28} />
                <stop offset="100%" stopColor={CHART_COLORS.primary} stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <XAxis
              dataKey="market_timestamp"
              tickFormatter={(value: string) =>
                new Date(value).toLocaleDateString("en-IN", { month: "short", day: "numeric" })
              }
              tick={{ fill: AXIS_STROKE, fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              minTickGap={20}
            />
            <YAxis
              domain={["auto", "auto"]}
              tickFormatter={(value: number) => formatCurrency(value, quote.quote_currency, true)}
              tick={{ fill: AXIS_STROKE, fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              width={82}
            />
            <Tooltip content={<HistoryTooltip currency={quote.quote_currency} />} />
            <Area
              type="monotone"
              dataKey="price"
              name="Price"
              stroke={CHART_COLORS.primary}
              strokeWidth={2.5}
              fill={`url(#${gradientId})`}
              dot={false}
              activeDot={{ r: 5, fill: CHART_COLORS.primary, stroke: "var(--surface)", strokeWidth: 2 }}
              isAnimationActive={animate}
              animationDuration={480}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </ChartSurface>
  );
}

export function MarketQuoteSparkline({ quote }: { quote: MarketQuote }) {
  const [isVisible, setIsVisible] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const animate = useChartAnimation();
  const gradientId = `marketSpark-${useId().replace(/:/g, "")}`;
  const historyQuery = usePriceHistory(quote, 30, isVisible);
  const data = chartPoints(historyQuery.data ?? []);

  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    if (!("IntersectionObserver" in window)) {
      setIsVisible(true);
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setIsVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "160px" },
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  if (historyQuery.isError) {
    return (
      <button
        type="button"
        className="market-sparkline-retry"
        onClick={() => void historyQuery.refetch()}
        aria-label={`Retry loading ${quote.asset_symbol} price history`}
        title="Price history could not be loaded"
      >
        Retry
      </button>
    );
  }

  if (!isVisible || historyQuery.isLoading) {
    return <span ref={ref} className="market-sparkline-placeholder" role="status" aria-label="Loading price history" />;
  }

  if (data.length === 0) {
    return (
      <span
        ref={ref}
        className="market-sparkline-empty"
        role="img"
        aria-label={`No stored price history for ${quote.asset_symbol}`}
        title="No stored price history"
      >
        No history
      </span>
    );
  }

  return (
    <div
      ref={ref}
      className="market-sparkline"
      role="img"
      aria-label={`${quote.asset_symbol} historical price trend`}
      title={`${quote.asset_symbol} historical price trend in ${quote.quote_currency}`}
    >
      <ResponsiveContainer width="100%" height={44}>
        <AreaChart data={data} accessibilityLayer margin={{ top: 4, right: 2, bottom: 2, left: 2 }}>
          <defs>
            <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={CHART_COLORS.primary} stopOpacity={0.24} />
              <stop offset="100%" stopColor={CHART_COLORS.primary} stopOpacity={0} />
            </linearGradient>
          </defs>
          <Tooltip content={<HistoryTooltip currency={quote.quote_currency} />} />
          <Area
            type="monotone"
            dataKey="price"
            stroke={CHART_COLORS.primary}
            strokeWidth={2}
            fill={`url(#${gradientId})`}
            dot={false}
            activeDot={{ r: 3, fill: CHART_COLORS.primary, stroke: "var(--surface)", strokeWidth: 1 }}
            isAnimationActive={animate}
            animationDuration={380}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
