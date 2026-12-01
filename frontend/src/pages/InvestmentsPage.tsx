import { useQuery } from "@tanstack/react-query";
import { LineChart, ShieldCheck, TrendingUp } from "lucide-react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { PageHeader } from "../components/shared/page-header";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { ErrorState, LoadingState } from "../components/ui/states";
import { currentMonth } from "../lib/format";
import type { Allocation } from "../types";

export default function InvestmentsPage() {
  const month = currentMonth();
  const query = useQuery({
    queryKey: ["analytics", "allocation", month],
    queryFn: () => api.get<Allocation>(`/analytics/allocation?month=${month}-01`),
  });

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Wealth"
        title="Investments"
        description="A dedicated investment domain is being built. Until it ships, FinPath will not show estimated holdings, returns, or gains as if they were real."
      />

      {query.isLoading ? (
        <LoadingState label="Checking investment data" rows={3} />
      ) : query.isError ? (
        <ErrorState
          message={query.error instanceof Error ? query.error.message : "Could not load allocation"}
          onRetry={() => void query.refetch()}
        />
      ) : (
        <div className="ui-module-grid">
          <Card>
            <CardHeader>
              <CardTitle>Portfolio value</CardTitle>
              <Badge variant="warning">Not yet available</Badge>
            </CardHeader>
            <CardContent>
              <p className="ui-display-value">—</p>
              <p className="ui-muted">
                {query.data?.investments_note ??
                  "No investment holdings are recorded yet."}
              </p>
              <p className="ui-muted">
                Your net worth currently includes cash, recorded assets, and liabilities only. The
                allocation report labels the investment component explicitly rather than assuming a
                value.
              </p>
              <div className="ui-inline-actions">
                <Button asChild variant="outline">
                  <Link to="/reports">View allocation report</Link>
                </Button>
                <Button asChild variant="ghost">
                  <Link to="/portfolio">Record an asset</Link>
                </Button>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>What this module will include</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="ui-feature-list">
                <li>
                  <TrendingUp size={16} aria-hidden="true" />
                  Holdings, purchase history, and cost-basis methodology (FIFO / weighted average).
                </li>
                <li>
                  <LineChart size={16} aria-hidden="true" />
                  Realised and unrealised gains, portfolio performance, and asset-class exposure.
                </li>
                <li>
                  <ShieldCheck size={16} aria-hidden="true" />
                  Explicit separation of estimated market values from actual recorded transactions.
                </li>
              </ul>
              <p className="ui-muted">
                Marketplace data licensing and FX policy must be agreed before performance figures
                are shown. FinPath will not fabricate returns in the meantime.
              </p>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
