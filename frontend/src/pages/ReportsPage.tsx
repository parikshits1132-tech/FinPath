import { useQuery } from "@tanstack/react-query";
import { Download, FileBarChart, Landmark, TrendingDown, TrendingUp, Wallet } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { api } from "../api";
import { CashFlowChart } from "../components/charts/cash-flow-chart";
import { AllocationDonut, SpendingDonut } from "../components/charts/donut-charts";
import { NetWorthAreaChart } from "../components/charts/net-worth-chart";
import { ChartContainer } from "../components/shared/chart-container";
import { DateRangeFilter } from "../components/shared/date-range-filter";
import { LoadingSkeleton } from "../components/shared/loading-skeleton";
import { MetricCard } from "../components/shared/metric-card";
import { PageHeader } from "../components/shared/page-header";
import { ReportChartCard } from "../components/shared/report-chart-card";
import { ResponsiveTable } from "../components/shared/responsive-table";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Progress } from "../components/ui/feedback";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { currentMonth, formatMoney, formatMonth, formatPercent } from "../lib/format";
import type {
  Allocation,
  CashFlow,
  CashFlowSeries,
  DashboardBudgets,
  InvestmentAllocation,
  NetWorthSeries,
} from "../types";

const WINDOW_MONTHS = 12;

const EXPORTS = [
  { label: "Transactions", path: "/exports/transactions.csv", filename: "finpath-transactions.csv" },
  { label: "Net worth (12m)", path: "/exports/net-worth.csv?months=12", filename: "finpath-net-worth.csv" },
  { label: "Accounts", path: "/exports/accounts.csv", filename: "finpath-accounts.csv" },
];

export default function ReportsPage() {
  const [month, setMonth] = useState(currentMonth());

  const seriesQuery = useQuery({
    queryKey: ["analytics", "cash-flow", "reports", month],
    queryFn: () =>
      api.get<CashFlowSeries>(`/analytics/cash-flow?months=${WINDOW_MONTHS}&end_month=${month}-01`),
  });
  const allocationQuery = useQuery({
    queryKey: ["analytics", "allocation", month],
    queryFn: () => api.get<Allocation>(`/analytics/allocation?month=${month}-01`),
  });
  const monthFlowQuery = useQuery({
    queryKey: ["cash-flow", "reports", month],
    queryFn: () => api.get<CashFlow>(`/cash-flow?month=${month}-01`),
  });
  const budgetsQuery = useQuery({
    queryKey: ["dashboard", "budgets", "reports", month],
    queryFn: () => api.get<DashboardBudgets>(`/dashboard/budgets?month=${month}-01`),
  });
  const netWorthQuery = useQuery({
    queryKey: ["dashboard", "net-worth", "reports"],
    queryFn: () => api.get<NetWorthSeries>("/dashboard/net-worth?months=12"),
  });
  const investmentAllocationQuery = useQuery({
    queryKey: ["investments", "allocation", "reports"],
    queryFn: () => api.get<InvestmentAllocation>("/investments/allocation"),
  });

  async function download(path: string, filename: string) {
    try {
      await api.download(path, filename);
      toast.success("Export ready", { description: filename });
    } catch (error) {
      toast.error("Export failed", {
        description: error instanceof Error ? error.message : "Could not download the export",
      });
    }
  }

  const points = seriesQuery.data?.points ?? [];
  const allocation = allocationQuery.data;
  const monthFlow = monthFlowQuery.data;
  const budgets = budgetsQuery.data;
  const netWorth = netWorthQuery.data;
  const investmentAllocation = investmentAllocationQuery.data;
  const totalIncome = Number(seriesQuery.data?.total_income ?? 0);
  const totalExpenses = Number(seriesQuery.data?.total_expenses ?? 0);
  const savingsRate = seriesQuery.data?.savings_rate ?? null;
  const bestMonth = [...points].sort((a, b) => Number(b.net) - Number(a.net))[0] ?? null;

  const investmentSlices = (investmentAllocation?.by_asset_type ?? [])
    .filter((item) => Number(item.market_value_inr) > 0)
    .map((item) => ({
      label: item.label,
      amount: item.market_value_inr,
      percent: item.percent,
    }));
  const coverage = investmentAllocation?.coverage;
  const unpricedHoldings = coverage?.unpriced_holdings ?? 0;
  const totalHoldings = coverage?.total_holdings ?? 0;
  const investmentEmptyDescription =
    totalHoldings > 0
      ? investmentAllocation?.warnings[0] ??
        `${unpricedHoldings} of ${totalHoldings} holdings have no stored market price and are excluded rather than valued at zero.`
      : "Add holdings with stored market prices to see an investment allocation.";

  const loading = seriesQuery.isLoading || allocationQuery.isLoading;
  const failing = seriesQuery.isError && allocationQuery.isError && monthFlowQuery.isError;

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Plan & grow"
        title="Reports & exports"
        description="Transfer-aware cash flow, category spending, budget performance, net worth, and allocation — all computed from your own ledger and downloads."
        actions={
          <>
            <DateRangeFilter
              value={month}
              onChange={setMonth}
              label="Month"
              ariaLabel="Report month"
              hideLabel
            />
            {EXPORTS.map((item) => (
              <Button
                key={item.filename}
                variant="outline"
                onClick={() => void download(item.path, item.filename)}
              >
                <Download size={15} aria-hidden="true" />
                {item.label}
              </Button>
            ))}
          </>
        }
      />

      {failing ? (
        <ErrorState
          message="Reports could not be loaded. Check the backend connection and try again."
          onRetry={() => {
            void seriesQuery.refetch();
            void allocationQuery.refetch();
            void monthFlowQuery.refetch();
            void budgetsQuery.refetch();
            void netWorthQuery.refetch();
          }}
        />
      ) : loading ? (
        <LoadingSkeleton label="Building report" rows={3} />
      ) : (
        <>
          {seriesQuery.isError ? (
            <ErrorState
              message="Cash-flow summary could not be loaded."
              onRetry={() => void seriesQuery.refetch()}
            />
          ) : (
            <section className="ui-metric-grid" aria-label="Window summary">
              <MetricCard
                label={`Income · ${WINDOW_MONTHS} months`}
                value={formatMoney(totalIncome)}
                hint="Transfers excluded"
                icon={TrendingUp}
                tone="positive"
              />
              <MetricCard
                label={`Expenses · ${WINDOW_MONTHS} months`}
                value={formatMoney(totalExpenses)}
                hint="Transfers excluded"
                icon={TrendingDown}
                tone="negative"
              />
              <MetricCard
                label="Average savings rate"
                value={savingsRate === null ? "—" : formatPercent(savingsRate)}
                hint="Net cash flow ÷ income for the window"
                icon={Wallet}
              />
              <MetricCard
                label="Best month"
                value={bestMonth ? formatMonth(bestMonth.month) : "—"}
                hint={bestMonth ? `${formatMoney(bestMonth.net)} net cash flow` : "No data"}
                icon={FileBarChart}
                tone="positive"
              />
            </section>
          )}

          <Tabs defaultValue="cash-flow">
            <TabsList aria-label="Report type">
              <TabsTrigger value="cash-flow">Cash flow</TabsTrigger>
              <TabsTrigger value="allocation">Allocation</TabsTrigger>
            </TabsList>

            <TabsContent value="cash-flow">
              <div className="ui-dashboard-grid">
                <ReportChartCard
                  className="ui-span-12"
                  title="Income vs expenses"
                  description={`Monthly income, spending, and net cash flow for the 12 months ending ${formatMonth(`${month}-01`)}. Transfers are excluded.`}
                  actions={<Badge variant="outline">{points.length} months</Badge>}
                >
                  {seriesQuery.isError ? (
                    <EmptyState
                      title="Cash flow unavailable"
                      description="Try refreshing the report."
                      action={
                        <Button variant="outline" size="sm" onClick={() => void seriesQuery.refetch()}>
                          Retry
                        </Button>
                      }
                    />
                  ) : (
                    <ChartContainer ariaLabel="Income versus expenses chart">
                      <CashFlowChart points={points} />
                    </ChartContainer>
                  )}
                </ReportChartCard>

                <ReportChartCard
                  className="ui-span-6"
                  title="Spending by category"
                  description={`Expense categories for ${formatMonth(`${month}-01`)}. Transfers are excluded.`}
                  actions={<Badge variant="outline">{monthFlow?.by_category.length ?? 0} categories</Badge>}
                  footer={
                    monthFlow ? (
                      <div className="ui-chart-summary">
                        <div>
                          <span>Expenses</span>
                          <strong>{formatMoney(monthFlow.expenses)}</strong>
                        </div>
                        <div>
                          <span>Income</span>
                          <strong>{formatMoney(monthFlow.income)}</strong>
                        </div>
                        <div>
                          <span>Transfers excluded</span>
                          <strong>{formatMoney(monthFlow.transfers_excluded)}</strong>
                        </div>
                      </div>
                    ) : null
                  }
                >
                  {monthFlowQuery.isLoading ? (
                    <LoadingState label="Loading category spending" rows={1} />
                  ) : monthFlowQuery.isError ? (
                    <EmptyState
                      title="Spending breakdown unavailable"
                      description="Try refreshing the report."
                      action={
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => void monthFlowQuery.refetch()}
                        >
                          Retry
                        </Button>
                      }
                    />
                  ) : (
                    <ChartContainer>
                      <SpendingDonut
                        categories={monthFlow?.by_category ?? []}
                        total={Number(monthFlow?.expenses ?? 0)}
                      />
                    </ChartContainer>
                  )}
                </ReportChartCard>

                <ReportChartCard
                  className="ui-span-6"
                  title="Budget performance"
                  description={`Budgeted spend against limits for ${formatMonth(`${month}-01`)}.`}
                  actions={
                    budgets ? (
                      <Badge variant={budgets.over_budget_count > 0 ? "warning" : "outline"}>
                        {budgets.over_budget_count} over budget
                      </Badge>
                    ) : undefined
                  }
                  footer={
                    budgets ? (
                      <div className="ui-chart-summary">
                        <div>
                          <span>Total limit</span>
                          <strong>{formatMoney(budgets.total_limit)}</strong>
                        </div>
                        <div>
                          <span>Spent</span>
                          <strong>{formatMoney(budgets.total_spent)}</strong>
                        </div>
                        <div>
                          <span>Remaining</span>
                          <strong>{formatMoney(budgets.total_remaining)}</strong>
                        </div>
                        <div>
                          <span>Utilisation</span>
                          <strong>{formatPercent(budgets.utilisation_percent)}</strong>
                        </div>
                      </div>
                    ) : null
                  }
                >
                  {budgetsQuery.isLoading ? (
                    <LoadingState label="Loading budget performance" rows={1} />
                  ) : budgetsQuery.isError ? (
                    <EmptyState
                      title="Budget performance unavailable"
                      description="Try refreshing the report."
                      action={
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => void budgetsQuery.refetch()}
                        >
                          Retry
                        </Button>
                      }
                    />
                  ) : !budgets || budgets.budgets.length === 0 ? (
                    <EmptyState
                      title="No budgets set for this month"
                      description="Set category budgets to compare spending against your limits."
                    />
                  ) : (
                    <div className="report-budget-list">
                      {budgets.budgets.map((budget) => {
                        const used = Number(budget.percent_used);
                        return (
                          <div className="report-budget-row" key={budget.id}>
                            <div className="report-budget-head">
                              <span title={budget.category_name}>{budget.category_name}</span>
                              <strong>{formatPercent(used)}</strong>
                            </div>
                            <Progress
                              value={Math.min(100, Math.max(0, used))}
                              tone={
                                budget.is_over_budget
                                  ? "danger"
                                  : used >= 80
                                    ? "warning"
                                    : "primary"
                              }
                              aria-label={`${budget.category_name} budget used`}
                            />
                            <div className="report-budget-meta">
                              <span>
                                {formatMoney(budget.spent_amount)} of {formatMoney(budget.limit_amount)}
                              </span>
                              <span>
                                {budget.is_over_budget
                                  ? `Over by ${formatMoney(Math.abs(Number(budget.remaining_amount)))}`
                                  : `${formatMoney(budget.remaining_amount)} left`}
                              </span>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </ReportChartCard>

                <ReportChartCard
                  className="ui-span-6"
                  title="Net worth trend"
                  description="Monthly closed snapshots. Marked points are estimated or backfilled."
                  actions={
                    netWorth?.snapshots.length ? (
                      <Badge variant="outline">{netWorth.snapshots.length} snapshots</Badge>
                    ) : undefined
                  }
                  footer={
                    netWorth?.latest ? (
                      <div className="ui-chart-summary">
                        <div>
                          <span>Latest net worth</span>
                          <strong>{formatMoney(netWorth.latest.net_worth)}</strong>
                        </div>
                        <div>
                          <span>Change over window</span>
                          <strong>
                            {netWorth.trend.change_amount === null
                              ? "—"
                              : formatMoney(netWorth.trend.change_amount)}
                          </strong>
                        </div>
                        <div>
                          <span>Change percent</span>
                          <strong>
                            {netWorth.trend.change_percent === null
                              ? "—"
                              : formatPercent(netWorth.trend.change_percent, true)}
                          </strong>
                        </div>
                      </div>
                    ) : null
                  }
                >
                  {netWorthQuery.isLoading ? (
                    <LoadingState label="Loading net worth trend" rows={1} />
                  ) : netWorthQuery.isError ? (
                    <EmptyState
                      title="Net worth trend unavailable"
                      description="Try refreshing the report."
                      action={
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => void netWorthQuery.refetch()}
                        >
                          Retry
                        </Button>
                      }
                    />
                  ) : (
                    <ChartContainer ariaLabel="Net worth trend chart">
                      <NetWorthAreaChart snapshots={netWorth?.snapshots ?? []} />
                    </ChartContainer>
                  )}
                </ReportChartCard>

                <ReportChartCard
                  className="ui-span-6"
                  title="Investment allocation"
                  description="Priced holdings only. Unpriced holdings are excluded, never valued at zero."
                  actions={
                    investmentAllocation ? (
                      <Badge variant="outline">
                        {coverage?.priced_holdings ?? 0}/{totalHoldings} priced
                      </Badge>
                    ) : undefined
                  }
                  footer={
                    investmentAllocation ? (
                      <div className="ui-chart-summary">
                        <div>
                          <span>Market value</span>
                          <strong>
                            {investmentAllocation.total_market_value_inr === null
                              ? "Not available"
                              : formatMoney(investmentAllocation.total_market_value_inr)}
                          </strong>
                        </div>
                        <div>
                          <span>Priced holdings</span>
                          <strong>{coverage?.priced_holdings ?? 0}</strong>
                        </div>
                        <div>
                          <span>Unpriced holdings</span>
                          <strong>{unpricedHoldings}</strong>
                        </div>
                      </div>
                    ) : null
                  }
                >
                  {investmentAllocationQuery.isLoading ? (
                    <LoadingState label="Loading investment allocation" rows={1} />
                  ) : investmentAllocationQuery.isError ? (
                    <EmptyState
                      title="Investment allocation unavailable"
                      description="Your investment allocation could not be loaded."
                      action={
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => void investmentAllocationQuery.refetch()}
                        >
                          Retry
                        </Button>
                      }
                    />
                  ) : investmentSlices.length > 0 ? (
                    <>
                      <ChartContainer ariaLabel="Investment allocation donut chart">
                        <AllocationDonut
                          slices={investmentSlices}
                          ariaLabel="Investment allocation by asset type"
                        />
                      </ChartContainer>
                      {investmentAllocation?.warnings[0] && (
                        <p className="report-chart-note">{investmentAllocation.warnings[0]}</p>
                      )}
                    </>
                  ) : (
                    <>
                      <EmptyState
                        title="No priced holdings yet"
                        description={investmentEmptyDescription}
                      />
                      {(investmentAllocation?.unpriced_symbols.length ?? 0) > 0 && (
                        <p className="report-chart-note">
                          Unpriced symbols: {investmentAllocation?.unpriced_symbols.join(", ")}
                        </p>
                      )}
                    </>
                  )}
                </ReportChartCard>

                <Card className="ui-span-12">
                  <CardHeader>
                    <div>
                      <CardTitle>Month-by-month detail</CardTitle>
                      <p className="ui-card-description">
                        Savings rate is net cash flow divided by income for each month; transfers
                        are excluded.
                      </p>
                    </div>
                    <Badge variant="outline">{points.length} rows</Badge>
                  </CardHeader>
                  <CardContent>
                    {points.length === 0 ? (
                      <EmptyState
                        title="No cash flow in this window"
                        description="Import a statement or add transactions to populate the report."
                      />
                    ) : (
                      <ResponsiveTable ariaLabel="Month-by-month cash flow detail">
                        <thead>
                          <tr>
                            <th>Month</th>
                            <th className="align-right">Income</th>
                            <th className="align-right">Expenses</th>
                            <th className="align-right">Net</th>
                            <th className="align-right">Savings rate</th>
                          </tr>
                        </thead>
                        <tbody>
                          {points.map((point) => (
                            <tr key={`row-${point.month}`}>
                              <td className="nowrap">{formatMonth(point.month)}</td>
                              <td className="align-right nowrap">{formatMoney(point.income)}</td>
                              <td className="align-right nowrap">{formatMoney(point.expenses)}</td>
                              <td className="align-right nowrap">{formatMoney(point.net)}</td>
                              <td className="align-right nowrap">
                                {formatPercent(point.savings_rate)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </ResponsiveTable>
                    )}
                  </CardContent>
                </Card>
              </div>
            </TabsContent>

            <TabsContent value="allocation">
              <div className="ui-dashboard-grid">
                <ReportChartCard
                  className="ui-span-6"
                  title="What you own"
                  description={`Asset composition as of ${allocation ? formatMonth(allocation.as_of) : formatMonth(`${month}-01`)}.`}
                  footer={
                    allocation ? (
                      <div className="ui-chart-summary">
                        <div>
                          <span>Cash</span>
                          <strong>{formatMoney(allocation.accounts_cash_total)}</strong>
                        </div>
                        <div>
                          <span>Assets</span>
                          <strong>{formatMoney(allocation.assets_total)}</strong>
                        </div>
                        <div>
                          <span>Total</span>
                          <strong>{formatMoney(allocation.total_assets)}</strong>
                        </div>
                      </div>
                    ) : null
                  }
                >
                  {allocationQuery.isError ? (
                    <EmptyState
                      title="Asset allocation unavailable"
                      description="Try refreshing the report."
                      action={
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => void allocationQuery.refetch()}
                        >
                          Retry
                        </Button>
                      }
                    />
                  ) : allocation && allocation.asset_allocation.length > 0 ? (
                    <ChartContainer>
                      <AllocationDonut
                        slices={allocation.asset_allocation}
                        ariaLabel="Asset allocation donut chart"
                      />
                    </ChartContainer>
                  ) : (
                    <EmptyState
                      title="No assets recorded"
                      description="Record assets on the Assets & liabilities page."
                    />
                  )}
                </ReportChartCard>

                <ReportChartCard
                  className="ui-span-6"
                  title="What you owe"
                  description={`Liability composition as of ${allocation ? formatMonth(allocation.as_of) : formatMonth(`${month}-01`)}.`}
                  footer={
                    allocation ? (
                      <div className="ui-chart-summary">
                        <div>
                          <span>Card debt</span>
                          <strong>{formatMoney(allocation.accounts_debt_total)}</strong>
                        </div>
                        <div>
                          <span>Loans & liabilities</span>
                          <strong>{formatMoney(allocation.liabilities_total)}</strong>
                        </div>
                        <div>
                          <span>Net worth</span>
                          <strong>{formatMoney(allocation.net_worth)}</strong>
                        </div>
                      </div>
                    ) : null
                  }
                >
                  {allocationQuery.isError ? (
                    <EmptyState
                      title="Liability allocation unavailable"
                      description="Try refreshing the report."
                      action={
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => void allocationQuery.refetch()}
                        >
                          Retry
                        </Button>
                      }
                    />
                  ) : allocation && allocation.liability_allocation.length > 0 ? (
                    <ChartContainer>
                      <AllocationDonut
                        slices={allocation.liability_allocation}
                        ariaLabel="Liability allocation donut chart"
                      />
                    </ChartContainer>
                  ) : (
                    <EmptyState
                      title="No liabilities recorded"
                      description="Term loans and card debt appear here when recorded."
                    />
                  )}
                </ReportChartCard>

                {allocation && (
                  <Card className="ui-span-12">
                    <CardHeader>
                      <div>
                        <CardTitle>Allocation notes</CardTitle>
                        <p className="ui-card-description">
                          Explicit assumptions behind the numbers above.
                        </p>
                      </div>
                      <Landmark size={18} aria-hidden="true" className="ui-muted-icon" />
                    </CardHeader>
                    <CardContent>
                      <p className="ui-muted">{allocation.investments_note}</p>
                      <p className="ui-muted">
                        Credit-card balances are reported once, as debt. Transfers between your own
                        accounts never change net worth.
                      </p>
                    </CardContent>
                  </Card>
                )}
              </div>
            </TabsContent>
          </Tabs>
        </>
      )}
    </div>
  );
}
