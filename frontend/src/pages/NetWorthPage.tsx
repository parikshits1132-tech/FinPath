import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChartNoAxesCombined, RefreshCw, TrendingDown, TrendingUp } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { api } from "../api";
import { NetWorthAreaChart } from "../components/charts/net-worth-chart";
import { ChartCard } from "../components/shared/chart-card";
import { MetricCard } from "../components/shared/metric-card";
import { PageHeader } from "../components/shared/page-header";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/states";
import { formatMoney, formatMonth, formatPercent, formatSignedMoney } from "../lib/format";
import type { NetWorthSeries } from "../types";

const WINDOW_MONTHS = 12;

export default function NetWorthPage() {
  const queryClient = useQueryClient();
  const [backfill, setBackfill] = useState(true);

  const seriesQuery = useQuery({
    queryKey: ["net-worth", WINDOW_MONTHS],
    queryFn: () => api.get<NetWorthSeries>(`/net-worth?months=${WINDOW_MONTHS}`),
  });

  const buildMutation = useMutation({
    mutationFn: (backfill: boolean) =>
      api.post<NetWorthSeries>("/net-worth/build", {
        backfill_estimated: backfill,
        months: WINDOW_MONTHS,
      }),
    onSuccess: (series) => {
      queryClient.setQueryData(["net-worth", WINDOW_MONTHS], series);
      for (const key of [["net-worth"], ["analytics"], ["insights"]]) {
        void queryClient.invalidateQueries({ queryKey: key });
      }
      toast.success("Net-worth snapshot built", {
        description: series.latest
          ? `Net worth is ${formatMoney(series.latest.net_worth)}.`
          : "The current month was captured.",
      });
    },
    onError: (error) => {
      toast.error("Could not build snapshot", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const series = seriesQuery.data;
  const snapshots = series?.snapshots ?? [];
  const latest = series?.latest ?? null;
  const trend = series?.trend ?? null;

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Wealth"
        title="Your trajectory, month by month"
        description="A forward-only snapshot of everything you own minus everything you owe. Estimated months are flagged and never overwrite real history."
        actions={
          <>
            <label className="ui-check">
              <input
                type="checkbox"
                checked={backfill}
                onChange={(event) => setBackfill(event.target.checked)}
              />
              <span>Include estimated history</span>
            </label>
            <Button
              onClick={() => buildMutation.mutate(backfill)}
              disabled={buildMutation.isPending}
            >
              <RefreshCw size={15} aria-hidden="true" />
              {buildMutation.isPending ? "Building…" : "Build snapshot"}
            </Button>
          </>
        }
      />

      {seriesQuery.isError ? (
        <ErrorState
          message={
            seriesQuery.error instanceof Error
              ? seriesQuery.error.message
              : "Could not load net worth"
          }
          onRetry={() => void seriesQuery.refetch()}
        />
      ) : seriesQuery.isLoading ? (
        <LoadingState label="Loading net worth" rows={3} />
      ) : snapshots.length === 0 ? (
        <EmptyState
          title="No snapshots yet"
          description="Build the current month to capture your net worth, and optionally backfill estimated history for the trailing year."
          action={
            <Button onClick={() => buildMutation.mutate(true)} disabled={buildMutation.isPending}>
              {buildMutation.isPending ? "Building…" : "Build snapshot"}
            </Button>
          }
        />
      ) : (
        <>
          <section className="ui-metric-grid" aria-label="Net worth summary">
            <MetricCard
              label="Net worth"
              icon={ChartNoAxesCombined}
              value={formatMoney(latest?.net_worth ?? "0")}
              change={trend?.change_percent ?? null}
              changeLabel={
                trend?.start_month && trend?.end_month
                  ? `${formatMonth(trend.start_month)} → ${formatMonth(trend.end_month)}`
                  : "Over the window"
              }
              hint={latest ? formatMonth(latest.snapshot_month) : undefined}
              tooltip="Cash and recorded assets minus card debt and liabilities. A snapshot never rewrites an earlier month."
            />
            <MetricCard
              label="Total assets"
              icon={TrendingUp}
              value={formatMoney(latest?.total_assets ?? "0")}
              hint="Accounts, cash & recorded assets"
              tooltip="Includes derived account balances and the current value of recorded assets."
            />
            <MetricCard
              label="Total liabilities"
              icon={TrendingDown}
              value={formatMoney(latest?.total_liabilities ?? "0")}
              hint="Card debt & term loans"
              tooltip="Credit-card debt is counted once, from financial_accounts. Term loans come from liabilities."
            />
            <MetricCard
              label={trend?.is_growth ? "Growth" : "Change"}
              icon={trend?.is_growth ? TrendingUp : TrendingDown}
              value={
                trend?.change_amount != null ? formatSignedMoney(trend.change_amount) : "—"
              }
              hint={
                trend?.change_percent != null
                  ? `${formatPercent(trend.change_percent, true)} over ${trend.months} months`
                  : "Not enough snapshots to compare"
              }
            />
          </section>

          <ChartCard
            title={`Last ${snapshots.length} months`}
            description={
              trend?.start_month && trend?.end_month
                ? `${formatMonth(trend.start_month)} → ${formatMonth(trend.end_month)}`
                : "Forward-only monthly snapshots"
            }
            actions={
              <div className="ui-legend-inline">
                <span className="legend-item">
                  <span className="legend-swatch legend-swatch-actual" /> Actual
                </span>
                <span className="legend-item">
                  <span className="legend-swatch legend-swatch-estimated" /> Estimated
                </span>
              </div>
            }
          >
            <NetWorthAreaChart snapshots={snapshots} />
          </ChartCard>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Snapshot history</CardTitle>
                <p className="ui-card-description">
                  Estimated months were backfilled and are labelled — they are never presented as
                  actual valuations.
                </p>
              </div>
              <Badge variant="outline">{snapshots.length} months</Badge>
            </CardHeader>
            <CardContent>
              <div className="table-wrap">
                <table className="ui-table">
                  <thead>
                    <tr>
                      <th>Month</th>
                      <th className="align-right">Accounts</th>
                      <th className="align-right">Assets</th>
                      <th className="align-right">Card debt</th>
                      <th className="align-right">Liabilities</th>
                      <th className="align-right">Net worth</th>
                      <th>Basis</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[...snapshots].reverse().map((snapshot) => (
                      <tr key={snapshot.id}>
                        <td className="nowrap">{formatMonth(snapshot.snapshot_month)}</td>
                        <td className="align-right">{formatMoney(snapshot.accounts_cash_total)}</td>
                        <td className="align-right">{formatMoney(snapshot.assets_total)}</td>
                        <td className="align-right">{formatMoney(snapshot.accounts_debt_total)}</td>
                        <td className="align-right">{formatMoney(snapshot.liabilities_total)}</td>
                        <td className="align-right">
                          <strong>{formatMoney(snapshot.net_worth)}</strong>
                        </td>
                        <td>
                          <Badge variant={snapshot.is_estimated ? "warning" : "success"}>
                            {snapshot.is_estimated ? "Estimated" : "Actual"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
