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

import { formatMoney, formatMoneyCompact, formatMonthShort } from "../../lib/format";
import type { CashFlowPoint } from "../../types";
import { EmptyState } from "../ui/states";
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
        <ComposedChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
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
            width={70}
          />
          <Tooltip
            formatter={(value, name) => [formatMoney(Number(value)), String(name)]}
            labelFormatter={(label) => labelFormatter(String(label))}
            contentStyle={{ borderRadius: 12, border: "1px solid #e6ebe7" }}
          />
          <Bar
            dataKey="income"
            name="Income"
            fill={CHART_COLORS.income}
            radius={[6, 6, 0, 0]}
            maxBarSize={26}
          />
          <Bar
            dataKey="expenses"
            name="Expenses"
            fill={CHART_COLORS.expense}
            radius={[6, 6, 0, 0]}
            maxBarSize={26}
          />
          <Line
            type="monotone"
            dataKey="net"
            name="Net"
            stroke={CHART_COLORS.net}
            strokeWidth={2}
            dot={false}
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
