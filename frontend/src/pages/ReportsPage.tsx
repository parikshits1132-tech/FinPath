import { useQuery } from "@tanstack/react-query";
import { Download, FileBarChart } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { api } from "../api";
import { CashFlowChart } from "../components/charts/cash-flow-chart";
import { AllocationDonut } from "../components/charts/donut-charts";
import { ChartCard } from "../components/shared/chart-card";
import { PageHeader } from "../components/shared/page-header";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { currentMonth, formatMoney, formatMonth, formatPercent } from "../lib/format";
import type { Allocation, CashFlowSeries } from "../types";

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
  const totalIncome = points.reduce((sum, point) => sum + Number(point.income), 0);
  const totalExpenses = points.reduce((sum, point) => sum + Number(point.expenses), 0);
  const savingsRate = totalIncome > 0 ? ((totalIncome - totalExpenses) / totalIncome) * 100 : null;
  const bestMonth = [...points].sort((a, b) => Number(b.net) - Number(a.net))[0] ?? null;

  const loading = seriesQuery.isLoading || allocationQuery.isLoading;
  const failing = seriesQuery.isError && allocationQuery.isError;

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Plan & grow"
        title="Reports & exports"
        description="Transfer-aware cash flow, allocation composition, and downloadable snapshots of your own ledger."
        actions={
          <>
            <input
              type="month"
              className="ui-input ui-month-input"
              value={month}
              onChange={(event) => setMonth(event.target.value)}
              aria-label="Report month"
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
          }}
        />
      ) : loading ? (
        <LoadingState label="Building report" rows={3} />
      ) : (
        <>
          <section className="stat-grid stat-grid-4" aria-label="Window summary">
            <article className="stat-card">
              <span>Income · 12 months</span>
              <span className="money">{formatMoney(totalIncome)}</span>
              <small>Transfers excluded</small>
            </article>
            <article className="stat-card">
              <span>Expenses · 12 months</span>
              <span className="money">{formatMoney(totalExpenses)}</span>
              <small>Transfers excluded</small>
            </article>
            <article className="stat-card">
              <span>Average savings rate</span>
              <strong>{savingsRate === null ? "—" : formatPercent(savingsRate)}</strong>
              <small>Net of spending, not returns</small>
            </article>
            <article className="stat-card">
              <span>Best month</span>
              <strong>{bestMonth ? formatMonth(bestMonth.month) : "—"}</strong>
              <small>{bestMonth ? formatMoney(bestMonth.net) : "No data"}</small>
            </article>
          </section>

          <Tabs defaultValue="cash-flow">
            <TabsList aria-label="Report type">
              <TabsTrigger value="cash-flow">Cash flow</TabsTrigger>
              <TabsTrigger value="allocation">Allocation</TabsTrigger>
            </TabsList>

            <TabsContent value="cash-flow">
              <div className="ui-stack">
                <ChartCard
                  title="Monthly cash flow"
                  description={`Income, expenses and net cash flow for the 12 months ending ${formatMonth(`${month}-01`)}.`}
                  actions={<Badge variant="outline">{points.length} months</Badge>}
                >
                  {seriesQuery.isError ? (
                    <EmptyState title="Cash flow unavailable" description="Try refreshing the report." />
                  ) : (
                    <CashFlowChart points={points} />
                  )}
                </ChartCard>

                <Card>
                  <CardHeader>
                    <div>
                      <CardTitle>Month-by-month detail</CardTitle>
                      <p className="ui-card-description">
                        Savings rate is net cash flow divided by income for the month.
                      </p>
                    </div>
                  </CardHeader>
                  <CardContent>
                    {points.length === 0 ? (
                      <EmptyState
                        title="No cash flow in this window"
                        description="Import a statement or add transactions to populate the report."
                      />
                    ) : (
                      <div className="table-wrap">
                        <table className="ui-table">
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
                        </table>
                      </div>
                    )}
                  </CardContent>
                </Card>
              </div>
            </TabsContent>

            <TabsContent value="allocation">
              <div className="ui-dashboard-grid">
                <ChartCard
                  className="ui-span-6"
                  title="What you own"
                  description={`As of ${allocation ? formatMonth(allocation.as_of) : formatMonth(`${month}-01`)}`}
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
                  {allocation && allocation.asset_allocation.length > 0 ? (
                    <AllocationDonut
                      slices={allocation.asset_allocation}
                      ariaLabel="Asset allocation donut chart"
                    />
                  ) : (
                    <EmptyState
                      title="No assets recorded"
                      description="Record assets on the Assets & liabilities page."
                    />
                  )}
                </ChartCard>

                <ChartCard
                  className="ui-span-6"
                  title="What you owe"
                  description={`As of ${allocation ? formatMonth(allocation.as_of) : formatMonth(`${month}-01`)}`}
                  footer={
                    allocation ? (
                      <div className="ui-chart-summary">
                        <div>
                          <span>Card debt</span>
                          <strong>{formatMoney(allocation.accounts_debt_total)}</strong>
                        </div>
                        <div>
                          <span>Loans</span>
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
                  {allocation && allocation.liability_allocation.length > 0 ? (
                    <AllocationDonut
                      slices={allocation.liability_allocation}
                      ariaLabel="Liability allocation donut chart"
                    />
                  ) : (
                    <EmptyState
                      title="No liabilities recorded"
                      description="Term loans and card debt appear here when recorded."
                    />
                  )}
                </ChartCard>

                {allocation && (
                  <Card className="ui-span-12">
                    <CardHeader>
                      <div>
                        <CardTitle>Allocation notes</CardTitle>
                        <p className="ui-card-description">
                          Explicit assumptions behind the numbers above.
                        </p>
                      </div>
                      <FileBarChart size={18} aria-hidden="true" className="ui-muted-icon" />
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
