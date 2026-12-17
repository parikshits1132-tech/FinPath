import { useQuery } from "@tanstack/react-query";
import { CalendarDays, ChevronDown, Copy, Plus } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { api } from "../api";
import { ActivityStack } from "../components/dashboard/ActivityCards";
import { BudgetGaugeCard } from "../components/dashboard/BudgetGaugeCard";
import { CashFlowFunnelCard } from "../components/dashboard/CashFlowFunnelCard";
import { FOCUS_RING } from "../components/dashboard/helpers";
import { InsightsCard } from "../components/dashboard/InsightsCard";
import { NetWorthCard } from "../components/dashboard/NetWorthCard";
import { NetWorthTrendCard } from "../components/dashboard/NetWorthTrendCard";
import { RecentTransactionsCard } from "../components/dashboard/RecentTransactionsCard";
import { SavingsRateCard } from "../components/dashboard/SavingsRateCard";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "../components/ui/dropdown-menu";
import { cn } from "../lib/cn";
import { currentMonth, formatMonth } from "../lib/format";
import type {
  Account,
  CashFlowSeries,
  DashboardBudgets,
  DashboardGoals,
  InsightsBundle,
  NetWorthSeries,
  TransactionList,
} from "../types";

type PeriodView = "month" | "year";

const WINDOW_MONTHS = 24;

const FILTER_PILL =
  "inline-flex items-center gap-gutter-sm min-h-target-min px-gutter-lg py-gutter-sm rounded-full bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface dark:text-dark-on-surface font-label text-label-md shadow-sm hover:bg-light-surface-container-low dark:hover:bg-dark-surface-container transition-colors duration-control-tap";

const ICON_BUTTON =
  "inline-flex items-center justify-center w-target-min h-target-min rounded-full bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface-variant dark:text-dark-on-surface-variant hover:text-light-on-surface dark:hover:text-dark-on-surface transition-colors duration-control-tap";

export default function DashboardPage() {
  const [month, setMonth] = useState(currentMonth());
  const [view, setView] = useState<PeriodView>("month");
  const [accountFilter, setAccountFilter] = useState("");
  const [signatureVisible, setSignatureVisible] = useState(true);

  const seriesQuery = useQuery({
    queryKey: ["dashboard", "cash-flow", view, month],
    queryFn: () =>
      api.get<CashFlowSeries>(
        `/dashboard/cash-flow?months=${view === "month" ? 12 : WINDOW_MONTHS}&end_month=${month}-01&granularity=${view}`,
      ),
  });
  const transactionsQuery = useQuery({
    queryKey: ["transactions", "recent", accountFilter],
    queryFn: () => {
      const params = new URLSearchParams({ limit: "6" });
      if (accountFilter) params.set("account_id", accountFilter);
      return api.get<TransactionList>(`/transactions?${params.toString()}`);
    },
  });
  const accountsQuery = useQuery({
    queryKey: ["accounts"],
    queryFn: () => api.get<Account[]>("/accounts?include_inactive=false"),
  });
  const budgetsQuery = useQuery({
    queryKey: ["dashboard", "budgets", month],
    queryFn: () => api.get<DashboardBudgets>(`/dashboard/budgets?month=${month}-01`),
  });
  const netWorthQuery = useQuery({
    queryKey: ["net-worth", 12],
    queryFn: () => api.get<NetWorthSeries>("/dashboard/net-worth?months=12"),
  });
  const insightsQuery = useQuery({
    queryKey: ["insights", month],
    queryFn: () => api.get<InsightsBundle>(`/insights?month=${month}-01`),
  });
  const goalsQuery = useQuery({
    queryKey: ["dashboard", "goals"],
    queryFn: () => api.get<DashboardGoals>("/dashboard/goals"),
  });

  const chartPoints = seriesQuery.data?.points ?? [];
  const selectedYear = month.slice(0, 4);
  const currentPoint =
    view === "month"
      ? (chartPoints.find((point) => point.month.slice(0, 7) === month) ?? null)
      : (chartPoints.find((point) => point.month.slice(0, 4) === selectedYear) ?? null);

  const periodLabel = view === "month" ? formatMonth(`${month}-01`) : selectedYear;

  const budgetData = budgetsQuery.data;
  const budgets = budgetData?.budgets ?? [];
  const budgetLimit = Number(budgetData?.total_limit ?? 0);
  const budgetRemaining = Number(budgetData?.total_remaining ?? 0);
  const budgetUtilisation = budgetData?.utilisation_percent ?? 0;
  const overBudgetCount = budgetData?.over_budget_count ?? 0;

  const insights = insightsQuery.data?.insights ?? [];

  const netWorthSeries = netWorthQuery.data;
  const latestSnapshot = netWorthSeries?.latest ?? null;
  const snapshots = netWorthSeries?.snapshots ?? [];
  const netWorthChangePercent = netWorthSeries?.trend.change_percent ?? null;

  const accounts = accountsQuery.data ?? [];
  const recentTransactions = transactionsQuery.data?.items ?? [];
  const transactionTotal = transactionsQuery.data?.total ?? 0;

  async function handleCopyLink() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      toast.success("Dashboard link copied");
    } catch {
      toast.error("Could not copy link");
    }
  }

  return (
    <div className="flex flex-col gap-gutter-xl">
      {/* Page Title & Always-Visible Filter Controls */}
      <section className="flex flex-col lg:flex-row lg:items-center justify-between gap-gutter-lg pt-gutter-xs">
        <div className="flex items-center gap-gutter-md">
          <h1 className="font-display text-display-lg-mobile md:text-display-lg text-light-on-surface dark:text-dark-on-surface">
            Overview
          </h1>
          <button
            type="button"
            aria-label="Copy dashboard link"
            title="Copy dashboard link"
            onClick={handleCopyLink}
            className={cn(ICON_BUTTON, FOCUS_RING)}
          >
            <Copy size={17} aria-hidden="true" />
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-gutter-sm">
          <label className="relative inline-flex items-center gap-gutter-sm min-h-target-min px-gutter-lg py-gutter-sm rounded-full bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface dark:text-dark-on-surface font-label text-label-md shadow-sm focus-within:ring-2 focus-within:ring-accent-blue">
            <CalendarDays
              size={16}
              aria-hidden="true"
              className="text-light-on-surface-variant dark:text-dark-on-surface-variant"
            />
            <span className="sr-only">Reporting month</span>
            <input
              type="month"
              aria-label="Reporting month"
              value={month}
              onChange={(event) => {
                if (event.target.value) setMonth(event.target.value);
              }}
              className="bg-transparent border-0 p-0 font-label text-label-md tabular-nums text-light-on-surface dark:text-dark-on-surface focus:outline-none focus:ring-0 cursor-pointer"
            />
          </label>

          <span className="font-label text-label-md text-light-on-surface-variant dark:text-dark-on-surface-variant px-gutter-xs">
            compared to
          </span>

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button
                type="button"
                aria-label="Comparison granularity"
                className={cn(FILTER_PILL, FOCUS_RING)}
              >
                <span>{view === "month" ? "Monthly" : "Yearly"}</span>
                <ChevronDown
                  size={16}
                  aria-hidden="true"
                  className="text-light-on-surface-variant dark:text-dark-on-surface-variant"
                />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent
              align="end"
              className="!min-w-[140px] !rounded !border-light-outline-variant dark:!border-dark-outline-variant !bg-light-surface-container-lowest dark:!bg-dark-surface-container-low !p-gutter-xs"
            >
              <DropdownMenuItem
                onSelect={() => setView("month")}
                className="!rounded !px-gutter-md !py-gutter-sm !font-label !text-label-sm !text-light-on-surface dark:!text-dark-on-surface"
              >
                Monthly
              </DropdownMenuItem>
              <DropdownMenuItem
                onSelect={() => setView("year")}
                className="!rounded !px-gutter-md !py-gutter-sm !font-label !text-label-sm !text-light-on-surface dark:!text-dark-on-surface"
              >
                Yearly
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <button
            type="button"
            aria-expanded={signatureVisible}
            aria-controls="signature-row"
            onClick={() => setSignatureVisible((visible) => !visible)}
            className={cn(
              "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-sm rounded-full bg-light-surface-container-low dark:bg-dark-surface-container border border-light-outline-variant dark:border-dark-outline-variant text-light-on-surface dark:text-dark-on-surface font-label text-label-md hover:bg-light-surface-container dark:hover:bg-dark-surface-container-high transition-colors duration-control-tap",
              FOCUS_RING,
            )}
          >
            <span>{signatureVisible ? "Hide widget" : "Add widget"}</span>
            <Plus size={16} aria-hidden="true" />
          </button>
        </div>
      </section>

      {/* Responsive Bento Grid: 12 cols Desktop (lg), 8 cols Tablet (md), 1 col Mobile */}
      <main className="grid grid-cols-1 md:grid-cols-8 lg:grid-cols-12 gap-gutter-xl items-stretch">
        <CashFlowFunnelCard
          periodLabel={periodLabel}
          month={month}
          loading={seriesQuery.isLoading || budgetsQuery.isLoading || goalsQuery.isLoading}
          error={seriesQuery.isError}
          onRetry={() => void seriesQuery.refetch()}
          currentPoint={currentPoint}
          budgetData={budgetData}
          budgetError={budgetsQuery.isError}
          goalData={goalsQuery.data}
          goalError={goalsQuery.isError}
          insights={insights}
          insightsLoading={insightsQuery.isLoading}
          insightsError={insightsQuery.isError}
        />

        <NetWorthCard
          loading={netWorthQuery.isLoading}
          error={netWorthQuery.isError}
          onRetry={() => void netWorthQuery.refetch()}
          latest={latestSnapshot}
          changePercent={netWorthChangePercent}
        />

        <SavingsRateCard
          points={chartPoints}
          loading={seriesQuery.isLoading}
          error={seriesQuery.isError}
          onRetry={() => void seriesQuery.refetch()}
        />

        <ActivityStack
          points={chartPoints}
          view={view}
          seriesLoading={seriesQuery.isLoading}
          txLoading={transactionsQuery.isLoading}
          txError={transactionsQuery.isError}
          txTotal={transactionTotal}
          onTxRetry={() => void transactionsQuery.refetch()}
          incomeChangePercent={currentPoint?.income_change_percent ?? null}
          budgetLoading={budgetsQuery.isLoading}
          budgetError={budgetsQuery.isError}
          onBudgetRetry={() => void budgetsQuery.refetch()}
          budgets={budgets}
          budgetUtilisation={budgetUtilisation}
          budgetLimit={budgetLimit}
          budgetRemaining={budgetRemaining}
          overBudgetCount={overBudgetCount}
        />

        <InsightsCard
          insights={insights}
          loading={insightsQuery.isLoading}
          error={insightsQuery.isError}
          onRetry={() => void insightsQuery.refetch()}
          periodLabel={periodLabel}
        />

        {signatureVisible && (
          <div
            id="signature-row"
            className="md:col-span-8 lg:col-span-12 grid grid-cols-1 md:grid-cols-8 lg:grid-cols-12 gap-gutter-xl"
          >
            <BudgetGaugeCard
              loading={budgetsQuery.isLoading}
              error={budgetsQuery.isError}
              onRetry={() => void budgetsQuery.refetch()}
              budgetData={budgetData}
              budgets={budgets}
            />
            <NetWorthTrendCard
              loading={netWorthQuery.isLoading}
              error={netWorthQuery.isError}
              onRetry={() => void netWorthQuery.refetch()}
              snapshots={snapshots}
            />
          </div>
        )}

        <RecentTransactionsCard
          accounts={accounts}
          accountFilter={accountFilter}
          onAccountFilterChange={setAccountFilter}
          transactions={recentTransactions}
          loading={transactionsQuery.isLoading}
          error={transactionsQuery.isError}
          onRetry={() => void transactionsQuery.refetch()}
        />
      </main>
    </div>
  );
}
