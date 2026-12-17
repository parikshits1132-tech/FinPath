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
import type { NetWorthSnapshot } from "../../types";
import { EmptyState } from "../ui/states";
import { ChartSurface } from "./chart-surface";
import { ChartTooltip } from "./chart-tooltip";
import { AXIS_STROKE, CHART_COLORS } from "./theme";
import { useChartAnimation } from "./use-chart-animation";

export function NetWorthAreaChart({ snapshots }: { snapshots: NetWorthSnapshot[] }) {
  const animate = useChartAnimation();
  const gradientId = `netWorthFill-${useId().replace(/:/g, "")}`;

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
    <ChartSurface ariaLabel="Net worth trend over time" className="ui-chart">
      <div className="chart-plot">
        <ResponsiveContainer width="100%" height={280}>
          <AreaChart data={data} accessibilityLayer margin={{ top: 10, right: 10, bottom: 0, left: 0 }}>
            <defs>
              <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={CHART_COLORS.primary} stopOpacity={0.3} />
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
            <Tooltip content={<ChartTooltip labelFormatter={formatMonthShort} showBasis />} />
            <Area
              type="monotone"
              dataKey="net_worth"
              name="Net worth"
              stroke={CHART_COLORS.primary}
              strokeWidth={2.5}
              fill={`url(#${gradientId})`}
              isAnimationActive={animate}
              animationDuration={460}
              dot={(props) => {
                const { cx, cy, payload, index } = props as {
                  cx?: number;
                  cy?: number;
                  payload?: { is_estimated?: boolean };
                  index?: number;
                };
                if (cx === undefined || cy === undefined || !payload?.is_estimated) {
                  return <g key={`dot-${index ?? 0}`} />;
                }
                return (
                  <circle
                    key={`estimated-${index ?? 0}`}
                    cx={cx}
                    cy={cy}
                    r={3.5}
                    fill="var(--surface)"
                    stroke={CHART_COLORS.warning}
                    strokeWidth={2}
                  />
                );
              }}
              activeDot={{ r: 5, fill: CHART_COLORS.primary, stroke: "var(--surface)", strokeWidth: 2 }}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
      <p className="visually-hidden">
        Area chart of net worth by month. Estimated backfilled points are marked in the tooltip and
        with amber ring markers.
      </p>
    </ChartSurface>
  );
}
