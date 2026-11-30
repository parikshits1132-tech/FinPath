import { useEffect, useState, type FormEvent } from "react";

import { api } from "../api";
import { Money, formatDate } from "../components/Money";
import type { Account, Category, Transaction, TransactionList } from "../types";

const PAGE_SIZE = 25;

interface Filters {
  month: string;
  accountId: string;
  categoryId: string;
  direction: string;
  transfer: string;
  search: string;
}

function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

function monthRange(month: string): { start: string; end: string } {
  const [year, monthNumber] = month.split("-").map(Number);
  const lastDay = new Date(year, monthNumber, 0).getDate();
  return {
    start: `${month}-01`,
    end: `${month}-${String(lastDay).padStart(2, "0")}`,
  };
}

const emptyFilters: Filters = {
  month: currentMonth(),
  accountId: "",
  categoryId: "",
  direction: "",
  transfer: "",
  search: "",
};

export default function TransactionsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [filters, setFilters] = useState<Filters>(emptyFilters);
  const [applied, setApplied] = useState<Filters>(emptyFilters);
  const [data, setData] = useState<TransactionList | null>(null);
  const [page, setPage] = useState(0);
  const [version, setVersion] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function loadLookups() {
      try {
        const [accountList, categoryList] = await Promise.all([
          api.get<Account[]>("/accounts?include_inactive=false"),
          api.get<Category[]>("/categories"),
        ]);
        setAccounts(accountList);
        setCategories(categoryList);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Could not load filters");
      }
    }
    void loadLookups();
  }, []);

  useEffect(() => {
    let active = true;
    async function loadTransactions() {
      setLoading(true);
      const range = monthRange(applied.month);
      const params = new URLSearchParams({
        date_from: range.start,
        date_to: range.end,
        limit: String(PAGE_SIZE),
        offset: String(page * PAGE_SIZE),
      });
      if (applied.accountId) params.set("account_id", applied.accountId);
      if (applied.categoryId) params.set("category_id", applied.categoryId);
      if (applied.direction) params.set("direction", applied.direction);
      if (applied.transfer) params.set("is_transfer", applied.transfer);
      if (applied.search.trim()) params.set("search", applied.search.trim());
      try {
        const result = await api.get<TransactionList>(`/transactions?${params.toString()}`);
        if (active) {
          setData(result);
          setError(null);
        }
      } catch (caught) {
        if (active) setError(caught instanceof Error ? caught.message : "Could not load transactions");
      } finally {
        if (active) setLoading(false);
      }
    }
    void loadTransactions();
    return () => {
      active = false;
    };
  }, [applied, page, version]);

  function applyFilters(event: FormEvent) {
    event.preventDefault();
    setPage(0);
    setApplied({ ...filters });
  }

  function resetFilters() {
    setFilters({ ...emptyFilters, month: filters.month });
    setPage(0);
    setApplied({ ...emptyFilters, month: filters.month });
  }

  async function updateCategory(transaction: Transaction, categoryId: string) {
    try {
      await api.patch<Transaction>(`/transactions/${transaction.id}`, {
        category_id: categoryId || null,
      });
      setVersion((value) => value + 1);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not categorise transaction");
    }
  }

  async function toggleTransfer(transaction: Transaction) {
    try {
      await api.patch<Transaction>(`/transactions/${transaction.id}`, {
        is_transfer: !transaction.is_transfer,
      });
      setVersion((value) => value + 1);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update transfer flag");
    }
  }

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const groupedCategories = {
    expense: categories.filter((category) => category.kind === "expense"),
    income: categories.filter((category) => category.kind === "income"),
    transfer: categories.filter((category) => category.kind === "transfer"),
  };

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Transactions</p>
          <h1>Every rupee, accounted for</h1>
          <p className="page-subtitle">
            Categorise manually or let keyword rules fill the gaps. Transfers are excluded from
            income and spending totals.
          </p>
        </div>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      <section className="stat-grid stat-grid-4">
        <article className="stat-card">
          <span>Income</span>
          <Money value={data?.credits ?? "0"} />
          <small>Transfers excluded</small>
        </article>
        <article className="stat-card">
          <span>Spending</span>
          <Money value={data?.debits ?? "0"} />
          <small>Transfers excluded</small>
        </article>
        <article className="stat-card">
          <span>Net</span>
          <Money value={data?.net ?? "0"} />
          <small>For the selected filters</small>
        </article>
        <article className="stat-card">
          <span>Transfers</span>
          <Money value={data?.transfers ?? "0"} />
          <small>Reported, never counted</small>
        </article>
      </section>

      <form className="panel filters" onSubmit={applyFilters}>
        <label className="field">
          <span>Month</span>
          <input
            type="month"
            value={filters.month}
            onChange={(event) => setFilters({ ...filters, month: event.target.value })}
            required
          />
        </label>
        <label className="field">
          <span>Account</span>
          <select
            value={filters.accountId}
            onChange={(event) => setFilters({ ...filters, accountId: event.target.value })}
          >
            <option value="">All accounts</option>
            {accounts.map((account) => (
              <option key={account.id} value={account.id}>
                {account.name}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Category</span>
          <select
            value={filters.categoryId}
            onChange={(event) => setFilters({ ...filters, categoryId: event.target.value })}
          >
            <option value="">All categories</option>
            {categories.map((category) => (
              <option key={category.id} value={category.id}>
                {category.name}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Direction</span>
          <select
            value={filters.direction}
            onChange={(event) => setFilters({ ...filters, direction: event.target.value })}
          >
            <option value="">Both</option>
            <option value="credit">Credit</option>
            <option value="debit">Debit</option>
          </select>
        </label>
        <label className="field">
          <span>Transfers</span>
          <select
            value={filters.transfer}
            onChange={(event) => setFilters({ ...filters, transfer: event.target.value })}
          >
            <option value="">Include</option>
            <option value="false">Exclude transfers</option>
            <option value="true">Only transfers</option>
          </select>
        </label>
        <label className="field field-grow">
          <span>Search</span>
          <input
            value={filters.search}
            onChange={(event) => setFilters({ ...filters, search: event.target.value })}
            placeholder="Description or reference"
            maxLength={200}
          />
        </label>
        <div className="filters-actions">
          <button type="submit" className="button button-primary">
            Apply
          </button>
          <button type="button" className="button button-ghost" onClick={resetFilters}>
            Reset
          </button>
        </div>
      </form>

      <section className="panel">
        {loading ? (
          <div className="centered">
            <div className="spinner" />
          </div>
        ) : items.length === 0 ? (
          <div className="empty-state compact">
            <h2>No transactions found</h2>
            <p>Try another month, or import a bank statement.</p>
          </div>
        ) : (
          <>
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Description</th>
                    <th>Account</th>
                    <th>Category</th>
                    <th>Transfer</th>
                    <th className="align-right">Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((transaction) => (
                    <tr key={transaction.id}>
                      <td className="nowrap">{formatDate(transaction.transaction_date)}</td>
                      <td>
                        <div className="description">{transaction.description_clean}</div>
                        <small className="muted">
                          {transaction.description_raw !== transaction.description_clean
                            ? transaction.description_raw
                            : transaction.reference_number ?? "—"}
                        </small>
                      </td>
                      <td className="nowrap">{transaction.account_name}</td>
                      <td>
                        <select
                          className="select-inline"
                          value={transaction.category_id ?? ""}
                          onChange={(event) =>
                            void updateCategory(transaction, event.target.value)
                          }
                        >
                          <option value="">Uncategorised</option>
                          {(["expense", "income", "transfer"] as const).map((kind) =>
                            groupedCategories[kind].length > 0 ? (
                              <optgroup
                                key={kind}
                                label={
                                  kind === "expense"
                                    ? "Expenses"
                                    : kind === "income"
                                      ? "Income"
                                      : "Transfers"
                                }
                              >
                                {groupedCategories[kind].map((category) => (
                                  <option key={category.id} value={category.id}>
                                    {category.name}
                                  </option>
                                ))}
                              </optgroup>
                            ) : null,
                          )}
                        </select>
                        <span className={`source source-${transaction.categorisation_source}`}>
                          {transaction.categorisation_source}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className={`toggle ${transaction.is_transfer ? "toggle-on" : ""}`}
                          onClick={() => void toggleTransfer(transaction)}
                          title="Toggle self-transfer flag"
                        >
                          {transaction.is_transfer ? "Transfer" : "Spend"}
                        </button>
                      </td>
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
            <div className="pagination">
              <small>
                {total === 0
                  ? "No results"
                  : `${page * PAGE_SIZE + 1}–${page * PAGE_SIZE + items.length} of ${total}`}
              </small>
              <div>
                <button
                  type="button"
                  className="button button-ghost"
                  disabled={page === 0}
                  onClick={() => setPage((value) => Math.max(0, value - 1))}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="button button-ghost"
                  disabled={(page + 1) * PAGE_SIZE >= total}
                  onClick={() => setPage((value) => value + 1)}
                >
                  Next
                </button>
              </div>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
