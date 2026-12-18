import { ArrowUpRight, CircleAlert, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";

import { formatMoney, formatMoneyCompact } from "../../lib/format";
import { cn } from "../../lib/cn";
import type { Budget, DashboardBudgets } from "../../types";
import { ChartSurface } from "../charts/chart-surface";
import { DotMatrixProgress } from "../charts/dot-matrix-progress";
import {
  CARD_BASE,
  FOCUS_RING,
  ICON_LINK,
  formatPercentWhole,
} from "./helpers";

interface BudgetGaugeCardProps {
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  budgetData: DashboardBudgets | undefined;
  budgets: Budget[];
}

export function BudgetGaugeCard({
  loading,
  error,
  onRetry,
  budgetData,
  budgets,
}: BudgetGaugeCardProps) {
  const spent = Number(budgetData?.total_spent ?? 0);
  const limit = Number(budgetData?.total_limit ?? 0);
  const utilisation = budgetData?.utilisation_percent ?? 0;
  const overCount = budgetData?.over_budget_count ?? 0;

  const topBudget = [...budgets].sort((a, b) => b.percent_used - a.percent_used)[0] ?? null;

  return (
    <article
      className={cn(
        CARD_BASE,
        "card-fade-rise md:col-span-4 lg:col-span-5 flex flex-col justify-between gap-gutter-md",
      )}
      style={{ animationDelay: "360ms" }}
      aria-labelledby="budget-gauge-title"
    >
      <header className="flex items-center justify-between gap-gutter-md">
        <h2
          id="budget-gauge-title"
          className="font-title text-title-md text-primary"
        >
          Budget gauge
        </h2>
        <Link to="/budgets" aria-label="Open budgets" className={cn(ICON_LINK, FOCUS_RING)}>
          <ArrowUpRight size={18} aria-hidden="true" />
        </Link>
      </header>

      {loading ? (
        <div
          className="h-[192px] rounded-md skeleton-shimmer"
          role="status"
          aria-label="Loading budget gauge"
        />
      ) : error ? (
        <div className="h-[192px] flex flex-col items-center justify-center text-center gap-gutter-sm">
          <CircleAlert size={28} aria-hidden="true" className="text-danger" />
          <p className="font-label text-label-md text-primary">
            Budget data unavailable
          </p>
          <p className="font-body text-label-sm text-secondary">
            Monthly category limits could not be loaded.
          </p>
          <button
            type="button"
            onClick={onRetry}
            className={cn(
              "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
              FOCUS_RING,
            )}
          >
            <RefreshCw size={14} aria-hidden="true" /> Retry
          </button>
        </div>
      ) : !budgetData || budgets.length === 0 ? (
        <div className="h-[192px] flex flex-col items-center justify-center text-center gap-gutter-sm">
          <CircleAlert
            size={28}
            aria-hidden="true"
            className="text-secondary"
          />
          <p className="font-title text-title-md text-primary">
            No budgets set this month
          </p>
          <p className="font-body text-body-md text-secondary max-w-sm">
            Set category limits to track how much of each budget you have used.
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
        <div className="flex flex-col items-center gap-gutter-md">
          <div className="flex w-full flex-col items-center gap-gutter-xs">
            <span className="font-display text-display-md-mobile md:text-display-md text-primary tabular-nums">
              {formatPercentWhole(utilisation)}
            </span>
            <span className="font-label text-label-sm text-secondary">
              {formatMoneyCompact(spent)} spent of {formatMoneyCompact(limit)} limit
            </span>
            <ChartSurface
              ariaLabel={`Budget utilisation: ${formatMoney(spent)} spent of ${formatMoney(limit)}, ${formatPercentWhole(utilisation)} used`}
              className="budget-gauge-chart"
            >
              <DotMatrixProgress value={utilisation} label="Overall budget utilisation" dots={100} />
            </ChartSurface>
          </div>

          <div className="w-full flex flex-wrap items-center justify-between gap-gutter-sm rounded bg-light-surface-container-low dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant px-gutter-md py-gutter-sm">
            {topBudget ? (
              <div className="flex flex-col min-w-0">
                <span className="font-label text-label-sm text-secondary">
                  Highest category
                </span>
                <span className="font-label text-label-md font-semibold text-primary break-words">
                  {topBudget.category_name}
                </span>
                <span className="font-body text-label-sm text-secondary tabular-nums">
                  {formatMoneyCompact(topBudget.spent_amount)} of{" "}
                  {formatMoneyCompact(topBudget.limit_amount)}{" · "}
                  {formatPercentWhole(topBudget.percent_used)}
                </span>
              </div>
            ) : null}
            <div className="flex flex-col items-end text-right">
              <span className="font-label text-label-sm text-secondary">
                Remaining
              </span>
              <span
                className={cn(
                  "font-title text-title-md tabular-nums",
                  Number(budgetData.total_remaining) < 0
                    ? "text-danger"
                    : "text-primary",
                )}
                title={formatMoney(budgetData.total_remaining)}
              >
                {formatMoneyCompact(budgetData.total_remaining)}
              </span>
              {overCount > 0 && (
                <span className="font-label text-label-sm text-danger">
                  {overCount} over limit
                </span>
              )}
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
