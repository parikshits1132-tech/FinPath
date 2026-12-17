import {
  ArrowRight,
  ArrowUpRight,
  ChevronDown,
  CircleAlert,
  RefreshCw,
  Sparkles,
  TriangleAlert,
  X,
} from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { formatMoneyCompact, formatPercent } from "../../lib/format";
import { cn } from "../../lib/cn";
import { ChartSurface } from "../charts/chart-surface";
import type {
  CashFlowPoint,
  DashboardBudgets,
  DashboardGoals,
  Insight,
  InsightSeverity,
} from "../../types";
import { CARD_BASE, FOCUS_RING, ICON_LINK, formatPercentWhole } from "./helpers";

interface CashFlowFunnelCardProps {
  periodLabel: string;
  month: string;
  loading: boolean;
  error: boolean;
  onRetry: () => void;
  currentPoint: CashFlowPoint | null;
  budgetData: DashboardBudgets | undefined;
  budgetError: boolean;
  goalData: DashboardGoals | undefined;
  goalError: boolean;
  insights: Insight[];
  insightsLoading: boolean;
  insightsError: boolean;
}

interface FunnelStage {
  key: string;
  label: string;
  value: number;
  detail: string;
}

const STAGE_X = [44, 192, 338, 484, 630];
const STAGE_WIDTH = [120, 118, 118, 118, 118];
const STAGE_TOOLTIP_LEFT = [16, 33, 52, 71, 84];
const BASELINE = 168;
const BAR_AREA = 146;

function severityAccent(severity: InsightSeverity): string {
  if (severity === "warning") return "text-accent-orange";
  if (severity === "positive") return "text-accent-lime";
  return "text-accent-blue";
}

export function CashFlowFunnelCard({
  periodLabel,
  month,
  loading,
  error,
  onRetry,
  currentPoint,
  budgetData,
  budgetError,
  goalData,
  goalError,
  insights,
  insightsLoading,
  insightsError,
}: CashFlowFunnelCardProps) {
  const [activeStage, setActiveStage] = useState(2);
  const [exploreOpen, setExploreOpen] = useState(true);
  const [showDiagnosis, setShowDiagnosis] = useState(false);

  const income = Number(currentPoint?.income ?? 0);
  const expenses = Number(currentPoint?.expenses ?? 0);
  const net = Number(currentPoint?.net ?? 0);
  const transfers = Number(currentPoint?.transfers_excluded ?? 0);
  const budgetLimit = Number(budgetData?.total_limit ?? 0);
  const goalTarget = Number(goalData?.total_target ?? 0);
  const goalSaved = Number(goalData?.total_current ?? 0);

  const stages: FunnelStage[] = [
    {
      key: "income",
      label: "Income",
      value: income,
      detail: currentPoint
        ? transfers > 0
          ? `Transfers excluded · ${formatMoneyCompact(transfers)} moved`
          : "Transfers excluded"
        : "No income recorded",
    },
    {
      key: "expenses",
      label: "Expenses",
      value: expenses,
      detail: currentPoint
        ? `${income > 0 ? `${formatPercent((expenses / income) * 100)} of income` : "No income recorded"} · transfers excluded`
        : "No expenses recorded",
    },
    {
      key: "net",
      label: "Net cash flow",
      value: net,
      detail: currentPoint
        ? `Savings rate ${formatPercent(currentPoint.savings_rate)}`
        : "No cash flow recorded",
    },
    {
      key: "budget",
      label: "Budgeted",
      value: budgetLimit,
      detail: budgetError
        ? "Budget data unavailable"
        : budgetLimit > 0 && budgetData
          ? `${formatPercentWhole(budgetData.utilisation_percent)} used · ${formatMoneyCompact(budgetData.total_remaining)} left`
          : "No budgets set this month",
    },
    {
      key: "goals",
      label: "Goals saved",
      value: goalSaved,
      detail: goalError
        ? "Goal data unavailable"
        : goalTarget > 0 && goalData
          ? `${formatPercentWhole(goalData.overall_progress_percent)} of ${formatMoneyCompact(goalTarget)} target`
          : "No savings goals yet",
    },
  ];

  const safeStage = Math.min(Math.max(activeStage, 0), stages.length - 1);
  const active = stages[safeStage];
  const hasData = currentPoint !== null || budgetLimit > 0 || goalSaved > 0;
  const maxValue = Math.max(1, ...stages.map((stage) => Math.abs(stage.value)));
  const barHeights = stages.map((stage) =>
    stage.value === 0 ? 6 : Math.max(10, Math.round((Math.abs(stage.value) / maxValue) * BAR_AREA)),
  );
  const topInsight = insights[0] ?? null;

  return (
    <article
      className={cn(CARD_BASE, "card-fade-rise md:col-span-8 lg:col-span-8 flex flex-col gap-gutter-lg")}
      style={{ animationDelay: "0ms" }}
    >
      <header className="flex items-center justify-between gap-gutter-md">
        <h2 className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
          Cash flow
        </h2>
        <Link to="/reports" aria-label="Open reports" className={cn(ICON_LINK, FOCUS_RING)}>
          <ArrowUpRight size={18} aria-hidden="true" />
        </Link>
      </header>

      {loading ? (
        <div
          className="flex flex-col gap-gutter-md py-gutter-sm"
          role="status"
          aria-label="Loading cash flow"
        >
          <div className="grid grid-cols-5 gap-gutter-md">
            {[0, 1, 2, 3, 4].map((i) => (
              <div key={i} className="h-10 rounded-sm skeleton-shimmer" />
            ))}
          </div>
          <div className="h-[142px] rounded-md skeleton-shimmer" />
        </div>
      ) : error ? (
        <div className="flex flex-col items-center justify-center text-center py-shell-pad gap-gutter-sm">
          <CircleAlert size={32} aria-hidden="true" className="text-light-error dark:text-dark-error" />
          <p className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
            Unable to load cash flow
          </p>
          <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant max-w-md">
            Cash-flow data could not be loaded for this period. Retry to fetch the latest figures.
          </p>
          <button
            type="button"
            onClick={onRetry}
            className={cn(
              "mt-gutter-xs inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
              FOCUS_RING,
            )}
          >
            <RefreshCw size={14} aria-hidden="true" /> Retry
          </button>
        </div>
      ) : !hasData ? (
        <div className="flex flex-col items-center justify-center text-center py-shell-pad gap-gutter-sm">
          <CircleAlert size={32} aria-hidden="true" className="text-light-on-surface-variant dark:text-dark-on-surface-variant" />
          <p className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
            No cash flow in this window
          </p>
          <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant max-w-md">
            Import a statement or add a transaction to populate income, expenses and budget
            progress for this period.
          </p>
          <Link
            to="/imports"
            className={cn(
              "mt-gutter-xs inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
              FOCUS_RING,
            )}
          >
            Import a statement
          </Link>
        </div>
      ) : (
        <div className="overflow-x-auto pb-gutter-xs">
          <div className="min-w-[600px] flex flex-col gap-gutter-md">
            {/* Stage labels + values */}
            <div className="grid grid-cols-5 gap-gutter-sm pl-8">
              {stages.map((stage, index) => {
                const selected = index === safeStage;
                return (
                  <button
                    key={stage.key}
                    type="button"
                    onMouseEnter={() => setActiveStage(index)}
                    onFocus={() => setActiveStage(index)}
                    onClick={() => setActiveStage(index)}
                    aria-pressed={selected}
                    aria-describedby="funnel-tooltip"
                    className={cn("funnel-stage-btn text-left group cursor-pointer rounded-sm", FOCUS_RING)}
                  >
                    <span
                      className={cn(
                        "block font-label text-label-sm",
                        selected
                          ? "text-light-on-surface dark:text-dark-on-surface"
                          : "text-light-on-surface-variant dark:text-dark-on-surface-variant",
                      )}
                    >
                      {stage.label}
                    </span>
                    <span
                      className={cn(
                        "block font-headline text-headline-md tabular-nums mt-0.5",
                        selected
                          ? "text-light-on-surface dark:text-dark-on-surface"
                          : "text-light-on-surface-variant dark:text-dark-on-surface-variant",
                      )}
                    >
                      {formatMoneyCompact(stage.value)}
                    </span>
                  </button>
                );
              })}
            </div>

            {/* Hatched gradient column chart */}
            <ChartSurface
              ariaLabel={`Cash flow for ${periodLabel}: income ${formatMoneyCompact(income)}, expenses ${formatMoneyCompact(expenses)}, net ${formatMoneyCompact(net)}`}
              className="funnel-chart-surface"
            >
              <div className="relative w-full h-[182px] select-none">
                <svg
                  viewBox="0 0 760 182"
                  className="w-full h-full overflow-visible"
                  role="img"
                  aria-label={`Cash flow for ${periodLabel}: income ${formatMoneyCompact(income)}, expenses ${formatMoneyCompact(expenses)}, net ${formatMoneyCompact(net)}`}
                >
                <defs>
                  <linearGradient id="funnelActiveGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="var(--chart-primary)" />
                    <stop offset="100%" stopColor="var(--chart-primary)" stopOpacity="0.48" />
                  </linearGradient>
                  <pattern
                    id="diagHatch"
                    width="8"
                    height="8"
                    patternTransform="rotate(42 0 0)"
                    patternUnits="userSpaceOnUse"
                  >
                    <line x1="0" y1="0" x2="0" y2="8" stroke="#FFFFFF" strokeOpacity="0.38" strokeWidth="2.2" />
                  </pattern>
                </defs>

                {/* Y axis scale labels */}
                <g
                  className="font-label text-label-sm fill-light-on-surface-variant dark:fill-dark-on-surface-variant tabular-nums"
                  fontSize="11"
                >
                  {[1, 0.75, 0.5, 0.25, 0].map((ratio, index) => (
                    <text key={ratio} x="0" y={24 + index * 37}>
                      {formatMoneyCompact(maxValue * ratio)}
                    </text>
                  ))}
                </g>

                {stages.map((stage, index) => {
                  const top = BASELINE - barHeights[index];
                  const selected = index === safeStage;
                  const color =
                    stage.key === "income"
                      ? "var(--chart-income)"
                      : stage.key === "expenses"
                        ? "var(--chart-expense)"
                        : stage.key === "goals"
                          ? "var(--chart-savings)"
                          : stage.key === "net"
                            ? "var(--chart-primary)"
                            : "var(--chart-neutral)";
                  return (
                    <g
                      key={stage.key}
                      className="cursor-pointer"
                      onMouseEnter={() => setActiveStage(index)}
                      onClick={() => setActiveStage(index)}
                    >
                      <rect
                        x={STAGE_X[index]}
                        y={top}
                        width={STAGE_WIDTH[index]}
                        height={barHeights[index]}
                        rx="6"
                        fill={selected ? "url(#funnelActiveGrad)" : color}
                      />
                      <rect
                        x={STAGE_X[index]}
                        y={top}
                        width={STAGE_WIDTH[index]}
                        height={barHeights[index]}
                        rx="6"
                        fill="url(#diagHatch)"
                        opacity={selected ? 0.5 : 1}
                      />
                      <rect
                        x={STAGE_X[index] + STAGE_WIDTH[index] / 2 - 12}
                        y={top - 8}
                        width="24"
                        height="4"
                        rx="2"
                        fill={selected ? "var(--chart-primary)" : color}
                      />
                    </g>
                  );
                })}
                </svg>

                <div
                  id="funnel-tooltip"
                  role="tooltip"
                  style={{
                    left: `clamp(160px, ${STAGE_TOOLTIP_LEFT[safeStage]}%, calc(100% - 160px))`,
                  }}
                  className="pointer-events-none absolute top-9 -translate-x-1/2 px-gutter-md py-gutter-sm rounded-full bg-tooltip-surface text-on-tooltip shadow-[0_10px_24px_-4px_rgba(15,23,42,0.22)] flex items-center gap-gutter-sm whitespace-nowrap transition-all duration-tooltip-enter ease-tooltip-enter z-20 max-w-[min(320px,calc(100%-16px))] overflow-hidden"
                >
                  <span className="font-label text-label-sm tabular-nums text-tooltip-highlight font-semibold shrink-0">
                    {formatMoneyCompact(active.value)}
                  </span>
                  <span className="font-label text-label-sm text-on-tooltip truncate">{active.detail}</span>
                </div>
              </div>
            </ChartSurface>
          </div>
        </div>
      )}

      {/* Liquid Glass explore bar backed by deterministic insights */}
      <div className="rounded-md liquid-glass p-gutter-md flex flex-col gap-gutter-sm">
        <div className="flex items-center justify-between gap-gutter-sm px-gutter-xs">
          <div className="flex items-center gap-gutter-xs">
            <Sparkles size={18} aria-hidden="true" className="text-accent-blue" />
            <span className="font-label text-label-md text-light-on-surface dark:text-dark-on-surface">
              What would you like to explore next?
            </span>
          </div>
          <button
            type="button"
            aria-label={exploreOpen ? "Collapse insight explorer" : "Expand insight explorer"}
            aria-expanded={exploreOpen}
            onClick={() => setExploreOpen((open) => !open)}
            className={cn(
              "inline-flex items-center justify-center w-8 h-8 rounded-full text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface",
              FOCUS_RING,
            )}
          >
            <ChevronDown
              size={18}
              aria-hidden="true"
              className={cn("transition-transform duration-control-tap", exploreOpen && "rotate-180")}
            />
          </button>
        </div>

        {exploreOpen && (
          <>
            <div className="bg-light-surface-container-lowest dark:bg-dark-surface-container-low rounded border border-light-outline-variant dark:border-dark-outline-variant px-gutter-md py-gutter-sm flex flex-wrap lg:flex-nowrap items-center justify-between gap-gutter-sm shadow-sm">
              <div className="flex flex-wrap items-center gap-gutter-xs min-h-[32px]">
                <span className="font-body text-body-md text-light-on-surface dark:text-dark-on-surface">
                  What changed in my spending and budgets this month?
                </span>
                <Link
                  to="/insights"
                  className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-sm bg-warning-container text-on-warning-container border border-light-outline-variant font-mono text-mono-sm hover:opacity-85"
                  aria-label={`Open observations for ${periodLabel}`}
                >
                  /insights?month={month}
                </Link>
              </div>
              <button
                type="button"
                onClick={() => setShowDiagnosis((open) => !open)}
                aria-expanded={showDiagnosis}
                aria-controls="ai-diagnosis"
                className={cn(
                  "shrink-0 inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm hover:opacity-90 transition-opacity",
                  FOCUS_RING,
                )}
              >
                <ArrowRight size={15} aria-hidden="true" />
                <span>{showDiagnosis ? "Hide" : "Analyze"}</span>
              </button>
            </div>

            {showDiagnosis && (
              <div
                id="ai-diagnosis"
                role="status"
                className="rounded bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant p-gutter-md flex items-start justify-between gap-gutter-md"
              >
                {insightsLoading ? (
                  <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    Loading observations for {periodLabel}…
                  </p>
                ) : insightsError ? (
                  <p className="font-body text-body-md text-light-error dark:text-dark-error">
                    Observations are unavailable right now. Try again shortly.
                  </p>
                ) : topInsight ? (
                  <div className="flex items-start gap-gutter-sm">
                    <TriangleAlert
                      size={18}
                      aria-hidden="true"
                      className={cn("mt-0.5 shrink-0", severityAccent(topInsight.severity))}
                    />
                    <p className="font-body text-body-md text-light-on-surface dark:text-dark-on-surface">
                      <strong className="font-semibold">{topInsight.title}:</strong>{" "}
                      {topInsight.message}{" "}
                      <Link to="/insights" className="font-semibold text-accent-blue hover:underline">
                        All observations
                      </Link>
                    </p>
                  </div>
                ) : (
                  <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant">
                    No observations recorded for {periodLabel} yet. Add transactions or set budgets
                    to generate them.
                  </p>
                )}
                <button
                  type="button"
                  id="ai-close-diagnosis"
                  aria-label="Dismiss diagnosis"
                  onClick={() => setShowDiagnosis(false)}
                  className={cn(
                    "shrink-0 inline-flex items-center justify-center w-8 h-8 rounded-full text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface",
                    FOCUS_RING,
                  )}
                >
                  <X size={16} aria-hidden="true" />
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </article>
  );
}
