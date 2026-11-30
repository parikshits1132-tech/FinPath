import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import { Money, formatMonth } from "../components/Money";
import type { NetWorthSeries } from "../types";

const WINDOW_MONTHS = 12;

export default function NetWorthPage() {
  const [series, setSeries] = useState<NetWorthSeries | null>(null);
  const [loading, setLoading] = useState(true);
  const [building, setBuilding] = useState(false);
  const [backfill, setBackfill] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setSeries(await api.get<NetWorthSeries>(`/net-worth?months=${WINDOW_MONTHS}`));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load net worth");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function build() {
    setBuilding(true);
    setError(null);
    try {
      setSeries(
        await api.post<NetWorthSeries>("/net-worth/build", {
          backfill_estimated: backfill,
          months: WINDOW_MONTHS,
        }),
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not build net worth");
    } finally {
      setBuilding(false);
    }
  }

  const snapshots = series?.snapshots ?? [];
  const latest = series?.latest ?? null;
  const trend = series?.trend ?? null;

  const values = snapshots.map((snapshot) => Number(snapshot.net_worth));
  const maxValue = Math.max(1, ...values.map((value) => Math.abs(value)));
  const hasNegative = values.some((value) => value < 0);

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Net worth</p>
          <h1>Your trajectory, month by month</h1>
          <p className="page-subtitle">
            A forward-only snapshot of everything you own minus everything you owe. Estimated
            months are clearly flagged and never overwrite real history.
          </p>
        </div>
        <div className="page-actions">
          <label className="checkbox">
            <input
              type="checkbox"
              checked={backfill}
              onChange={(event) => setBackfill(event.target.checked)}
            />
            <span>Include estimated history</span>
          </label>
          <button
            type="button"
            className="button button-primary"
            onClick={() => void build()}
            disabled={building}
          >
            {building ? "Building…" : "Build snapshot"}
          </button>
        </div>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div className="centered">
          <div className="spinner" />
        </div>
      ) : snapshots.length === 0 ? (
        <div className="empty-state">
          <h2>No snapshots yet</h2>
          <p>
            Build the current month to capture your net worth, and optionally backfill estimated
            history for the trailing year.
          </p>
          <button
            type="button"
            className="button button-primary"
            onClick={() => void build()}
            disabled={building}
          >
            {building ? "Building…" : "Build snapshot"}
          </button>
        </div>
      ) : (
        <>
          <section className="stat-grid stat-grid-4">
            <article className="stat-card">
              <span>Net worth</span>
              <Money value={latest?.net_worth ?? "0"} />
              <small>{latest ? formatMonth(latest.snapshot_month) : "—"}</small>
            </article>
            <article className="stat-card">
              <span>Total assets</span>
              <Money value={latest?.total_assets ?? "0"} />
              <small>Accounts, cash & assets</small>
            </article>
            <article className="stat-card">
              <span>Total liabilities</span>
              <Money value={latest?.total_liabilities ?? "0"} />
              <small>Card debt & term loans</small>
            </article>
            <article className="stat-card">
              <span>{trend?.is_growth ? "Growth" : "Change"}</span>
              <Money value={trend?.change_amount ?? "0"} />
              <small>
                {trend?.change_percent != null
                  ? `${trend.change_percent >= 0 ? "+" : ""}${trend.change_percent.toFixed(1)}%`
                  : "Over the window"}
              </small>
            </article>
          </section>

          <section className="panel stack">
            <div className="panel-header">
              <h2>Last {snapshots.length} months</h2>
              <small className="muted">
                {trend?.start_month && trend?.end_month
                  ? `${formatMonth(trend.start_month)} → ${formatMonth(trend.end_month)}`
                  : ""}
              </small>
            </div>
            <div className={`networth-chart ${hasNegative ? "networth-chart-signed" : ""}`}>
              {snapshots.map((snapshot) => {
                const value = Number(snapshot.net_worth);
                const height = Math.max(2, (Math.abs(value) / maxValue) * 100);
                return (
                  <div className="networth-bar" key={snapshot.id}>
                    <div className="networth-bar-track">
                      <div
                        className={`networth-bar-fill ${value < 0 ? "networth-bar-negative" : ""} ${
                          snapshot.is_estimated ? "networth-bar-estimated" : ""
                        }`}
                        style={{ height: `${height}%` }}
                        title={`${formatMonth(snapshot.snapshot_month)}: ${value.toLocaleString(
                          "en-IN",
                        )}`}
                      />
                    </div>
                    <small>{formatMonth(snapshot.snapshot_month).slice(0, 3)}</small>
                  </div>
                );
              })}
            </div>
            <div className="chart-legend">
              <span className="legend-item">
                <span className="legend-swatch legend-swatch-actual" /> Actual
              </span>
              <span className="legend-item">
                <span className="legend-swatch legend-swatch-estimated" /> Estimated
              </span>
            </div>
          </section>

          <section className="panel">
            <div className="table-wrap">
              <table className="table">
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
                      <td className="align-right">
                        <Money value={snapshot.accounts_cash_total} />
                      </td>
                      <td className="align-right">
                        <Money value={snapshot.assets_total} />
                      </td>
                      <td className="align-right">
                        <Money value={snapshot.accounts_debt_total} />
                      </td>
                      <td className="align-right">
                        <Money value={snapshot.liabilities_total} />
                      </td>
                      <td className="align-right">
                        <Money value={snapshot.net_worth} />
                      </td>
                      <td>
                        <span
                          className={`badge ${
                            snapshot.is_estimated ? "badge-warning" : "badge-success"
                          }`}
                        >
                          {snapshot.is_estimated ? "Estimated" : "Actual"}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
