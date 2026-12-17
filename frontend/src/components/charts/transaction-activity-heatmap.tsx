import { useEffect, useMemo, useState } from "react";

import { formatDate, formatMonth } from "../../lib/format";
import type { Transaction } from "../../types";
import { EmptyState, ErrorState, LoadingState } from "../ui/states";
import { ChartSurface } from "./chart-surface";

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

export function TransactionActivityHeatmap({
  month,
  transactions,
  isLoading,
  isError,
  onRetry,
}: {
  month: string;
  transactions: Transaction[];
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
}) {
  const [selectedDay, setSelectedDay] = useState<string | null>(null);
  const year = Number(month.slice(0, 4));
  const monthIndex = Number(month.slice(5, 7)) - 1;
  const daysInMonth = new Date(year, monthIndex + 1, 0).getDate();
  const firstWeekday = new Date(year, monthIndex, 1).getDay();
  const counts = useMemo(() => {
    const result = new Map<string, number>();
    for (const transaction of transactions) {
      const date = transaction.transaction_date.slice(0, 10);
      result.set(date, (result.get(date) ?? 0) + 1);
    }
    return result;
  }, [transactions]);
  const maximum = Math.max(0, ...counts.values());
  const selectedCount = selectedDay ? counts.get(selectedDay) ?? 0 : null;

  useEffect(() => {
    setSelectedDay(null);
  }, [month]);

  if (isLoading) return <LoadingState label="Loading daily transaction activity" rows={1} />;
  if (isError) {
    return (
      <ErrorState
        message="Daily transaction activity could not be loaded."
        onRetry={onRetry}
      />
    );
  }

  return (
    <ChartSurface
      ariaLabel={`Daily transaction activity for ${formatMonth(`${month}-01`)}`}
      className="transaction-heatmap-chart"
    >
      {transactions.length === 0 && (
        <EmptyState
          title="No activity this month"
          description="Transaction counts will appear here when the active filters match ledger entries."
        />
      )}
      <div className="activity-heatmap-weekdays" aria-hidden="true">
        {WEEKDAYS.map((day) => (
          <span key={day}>{day}</span>
        ))}
      </div>
      <div className="activity-heatmap-grid">
        {Array.from({ length: firstWeekday }, (_, index) => (
          <span key={`leading-${index}`} aria-hidden="true" />
        ))}
        {Array.from({ length: daysInMonth }, (_, index) => {
          const day = index + 1;
          const date = `${month}-${String(day).padStart(2, "0")}`;
          const count = counts.get(date) ?? 0;
          const level = count === 0 || maximum === 0 ? 0 : Math.ceil((count / maximum) * 4);
          return (
            <button
              key={date}
              type="button"
              className={`activity-heatmap-cell activity-heatmap-level-${level}`}
              aria-label={`${formatDate(date)}: ${count} transaction${count === 1 ? "" : "s"}`}
              aria-pressed={selectedDay === date}
              onClick={() => setSelectedDay((current) => (current === date ? null : date))}
            >
              <span className="activity-heatmap-day">{day}</span>
              <span className="activity-heatmap-count">{count}</span>
            </button>
          );
        })}
      </div>
      <p className="activity-heatmap-summary" aria-live="polite">
        {selectedDay
          ? `${formatDate(selectedDay)}: ${selectedCount} transaction${selectedCount === 1 ? "" : "s"}`
          : `${transactions.length.toLocaleString("en-IN")} transactions in ${formatMonth(`${month}-01`)}`}
      </p>
    </ChartSurface>
  );
}
