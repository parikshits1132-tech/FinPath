import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatMoneyCompact, formatMonthShort } from "../../lib/format";
import type { PerformancePoint } from "../../types";
import { EmptyState } from "../ui/states";
import { ChartTooltip } from "./chart-tooltip";
import { AXIS_STROKE, CHART_COLORS, GRID_STROKE } from "./theme";

/**
 * Holdings-based estimated value chart. This is explicitly not a TWR/IRR
 * series: it values today's quantities at historical prices and is labelled as
 * an estimate wherever it is displayed.
 */
export function InvestmentPerformanceChart({ points }: { points: PerformancePoint[] }) {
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
    <div className="ui-chart" role="img" aria-label="Estimated investment value over time">
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={data} margin={{ top: 10, right: 10, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} vertical={false} />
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
          <Line
            type="monotone"
            dataKey="estimated_value"
            name="Estimated value"
            stroke={CHART_COLORS.primary}
            strokeWidth={2.5}
            dot={false}
            activeDot={{
              r: 5,
              fill: CHART_COLORS.accent,
              stroke: "#ffffff",
              strokeWidth: 2,
            }}
            animationDuration={420}
          />
        </LineChart>
      </ResponsiveContainer>
      <p className="visually-hidden">
        Line chart of estimated holdings value by month. Values are holdings-based and do not model
        cash flows.
      </p>
    </div>
  );
}
