import { useQuery } from "@tanstack/react-query";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowDownToLine,
  ArrowUpRight,
  Landmark,
  PiggyBank,
  Plus,
  Sparkles,
  Target,
  Upload,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { CashFlowChart } from "../components/charts/cash-flow-chart";
import { AllocationDonut, SpendingDonut } from "../components/charts/donut-charts";
import { NetWorthAreaChart } from "../components/charts/net-worth-chart";
import { ChartCard } from "../components/shared/chart-card";
import { CurrencyDisplay, MetricCard } from "../components/shared/metric-card";
import { PageHeader } from "../components/shared/page-header";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Progress, Skeleton } from "../components/ui/feedback";
import { Select } from "../components/ui/input";
import { EmptyState, ErrorState, MetricSkeleton } from "../components/ui/states";
import { Tabs, TabsList, TabsTrigger } from "../components/ui/tabs";
import {
  currentMonth,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthShort,
  formatPercent,
} from "../lib/format";
import { staggerGridVariants, staggerItemVariants } from "../lib/motion";
import type {
  Account,
  Allocation,
  Budget,
  CashFlow,
  CashFlowPoint,
  CashFlowSeries,
  Goal,
  InsightSeverity,
  InsightsBundle,
  NetWorthSeries,
  TransactionList,
} from "../types";

type PeriodView = "month" | "year";

const WINDOW_MONTHS = 24;

function percentChange(current: number, previous: number | null): number | null {
  if (previous === null || previous === 0 || !Number.isFinite(previous)) return null;
  return ((current - previous) / Math.abs(previous)) * 100;
}

function aggregateByYear(points: CashFlowPoint[]): CashFlowPoint[] {
  const buckets = new Map<string, CashFlowPoint>();
  for (const point of points) {
    const year = point.month.slice(0, 4);
    const existing = buckets.get(year);
    if (!existing) {
      buckets.set(year, { ...point, month: year });
      continue;
    }
    const income = Number(existing.income) + Number(point.income);
    const expenses = Number(existing.expenses) + Number(point.expenses);
    const net = Number(existing.net) + Number(point.net);
    buckets.set(year, {
      month: year,
      income: income.toFixed(4),
      expenses: expenses.toFixed(4),
      net: net.toFixed(4),
      savings_rate: income > 0 ? Number(((net / income) * 100).toFixed(2)) : 0,
      transfers_excluded: (
        Number(existing.transfers_excluded) + Number(point.transfers_excluded)
      ).toFixed(4),
    });
  }
  return [...buckets.values()].sort((a, b) => a.month.localeCompare(b.month));
}

function severityVariant(severity: InsightSeverity) {
  if (severity === "warning") return "warning" as const;
  if (severity === "positive") return "success" as const;
  return "ai" as const;
}

export default function DashboardPage() {
  const [month, setMonth] = useState(currentMonth());
  const [view, setView] = useState<PeriodView>("month");
  const [accountFilter, setAccountFilter] = useState("");
  const reducedMotion = useReducedMotion();

  const seriesQuery = useQuery({
    queryKey: ["analytics", "cash-flow", "dashboard", month],
    queryFn: () =>
      api.get<CashFlowSeries>(`/dashboard/cash-flow?months=${WINDOW_MONTHS}&end_month=${month}-01`),
  });
  const cashFlowQuery = useQuery({
    queryKey: ["cash-flow", month],
    queryFn: () => api.get<CashFlow>(`/cash-flow?month=${month}-01`),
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
    queryKey: ["budgets", month],
    queryFn: () => api.get<Budget[]>(`/budgets?month=${month}-01`),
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
    queryKey: ["goals"],
    queryFn: () => api.get<Goal[]>("/goals"),
  });
  const allocationQuery = useQuery({
    queryKey: ["analytics", "allocation", month],
    queryFn: () => api.get<Allocation>(`/analytics/allocation?month=${month}-01`),
  });

  const monthlyPoints = useMemo(
    () => (seriesQuery.data?.points ?? []).slice(-12),
    [seriesQuery.data],
  );
  const yearlyPoints = useMemo(
    () => aggregateByYear(seriesQuery.data?.points ?? []),
    [seriesQuery.data],
  );
  const chartPoints = view === "month" ? monthlyPoints : yearlyPoints;

  const selectedYear = month.slice(0, 4);
  const currentPoint =
    view === "month"
      ? monthlyPoints.find((point) => point.month.startsWith(month)) ?? null
      : yearlyPoints.find((point) => point.month === selectedYear) ?? null;
  const previousPoint = useMemo(() => {
    if (view === "month") {
      const index = monthlyPoints.findIndex((point) => point.month.startsWith(month));
      return index > 0 ? monthlyPoints[index - 1] : null;
    }
    return yearlyPoints.find((point) => point.month === String(Number(selectedYear) - 1)) ?? null;
  }, [view, monthlyPoints, yearlyPoints, month, selectedYear]);

  const latest = netWorthQuery.data?.latest ?? null;
  const snapshots = netWorthQuery.data?.snapshots ?? [];
  const previousSnapshot = snapshots.length > 1 ? snapshots[snapshots.length - 2] : null;
  const netWorthChange = latest
    ? percentChange(
        Number(latest.net_worth),
        previousSnapshot ? Number(previousSnapshot.net_worth) : null,
      )
    : null;

  const budgets = budgetsQuery.data ?? [];
  const budgetLimit = budgets.reduce((sum, budget) => sum + Number(budget.limit_amount), 0);
  const budgetSpent = budgets.reduce((sum, budget) => sum + Number(budget.spent_amount), 0);
  const budgetPercent = budgetLimit > 0 ? Math.min(150, (budgetSpent / budgetLimit) * 100) : 0;
  const overBudget = budgets.filter((budget) => budget.is_over_budget);
  const topBudgets = [...budgets]
    .sort((a, b) => b.percent_used - a.percent_used)
    .slice(0, 4);

  const goals = goalsQuery.data ?? [];
  const goalTarget = goals.reduce((sum, goal) => sum + Number(goal.target_amount), 0);
  const goalSaved = goals.reduce((sum, goal) => sum + Number(goal.current_amount), 0);
  const goalPercent = goalTarget > 0 ? Math.min(100, (goalSaved / goalTarget) * 100) : 0;

  const expenseCategories = useMemo(
    () =>
      (cashFlowQuery.data?.by_category ?? [])
        .filter((category) => category.kind === "expense")
        .sort((a, b) => Math.abs(Number(b.amount)) - Math.abs(Number(a.amount)))
        .slice(0, 8),
    [cashFlowQuery.data],
  );
  const expenseTotal = expenseCategories.reduce(
    (sum, category) => sum + Math.abs(Number(category.amount)),
    0,
  );

  const recurring = (cashFlowQuery.data?.by_category ?? []).filter(
    (category) => category.kind === "expense" && category.transaction_count > 1,
  ).length;

  const accounts = accountsQuery.data ?? [];
  const selectedAccount = accounts.find((acct) => acct.id === accountFilter) ?? null;
  const recent = transactionsQuery.data?.items ?? [];
  const insights = insightsQuery.data?.insights ?? [];
  const allocation = allocationQuery.data;

  const loading = seriesQuery.isLoading && netWorthQuery.isLoading;
  const failing = seriesQuery.isError && netWorthQuery.isError;
  const periodLabel = view === "month" ? formatMonth(`${month}-01`) : selectedYear;

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Overview"
        title="Your money, clearly"
        description={`Net worth, ${view === "month" ? "monthly" : "yearly"} cash flow, budgets and grounded insights for ${periodLabel}.`}
        actions={
          <>
            <Tabs value={view} onValueChange={(value) => setView(value as PeriodView)}>
              <TabsList aria-label="Reporting period">
                <TabsTrigger value="month">Monthly</TabsTrigger>
                <TabsTrigger value="year">Yearly</TabsTrigger>
              </TabsList>
            </Tabs>
            <input
              type="month"
              className="ui-input ui-month-input"
              value={month}
              onChange={(event) => setMonth(event.target.value)}
              aria-label="Reporting month"
            />
            <Select
              className="ui-account-filter"
              value={accountFilter}
              onChange={(event) => setAccountFilter(event.target.value)}
              aria-label="Filter recent transactions by account"
            >
              <option value="">All accounts</option>
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name}
                </option>
              ))}
            </Select>
            <Button asChild variant="outline">
              <Link to="/imports">
                <Upload size={15} aria-hidden="true" />
                Import
              </Link>
            </Button>
            <Button asChild>
              <Link to="/transactions?new=1">
                <Plus size={15} aria-hidden="true" />
                Add transaction
              </Link>
            </Button>
          </>
        }
      />

      {failing ? (
        <ErrorState
          message="Cash flow and net worth could not be loaded. Check the backend connection and try again."
          onRetry={() => {
            void seriesQuery.refetch();
            void netWorthQuery.refetch();
          }}
        />
      ) : loading ? (
        <MetricSkeleton />
      ) : (
        <>
          <motion.section
            className="ui-metric-grid"
            aria-label="Key financial metrics"
            variants={staggerGridVariants}
            initial={reducedMotion ? false : "initial"}
            animate="animate"
          >
            <motion.div variants={staggerItemVariants}>
              <MetricCard
                label="Total net worth"
                icon={Landmark}
                value={
                  latest ? <CurrencyDisplay value={latest.net_worth} animateChanges /> : "—"
                }
                change={netWorthChange}
                changeLabel={
                  netWorthChange !== null
                    ? "vs previous snapshot"
                    : latest
                      ? "first snapshot"
                      : undefined
                }
                hint={
                  latest
                    ? `Snapshot for ${formatMonth(latest.snapshot_month)}`
                    : "No snapshot recorded yet"
                }
                tooltip="Assets minus liabilities from your latest net-worth snapshot. Credit-card balances count once, as debt."
              />
            </motion.div>
            <motion.div variants={staggerItemVariants}>
              <MetricCard
                label={view === "month" ? "Monthly income" : "Yearly income"}
                icon={ArrowDownToLine}
                value={
                  currentPoint ? (
                    <CurrencyDisplay value={currentPoint.income} animateChanges />
                  ) : (
                    "—"
                  )
                }
                change={
                  currentPoint
                    ? percentChange(
                        Number(currentPoint.income),
                        previousPoint ? Number(previousPoint.income) : null,
                      )
                    : null
                }
                changeLabel={
                  previousPoint ? `vs ${view === "month" ? "last month" : "last year"}` : undefined
                }
                hint={currentPoint ? "Transfers excluded" : "No income recorded"}
                tooltip="Credits classified as income. Transfers between your own accounts are excluded."
              />
            </motion.div>
            <motion.div variants={staggerItemVariants}>
              <MetricCard
                label={view === "month" ? "Monthly expenses" : "Yearly expenses"}
                icon={ArrowUpRight}
                value={
                  currentPoint ? (
                    <CurrencyDisplay value={currentPoint.expenses} animateChanges />
                  ) : (
                    "—"
                  )
                }
                change={
                  currentPoint
                    ? percentChange(
                        Number(currentPoint.expenses),
                        previousPoint ? Number(previousPoint.expenses) : null,
                      )
                    : null
                }
                changeLabel={
                  previousPoint ? `vs ${view === "month" ? "last month" : "last year"}` : undefined
                }
                invertChange
                hint={currentPoint ? "Transfers excluded" : "No spending recorded"}
                tooltip="Debits classified as expenses. A rise is treated as negative because it reduces what you keep."
              />
            </motion.div>
            <motion.div variants={staggerItemVariants}>
              <MetricCard
                label="Savings rate"
                icon={PiggyBank}
                value={currentPoint ? formatPercent(currentPoint.savings_rate) : "—"}
                change={
                  currentPoint && previousPoint
                    ? Number((currentPoint.savings_rate - previousPoint.savings_rate).toFixed(2))
                    : null
                }
                changeLabel={previousPoint ? "percentage points" : undefined}
                hint={currentPoint ? `Net ${formatMoney(currentPoint.net)}` : "Not enough data"}
                tooltip="Net cash flow divided by income, excluding transfers. Shown as a share of income, not a promise of returns."
              />
            </motion.div>
          </motion.section>

          <div className="ui-dashboard-grid">
            <ChartCard
              className="ui-span-8"
              title="Cash flow trend"
              description={
                view === "month"
                  ? "Income, expenses and net cash flow across the last 12 months."
                  : "Income, expenses and net cash flow by calendar year."
              }
              actions={
                <Badge variant="outline">{view === "month" ? "12 months" : "All years"}</Badge>
              }
            >
              {seriesQuery.isLoading ? (
                <Skeleton className="ui-skeleton-chart" />
              ) : (
                <CashFlowChart
                  points={chartPoints}
                  labelFormatter={view === "year" ? (value) => value : formatMonthShort}
                />
              )}
            </ChartCard>

            <ChartCard
              className="ui-span-4"
              title="Spending by category"
              description={`${periodLabel} · transfers excluded`}
              actions={
                <Button asChild variant="link" size="sm">
                  <Link to="/reports">Details</Link>
                </Button>
              }
            >
              {cashFlowQuery.isLoading ? (
                <Skeleton className="ui-skeleton-chart" />
              ) : cashFlowQuery.isError ? (
                <EmptyState
                  title="Could not load categories"
                  description="Transaction categories are unavailable right now."
                />
              ) : (
                <>
                  <SpendingDonut categories={expenseCategories} total={expenseTotal} />
                  <p className="ui-chart-footnote">
                    {recurring > 0
                      ? `${recurring} categories have repeat spending this month.`
                      : "No repeat categories recorded this month."}
                  </p>
                </>
              )}
            </ChartCard>

            <ChartCard
              className="ui-span-8"
              title="Net worth trend"
              description="Forward-only snapshots. Amber-ring markers indicate backfilled estimates."
              actions={
                <Button asChild variant="link" size="sm">
                  <Link to="/net-worth">Manage snapshots</Link>
                </Button>
              }
              footer={
                latest ? (
                  <div className="ui-chart-summary">
                    <div>
                      <span>Assets</span>
                      <strong>{formatMoney(latest.total_assets)}</strong>
                    </div>
                    <div>
                      <span>Liabilities</span>
                      <strong>{formatMoney(latest.total_liabilities)}</strong>
                    </div>
                    <div>
                      <span>Net worth</span>
                      <strong>{formatMoney(latest.net_worth)}</strong>
                    </div>
                  </div>
                ) : null
              }
            >
              {netWorthQuery.isLoading ? (
                <Skeleton className="ui-skeleton-chart" />
              ) : netWorthQuery.isError ? (
                <EmptyState
                  title="Could not load snapshots"
                  description="Net-worth history is unavailable right now."
                />
              ) : (
                <NetWorthAreaChart snapshots={snapshots} />
              )}
            </ChartCard>

            <ChartCard
              className="ui-span-4"
              title="Budget utilisation"
              description={periodLabel}
              actions={
                <Button asChild variant="link" size="sm">
                  <Link to="/budgets">Edit</Link>
                </Button>
              }
            >
              {budgetsQuery.isLoading ? (
                <Skeleton className="ui-skeleton-block" />
              ) : budgets.length === 0 ? (
                <EmptyState
                  title="No budgets yet"
                  description="Set monthly category limits to track utilisation."
                  action={
                    <Button asChild size="sm">
                      <Link to="/budgets">Create a budget</Link>
                    </Button>
                  }
                />
              ) : (
                <div className="ui-budget-summary">
                  <div className="ui-budget-summary-top">
                    <span>
                      <strong>{formatMoney(budgetSpent)}</strong> of {formatMoney(budgetLimit)}
                    </span>
                    <Badge variant={overBudget.length > 0 ? "danger" : "success"}>
                      {overBudget.length > 0
                        ? `${overBudget.length} over budget`
                        : `${budgetPercent.toFixed(0)}% used`}
                    </Badge>
                  </div>
                  <Progress
                    value={budgetPercent}
                    tone={overBudget.length > 0 ? "danger" : "primary"}
                  />
                  <div className="ui-budget-list">
                    {topBudgets.map((budget) => {
                      const near = !budget.is_over_budget && budget.percent_used >= 80;
                      return (
                        <div className="ui-budget-row" key={budget.id}>
                          <div className="ui-budget-row-head">
                            <span>{budget.category_name}</span>
                            <span>{formatPercent(budget.percent_used)}</span>
                          </div>
                          <Progress
                            value={Math.min(100, budget.percent_used)}
                            tone={budget.is_over_budget ? "danger" : near ? "warning" : "primary"}
                          />
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </ChartCard>

            <Card className="ui-span-8">
              <CardHeader>
                <div>
                  <CardTitle>Recent transactions</CardTitle>
                  <p className="ui-card-description">
                    {selectedAccount
                      ? `Filtered to ${selectedAccount.name}`
                      : `${accounts.length} active accounts`}{" "}
                    · transfers are flagged, never counted
                  </p>
                </div>
                <Button asChild variant="link" size="sm">
                  <Link to="/transactions">View ledger</Link>
                </Button>
              </CardHeader>
              <CardContent>
                {transactionsQuery.isLoading ? (
                  <Skeleton className="ui-skeleton-block" />
                ) : recent.length === 0 ? (
                  <EmptyState
                    title="No transactions yet"
                    description={
                      selectedAccount
                        ? `No recent entries recorded for ${selectedAccount.name}.`
                        : "Import a bank statement or add a transaction to get started."
                    }
                    action={
                      <Button asChild size="sm">
                        <Link to="/imports">Import a statement</Link>
                      </Button>
                    }
                  />
                ) : (
                  <div className="ui-list">
                    {recent.map((transaction) => (
                      <div className="ui-list-row" key={transaction.id}>
                        <div className="ui-list-main">
                          <strong>{transaction.description_clean}</strong>
                          <small>
                            {formatDate(transaction.transaction_date)} · {transaction.account_name}
                            {transaction.is_transfer ? " · Transfer" : ""}
                          </small>
                        </div>
                        <div className="ui-list-side">
                          <span>{transaction.category_name ?? "Uncategorised"}</span>
                          <span
                            className={
                              transaction.direction === "credit" ? "amount-credit" : "amount-debit"
                            }
                          >
                            {transaction.direction === "credit" ? "+" : "−"}
                            {formatMoney(transaction.amount)}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="ui-span-4">
              <CardHeader>
                <div>
                  <CardTitle>Financial goals</CardTitle>
                  <p className="ui-card-description">
                    {goals.length > 0
                      ? `${goals.length} goal${goals.length === 1 ? "" : "s"} tracked`
                      : "Deterministic monthly projections"}
                  </p>
                </div>
                <Button asChild variant="link" size="sm">
                  <Link to="/goals">Open</Link>
                </Button>
              </CardHeader>
              <CardContent>
                {goalsQuery.isLoading ? (
                  <Skeleton className="ui-skeleton-block" />
                ) : goals.length === 0 ? (
                  <EmptyState
                    title="No goals yet"
                    description="Create a savings target to see a projected completion date."
                    action={
                      <Button asChild size="sm">
                        <Link to="/goals">
                          <Target size={14} aria-hidden="true" /> Create a goal
                        </Link>
                      </Button>
                    }
                  />
                ) : (
                  <div className="ui-goals-summary">
                    <div className="ui-goals-summary-top">
                      <span>
                        <strong>{formatMoney(goalSaved)}</strong> saved of{" "}
                        {formatMoney(goalTarget)}
                      </span>
                      <Badge variant="primary">{goalPercent.toFixed(0)}%</Badge>
                    </div>
                    <Progress value={goalPercent} />
                    <div className="ui-goal-list">
                      {goals.slice(0, 3).map((goal) => (
                        <div className="ui-goal-row" key={goal.id}>
                          <div className="ui-goal-row-head">
                            <span>{goal.name}</span>
                            <span>{formatPercent(goal.progress_percent)}</span>
                          </div>
                          <Progress
                            value={Math.min(100, goal.progress_percent)}
                            tone={goal.is_complete ? "success" : "primary"}
                          />
                          <small>
                            {goal.is_complete
                              ? "Complete"
                              : goal.projected_completion_date
                                ? `Projected ${formatMonth(goal.projected_completion_date)}`
                                : "Add a monthly contribution for a projection"}
                          </small>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="ui-span-8 ui-card-ai">
              <CardHeader>
                <div>
                  <div className="ui-inline-icon">
                    <CardTitle>AI financial insights</CardTitle>
                    <Badge variant="ai">
                      <Sparkles size={11} aria-hidden="true" /> Grounded
                    </Badge>
                  </div>
                  <p className="ui-card-description">
                    Rule-based observations computed from your own records. No numbers are invented.
                  </p>
                </div>
                <Button asChild variant="link" size="sm">
                  <Link to="/insights">All insights</Link>
                </Button>
              </CardHeader>
              <CardContent>
                {insightsQuery.isLoading ? (
                  <Skeleton className="ui-skeleton-block" />
                ) : insights.length === 0 ? (
                  <EmptyState
                    icon={<Sparkles size={22} />}
                    title="No observations yet"
                    description="Import transactions and set budgets to generate evidence-backed insights."
                  />
                ) : (
                  <div className="ui-insight-list">
                    {insights.slice(0, 3).map((insight) => (
                      <article className="ui-insight" key={insight.key}>
                        <div className="ui-insight-head">
                          <Badge variant={severityVariant(insight.severity)}>
                            {insight.category.replace(/_/g, " ")}
                          </Badge>
                          <strong>{insight.title}</strong>
                        </div>
                        <p>{insight.message}</p>
                      </article>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="ui-span-4">
              <CardHeader>
                <div>
                  <CardTitle>Investments &amp; assets</CardTitle>
                  <p className="ui-card-description">Composition at {periodLabel}</p>
                </div>
                <Button asChild variant="link" size="sm">
                  <Link to="/investments">Open</Link>
                </Button>
              </CardHeader>
              <CardContent>
                {allocationQuery.isLoading ? (
                  <Skeleton className="ui-skeleton-block" />
                ) : allocationQuery.isError || !allocation ? (
                  <EmptyState
                    title="Allocation unavailable"
                    description="The allocation report could not be loaded."
                  />
                ) : (
                  <>
                    <AllocationDonut
                      slices={allocation.asset_allocation}
                      ariaLabel="Asset allocation donut chart"
                    />
                    <p className="ui-chart-footnote">{allocation.investments_note}</p>
                    <Button asChild variant="outline" size="sm" className="ui-full-button">
                      <Link to="/reports">View allocation report</Link>
                    </Button>
                  </>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
