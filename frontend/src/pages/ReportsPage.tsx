import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import { Money, formatMonth } from "../components/Money";
import type { Allocation, CashFlowSeries } from "../types";

const WINDOW_MONTHS = 12;

function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

export default function ReportsPage() {
  const [month, setMonth] = useState(currentMonth());
  const [series, setSeries] = useState<CashFlowSeries | null>(null);
  const [allocation, setAllocation] = useState<Allocation | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [seriesResult, allocationResult] = await Promise.all([
        api.get<CashFlowSeries>(
          `/analytics/cash-flow?months=${WINDOW_MONTHS}&end_month=${month}-01`,
        ),
        api.get<Allocation>(`/analytics/allocation?month=${month}-01`),
      ]);
      setSeries(seriesResult);
      setAllocation(allocationResult);
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not build report");
    } finally {
      setLoading(false);
    }
  }, [month]);

  useEffect(() => {
    void load();
  }, [load]);

  const points = series?.points ?? [];
  const maxFlow = Math.max(
    1,
    ...points.flatMap((point) => [Math.abs(Number(point.income)), Math.abs(Number(point.expenses))]),
  );

  const hasCashFlow = points.some(
    (point) => Number(point.income) !== 0 || Number(point.expenses) !== 0,
  );

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Reports</p>
          <h1>Cash flow &amp; allocation</h1>
          <p className="page-subtitle">
            Transfer-aware monthly cash flow for the last {WINDOW_MONTHS} months, plus the
            composition of what you own and owe at the end of the selected month.
          </p>
        </div>
        <label className="field field-inline">
          <span>Month</span>
          <input
            type="month"
            value={month}
            onChange={(event) => setMonth(event.target.value)}
            required
          />
        </label>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      {loading ? (
        <div className="centered">
          <div className="spinner" />
        </div>
      ) : (
        <>
          <section className="panel">
            <div className="panel-header">
              <h2>Monthly cash flow</h2>
              <div className="chart-legend">
                <span className="legend-item">
                  <span className="legend-swatch legend-swatch-income" /> Income
                </span>
                <span className="legend-item">
                  <span className="legend-swatch legend-swatch-expense" /> Expenses
                </span>
              </div>
            </div>
            {!hasCashFlow ? (
              <div className="empty-state compact">
                <p>No income or expenses recorded in this window.</p>
              </div>
            ) : (
              <>
                <div className="flow-chart">
                  {points.map((point) => {
                    const income = Number(point.income);
                    const expenses = Number(point.expenses);
                    return (
                      <div className="flow-bar" key={point.month}>
                        <div className="flow-pair">
                          <div className="flow-track">
                            <div
                              className="flow-fill flow-fill-income"
                              style={{ height: `${Math.max(1, (income / maxFlow) * 100)}%` }}
                              title={`Income ${income}`}
                            />
                          </div>
                          <div className="flow-track">
                            <div
                              className="flow-fill flow-fill-expense"
                              style={{ height: `${Math.max(1, (expenses / maxFlow) * 100)}%` }}
                              title={`Expenses ${expenses}`}
                            />
                          </div>
                        </div>
                        <small>{formatMonth(point.month).slice(0, 3)}</small>
                      </div>
                    );
                  })}
                </div>
                <div className="table-wrap">
                  <table className="table">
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
                          <td className="align-right nowrap">
                            <Money value={point.income} />
                          </td>
                          <td className="align-right nowrap">
                            <Money value={point.expenses} />
                          </td>
                          <td className="align-right nowrap">
                            <Money value={point.net} />
                          </td>
                          <td className="align-right nowrap">{point.savings_rate.toFixed(1)}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>

          <div className="panel-grid">
            <section className="panel">
              <div className="panel-header">
                <h2>What you own</h2>
                <small className="muted">
                  {allocation ? `As of ${formatMonth(allocation.as_of)}` : "—"}
                </small>
              </div>
              {!allocation || allocation.asset_allocation.length === 0 ? (
                <div className="empty-state compact">
                  <p>No assets recorded for this month.</p>
                </div>
              ) : (
                <div className="allocation-list">
                  {allocation.asset_allocation.map((slice) => (
                    <div className="allocation-row" key={slice.label}>
                      <div className="allocation-head">
                        <span>{slice.label}</span>
                        <span className="nowrap">
                          <Money value={slice.amount} /> · {slice.percent.toFixed(1)}%
                        </span>
                      </div>
                      <div className="progress">
                        <div
                          className="progress-fill"
                          style={{ width: `${Math.max(1, slice.percent)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
              <div className="allocation-total">
                <span>Total assets</span>
                {allocation ? <Money value={allocation.total_assets} /> : <span>—</span>}
              </div>
              {allocation && (
                <p className="muted allocation-note">{allocation.investments_note}</p>
              )}
            </section>

            <section className="panel">
              <div className="panel-header">
                <h2>What you owe</h2>
                <small className="muted">
                  {allocation ? `As of ${formatMonth(allocation.as_of)}` : "—"}
                </small>
              </div>
              {!allocation || allocation.liability_allocation.length === 0 ? (
                <div className="empty-state compact">
                  <p>No liabilities recorded for this month.</p>
                </div>
              ) : (
                <div className="allocation-list">
                  {allocation.liability_allocation.map((slice) => (
                    <div className="allocation-row" key={slice.label}>
                      <div className="allocation-head">
                        <span>{slice.label}</span>
                        <span className="nowrap">
                          <Money value={slice.amount} /> · {slice.percent.toFixed(1)}%
                        </span>
                      </div>
                      <div className="progress">
                        <div
                          className="progress-fill progress-over"
                          style={{ width: `${Math.max(1, slice.percent)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              )}
              <div className="allocation-total">
                <span>Total liabilities</span>
                {allocation ? <Money value={allocation.total_liabilities} /> : <span>—</span>}
              </div>
              <div className="allocation-total allocation-total-strong">
                <span>Net worth</span>
                {allocation ? <Money value={allocation.net_worth} /> : <span>—</span>}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
