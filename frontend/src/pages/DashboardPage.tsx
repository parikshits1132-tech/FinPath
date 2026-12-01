import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { Money, formatDate, formatMonth } from "../components/Money";
import type {
  Account,
  Budget,
  CashFlow,
  InsightsBundle,
  NetWorthSeries,
  TransactionList,
} from "../types";

const TRANSACTION_LIMIT = 8;
const WINDOW_MONTHS = 12;
const TOP_CATEGORIES = 8;

function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

export default function DashboardPage() {
  const [month, setMonth] = useState(currentMonth());
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [transactions, setTransactions] = useState<TransactionList | null>(null);
  const [cashFlow, setCashFlow] = useState<CashFlow | null>(null);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [netWorth, setNetWorth] = useState<NetWorthSeries | null>(null);
  const [insights, setInsights] = useState<InsightsBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [accountsResult, transactionsResult, cashFlowResult, budgetsResult, netWorthResult, insightsResult] =
      await Promise.all([
        api.get<Account[]>("/accounts").catch(() => null),
        api.get<TransactionList>(`/transactions?limit=${TRANSACTION_LIMIT}`).catch(() => null),
        api.get<CashFlow>(`/cash-flow?month=${month}-01`).catch(() => null),
        api.get<Budget[]>(`/budgets?month=${month}-01`).catch(() => null),
        api.get<NetWorthSeries>(`/net-worth?months=${WINDOW_MONTHS}`).catch(() => null),
        api.get<InsightsBundle>(`/insights?month=${month}-01`).catch(() => null),
      ]);

    setAccounts(accountsResult ?? []);
    setTransactions(transactionsResult);
    setCashFlow(cashFlowResult);
    setBudgets(budgetsResult ?? []);
    setNetWorth(netWorthResult);
    setInsights(insightsResult);
    setError(cashFlowResult && budgetsResult ? null : "Some panels could not be refreshed.");
    setLoading(false);
  }, [month]);

  useEffect(() => {
    void load();
  }, [load]);

  async function download(path: string, filename: string) {
    setDownloading(filename);
    setError(null);
    try {
      await api.download(path, filename);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not download export");
    } finally {
      setDownloading(null);
    }
  }

  const latest = netWorth?.latest ?? null;
  const snapshots = netWorth?.snapshots ?? [];
  const recent = transactions?.items ?? [];
  const monthLabel = formatMonth(`${month}-01`);

  const expenseCategories = (cashFlow?.by_category ?? [])
    .filter((category) => category.kind === "expense")
    .sort((a, b) => Math.abs(Number(b.amount)) - Math.abs(Number(a.amount)));
  const maxExpense = Math.max(1, ...expenseCategories.map((category) => Math.abs(Number(category.amount))));

  const snapshotValues = snapshots.map((snapshot) => Math.abs(Number(snapshot.net_worth)));
  const maxSnapshot = Math.max(1, ...snapshotValues);

  const exports = [
    {
      label: "Transactions",
      path: "/exports/transactions.csv",
      filename: "finpath-transactions.csv",
    },
    {
      label: "Net worth (12m)",
      path: `/exports/net-worth.csv?months=${WINDOW_MONTHS}`,
      filename: "finpath-net-worth.csv",
    },
    {
      label: "Budgets (this month)",
      path: `/exports/budgets.csv?month=${month}-01`,
      filename: "finpath-budgets.csv",
    },
    {
      label: "Accounts",
      path: "/exports/accounts.csv",
      filename: "finpath-accounts.csv",
    },
  ];

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Dashboard</p>
          <h1>Your money at a glance</h1>
          <p className="page-subtitle">
            Net worth, spending, budgets and exports for {monthLabel}, all on one page.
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
          <section className="kpi-grid">
            <article className="kpi-card">
              <span className="kpi-label">Net worth</span>
              {latest ? (
                <Money value={latest.net_worth} className="kpi-value" />
              ) : (
                <strong className="kpi-value kpi-empty">—</strong>
              )}
              <small className="muted">
                {latest ? formatMonth(latest.snapshot_month) : "Build one on the Net Worth page"}
              </small>
            </article>
            <article className="kpi-card">
              <span className="kpi-label">Total assets</span>
              {latest ? (
                <Money value={latest.total_assets} className="kpi-value" />
              ) : (
                <strong className="kpi-value kpi-empty">—</strong>
              )}
              <small className="muted">Cash, investments &amp; property</small>
            </article>
            <article className="kpi-card">
              <span className="kpi-label">Total liabilities</span>
              {latest ? (
                <Money value={latest.total_liabilities} className="kpi-value" />
              ) : (
                <strong className="kpi-value kpi-empty">—</strong>
              )}
              <small className="muted">Card debt &amp; term loans</small>
            </article>
            <article className="kpi-card">
              <span className="kpi-label">This month net</span>
              {cashFlow ? (
                <Money value={cashFlow.net} className="kpi-value" />
              ) : (
                <strong className="kpi-value kpi-empty">—</strong>
              )}
              <small className="muted">
                {cashFlow ? (
                  <>
                    In <Money value={cashFlow.income} /> · Out <Money value={cashFlow.expenses} />
                  </>
                ) : (
                  `No activity in ${monthLabel}`
                )}
              </small>
            </article>
          </section>

          <section className="panel dashboard-insights">
            <div className="panel-header">
              <h2>What stands out</h2>
              <div className="page-actions">
                <small className="muted">{monthLabel}</small>
                <Link to="/insights" className="panel-link">
                  All insights
                </Link>
              </div>
            </div>
            {(insights?.insights.length ?? 0) === 0 ? (
              <div className="empty-state compact">
                <p>
                  No grounded observations yet. Import transactions and set budgets to see
                  evidence-backed insights.
                </p>
              </div>
            ) : (
              <div className="insight-strip">
                {insights!.insights.slice(0, 3).map((insight) => (
                  <article key={insight.key} className="mini-insight">
                    <span
                      className={`badge ${
                        insight.severity === "warning"
                          ? "badge-warning"
                          : insight.severity === "positive"
                            ? "badge-success"
                            : "badge-neutral"
                      }`}
                    >
                      {insight.category.replace(/_/g, " ")}
                    </span>
                    <strong>{insight.title}</strong>
                    <p className="muted">{insight.message}</p>
                  </article>
                ))}
              </div>
            )}
          </section>

          <div className="panel-grid">
            <section className="panel">
              <div className="panel-header">
                <h2>Spending by category</h2>
                <small className="muted">{monthLabel}</small>
              </div>
              {expenseCategories.length === 0 ? (
                <div className="empty-state compact">
                  <p>No spending recorded for this month yet.</p>
                </div>
              ) : (
                <div className="spend-list">
                  {expenseCategories.slice(0, TOP_CATEGORIES).map((category) => {
                    const amount = Math.abs(Number(category.amount));
                    const width = Math.max(2, (amount / maxExpense) * 100);
                    return (
                      <div className="spend-row" key={category.category_id ?? category.category_name}>
                        <div className="spend-head">
                          <span>{category.category_name}</span>
                          <Money value={category.amount} />
                        </div>
                        <div className="spend-bar">
                          <div className="spend-bar-fill" style={{ width: `${width}%` }} />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </section>

            <section className="panel">
              <div className="panel-header">
                <h2>Budgets</h2>
                <small className="muted">{monthLabel}</small>
              </div>
              {budgets.length === 0 ? (
                <div className="empty-state compact">
                  <p>No budgets set for this month.</p>
                </div>
              ) : (
                <div className="budget-list">
                  {budgets.map((budget) => {
                    const percent = Math.max(0, Math.min(100, budget.percent_used));
                    return (
                      <article key={budget.id} className="budget-row">
                        <div className="budget-head">
                          <div>
                            <h3>{budget.category_name}</h3>
                            <small className="muted">
                              <Money value={budget.spent_amount} /> of{" "}
                              <Money value={budget.limit_amount} />
                            </small>
                          </div>
                          <span
                            className={`badge ${
                              budget.is_over_budget ? "badge-danger" : "badge-success"
                            }`}
                          >
                            {budget.is_over_budget ? "Over budget" : `${percent.toFixed(0)}% used`}
                          </span>
                        </div>
                        <div className="progress" role="progressbar" aria-valuenow={percent}>
                          <div
                            className={`progress-fill ${
                              budget.is_over_budget ? "progress-over" : ""
                            }`}
                            style={{ width: `${percent}%` }}
                          />
                        </div>
                      </article>
                    );
                  })}
                </div>
              )}
            </section>
          </div>

          <div className="panel-grid">
            <section className="panel">
              <div className="panel-header">
                <h2>Net worth trend</h2>
                <small className="muted">
                  {snapshots.length > 0 ? `Last ${snapshots.length} months` : "No data"}
                </small>
              </div>
              {snapshots.length === 0 ? (
                <div className="empty-state compact">
                  <p>No snapshots yet — build one on the Net Worth page.</p>
                </div>
              ) : (
                <>
                  <div className="dash-trend">
                    {snapshots.map((snapshot) => {
                      const value = Number(snapshot.net_worth);
                      const height = Math.max(2, (Math.abs(value) / maxSnapshot) * 100);
                      return (
                        <div className="dash-trend-bar" key={snapshot.id}>
                          <div className="dash-trend-bar-track">
                            <div
                              className={`dash-trend-fill ${
                                value < 0 ? "dash-trend-negative" : ""
                              } ${snapshot.is_estimated ? "dash-trend-estimated" : ""}`}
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
                </>
              )}
            </section>

            <section className="panel">
              <div className="panel-header">
                <h2>Recent transactions</h2>
                <div className="page-actions">
                  <small className="muted">{accounts.length} accounts</small>
                  <Link to="/transactions" className="panel-link">
                    View all
                  </Link>
                </div>
              </div>
              {recent.length === 0 ? (
                <div className="empty-state compact">
                  <p>No transactions yet. Import a statement to get started.</p>
                </div>
              ) : (
                <div className="table-wrap">
                  <table className="table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Description</th>
                        <th>Category</th>
                        <th className="align-right">Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {recent.map((transaction) => (
                        <tr key={transaction.id}>
                          <td className="nowrap">{formatDate(transaction.transaction_date)}</td>
                          <td className="description">{transaction.description_clean}</td>
                          <td>{transaction.category_name ?? "Uncategorised"}</td>
                          <td className="align-right nowrap">
                            <span
                              className={
                                transaction.direction === "credit" ? "amount-credit" : "amount-debit"
                              }
                            >
                              {transaction.direction === "credit" ? "+" : "−"}
                              <Money value={transaction.amount} />
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>

          <section className="panel">
            <div className="panel-header">
              <h2>Exports</h2>
              <small className="muted">Download CSV snapshots of your data</small>
            </div>
            <div className="export-actions">
              {exports.map((item) => (
                <button
                  key={item.filename}
                  type="button"
                  className="button button-ghost"
                  disabled={downloading !== null}
                  onClick={() => void download(item.path, item.filename)}
                >
                  {downloading === item.filename ? "Preparing…" : item.label}
                </button>
              ))}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
