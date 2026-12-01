import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatMoney, formatMoneyCompact, formatMonthShort } from "../../lib/format";
import type { NetWorthSnapshot } from "../../types";
import { EmptyState } from "../ui/states";
import { AXIS_STROKE, CHART_COLORS, GRID_STROKE } from "./theme";

export function NetWorthAreaChart({ snapshots }: { snapshots: NetWorthSnapshot[] }) {
  if (snapshots.length === 0) {
    return (
      <EmptyState
        title="No snapshots yet"
        description="Build a net-worth snapshot to start the historical trend."
      />
    );
  }

  const data = snapshots.map((snapshot) => ({
    month: snapshot.snapshot_month,
    net_worth: Number(snapshot.net_worth),
    assets: Number(snapshot.total_assets),
    liabilities: Number(snapshot.total_liabilities),
    is_estimated: snapshot.is_estimated,
  }));

  return (
    <div className="ui-chart" role="img" aria-label="Net worth trend over time">
      <ResponsiveContainer width="100%" height={280}>
        <AreaChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <defs>
            <linearGradient id="netWorthFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={CHART_COLORS.income} stopOpacity={0.28} />
              <stop offset="100%" stopColor={CHART_COLORS.income} stopOpacity={0.02} />
            </linearGradient>
          </defs>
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
            width={70}
          />
          <Tooltip
            formatter={(value, name) => [formatMoney(Number(value)), String(name)]}
            labelFormatter={(label) => formatMonthShort(String(label))}
            contentStyle={{ borderRadius: 12, border: "1px solid #e6ebe7" }}
          />
          <Area
            type="monotone"
            dataKey="net_worth"
            name="Net worth"
            stroke={CHART_COLORS.income}
            strokeWidth={2.5}
            fill="url(#netWorthFill)"
          />
        </AreaChart>
      </ResponsiveContainer>
      <p className="visually-hidden">
        Area chart of net worth by month. Point values are available in the tooltip.
      </p>
    </div>
  );
}
