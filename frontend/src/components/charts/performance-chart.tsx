import { useId } from "react";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatMoneyCompact, formatMonthShort } from "../../lib/format";
import type { PerformancePoint } from "../../types";
import { EmptyState } from "../ui/states";
import { ChartSurface } from "./chart-surface";
import { ChartTooltip } from "./chart-tooltip";
import { AXIS_STROKE, CHART_COLORS } from "./theme";
import { useChartAnimation } from "./use-chart-animation";

/**
 * Holdings-based estimated value chart. This is explicitly not a TWR/IRR
 * series: it values today's quantities at historical prices and is labelled as
 * an estimate wherever it is displayed.
 */
export function InvestmentPerformanceChart({ points }: { points: PerformancePoint[] }) {
  const animate = useChartAnimation();
  const gradientId = `investmentValueFill-${useId().replace(/:/g, "")}`;
  const data = points.map((point) => ({
    month: point.as_of,
    estimated_value: Number(point.market_value_inr),
    coverage: point.coverage_percent,
  }));

  if (data.length === 0) {
    return (
      <EmptyState
        title="No performance history yet"
        description="Refresh prices so dated observations are stored, then check back."
      />
    );
  }

  return (
    <ChartSurface ariaLabel="Estimated investment value over time" className="ui-chart">
      <div className="chart-plot">
        <ResponsiveContainer width="100%" height={280}>
          <AreaChart data={data} accessibilityLayer margin={{ top: 10, right: 10, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={CHART_COLORS.primary} stopOpacity={0.28} />
                <stop offset="100%" stopColor={CHART_COLORS.primary} stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <XAxis
              dataKey="month"
              tickFormatter={formatMonthShort}
              tick={{ fill: AXIS_STROKE, fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              minTickGap={12}
            />
            <YAxis
              tickFormatter={(value) => formatMoneyCompact(Number(value))}
              tick={{ fill: AXIS_STROKE, fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              width={72}
            />
            <Tooltip content={<ChartTooltip labelFormatter={formatMonthShort} />} />
            <Area
              type="monotone"
              dataKey="estimated_value"
              name="Estimated value"
              stroke={CHART_COLORS.primary}
              strokeWidth={2.5}
              fill={`url(#${gradientId})`}
              dot={false}
              activeDot={{ r: 5, fill: CHART_COLORS.primary, stroke: "var(--surface)", strokeWidth: 2 }}
              isAnimationActive={animate}
              animationDuration={420}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <p className="visually-hidden">
        Area chart of estimated holdings value by month. Values are holdings-based and do not model
        cash flows.
      </p>
    </ChartSurface>
  );
}
