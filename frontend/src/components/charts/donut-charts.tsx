import { useState } from "react";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { formatMoney, formatPercent } from "../../lib/format";
import type { AllocationSlice, CashFlowCategory } from "../../types";
import { EmptyState } from "../ui/states";
import { ChartSurface } from "./chart-surface";
import { ChartTooltip } from "./chart-tooltip";
import { useChartAnimation } from "./use-chart-animation";
import { CATEGORY_COLORS } from "./theme";

interface Slice {
  name: string;
  value: number;
}

function Donut({
  data,
  total,
  ariaLabel,
}: {
  data: Slice[];
  total: number;
  ariaLabel: string;
}) {
  const animate = useChartAnimation();
  const [activeIndex, setActiveIndex] = useState<number | null>(null);
  const ranked = [...data].sort((a, b) => b.value - a.value);

  if (data.length === 0 || total <= 0) {
    return <EmptyState title="Nothing recorded" description="Data will appear once transactions exist." />;
  }

  return (
    <ChartSurface ariaLabel={ariaLabel} className="ui-donut">
      <div className="chart-donut-plot">
        <ResponsiveContainer width="100%" height={240}>
          <PieChart accessibilityLayer>
            <Pie
              data={data}
              dataKey="value"
              nameKey="name"
              innerRadius={66}
              outerRadius={96}
              paddingAngle={2}
              strokeWidth={0}
              isAnimationActive={animate}
              animationDuration={420}
              onMouseEnter={(_, index) => setActiveIndex(index)}
              onMouseLeave={() => setActiveIndex(null)}
            >
              {data.map((entry, index) => (
                <Cell
                  key={`${entry.name}-${index}`}
                  fill={CATEGORY_COLORS[index % CATEGORY_COLORS.length]}
                  fillOpacity={activeIndex !== null && activeIndex !== index ? 0.3 : 1}
                />
              ))}
            </Pie>
            <Tooltip content={<ChartTooltip total={total} />} />
          </PieChart>
        </ResponsiveContainer>
        <div className="chart-donut-center" aria-hidden="true">
          <span>Total</span>
          <strong>{formatMoney(total)}</strong>
        </div>
      </div>
      <ol className="ui-chart-legend chart-ranked-legend">
        {ranked.map((entry) => {
          const index = data.findIndex((slice) => slice.name === entry.name);
          const share = total > 0 ? (entry.value / total) * 100 : 0;
          return (
            <li key={entry.name}>
              <span
                className="ui-legend-swatch"
                style={{ background: CATEGORY_COLORS[index % CATEGORY_COLORS.length] }}
                aria-hidden="true"
              />
              <span className="chart-ranked-name">{entry.name}</span>
              <span className="chart-ranked-share">{formatPercent(share)}</span>
              <strong>{formatMoney(entry.value)}</strong>
            </li>
          );
        })}
      </ol>
    </ChartSurface>
  );
}

export function SpendingDonut({
  categories,
  total,
}: {
  categories: CashFlowCategory[];
  total: number;
}) {
  const data = categories
    .filter((category) => category.kind === "expense" && Math.abs(Number(category.amount)) > 0)
    .map((category) => ({ name: category.category_name, value: Math.abs(Number(category.amount)) }));

  return <Donut data={data} total={total} ariaLabel="Spending by category donut chart" />;
}

export function AllocationDonut({
  slices,
  ariaLabel = "Allocation donut chart",
}: {
  slices: AllocationSlice[];
  ariaLabel?: string;
}) {
  const data = slices.map((slice) => ({ name: slice.label, value: Number(slice.amount) }));
  const total = data.reduce((sum, slice) => sum + slice.value, 0);
  return <Donut data={data} total={total} ariaLabel={ariaLabel} />;
}
