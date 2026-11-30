import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api } from "../api";
import { Money } from "../components/Money";
import type { Budget, Category } from "../types";

function currentMonth(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

const emptyForm = { category_id: "", limit_amount: "0.0000" };

export default function BudgetsPage() {
  const [month, setMonth] = useState(currentMonth());
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState(emptyForm);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setBudgets(await api.get<Budget[]>(`/budgets?month=${month}-01`));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load budgets");
    } finally {
      setLoading(false);
    }
  }, [month]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    async function loadCategories() {
      try {
        const all = await api.get<Category[]>("/categories");
        setCategories(all.filter((category) => category.kind === "expense"));
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Could not load categories");
      }
    }
    void loadCategories();
  }, []);

  function openCreate() {
    setEditingId(null);
    setForm(emptyForm);
    setFormOpen(true);
  }

  function openEdit(budget: Budget) {
    setEditingId(budget.id);
    setForm({ category_id: budget.category_id, limit_amount: budget.limit_amount });
    setFormOpen(true);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (editingId) {
        await api.patch<Budget>(`/budgets/${editingId}`, {
          limit_amount: form.limit_amount,
        });
      } else {
        await api.post<Budget>("/budgets", {
          category_id: form.category_id,
          period_month: `${month}-01`,
          limit_amount: form.limit_amount,
        });
      }
      setFormOpen(false);
      setForm(emptyForm);
      setEditingId(null);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save budget");
    } finally {
      setBusy(false);
    }
  }

  async function remove(budget: Budget) {
    if (!window.confirm(`Delete the ${budget.category_name} budget?`)) return;
    try {
      await api.delete(`/budgets/${budget.id}`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete budget");
    }
  }

  const budgeted = budgets.reduce((sum, budget) => sum + Number(budget.limit_amount), 0);
  const spent = budgets.reduce((sum, budget) => sum + Number(budget.spent_amount), 0);
  const overCount = budgets.filter((budget) => budget.is_over_budget).length;
  const unbudgeted = categories.filter(
    (category) => !budgets.some((budget) => budget.category_id === category.id),
  );

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Budgets</p>
          <h1>Spend with a ceiling</h1>
          <p className="page-subtitle">
            Monthly limits per expense category, with spend derived from your transactions.
          </p>
        </div>
        <button type="button" className="button button-primary" onClick={openCreate}>
          Add budget
        </button>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      <section className="stat-grid stat-grid-4">
        <article className="stat-card">
          <span>Budgeted</span>
          <Money value={budgeted} />
          <small>{budgets.length} categories</small>
        </article>
        <article className="stat-card">
          <span>Spent</span>
          <Money value={spent} />
          <small>Transfers excluded</small>
        </article>
        <article className="stat-card">
          <span>Remaining</span>
          <Money value={budgeted - spent} />
          <small>Against all limits</small>
        </article>
        <article className="stat-card">
          <span>Over budget</span>
          <strong>{overCount}</strong>
          <small>{overCount === 0 ? "All under control" : "Categories overspent"}</small>
        </article>
      </section>

      <label className="field field-inline">
        <span>Month</span>
        <input
          type="month"
          value={month}
          onChange={(event) => {
            setLoading(true);
            setMonth(event.target.value);
          }}
          required
        />
      </label>

      {formOpen && (
        <form className="panel stack" onSubmit={handleSubmit}>
          <div className="panel-header">
            <h2>{editingId ? "Edit budget" : "New budget"}</h2>
            <button
              type="button"
              className="button button-ghost"
              onClick={() => setFormOpen(false)}
            >
              Cancel
            </button>
          </div>
          <div className="form-grid">
            <label className="field">
              <span>Category</span>
              <select
                value={form.category_id}
                onChange={(event) => setForm({ ...form, category_id: event.target.value })}
                disabled={Boolean(editingId)}
                required
              >
                <option value="" disabled>
                  Select an expense category
                </option>
                {(editingId ? categories : unbudgeted).map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Monthly limit (₹)</span>
              <input
                type="number"
                step="0.0001"
                min="0"
                value={form.limit_amount}
                onChange={(event) => setForm({ ...form, limit_amount: event.target.value })}
                required
              />
            </label>
          </div>
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? "Saving…" : editingId ? "Save changes" : "Create budget"}
          </button>
        </form>
      )}

      {loading ? (
        <div className="centered">
          <div className="spinner" />
        </div>
      ) : budgets.length === 0 ? (
        <div className="empty-state">
          <h2>No budgets for this month</h2>
          <p>Set a limit on an expense category to start tracking your spending.</p>
          <button type="button" className="button button-primary" onClick={openCreate}>
            Add budget
          </button>
        </div>
      ) : (
        <section className="panel stack">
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
                  <div className="budget-actions">
                    <span
                      className={`badge ${
                        budget.is_over_budget ? "badge-danger" : "badge-success"
                      }`}
                    >
                      {budget.is_over_budget ? "Over budget" : `${percent.toFixed(0)}% used`}
                    </span>
                    <button
                      type="button"
                      className="button button-ghost"
                      onClick={() => openEdit(budget)}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="button button-danger"
                      onClick={() => void remove(budget)}
                    >
                      Delete
                    </button>
                  </div>
                </div>
                <div className="progress" role="progressbar" aria-valuenow={percent}>
                  <div
                    className={`progress-fill ${
                      budget.is_over_budget ? "progress-over" : ""
                    }`}
                    style={{ width: `${percent}%` }}
                  />
                </div>
                <div className="budget-meta">
                  <span>
                    Remaining: <Money value={budget.remaining_amount} />
                  </span>
                  <span>
                    Variance: <Money value={budget.variance_amount} />
                  </span>
                </div>
              </article>
            );
          })}
        </section>
      )}
    </div>
  );
}
