import { ArrowUpRight, CircleAlert, RefreshCw } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { formatMoneyCompact, formatMonth, formatPercent } from "../../lib/format";
import { cn } from "../../lib/cn";
import { ChartSurface } from "../charts/chart-surface";
import type { Budget, CashFlowPoint } from "../../types";
import {
  CARD_BASE,
  CARD_HOVER,
  FOCUS_RING,
  ICON_LINK,
  formatPercentWhole,
  formatSignedPercent,
  pointLabel,
  type PeriodView,
} from "./helpers";

interface ActivityStackProps {
  points: CashFlowPoint[];
  view: PeriodView;
  seriesLoading: boolean;
  txLoading: boolean;
  txError: boolean;
  txTotal: number;
  onTxRetry: () => void;
  incomeChangePercent: number | null;

  budgetLoading: boolean;
  budgetError: boolean;
  onBudgetRetry: () => void;
  budgets: Budget[];
  budgetUtilisation: number;
  budgetLimit: number;
  budgetRemaining: number;
  overBudgetCount: number;
}

function comparisonClass(value: number | null): string {
  if (value === null || Number.isNaN(value) || value === 0) {
    return "text-secondary";
  }
  return value > 0
    ? "text-success"
    : "text-danger";
}

export function ActivityStack({
  points,
  view,
  seriesLoading,
  txLoading,
  txError,
  txTotal,
  onTxRetry,
  incomeChangePercent,
  budgetLoading,
  budgetError,
  onBudgetRetry,
  budgets,
  budgetUtilisation,
  budgetLimit,
  budgetRemaining,
  overBudgetCount,
}: ActivityStackProps) {
  const [hoverTx, setHoverTx] = useState<string | null>(null);
  const [hoverBudget, setHoverBudget] = useState<string | null>(null);

  /* The transaction card's source is cash flow, so the visual is explicitly labelled as income. */
  const txMatrix = useMemo(() => {
    const slice = points.slice(-9);
    const values = slice.map((point) => Math.max(0, Number(point.income)));
    const max = Math.max(1, ...values);
    const heights = slice.map((_, index) =>
      values[index] === 0 ? 0 : Math.max(1, Math.min(5, Math.round((values[index] / max) * 5))),
    );
    const peakIndex = values.reduce((best, value, index) => (value > values[best] ? index : best), 0);
    return { slice, heights, peakIndex, hasIncome: values.some((value) => value > 0) };
  }, [points]);

  const txPeakLabel =
    txMatrix.slice.length > 0 && txMatrix.hasIncome
      ? `Highest income: ${pointLabel(txMatrix.slice[txMatrix.peakIndex].month, view)}`
      : "No income history";

  /* ── Budgets dot matrix: utilisation of each budget ── */
  const budgetMatrix = useMemo(() => {
    const sorted = [...budgets].sort((a, b) => b.percent_used - a.percent_used).slice(0, 5);
    return { sorted };
  }, [budgets]);

  const budgetPeak =
    budgetMatrix.sorted.length > 0
      ? `Highest: ${budgetMatrix.sorted[0].category_name}`
      : "No budgets yet";

  const periodWord = view === "month" ? "month" : "year";

  return (
    <div className="contents">
      {/* Transactions */}
      <article
        className={cn(
          CARD_BASE,
          CARD_HOVER,
          "card-fade-rise md:col-span-4 lg:col-span-4 flex min-h-[320px] flex-col gap-gutter-md",
        )}
        style={{ animationDelay: "180ms" }}
      >
        <header className="flex items-center justify-between gap-gutter-md">
          <h2 className="font-title text-title-md text-primary">
            Transactions
          </h2>
          <Link to="/transactions" aria-label="Open transactions" className={cn(ICON_LINK, FOCUS_RING)}>
            <ArrowUpRight size={18} aria-hidden="true" />
          </Link>
        </header>

        {txLoading ? (
          <div className="flex flex-col gap-gutter-sm" role="status" aria-label="Loading transactions">
            <div className="h-10 w-32 rounded-sm skeleton-shimmer" />
            <div className="h-4 w-full rounded-full skeleton-shimmer" />
          </div>
        ) : txError ? (
          <div className="flex flex-col items-center justify-center text-center gap-gutter-sm py-gutter-md flex-1">
            <CircleAlert size={24} aria-hidden="true" className="text-danger" />
            <p className="font-label text-label-md text-primary">
              Transactions unavailable
            </p>
            <button
              type="button"
              onClick={onTxRetry}
              className={cn(
                "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
                FOCUS_RING,
              )}
            >
              <RefreshCw size={14} aria-hidden="true" /> Retry
            </button>
          </div>
        ) : (
          <div className="activity-chart-layout">
            <div className="activity-chart-summary">
              <div>
                <span className="block font-display text-display-md-mobile md:text-display-md text-primary tabular-nums">
                  {txTotal.toLocaleString("en-IN")}
                </span>
                <span className="block font-label text-label-sm text-secondary">
                  recorded transactions
                </span>
              </div>
              <div className="text-right">
                <span className="block font-label text-label-sm text-secondary">
                  vs last {periodWord}
                </span>
                <span
                  className={cn(
                    "block font-title text-title-md tabular-nums",
                    comparisonClass(incomeChangePercent),
                  )}
                >
                  {formatSignedPercent(incomeChangePercent)}
                </span>
                <span className="block font-label text-label-sm text-secondary">
                  income change
                </span>
              </div>
            </div>
            {!seriesLoading && txMatrix.slice.length > 0 && (
              <ChartSurface
                ariaLabel={`Income by recent ${periodWord}. ${txPeakLabel}.`}
                className="activity-dot-chart-surface"
              >
                <div className="activity-dot-chart">
                  {txMatrix.slice.map((point, index) => {
                    const label = `${pointLabel(point.month, view)} income: ${formatMoneyCompact(point.income)}`;
                    const isPeak = index === txMatrix.peakIndex;
                    return (
                      <button
                        key={point.month}
                        type="button"
                        className="activity-dot-column"
                        title={`${formatMonth(point.month)} income: ${formatMoneyCompact(point.income)}`}
                        aria-label={label}
                        onMouseEnter={() => setHoverTx(label)}
                        onMouseLeave={() => setHoverTx(null)}
                        onFocus={() => setHoverTx(label)}
                        onBlur={() => setHoverTx(null)}
                        onClick={() => setHoverTx(label)}
                      >
                        <span className="activity-dot-column-dots" aria-hidden="true">
                          {Array.from({ length: txMatrix.heights[index] }).map((_, dot) => (
                            <span
                              key={dot}
                              className={cn(
                                "activity-dot",
                                isPeak ? "activity-dot-highlight" : "",
                              )}
                            />
                          ))}
                        </span>
                        <span className="activity-dot-column-label">
                          {pointLabel(point.month, view)}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <p className="activity-chart-caption">
                  {hoverTx ?? "Income by period"}
                </p>
              </ChartSurface>
            )}
          </div>
        )}
      </article>

      {/* Budgets */}
      <article
        className={cn(
          CARD_BASE,
          CARD_HOVER,
          "card-fade-rise md:col-span-4 lg:col-span-4 flex min-h-[320px] flex-col gap-gutter-md",
        )}
        style={{ animationDelay: "240ms" }}
      >
        <header className="flex items-center justify-between gap-gutter-md">
          <h2 className="font-title text-title-md text-primary">
            Budgets
          </h2>
          <Link to="/budgets" aria-label="Open budgets" className={cn(ICON_LINK, FOCUS_RING)}>
            <ArrowUpRight size={18} aria-hidden="true" />
          </Link>
        </header>

        {budgetLoading ? (
          <div className="flex flex-col gap-gutter-sm" role="status" aria-label="Loading budgets">
            <div className="h-10 w-32 rounded-sm skeleton-shimmer" />
            <div className="h-4 w-full rounded-full skeleton-shimmer" />
          </div>
        ) : budgetError ? (
          <div className="flex flex-col items-center justify-center text-center gap-gutter-sm py-gutter-md flex-1">
            <CircleAlert size={24} aria-hidden="true" className="text-danger" />
            <p className="font-label text-label-md text-primary">
              Budgets unavailable
            </p>
            <button
              type="button"
              onClick={onBudgetRetry}
              className={cn(
                "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
                FOCUS_RING,
              )}
            >
              <RefreshCw size={14} aria-hidden="true" /> Retry
            </button>
          </div>
        ) : budgetMatrix.sorted.length === 0 ? (
          <div className="flex flex-col items-center justify-center text-center gap-gutter-sm py-gutter-md flex-1">
            <p className="font-title text-title-md text-primary">
              No budgets set
            </p>
            <p className="font-body text-label-sm text-secondary">
              Set category limits to track monthly utilisation.
            </p>
            <Link
              to="/budgets"
              className={cn(
                "inline-flex items-center min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
                FOCUS_RING,
              )}
            >
              Set budgets
            </Link>
          </div>
        ) : (
          <div className="flex min-w-0 flex-1 flex-col gap-gutter-md">
            <div className="flex flex-wrap items-end justify-between gap-gutter-md">
              <div>
                <span className="block font-display text-display-md-mobile md:text-display-md text-primary tabular-nums">
                  {formatPercentWhole(budgetUtilisation)}
                </span>
                <span className="block font-label text-label-sm text-secondary">
                  of {formatMoneyCompact(budgetLimit)} budgets used
                </span>
              </div>
              <div className="text-right">
                <span className="block font-label text-label-sm text-secondary">
                  remaining
                </span>
                <span
                  className={cn(
                    "block font-title text-title-md tabular-nums",
                    Number(budgetRemaining) < 0
                      ? "text-danger"
                      : "text-primary",
                  )}
                >
                  {formatMoneyCompact(budgetRemaining)}
                </span>
                {overBudgetCount > 0 && (
                  <span className="block font-label text-label-sm text-danger">
                    {overBudgetCount} over limit
                  </span>
                )}
              </div>
            </div>

            <ChartSurface
              ariaLabel={`Budget utilisation by category. ${budgetPeak}.`}
              className="budget-progress-chart"
            >
              <div className="budget-progress-list">
                {budgetMatrix.sorted.map((budget) => {
                  const label = `${budget.category_name}: ${formatPercentWhole(budget.percent_used)} used`;
                  const width = Math.max(0, Math.min(100, budget.percent_used));
                  return (
                    <button
                      key={budget.id}
                      type="button"
                      className="budget-progress-row"
                      aria-label={label}
                      title={`${budget.category_name}: ${formatPercent(budget.percent_used)} of ${formatMoneyCompact(budget.limit_amount)}`}
                      onMouseEnter={() => setHoverBudget(label)}
                      onMouseLeave={() => setHoverBudget(null)}
                      onFocus={() => setHoverBudget(label)}
                      onBlur={() => setHoverBudget(null)}
                      onClick={() => setHoverBudget(label)}
                    >
                      <span className="budget-progress-name" title={budget.category_name}>
                        {budget.category_name}
                      </span>
                      <span className="budget-progress-value">
                        {formatPercentWhole(budget.percent_used)}
                      </span>
                      <span className="budget-progress-track" aria-hidden="true">
                        <span
                          className="budget-progress-fill"
                          data-over={budget.percent_used > 100 ? "true" : undefined}
                          style={{ width: `${width}%` }}
                        />
                      </span>
                    </button>
                  );
                })}
              </div>
            </ChartSurface>
            <p className="activity-chart-caption -mt-gutter-xs">
              {hoverBudget ?? budgetPeak}
            </p>
          </div>
        )}
      </article>
    </div>
  );
}
