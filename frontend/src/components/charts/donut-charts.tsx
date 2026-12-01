import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";

import { formatMoney } from "../../lib/format";
import type { AllocationSlice, CashFlowCategory } from "../../types";
import { EmptyState } from "../ui/states";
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
  if (data.length === 0 || total <= 0) {
    return <EmptyState title="Nothing recorded" description="Data will appear once transactions exist." />;
  }
  return (
    <div className="ui-donut" role="img" aria-label={ariaLabel}>
      <ResponsiveContainer width="100%" height={260}>
        <PieChart>
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            innerRadius={72}
            outerRadius={104}
            paddingAngle={2}
            strokeWidth={0}
          >
            {data.map((entry, index) => (
              <Cell key={entry.name} fill={CATEGORY_COLORS[index % CATEGORY_COLORS.length]} />
            ))}
          </Pie>
          <Tooltip formatter={(value) => formatMoney(Number(value))} />
        </PieChart>
      </ResponsiveContainer>
      <ul className="ui-chart-legend">
        {data.map((entry, index) => (
          <li key={entry.name}>
            <span
              className="ui-legend-swatch"
              style={{ background: CATEGORY_COLORS[index % CATEGORY_COLORS.length] }}
            />
            <span>{entry.name}</span>
            <strong>{formatMoney(entry.value)}</strong>
          </li>
        ))}
      </ul>
    </div>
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

  return (
    <Donut data={data} total={total} ariaLabel="Spending by category donut chart" />
  );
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
