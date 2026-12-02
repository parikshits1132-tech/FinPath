import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatMoneyCompact, formatMonthShort } from "../../lib/format";
import type { CashFlowPoint } from "../../types";
import { EmptyState } from "../ui/states";
import { ChartTooltip } from "./chart-tooltip";
import { AXIS_STROKE, CHART_COLORS, GRID_STROKE } from "./theme";

export function CashFlowChart({
  points,
  labelFormatter = formatMonthShort,
}: {
  points: CashFlowPoint[];
  /** Axis and tooltip label renderer; defaults to short months. */
  labelFormatter?: (value: string) => string;
}) {
  const hasData = points.some(
    (point) => Number(point.income) !== 0 || Number(point.expenses) !== 0,
  );
  if (!hasData) {
    return (
      <EmptyState
        title="No cash flow yet"
        description="Import a statement or add transactions to see income and spending trends."
      />
    );
  }

  return (
    <div
      className="ui-chart"
      role="img"
      aria-label="Monthly income, expenses, and net cash flow chart"
    >
      <ResponsiveContainer width="100%" height={280}>
        <ComposedChart data={points} margin={{ top: 10, right: 10, bottom: 0, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} vertical={false} />
          <XAxis
            dataKey="month"
            tickFormatter={labelFormatter}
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
          <Tooltip
            cursor={{ fill: "rgba(77, 141, 247, 0.08)" }}
            content={<ChartTooltip labelFormatter={labelFormatter} />}
          />
          <Bar
            dataKey="income"
            name="Income"
            fill={CHART_COLORS.income}
            radius={[6, 6, 0, 0]}
            maxBarSize={26}
            animationDuration={420}
          />
          <Bar
            dataKey="expenses"
            name="Expenses"
            fill={CHART_COLORS.expense}
            radius={[6, 6, 0, 0]}
            maxBarSize={26}
            animationDuration={420}
          />
          <Line
            type="monotone"
            dataKey="net"
            name="Net"
            stroke={CHART_COLORS.primary}
            strokeWidth={2.5}
            dot={{ r: 2.5, fill: CHART_COLORS.primary, strokeWidth: 0 }}
            activeDot={{ r: 5, fill: CHART_COLORS.accent, stroke: "#fff", strokeWidth: 2 }}
            animationDuration={500}
          />
        </ComposedChart>
      </ResponsiveContainer>
      <p className="visually-hidden">
        Income and expenses per month with a net cash-flow line. Values are shown in the tooltip
        for each month.
      </p>
    </div>
  );
}
