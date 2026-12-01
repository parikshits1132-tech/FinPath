import { useCallback, useEffect, useState } from "react";

import { api } from "../api";
import { Money, formatDate } from "../components/Money";
import type { Goal, GoalType } from "../types";

const GOAL_TYPES: { value: GoalType; label: string }[] = [
  { value: "emergency_fund", label: "Emergency fund" },
  { value: "savings", label: "General savings" },
  { value: "retirement", label: "Retirement" },
  { value: "education", label: "Education" },
  { value: "home_purchase", label: "Home purchase" },
  { value: "debt_repayment", label: "Debt repayment" },
  { value: "other", label: "Other" },
];

interface GoalForm {
  name: string;
  goal_type: GoalType;
  target_amount: string;
  current_amount: string;
  monthly_contribution: string;
  target_date: string;
  notes: string;
}

const EMPTY_FORM: GoalForm = {
  name: "",
  goal_type: "savings",
  target_amount: "",
  current_amount: "0",
  monthly_contribution: "0",
  target_date: "",
  notes: "",
};

function toPayload(form: GoalForm): Record<string, unknown> {
  return {
    name: form.name.trim(),
    goal_type: form.goal_type,
    target_amount: form.target_amount || "0",
    current_amount: form.current_amount || "0",
    monthly_contribution: form.monthly_contribution || "0",
    target_date: form.target_date || null,
    notes: form.notes.trim() || null,
  };
}

export default function GoalsPage() {
  const [goals, setGoals] = useState<Goal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<GoalForm>(EMPTY_FORM);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.get<Goal[]>("/goals");
      setGoals(data);
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load goals");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function resetForm() {
    setForm(EMPTY_FORM);
    setEditingId(null);
  }

  function startEdit(goal: Goal) {
    setEditingId(goal.id);
    setForm({
      name: goal.name,
      goal_type: goal.goal_type,
      target_amount: goal.target_amount,
      current_amount: goal.current_amount,
      monthly_contribution: goal.monthly_contribution,
      target_date: goal.target_date ?? "",
      notes: goal.notes ?? "",
    });
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const payload = toPayload(form);
      if (editingId) {
        await api.patch<Goal>(`/goals/${editingId}`, payload);
      } else {
        await api.post<Goal>("/goals", payload);
      }
      resetForm();
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save goal");
    } finally {
      setSaving(false);
    }
  }

  async function remove(goal: Goal) {
    if (!window.confirm(`Delete the goal "${goal.name}"?`)) return;
    setError(null);
    try {
      await api.delete(`/goals/${goal.id}`);
      if (editingId === goal.id) resetForm();
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete goal");
    }
  }

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Plan &amp; grow</p>
          <h1>Financial goals</h1>
          <p className="page-subtitle">
            Track savings targets and see a deterministic completion estimate from your current
            monthly contribution. Estimates assume no investment return.
          </p>
        </div>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="panel-grid">
        <section className="panel">
          <div className="panel-header">
            <h2>{editingId ? "Edit goal" : "New goal"}</h2>
            {editingId && (
              <button type="button" className="button button-ghost" onClick={resetForm}>
                Cancel
              </button>
            )}
          </div>
          <form className="stack" onSubmit={save}>
            <div className="form-grid">
              <label className="field field-grow">
                <span>Goal name</span>
                <input
                  value={form.name}
                  onChange={(event) => setForm({ ...form, name: event.target.value })}
                  maxLength={120}
                  required
                />
              </label>
              <label className="field">
                <span>Type</span>
                <select
                  value={form.goal_type}
                  onChange={(event) =>
                    setForm({ ...form, goal_type: event.target.value as GoalType })
                  }
                >
                  {GOAL_TYPES.map((type) => (
                    <option key={type.value} value={type.value}>
                      {type.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Target amount (₹)</span>
                <input
                  type="number"
                  min="0.0001"
                  step="0.0001"
                  value={form.target_amount}
                  onChange={(event) => setForm({ ...form, target_amount: event.target.value })}
                  required
                />
              </label>
              <label className="field">
                <span>Saved so far (₹)</span>
                <input
                  type="number"
                  min="0"
                  step="0.0001"
                  value={form.current_amount}
                  onChange={(event) => setForm({ ...form, current_amount: event.target.value })}
                />
              </label>
              <label className="field">
                <span>Monthly contribution (₹)</span>
                <input
                  type="number"
                  min="0"
                  step="0.0001"
                  value={form.monthly_contribution}
                  onChange={(event) =>
                    setForm({ ...form, monthly_contribution: event.target.value })
                  }
                />
              </label>
              <label className="field">
                <span>Target date (optional)</span>
                <input
                  type="date"
                  value={form.target_date}
                  onChange={(event) => setForm({ ...form, target_date: event.target.value })}
                />
              </label>
              <label className="field field-grow">
                <span>Notes (optional)</span>
                <input
                  value={form.notes}
                  onChange={(event) => setForm({ ...form, notes: event.target.value })}
                  maxLength={1000}
                />
              </label>
            </div>
            <div className="page-actions">
              <button type="submit" className="button button-primary" disabled={saving}>
                {saving ? "Saving…" : editingId ? "Save changes" : "Create goal"}
              </button>
            </div>
          </form>
        </section>

        <section className="panel">
          <div className="panel-header">
            <h2>Your goals</h2>
            <small className="muted">{goals.length} tracked</small>
          </div>
          {loading ? (
            <div className="centered">
              <div className="spinner" />
            </div>
          ) : goals.length === 0 ? (
            <div className="empty-state compact">
              <p>No goals yet. Create one to start tracking progress.</p>
            </div>
          ) : (
            <div className="goal-list">
              {goals.map((goal) => {
                const percent = Math.max(0, Math.min(100, goal.progress_percent));
                const typeLabel =
                  GOAL_TYPES.find((type) => type.value === goal.goal_type)?.label ?? goal.goal_type;
                return (
                  <article key={goal.id} className="goal-card">
                    <div className="goal-head">
                      <div>
                        <h3>{goal.name}</h3>
                        <small className="muted">
                          {typeLabel} · <Money value={goal.current_amount} /> of{" "}
                          <Money value={goal.target_amount} />
                        </small>
                      </div>
                      <span className={`badge ${goal.is_complete ? "badge-success" : "badge-neutral"}`}>
                        {goal.is_complete ? "Complete" : `${percent.toFixed(0)}%`}
                      </span>
                    </div>
                    <div className="progress" role="progressbar" aria-valuenow={percent}>
                      <div className="progress-fill" style={{ width: `${percent}%` }} />
                    </div>
                    <div className="goal-meta">
                      <span>
                        Remaining <Money value={goal.remaining_amount} />
                      </span>
                      <span>
                        {goal.is_complete
                          ? "Target reached"
                          : goal.projected_completion_date
                            ? `Est. ${formatDate(goal.projected_completion_date)}`
                            : "Add a monthly contribution to project"}
                      </span>
                    </div>
                    <div className="goal-actions">
                      <button
                        type="button"
                        className="button button-ghost"
                        onClick={() => startEdit(goal)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="button button-danger"
                        onClick={() => void remove(goal)}
                      >
                        Delete
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
