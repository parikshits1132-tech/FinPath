import { useId, useMemo, useState } from "react";
import {
  Bar,
  ComposedChart,
  Line,
  ReferenceDot,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatMoney, formatMoneyCompact, formatMonthShort, formatPercent } from "../../lib/format";
import type { CashFlowPoint } from "../../types";
import { EmptyState } from "../ui/states";
import { ChartSurface } from "./chart-surface";
import { AXIS_STROKE, CHART_COLORS } from "./theme";
import { useChartAnimation } from "./use-chart-animation";

type SeriesKey = "income" | "expenses" | "net";

interface CashFlowTooltipPayload {
  payload?: CashFlowPoint;
}

function CashFlowTooltip({
  active,
  payload,
  label,
  labelFormatter,
}: {
  active?: boolean;
  payload?: CashFlowTooltipPayload[];
  label?: string | number;
  labelFormatter: (value: string) => string;
}) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;

  return (
    <div className="glass-surface ui-chart-tooltip">
      <div className="ui-chart-tooltip-head">
        <strong>{labelFormatter(String(label ?? point.month))}</strong>
      </div>
      <ul className="ui-chart-tooltip-list">
        {[
          ["Income", point.income, CHART_COLORS.income],
          ["Expenses", point.expenses, CHART_COLORS.expense],
          ["Net", point.net, CHART_COLORS.primary],
        ].map(([name, value, color]) => (
          <li key={String(name)}>
            <span className="ui-chart-tooltip-dot" style={{ background: String(color) }} />
            <span className="ui-chart-tooltip-name">{String(name)}</span>
            <strong className="ui-currency">{formatMoney(Number(value))}</strong>
          </li>
        ))}
        <li className="ui-chart-tooltip-change">
          <span className="ui-chart-tooltip-name">Savings rate</span>
          <strong>{formatPercent(point.savings_rate)}</strong>
        </li>
        {point.income_change_percent !== null && point.income_change_percent !== undefined && (
          <li className="ui-chart-tooltip-change">
            <span className="ui-chart-tooltip-name">Income change</span>
            <strong>{formatPercent(point.income_change_percent, true)}</strong>
          </li>
        )}
      </ul>
    </div>
  );
}

const SERIES: { key: SeriesKey; label: string; color: string }[] = [
  { key: "income", label: "Income", color: CHART_COLORS.income },
  { key: "expenses", label: "Expenses", color: CHART_COLORS.expense },
  { key: "net", label: "Net", color: CHART_COLORS.primary },
];

export function CashFlowChart({
  points,
  labelFormatter = formatMonthShort,
}: {
  points: CashFlowPoint[];
  labelFormatter?: (value: string) => string;
}) {
  const animate = useChartAnimation();
  const gradientId = `cashFlow-${useId().replace(/:/g, "")}`;
  const [visible, setVisible] = useState<Record<SeriesKey, boolean>>({
    income: true,
    expenses: true,
    net: true,
  });
  const [activeSeries, setActiveSeries] = useState<SeriesKey | null>(null);

  const data = useMemo(
    () =>
      points.map((point) => ({
        ...point,
        income: Number(point.income),
        expenses: Number(point.expenses),
        net: Number(point.net),
      })),
    [points],
  );
  const hasData = data.some((point) => point.income !== 0 || point.expenses !== 0);

  if (!hasData) {
    return (
      <EmptyState
        title="No cash flow yet"
        description="Import a statement or add transactions to see income and spending trends."
      />
    );
  }

  const bestPoint = data.reduce((best, point) => (point.net > best.net ? point : best), data[0]);
  const values = data.flatMap((point) => [point.income, point.expenses, point.net]);
  const domain: [number, number] = [Math.min(0, ...values), Math.max(0, ...values)];
  const visibleCount = Object.values(visible).filter(Boolean).length;
  const toggle = (key: SeriesKey) => {
    if (visible[key] && visibleCount === 1) return;
    setVisible((previous) => ({ ...previous, [key]: !previous[key] }));
  };

  return (
    <ChartSurface ariaLabel="Monthly income, expenses, and net cash flow chart" className="ui-chart">
      <div className="chart-series-legend" role="group" aria-label="Toggle chart series">
        {SERIES.map((series) => (
          <button
            type="button"
            key={series.key}
            className="chart-series-toggle"
            aria-pressed={visible[series.key]}
            disabled={visible[series.key] && visibleCount === 1}
            onClick={() => toggle(series.key)}
            onMouseEnter={() => setActiveSeries(series.key)}
            onMouseLeave={() => setActiveSeries(null)}
            onFocus={() => setActiveSeries(series.key)}
            onBlur={() => setActiveSeries(null)}
          >
            <span className="ui-legend-swatch" style={{ background: series.color }} aria-hidden="true" />
            <span>{series.label}</span>
          </button>
        ))}
      </div>
      <div className="chart-plot">
        <ResponsiveContainer width="100%" height={340}>
          <ComposedChart
            data={data}
            accessibilityLayer
            margin={{ top: 16, right: 12, bottom: 4, left: 0 }}
          >
            <defs>
              <linearGradient id={`${gradientId}-income`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={CHART_COLORS.income} />
                <stop offset="100%" stopColor={CHART_COLORS.incomeSoft} />
              </linearGradient>
              <linearGradient id={`${gradientId}-expenses`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={CHART_COLORS.expense} />
                <stop offset="100%" stopColor={CHART_COLORS.expenseSoft} />
              </linearGradient>
            </defs>
            <XAxis
              dataKey="month"
              tickFormatter={labelFormatter}
              tick={{ fill: AXIS_STROKE, fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              minTickGap={12}
            />
            <YAxis
              domain={domain}
              tickFormatter={(value) => formatMoneyCompact(Number(value))}
              tick={{ fill: AXIS_STROKE, fontSize: 12 }}
              axisLine={false}
              tickLine={false}
              width={72}
            />
            <ReferenceLine y={0} stroke={AXIS_STROKE} strokeOpacity={0.55} />
            <Tooltip
              cursor={{ fill: "var(--chart-primary)", fillOpacity: 0.07 }}
              content={<CashFlowTooltip labelFormatter={labelFormatter} />}
            />
            {visible.income && (
              <Bar
                dataKey="income"
                name="Income"
                fill={`url(#${gradientId}-income)`}
                fillOpacity={activeSeries && activeSeries !== "income" ? 0.22 : 1}
                radius={[7, 7, 7, 7]}
                maxBarSize={28}
                isAnimationActive={animate}
                animationDuration={420}
              />
            )}
            {visible.expenses && (
              <Bar
                dataKey="expenses"
                name="Expenses"
                fill={`url(#${gradientId}-expenses)`}
                fillOpacity={activeSeries && activeSeries !== "expenses" ? 0.22 : 1}
                radius={[7, 7, 7, 7]}
                maxBarSize={28}
                isAnimationActive={animate}
                animationDuration={420}
              />
            )}
            {visible.net && (
              <Line
                type="monotone"
                dataKey="net"
                name="Net"
                stroke={CHART_COLORS.primary}
                strokeOpacity={activeSeries && activeSeries !== "net" ? 0.22 : 1}
                strokeWidth={2.5}
                dot={(props) => {
                  const { cx, cy, payload, index } = props as {
                    cx?: number;
                    cy?: number;
                    payload?: { month?: string; net?: number };
                    index?: number;
                  };
                  if (cx === undefined || cy === undefined) return <g key={`dot-${index}`} />;
                  const isBest = payload?.month === bestPoint.month;
                  const isNegative = Number(payload?.net) < 0;
                  return (
                    <circle
                      key={`net-${index}`}
                      cx={cx}
                      cy={cy}
                      r={isBest ? 5 : isNegative ? 4 : 2}
                      fill={isNegative ? CHART_COLORS.expense : isBest ? CHART_COLORS.warning : CHART_COLORS.primary}
                      stroke={isBest ? "var(--surface)" : "none"}
                      strokeWidth={isBest ? 2 : 0}
                    />
                  );
                }}
                activeDot={{ r: 5, fill: CHART_COLORS.primary, stroke: "var(--surface)", strokeWidth: 2 }}
                isAnimationActive={animate}
                animationDuration={500}
              />
            )}
            {visible.net && (
              <ReferenceDot
                x={bestPoint.month}
                y={bestPoint.net}
                r={4}
                fill={CHART_COLORS.warning}
                stroke="var(--surface)"
                strokeWidth={2}
                label={{ value: "Best net", position: "top", fill: CHART_COLORS.warning, fontSize: 11 }}
              />
            )}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <p className="visually-hidden">
        Monthly income, expenses, net cash flow, and savings rates are available for each month.
      </p>
    </ChartSurface>
  );
}
