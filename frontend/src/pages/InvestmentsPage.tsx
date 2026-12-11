import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  FileSpreadsheet,
  Info,
  LineChart,
  PieChart,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
  UploadCloud,
  Wallet,
} from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { api } from "../api";
import { AllocationDonut } from "../components/charts/donut-charts";
import { InvestmentPerformanceChart } from "../components/charts/performance-chart";
import { ConfirmationDialog } from "../components/shared/confirmation-dialog";
import { MetricCard, PercentageChange } from "../components/shared/metric-card";
import { PageHeader } from "../components/shared/page-header";
import { DataTable } from "../components/tables/data-table";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "../components/ui/dialog";
import { FormField } from "../components/ui/form-field";
import { Select } from "../components/ui/input";
import { EmptyState, ErrorState, LoadingState, MetricSkeleton } from "../components/ui/states";
import { formatDate, formatMoney, formatPercent } from "../lib/format";
import type {
  CurrencyExposure,
  HoldingAction,
  HoldingValuation,
  HoldingsPreview,
  ImportBatch,
  InvestmentAllocation,
  InvestmentPerformance,
  PortfolioValuation,
  PriceStatus,
  ProviderStatus,
  RefreshResult,
} from "../types";

const MAX_HOLDINGS_BYTES = 10 * 1024 * 1024;

const PRICE_STATUS_VARIANT: Record<PriceStatus, "success" | "warning" | "neutral" | "info"> = {
  live: "success",
  stale: "warning",
  unavailable: "neutral",
  fx_unavailable: "info",
};

const PRICE_STATUS_LABEL: Record<PriceStatus, string> = {
  live: "Live",
  stale: "Stale",
  unavailable: "Unpriced",
  fx_unavailable: "FX unavailable",
};

const ACTION_VARIANT: Record<HoldingAction, "primary" | "info" | "neutral"> = {
  create: "primary",
  update: "info",
  no_change: "neutral",
};

const ACTION_LABEL: Record<HoldingAction, string> = {
  create: "New",
  update: "Update",
  no_change: "No change",
};

const PROVIDER_STATUS_VARIANT: Record<ProviderStatus, "success" | "warning" | "danger"> = {
  active: "success",
  unverified: "warning",
  unavailable: "danger",
};

const PROVIDER_STATUS_LABEL: Record<ProviderStatus, string> = {
  active: "Provider verified",
  unverified: "Coverage unverified",
  unavailable: "No provider coverage",
};

const ASSET_TYPE_LABEL: Record<string, string> = {
  equity: "Equity",
  etf: "ETF",
  mutual_fund: "Mutual fund",
  crypto: "Crypto",
  forex: "Forex",
};

function providerLabel(provider: string): string {
  return (
    {
      alpha_vantage: "Alpha Vantage",
      finnhub: "Finnhub",
      twelvedata: "Twelve Data",
      coingecko: "CoinGecko",
      amfi: "AMFI",
      frankfurter: "Frankfurter",
    }[provider] ?? provider
  );
}

function moneyOrDash(value: string | null | undefined): string {
  return value === null || value === undefined || value === "" ? "—" : formatMoney(value);
}

export default function InvestmentsPage() {
  const queryClient = useQueryClient();
  const [parser, setParser] = useState("broker_holdings");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<HoldingsPreview | null>(null);
  const [result, setResult] = useState<ImportBatch | null>(null);
  const [selected, setSelected] = useState<HoldingValuation | null>(null);

  const portfolioQuery = useQuery({
    queryKey: ["investments", "portfolio"],
    queryFn: () => api.get<PortfolioValuation>("/investments/portfolio"),
  });
  const performanceQuery = useQuery({
    queryKey: ["investments", "performance"],
    queryFn: () => api.get<InvestmentPerformance>("/investments/performance"),
  });
  const allocationQuery = useQuery({
    queryKey: ["investments", "allocation"],
    queryFn: () => api.get<InvestmentAllocation>("/investments/allocation"),
  });
  const exposureQuery = useQuery({
    queryKey: ["investments", "currency-exposure"],
    queryFn: () => api.get<CurrencyExposure>("/dashboard/currency-exposure"),
  });

  function buildForm(): FormData {
    const form = new FormData();
    form.append("parser_name", parser);
    if (file) form.append("file", file);
    return form;
  }

  const previewMutation = useMutation({
    mutationFn: (form: FormData) => api.upload<HoldingsPreview>("/imports/holdings/preview", form),
    onSuccess: (data) => {
      setPreview(data);
      setResult(null);
    },
    onError: (error) => {
      setPreview(null);
      toast.error("Preview failed", {
        description: error instanceof Error ? error.message : "Check the file and try again.",
      });
    },
  });

  const uploadMutation = useMutation({
    mutationFn: (form: FormData) => api.upload<ImportBatch>("/imports/holdings", form),
    onSuccess: (batch) => {
      setResult(batch);
      setPreview(null);
      setFile(null);
      void queryClient.invalidateQueries({ queryKey: ["investments"] });
      void queryClient.invalidateQueries({ queryKey: ["imports"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
      const actions = (batch.source_metadata?.actions ?? null) as
        | Record<string, number>
        | null;
      toast.success("Holdings imported", {
        description: actions
          ? `${actions.create ?? 0} created · ${actions.update ?? 0} updated · ${actions.no_change ?? 0} unchanged · ${batch.error_rows} row errors.`
          : `${batch.inserted_rows} positions written · ${batch.error_rows} row errors.`,
      });
    },
    onError: (error) => {
      toast.error("Import failed", {
        description: error instanceof Error ? error.message : "Check the file and try again.",
      });
    },
  });

  const refreshMutation = useMutation({
    mutationFn: () => api.post<RefreshResult>("/investments/refresh"),
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ["investments"] });
      if (data.status === "skipped") {
        toast.info("Price refresh skipped", {
          description: "A refresh is already running or there is nothing to refresh.",
        });
      } else {
        toast.success("Prices refreshed", {
          description: `${data.success} of ${data.total} instruments updated.`,
        });
      }
    },
    onError: (error) => {
      toast.error("Price refresh failed", {
        description: error instanceof Error ? error.message : "Try again shortly.",
      });
    },
  });

  function handleFile(next: File | null): void {
    setPreview(null);
    setResult(null);
    if (next && next.size > MAX_HOLDINGS_BYTES) {
      toast.error("File too large", { description: "Holdings files must be 10 MB or smaller." });
      setFile(null);
      return;
    }
    setFile(next);
  }

  function analyse(event: FormEvent): void {
    event.preventDefault();
    if (!file) return;
    previewMutation.mutate(buildForm());
  }

  const portfolio = portfolioQuery.data;
  const holdings = portfolio?.holdings ?? [];
  const performance = performanceQuery.data;
  const coverage = portfolio?.coverage;

  const holdingColumns = useMemo<ColumnDef<HoldingValuation, any>[]>(
    () => [
      {
        accessorKey: "symbol",
        header: "Symbol",
        cell: ({ row }) => (
          <div className="ui-table-identity">
            <strong className="nowrap">{row.original.symbol}</strong>
            <small className="ui-muted">
              {row.original.exchange ? `${row.original.exchange} · ` : ""}
              {providerLabel(row.original.provider)}
            </small>
            {row.original.is_simulated && (
              <Badge variant="ai">Simulated</Badge>
            )}
          </div>
        ),
      },
      {
        accessorKey: "name",
        header: "Name",
        cell: ({ row }) => (
          <div className="ui-table-identity">
            <span>{row.original.name}</span>
            <small className="ui-muted">
              {PROVIDER_STATUS_LABEL[row.original.provider_status]}
            </small>
          </div>
        ),
      },
      {
        accessorKey: "asset_type",
        header: "Class",
        cell: ({ row }) => (
          <Badge variant="outline">
            {ASSET_TYPE_LABEL[row.original.asset_type] ?? row.original.asset_type}
          </Badge>
        ),
      },
      {
        accessorKey: "quantity",
        header: "Quantity",
        cell: ({ row }) => <span className="nowrap">{row.original.quantity}</span>,
      },
      {
        accessorKey: "average_cost_per_unit",
        header: "Avg cost",
        cell: ({ row }) => (
          <span className="nowrap">
            {moneyOrDash(row.original.average_cost_per_unit)}{" "}
            <small className="ui-muted">{row.original.cost_currency}</small>
          </span>
        ),
      },
      {
        accessorKey: "price_status",
        header: "Price",
        cell: ({ row }) => (
          <span className="nowrap">
            <Badge variant={PRICE_STATUS_VARIANT[row.original.price_status]}>
              {PRICE_STATUS_LABEL[row.original.price_status]}
            </Badge>{" "}
            <small className="ui-muted">
              {moneyOrDash(row.original.market_price)}{" "}
              {row.original.market_price && row.original.price_currency
                ? row.original.price_currency
                : ""}
            </small>
          </span>
        ),
      },
      {
        accessorKey: "market_value_inr",
        header: "Value (INR)",
        cell: ({ row }) => (
          <span className="nowrap">{moneyOrDash(row.original.market_value_inr)}</span>
        ),
      },
      {
        accessorKey: "unrealised_gain_inr",
        header: "Unrealised",
        cell: ({ row }) => {
          const gain = row.original.unrealised_gain_inr;
          const percent = row.original.unrealised_gain_percent;
          if (gain === null) return <span className="ui-muted">—</span>;
          return (
            <span className="nowrap">
              {formatMoney(gain)}{" "}
              <small className="ui-muted">{formatPercent(percent, true)}</small>
            </span>
          );
        },
      },
      {
        id: "details",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setSelected(row.original)}
            aria-label={`View provenance for ${row.original.symbol}`}
          >
            <Info size={14} aria-hidden="true" />
            Details
          </Button>
        ),
      },
    ],
    [],
  );

  const step = result ? 3 : preview ? 2 : 1;

  const summary = (
    <div className="ui-metric-grid">
      <MetricCard
        label="Market value"
        icon={Wallet}
        value={moneyOrDash(portfolio?.market_value_inr)}
        hint={
          portfolio?.market_value_inr === null
            ? "No live prices stored yet"
            : `Across ${portfolio?.holdings_count ?? 0} holdings`
        }
        tooltip="Latest stored prices converted to INR. Never a forecast."
      />
      <MetricCard
        label="Cost basis"
        icon={PieChart}
        value={moneyOrDash(portfolio?.cost_basis_inr)}
        hint="From your statements, not from market value"
      />
      <MetricCard
        label="Unrealised gain"
        icon={TrendingUp}
        tone={
          (portfolio?.unrealised_gain_inr ?? null) === null
            ? "default"
            : Number(portfolio?.unrealised_gain_inr) >= 0
              ? "positive"
              : "negative"
        }
        value={
          portfolio && portfolio.unrealised_gain_inr !== null ? (
            <span>
              {formatMoney(portfolio.unrealised_gain_inr)}{" "}
              <PercentageChange value={portfolio.unrealised_gain_percent} />
            </span>
          ) : (
            "—"
          )
        }
        hint={
          portfolio?.unrealised_gain_inr === null
            ? "Needs priced holdings before a gain can be shown"
            : "Market value minus cost basis"
        }
      />
      <MetricCard
        label="Price coverage"
        icon={ShieldCheck}
        value={coverage ? `${formatPercent(coverage.priced_percent)}` : "—"}
        hint={
          coverage
            ? `${coverage.priced_holdings} of ${coverage.total_holdings} holdings priced`
            : "Coverage unknown"
        }
        tooltip="Unpriced holdings are reported at cost basis only and never valued at zero."
      />
    </div>
  );

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Wealth"
        title="Investments"
        description="Import broker or mutual-fund holdings, review every position before it is written, and value the portfolio from stored prices only — never from estimates."
        actions={
          <Button
            variant="outline"
            disabled={refreshMutation.isPending || (portfolio?.holdings_count ?? 0) === 0}
            onClick={() => refreshMutation.mutate()}
          >
            <RefreshCw size={15} aria-hidden="true" />
            {refreshMutation.isPending ? "Refreshing…" : "Refresh prices"}
          </Button>
        }
      />

      {portfolioQuery.isLoading ? (
        <MetricSkeleton count={4} />
      ) : portfolioQuery.isError ? (
        <ErrorState
          message={
            portfolioQuery.error instanceof Error
              ? portfolioQuery.error.message
              : "Could not load the portfolio valuation."
          }
          onRetry={() => void portfolioQuery.refetch()}
        />
      ) : (portfolio?.holdings_count ?? 0) === 0 ? (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>No holdings yet</CardTitle>
              <p className="ui-card-description">
                FinPath values only the positions you record. Nothing is estimated until you import
                or add one.
              </p>
            </div>
            <Badge variant="outline">Empty</Badge>
          </CardHeader>
          <CardContent>
            <EmptyState
              icon={<LineChart size={22} aria-hidden="true" />}
              title="Import a holdings file"
              description="Use a broker CSV or an AMFI mutual-fund export below. Every row is previewed as create, update, or no-change before anything is written."
              action={
                <Button
                  variant="outline"
                  onClick={() =>
                    document.getElementById("holdings-import")?.scrollIntoView({ behavior: "smooth" })
                  }
                >
                  <UploadCloud size={15} aria-hidden="true" />
                  Go to import
                </Button>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <>
          {summary}

          {(portfolio?.simulated_holdings ?? 0) > 0 && (
            <div className="ui-preview" role="status">
              <div className="filters-actions">
                <strong>Simulated demo positions</strong>
                <Badge variant="ai">{portfolio?.simulated_holdings} simulated</Badge>
              </div>
              <p className="ui-muted">
                The company/scheme identities below are real and priced by the named provider.
                Quantities, purchase dates and cost bases are generated for the demo and are not
                evidence that anyone owns these securities.
              </p>
            </div>
          )}

          {(coverage?.unpriced_holdings ?? 0) > 0 && (
            <div className="ui-preview" role="status">
              <div className="filters-actions">
                <strong>Coverage note</strong>
                <Badge variant="warning">{coverage?.unpriced_holdings} unpriced</Badge>
              </div>
              <p className="ui-muted">
                {portfolio?.warnings?.[0] ??
                  "Some holdings have no stored price (for example mutual-fund scheme codes). They are excluded from market value instead of being counted as zero."}
              </p>
            </div>
          )}

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Holdings</CardTitle>
                <p className="ui-card-description">
                  Quantities come from your imports; prices come from the configured market-data
                  providers.
                </p>
              </div>
              <Badge variant={portfolio?.is_estimate ? "warning" : "success"}>
                {portfolio?.is_estimate ? "Estimate" : "Stored prices"}
              </Badge>
            </CardHeader>
            <CardContent>
              <DataTable
                columns={holdingColumns}
                data={holdings}
                getRowId={(row) => row.holding_id}
                searchPlaceholder="Search holdings…"
                emptyTitle="No matching holdings"
                emptyDescription="Adjust the search to see your positions."
              />
              {portfolio?.methodology && (
                <p className="ui-muted">{portfolio.methodology}</p>
              )}
            </CardContent>
          </Card>
        </>
      )}

      <div className="ui-module-grid">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Allocation</CardTitle>
              <p className="ui-card-description">
                Market value by asset class, using valued holdings only. Unpriced positions never
                enter the total.
              </p>
            </div>
            <Badge variant="outline">{allocationQuery.data?.by_asset_type.length ?? 0} classes</Badge>
          </CardHeader>
          <CardContent>
            {allocationQuery.isLoading ? (
              <LoadingState label="Loading allocation" rows={3} />
            ) : allocationQuery.isError ? (
              <ErrorState
                message={
                  allocationQuery.error instanceof Error
                    ? allocationQuery.error.message
                    : "Could not load allocation."
                }
                onRetry={() => void allocationQuery.refetch()}
              />
            ) : (allocationQuery.data?.by_asset_type.length ?? 0) === 0 ? (
              <EmptyState
                title="No priced holdings"
                description="Allocation appears once at least one holding has a stored price."
              />
            ) : (
              <div className="ui-stack">
                <AllocationDonut
                  slices={(allocationQuery.data?.by_asset_type ?? []).map((item) => ({
                    label: item.label,
                    amount: item.market_value_inr,
                    percent: item.percent,
                  }))}
                  ariaLabel="Investment allocation by asset class"
                />
                {(allocationQuery.data?.unpriced_symbols.length ?? 0) > 0 && (
                  <p className="ui-muted">
                    Excluded (unpriced): {allocationQuery.data?.unpriced_symbols.join(", ")}
                  </p>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Currency exposure</CardTitle>
              <p className="ui-card-description">
                Original-currency value, the FX rate used, and the INR equivalent. Unpriced or
                FX-missing holdings are counted but never valued at zero.
              </p>
            </div>
            <Badge variant="outline">
              {exposureQuery.data?.total_financial_assets_inr
                ? formatMoney(exposureQuery.data.total_financial_assets_inr)
                : "—"}
            </Badge>
          </CardHeader>
          <CardContent>
            {exposureQuery.isLoading ? (
              <LoadingState label="Loading currency exposure" rows={3} />
            ) : exposureQuery.isError ? (
              <ErrorState
                message={
                  exposureQuery.error instanceof Error
                    ? exposureQuery.error.message
                    : "Could not load currency exposure."
                }
                onRetry={() => void exposureQuery.refetch()}
              />
            ) : (exposureQuery.data?.exposures.length ?? 0) === 0 ? (
              <EmptyState title="No exposure yet" description="Add holdings to see currency mix." />
            ) : (
              <div className="table-wrap">
                <table className="ui-table">
                  <thead>
                    <tr>
                      <th>Currency</th>
                      <th>Original value</th>
                      <th>FX → INR</th>
                      <th>INR value</th>
                      <th>Share</th>
                      <th>Notes</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(exposureQuery.data?.exposures ?? []).map((bucket) => (
                      <tr key={bucket.currency}>
                        <td>
                          <strong>{bucket.currency}</strong>
                          <br />
                          <small className="ui-muted">
                            {bucket.holdings_count} holding{bucket.holdings_count === 1 ? "" : "s"}
                          </small>
                        </td>
                        <td className="nowrap">
                          {bucket.original_value === null ? "—" : formatMoney(bucket.original_value)}
                        </td>
                        <td className="nowrap">
                          {bucket.exchange_rate === null ? (
                            <span className="ui-muted">—</span>
                          ) : (
                            <>
                              {bucket.currency === "INR" ? "1.0000" : bucket.exchange_rate}
                              <br />
                              <small className="ui-muted">
                                {bucket.rate_provider ?? "—"}
                                {bucket.rate_timestamp
                                  ? ` · ${formatDate(bucket.rate_timestamp)}`
                                  : ""}
                              </small>
                            </>
                          )}
                        </td>
                        <td className="nowrap">{moneyOrDash(bucket.reporting_value_inr)}</td>
                        <td className="nowrap">
                          {formatPercent(bucket.percent_of_financial_assets)}
                        </td>
                        <td>
                          <span className="ui-chip-row">
                            {bucket.unpriced_count > 0 && (
                              <Badge variant="neutral">{bucket.unpriced_count} unpriced</Badge>
                            )}
                            {bucket.fx_unavailable_count > 0 && (
                              <Badge variant="info">
                                {bucket.fx_unavailable_count} FX missing
                              </Badge>
                            )}
                            {bucket.unpriced_count === 0 && bucket.fx_unavailable_count === 0 && (
                              <Badge variant="success">Priced</Badge>
                            )}
                          </span>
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

      <div className="ui-module-grid">
        <Card id="holdings-import">
          <CardHeader>
            <div>
              <CardTitle>Import holdings</CardTitle>
              <p className="ui-card-description">
                Merge mode: existing positions are updated in place, new ones are created, and
                re-importing the same file changes nothing. Cost basis is only ever read from the
                statement.
              </p>
            </div>
            <FileSpreadsheet size={18} aria-hidden="true" className="ui-muted-icon" />
          </CardHeader>
          <CardContent>
            <div className="ui-steps" aria-label="Import progress">
              {[
                { number: 1, label: "Choose & preview" },
                { number: 2, label: "Confirm merge" },
                { number: 3, label: "Review results" },
              ].map((item) => (
                <div
                  key={item.number}
                  className={`ui-step ${
                    step === item.number ? "ui-step-active" : step > item.number ? "ui-step-done" : ""
                  }`}
                >
                  <span className="ui-step-number">{item.number}</span>
                  <span>{item.label}</span>
                </div>
              ))}
            </div>

            <form className="ui-stack" onSubmit={analyse}>
              <FormField
                label="Export type"
                htmlFor="holdings-parser"
                hint="Broker exports carry symbol, quantity, and average cost. Mutual-fund exports carry scheme code, folio, and units."
              >
                <Select
                  id="holdings-parser"
                  value={parser}
                  onChange={(event) => {
                    setParser(event.target.value);
                    setPreview(null);
                    setResult(null);
                  }}
                >
                  <option value="broker_holdings">Broker CSV (equities / ETFs)</option>
                  <option value="mutual_fund_holdings">Mutual-fund CSV (AMFI schemes)</option>
                </Select>
              </FormField>

              <FormField
                label="Holdings file"
                htmlFor="holdings-file"
                required
                hint="Accepted: .csv up to 10 MB."
              >
                <input
                  id="holdings-file"
                  className="ui-file-input"
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(event) => handleFile(event.target.files?.[0] ?? null)}
                  required
                />
              </FormField>

              {file && (
                <div className="ui-file-chip">
                  <FileSpreadsheet size={15} aria-hidden="true" />
                  <span>{file.name}</span>
                  <small>{Math.max(1, Math.round(file.size / 1024))} KB</small>
                </div>
              )}

              <div className="filters-actions">
                <Button
                  type="submit"
                  variant={preview ? "outline" : "primary"}
                  disabled={previewMutation.isPending || !file}
                >
                  <ShieldCheck size={15} aria-hidden="true" />
                  {previewMutation.isPending
                    ? "Analysing…"
                    : preview
                      ? "Re-run preview"
                      : "Preview holdings"}
                </Button>
                {preview && (
                  <ConfirmationDialog
                    title="Merge these holdings?"
                    description={`${preview.create_rows} new, ${preview.update_rows} updated, ${preview.no_change_rows} unchanged. ${preview.error_rows} rows will be kept as errors. Existing holdings not in this file are left untouched.`}
                    confirmLabel="Confirm merge"
                    onConfirm={async () => {
                      await uploadMutation.mutateAsync(buildForm());
                    }}
                    trigger={
                      <Button
                        type="button"
                        disabled={uploadMutation.isPending || preview.create_rows + preview.update_rows === 0}
                      >
                        <UploadCloud size={15} aria-hidden="true" />
                        {uploadMutation.isPending
                          ? "Importing…"
                          : preview.create_rows + preview.update_rows === 0
                            ? "Nothing to apply"
                            : `Apply ${preview.create_rows + preview.update_rows} changes`}
                      </Button>
                    }
                  />
                )}
              </div>

              {previewMutation.isError && (
                <p className="ui-form-error" role="alert">
                  {previewMutation.error instanceof Error
                    ? previewMutation.error.message
                    : "The holdings file could not be previewed."}
                </p>
              )}
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>{result ? "Import result" : preview ? "Validated preview" : "Source preview"}</CardTitle>
              <p className="ui-card-description">
                {preview
                  ? "Each row's action before anything is written. Confirm to merge."
                  : "Nothing is written until you confirm a preview."}
              </p>
            </div>
            <Badge variant="outline">
              {preview
                ? `${preview.ready_rows} ready`
                : result
                  ? result.status
                  : file
                    ? "CSV"
                    : "No file"}
            </Badge>
          </CardHeader>
          <CardContent>
            {result ? (
              <div className="ui-stack">
                <div className="stat-grid stat-grid-4">
                  <article className="stat-card">
                    <span>Created</span>
                    <strong>{result.inserted_rows}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Updated</span>
                    <strong>
                      {((result.source_metadata?.actions as Record<string, number> | null)?.update ??
                        0)}
                    </strong>
                  </article>
                  <article className="stat-card">
                    <span>Unchanged</span>
                    <strong>{result.duplicate_rows}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Errors</span>
                    <strong>{result.error_rows}</strong>
                  </article>
                </div>
                <div className="ui-preview">
                  <div className="filters-actions">
                    <strong>{result.file_name}</strong>
                    <Badge
                      variant={
                        result.status === "completed"
                          ? "success"
                          : result.status === "partial_failed"
                            ? "warning"
                            : "danger"
                      }
                    >
                      {result.status}
                    </Badge>
                  </div>
                  <p className="ui-muted">
                    {result.error_rows > 0
                      ? "Row errors are saved for review on the Imports page. Nothing invalid was written."
                      : "Every row applied cleanly. Re-importing this file will be a no-op."}
                  </p>
                </div>
                <div className="filters-actions">
                  <Button asChild variant="outline" size="sm">
                    <Link to="/imports">Review row errors</Link>
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setResult(null);
                      void portfolioQuery.refetch();
                    }}
                  >
                    View holdings
                  </Button>
                </div>
              </div>
            ) : preview ? (
              <div className="ui-stack">
                <div className="stat-grid stat-grid-4">
                  <article className="stat-card">
                    <span>New</span>
                    <strong>{preview.create_rows}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Update</span>
                    <strong>{preview.update_rows}</strong>
                  </article>
                  <article className="stat-card">
                    <span>No change</span>
                    <strong>{preview.no_change_rows}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Errors</span>
                    <strong>{preview.error_rows}</strong>
                  </article>
                </div>

                {preview.warnings.length > 0 && (
                  <div className="ui-preview">
                    <strong>Parser notes</strong>
                    <ul className="ui-muted">
                      {preview.warnings.map((warning) => (
                        <li key={warning}>{warning}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {preview.rows.length > 0 && (
                  <div className="table-wrap">
                    <table className="ui-table ui-preview-table">
                      <thead>
                        <tr>
                          <th>Symbol</th>
                          <th>Name</th>
                          <th>Quantity</th>
                          <th>Avg cost</th>
                          <th>Action</th>
                        </tr>
                      </thead>
                      <tbody>
                        {preview.rows.map((row) => (
                          <tr key={`${row.row_number}-${row.symbol}`}>
                            <td className="nowrap">
                              <strong>{row.symbol}</strong>
                            </td>
                            <td>{row.name}</td>
                            <td className="nowrap">
                              {row.current_quantity
                                ? `${row.current_quantity} → ${row.quantity}`
                                : row.quantity}
                            </td>
                            <td className="nowrap">
                              {row.current_average_cost_per_unit && row.average_cost_per_unit
                                ? `${row.current_average_cost_per_unit} → ${row.average_cost_per_unit}`
                                : (row.average_cost_per_unit ?? "—")}
                            </td>
                            <td>
                              <Badge variant={ACTION_VARIANT[row.action]}>
                                {ACTION_LABEL[row.action]}
                              </Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {preview.errors.length > 0 && (
                  <div className="ui-stack">
                    <strong>Rows that cannot be applied</strong>
                    {preview.errors.slice(0, 5).map((error) => (
                      <article
                        key={`${error.row_number}-${error.error_code}`}
                        className="ui-error-card"
                      >
                        <header>
                          <div>
                            <strong>Row {error.row_number}</strong>
                            <Badge variant="danger">{error.error_code}</Badge>
                          </div>
                          <small>{error.error_message}</small>
                        </header>
                      </article>
                    ))}
                    {preview.error_rows > preview.errors.length && (
                      <p className="ui-muted">
                        Showing {preview.errors.length} of {preview.error_rows} errors. All row
                        errors are saved after import for correction.
                      </p>
                    )}
                  </div>
                )}

                <p className="ui-muted">
                  Showing {preview.rows.length} of {preview.total_rows} rows. Validation repeats on
                  the server when you confirm.
                </p>
              </div>
            ) : (
              <EmptyState
                title="Nothing selected"
                description="Choose a holdings export to preview its positions before importing."
              />
            )}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Estimated portfolio value</CardTitle>
            <p className="ui-card-description">
              Holdings valued at historical stored prices. This is an estimate of past value, not a
              time-weighted return.
            </p>
          </div>
          <Badge variant="warning">Estimate</Badge>
        </CardHeader>
        <CardContent>
          {performanceQuery.isLoading ? (
            <LoadingState label="Loading performance history" rows={3} />
          ) : performanceQuery.isError ? (
            <ErrorState
              message={
                performanceQuery.error instanceof Error
                  ? performanceQuery.error.message
                  : "Could not load performance history."
              }
              onRetry={() => void performanceQuery.refetch()}
            />
          ) : (
            <>
              <InvestmentPerformanceChart points={performance?.points ?? []} />
              {performance && performance.points.length > 0 && (
                <p className="ui-muted">
                  {formatDate(performance.start_date ?? performance.points[0].as_of)} →{" "}
                  {formatDate(performance.end_date ?? performance.points[performance.points.length - 1].as_of)}
                  {" · "}Change:{" "}
                  {performance.change_amount_inr === null ? (
                    "—"
                  ) : (
                    <strong>
                      {formatMoney(performance.change_amount_inr)} (
                      {formatPercent(performance.change_percent, true)})
                    </strong>
                  )}
                </p>
              )}
            </>
          )}
        </CardContent>
      </Card>

      <Dialog open={selected !== null} onOpenChange={(open) => !open && setSelected(null)}>
        <DialogContent>
          {selected && (
            <>
              <DialogHeader>
                <DialogTitle>
                  {selected.symbol} · {selected.name}
                </DialogTitle>
                <DialogDescription>
                  Instrument identity, provider lineage and the exact stored values used for this
                  position. Nothing here is estimated beyond the labelled simulated cost basis.
                </DialogDescription>
              </DialogHeader>

              <div className="ui-stack">
                <div className="ui-chip-row">
                  <Badge variant="outline">
                    {ASSET_TYPE_LABEL[selected.asset_type] ?? selected.asset_type}
                  </Badge>
                  <Badge variant={PROVIDER_STATUS_VARIANT[selected.provider_status]}>
                    {PROVIDER_STATUS_LABEL[selected.provider_status]}
                  </Badge>
                  <Badge variant={PRICE_STATUS_VARIANT[selected.price_status]}>
                    {PRICE_STATUS_LABEL[selected.price_status]}
                  </Badge>
                  {selected.is_simulated && <Badge variant="ai">Simulated position</Badge>}
                </div>

                <div className="stat-grid stat-grid-4">
                  <article className="stat-card">
                    <span>Market value</span>
                    <strong>{moneyOrDash(selected.market_value_inr)}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Cost basis</span>
                    <strong>{moneyOrDash(selected.cost_basis_inr)}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Unrealised</span>
                    <strong>{moneyOrDash(selected.unrealised_gain_inr)}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Return</span>
                    <strong>{formatPercent(selected.unrealised_gain_percent, true)}</strong>
                  </article>
                </div>

                <table className="ui-table">
                  <tbody>
                    <tr>
                      <th scope="row">Provider</th>
                      <td>{providerLabel(selected.provider)}</td>
                    </tr>
                    <tr>
                      <th scope="row">Provider asset ID</th>
                      <td>{selected.provider_asset_id ?? "—"}</td>
                    </tr>
                    <tr>
                      <th scope="row">Exchange / venue</th>
                      <td>{selected.exchange ?? "—"}</td>
                    </tr>
                    <tr>
                      <th scope="row">Quote currency</th>
                      <td>{selected.quote_currency}</td>
                    </tr>
                    <tr>
                      <th scope="row">ISIN</th>
                      <td>{selected.isin ?? "—"}</td>
                    </tr>
                    <tr>
                      <th scope="row">Quantity</th>
                      <td>{selected.quantity}</td>
                    </tr>
                    <tr>
                      <th scope="row">Average cost</th>
                      <td>
                        {moneyOrDash(selected.average_cost_per_unit)} {selected.cost_currency}
                      </td>
                    </tr>
                    <tr>
                      <th scope="row">Purchased</th>
                      <td>{selected.purchased_at ? formatDate(selected.purchased_at) : "—"}</td>
                    </tr>
                    <tr>
                      <th scope="row">Market price</th>
                      <td>
                        {moneyOrDash(selected.market_price)}{" "}
                        {selected.price_currency ?? ""}
                      </td>
                    </tr>
                    <tr>
                      <th scope="row">Price timestamp</th>
                      <td>{selected.price_timestamp ? formatDate(selected.price_timestamp) : "—"}</td>
                    </tr>
                    <tr>
                      <th scope="row">Retrieved at</th>
                      <td>
                        {selected.price_retrieved_at
                          ? formatDate(selected.price_retrieved_at)
                          : "—"}
                      </td>
                    </tr>
                    <tr>
                      <th scope="row">FX rate → INR</th>
                      <td>{selected.fx_rate ?? "—"}</td>
                    </tr>
                    <tr>
                      <th scope="row">Market value (original)</th>
                      <td>
                        {moneyOrDash(selected.market_value)} {selected.price_currency ?? ""}
                      </td>
                    </tr>
                  </tbody>
                </table>

                {selected.notes && <p className="ui-muted">{selected.notes}</p>}
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
