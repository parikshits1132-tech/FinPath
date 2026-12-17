import { useQuery } from "@tanstack/react-query";
import {
  Bitcoin,
  Coins as Coin,
  CreditCard,
  Fuel,
  Landmark,
  Search,
  TrendingUp,
  Watch,
  Wheat,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { MarketHistoryChart, MarketQuoteSparkline } from "../components/charts/market-history-charts";
import { PageHeader } from "../components/shared/page-header";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/states";
import { Input, Select } from "../components/ui/input";
import { formatCurrency, formatDate, formatMonthShort } from "../lib/format";
import type { MarketOverview, MarketQuote, ProviderHealth } from "../types";

const ASSET_LABELS: Record<string, string> = {
  equity: "Equities",
  etf: "ETFs",
  mutual_fund: "Mutual funds",
  crypto: "Cryptocurrency",
  forex: "Foreign exchange",
};

function freshnessBadge(status: string | null | undefined) {
  switch (status) {
    case "live":
      return <Badge variant="success">Live</Badge>;
    case "stale":
      return <Badge variant="warning">Stale</Badge>;
    case "fx_unavailable":
      return <Badge variant="info">FX unavailable</Badge>;
    case "unavailable":
    default:
      return <Badge variant="neutral">Unavailable</Badge>;
  }
}

function fmtDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  return formatDate(iso);
}

const CATEGORY_ROUTES: Array<{
  endpoint: string;
  label: string;
  path: string;
  icon: React.ElementType;
}> = [
  { endpoint: "indices", label: "Indices", path: "/market/indices", icon: Wheat },
  { endpoint: "commodities", label: "Commodities", path: "/market/commodities", icon: Fuel },
  { endpoint: "crypto", label: "Cryptocurrency", path: "/market/crypto", icon: Bitcoin },
  { endpoint: "mutual-funds", label: "Mutual funds", path: "/market/mutual-funds", icon: Coin },
  { endpoint: "forex", label: "Foreign exchange", path: "/market/forex", icon: CreditCard },
];

export default function MarketOverviewPage() {
  const [search, setSearch] = useState("");
  const [assetFilter, setAssetFilter] = useState<string>("");
  const [selectedQuoteKey, setSelectedQuoteKey] = useState("");

  const overviewQuery = useQuery({
    queryKey: ["market", "overview"],
    queryFn: () => api.get<MarketOverview>("/market/overview"),
  });
  const quotesQuery = useQuery({
    queryKey: ["market", "quotes"],
    queryFn: () => api.get<MarketQuote[]>("/market/quotes"),
  });
  const healthQuery = useQuery({
    queryKey: ["market", "providers", "health"],
    queryFn: () => api.get<ProviderHealth[]>("/market/providers/health"),
  });

  const overview = overviewQuery.data;
  const quotes = quotesQuery.data ?? [];
  const health = healthQuery.data ?? [];

  const filtered = useMemo(
    () =>
      quotes.filter(
        (q) =>
          q.asset_symbol.toLowerCase().includes(search.toLowerCase()) &&
          (!assetFilter || q.asset_type === assetFilter),
      ),
    [quotes, search, assetFilter],
  );

  const loading = overviewQuery.isLoading || quotesQuery.isLoading || healthQuery.isLoading;
  const failing = overviewQuery.isError || quotesQuery.isError || healthQuery.isError;

  const instrumentTypes = useMemo(
    () => [...new Set(quotes.map((q) => q.asset_type))].sort(),
    [quotes],
  );
  const selectedQuote =
    filtered.find((quote) => `${quote.asset_symbol}:${quote.provider}` === selectedQuoteKey) ??
    filtered[0] ??
    null;

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Markets"
        title="Market overview"
        description="Stored market observations — prices, indices, commodities, crypto and FX. Read-only; no live vendor call is made by reads."
        actions={
          <div className="ui-toolbar-actions">
            <div className="ui-datatable-search">
              <Search size={15} aria-hidden="true" />
              <Input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search symbol or currency…"
                aria-label="Search market quotes"
              />
            </div>
            <Button asChild variant="link" size="sm">
              <Link to="/investments">
                Open investments
              </Link>
            </Button>
          </div>
        }
      />

      {failing ? (
        <ErrorState
          message="Market data could not be loaded. Check the backend connection and try again."
          onRetry={() => {
            void overviewQuery.refetch();
            void quotesQuery.refetch();
            void healthQuery.refetch();
          }}
        />
      ) : loading ? (
        <LoadingState label="Loading market data" rows={3} />
      ) : (
        <>
          {/* Market overview hero stats */}
          <section className="ui-metric-grid" aria-label="Market data overview">
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Instruments tracked</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <Landmark size={17} />
                </span>
              </div>
              <div className="ui-metric-value">{overview?.instruments ?? 0}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">Provider-mapped instruments</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Stored prices</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <TrendingUp size={17} />
                </span>
              </div>
              <div className="ui-metric-value">{overview?.latest_prices ?? 0}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">Latest price rows</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">FX rate rows</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <CreditCard size={17} />
                </span>
              </div>
              <div className="ui-metric-value">{overview?.exchange_rate_rows ?? 0}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">Exchange-rate observations</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Data freshness</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <Watch size={17} />
                </span>
              </div>
              <div className="ui-metric-value">
                {overview?.newest_price_at ? formatMonthShort(overview.newest_price_at) : "—"}
              </div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">Newest price observed</span>
              </div>
            </article>
          </section>

          {/* Provider health */}
          <section className="ui-module-grid" aria-label="Provider health">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Provider health</CardTitle>
                  <p className="ui-card-description">
                    Configured market-data providers and their availability. Availability checks are
                    quota-safe and never force a paid call.
                  </p>
                </div>
              </CardHeader>
              <CardContent>
                <div className="table-wrap">
                  <table className="ui-table">
                    <thead>
                      <tr>
                        <th>Provider</th>
                        <th className="align-right">Configured</th>
                        <th className="align-right">Available</th>
                      </tr>
                    </thead>
                    <tbody>
                      {health.length === 0 ? (
                        <tr>
                          <td colSpan={3}>
                            <EmptyState
                              title="No provider health data"
                              description="Unable to load provider availability."
                            />
                          </td>
                        </tr>
                      ) : (
                        health.map((provider) => (
                          <tr key={provider.name}>
                            <td className="nowrap">{provider.name}</td>
                            <td className="align-right nowrap">
                              {provider.configured ? "Yes" : "No"}
                            </td>
                            <td className="align-right nowrap">
                              {provider.available ? "Yes" : "No"}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          </section>

          {selectedQuote && (
            <section className="ui-module-grid" aria-label={`${selectedQuote.asset_symbol} price history`}>
              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>{selectedQuote.asset_symbol} price history</CardTitle>
                    <p className="ui-card-description">
                      Stored observations from {selectedQuote.provider}; this chart does not make live vendor requests.
                    </p>
                  </div>
                </CardHeader>
                <CardContent>
                  <MarketHistoryChart quote={selectedQuote} />
                </CardContent>
              </Card>
            </section>
          )}

          {/* Quotes table */}
          <section className="ui-datatable" aria-label="Market quotes">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Latest quotes</CardTitle>
                  <p className="ui-card-description">
                    Latest stored price per instrument. A price labelled “stale” is the most recent
                    stored observation, not a live quote.
                  </p>
                </div>
              </CardHeader>
              <CardContent>
                <div className="ui-datatable-toolbar">
                  <div className="ui-datatable-search">
                    <Search size={15} aria-hidden="true" />
                    <Input
                      value={search}
                      onChange={(event) => setSearch(event.target.value)}
                      placeholder="Search symbol or currency…"
                      aria-label="Search quotes"
                    />
                    <span className="ui-muted">
                      {filtered.length} of {quotes.length} quotes
                    </span>
                  </div>
                  <div className="ui-inline-filters">
                    <label className="ui-filter-label">Asset type</label>
                    <Select
                      value={assetFilter}
                      onChange={(event) => setAssetFilter(event.target.value)}
                      aria-label="Filter by asset type"
                    >
                      <option value="">All</option>
                      {instrumentTypes.map((type) => (
                        <option key={type} value={type}>
                          {ASSET_LABELS[type] ?? type}
                        </option>
                      ))}
                    </Select>
                  </div>
                </div>

                {filtered.length === 0 ? (
                  <EmptyState
                    title="No quotes match"
                    description="Try a different search term or asset-type filter."
                  />
                ) : (
                  <div className="table-wrap">
                    <table className="ui-table">
                      <thead>
                        <tr>
                          <th>Symbol</th>
                          <th>Type</th>
                          <th className="align-right">Price</th>
                          <th>Currency</th>
                          <th className="align-right">Provider</th>
                          <th>Trend</th>
                          <th className="align-right">Freshness</th>
                          <th className="align-right">Observed</th>
                        </tr>
                      </thead>
                      <tbody>
                        {filtered.map((quote) => (
                          <tr key={`${quote.asset_symbol}-${quote.provider}`}>
                            <td className="nowrap">
                              <button
                                type="button"
                                className="market-symbol-button"
                                aria-pressed={
                                  `${quote.asset_symbol}:${quote.provider}` ===
                                  `${selectedQuote?.asset_symbol}:${selectedQuote?.provider}`
                                }
                                onClick={() =>
                                  setSelectedQuoteKey(`${quote.asset_symbol}:${quote.provider}`)
                                }
                              >
                                {quote.asset_symbol}
                              </button>{" "}
                              {quote.provider_asset_id && (
                                <span className="ui-muted"> · {quote.provider_asset_id}</span>
                              )}
                            </td>
                            <td className="nowrap">
                              <span className="ui-badge-neutral">
                                {ASSET_LABELS[quote.asset_type] ?? quote.asset_type}
                              </span>
                            </td>
                            <td className="align-right nowrap money">
                              {formatCurrency(quote.price, quote.quote_currency)}
                            </td>
                            <td className="nowrap">{quote.quote_currency}</td>
                            <td className="align-right nowrap">{quote.provider}</td>
                            <td>
                              <MarketQuoteSparkline quote={quote} />
                            </td>
                            <td className="align-right nowrap">{freshnessBadge(quote.data_status)}</td>
                            <td className="align-right nowrap">{fmtDate(quote.market_timestamp)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>
          </section>

          {/* Instrument categories */}
          <section className="ui-module-grid" aria-label="Instrument categories">
            {CATEGORY_ROUTES.map((category) => {
              const Icon = category.icon;
              return (
                <Card key={category.endpoint} className="ui-card">
                  <CardHeader>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <CardTitle>{category.label}</CardTitle>
                      <Icon size={16} aria-hidden="true" />
                    </div>
                    <p className="ui-card-description">
                      Stored {category.label.toLowerCase()} instruments.
                    </p>
                  </CardHeader>
                  <CardContent>
                    <EmptyState
                      title="No data stored"
                      description={`No ${category.label.toLowerCase()} instruments are stored yet. Configure a licensed provider and refresh prices.`}
                    />
                  </CardContent>
                </Card>
              );
            })}
          </section>
        </>
      )}
    </div>
  );
}
