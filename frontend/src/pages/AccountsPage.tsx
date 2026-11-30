import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ApiError, api } from "../api";
import { Money } from "../components/Money";
import type { Account, AccountType } from "../types";

const accountTypes: { value: AccountType; label: string }[] = [
  { value: "savings", label: "Savings" },
  { value: "checking", label: "Checking" },
  { value: "credit_card", label: "Credit card" },
  { value: "cash", label: "Cash" },
  { value: "wallet", label: "Wallet" },
];

const typeLabels: Record<AccountType, string> = {
  savings: "Savings",
  checking: "Checking",
  credit_card: "Credit card",
  cash: "Cash",
  wallet: "Wallet",
};

interface AccountForm {
  name: string;
  account_type: AccountType;
  institution_name: string;
  masked_account_number: string;
  opening_balance: string;
  opening_balance_date: string;
}

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

const emptyForm: AccountForm = {
  name: "",
  account_type: "savings",
  institution_name: "",
  masked_account_number: "",
  opening_balance: "0.0000",
  opening_balance_date: today(),
};

export default function AccountsPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<AccountForm>(emptyForm);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setAccounts(await api.get<Account[]>("/accounts"));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load accounts");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function openCreate() {
    setEditingId(null);
    setForm(emptyForm);
    setFormOpen(true);
  }

  function openEdit(account: Account) {
    setEditingId(account.id);
    setForm({
      name: account.name,
      account_type: account.account_type,
      institution_name: account.institution_name ?? "",
      masked_account_number: account.masked_account_number ?? "",
      opening_balance: account.opening_balance,
      opening_balance_date: account.opening_balance_date,
    });
    setFormOpen(true);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const payload = {
      name: form.name.trim(),
      account_type: form.account_type,
      institution_name: form.institution_name.trim() || null,
      masked_account_number: form.masked_account_number.trim() || null,
      opening_balance: form.opening_balance,
      opening_balance_date: form.opening_balance_date,
    };
    try {
      if (editingId) {
        await api.patch<Account>(`/accounts/${editingId}`, payload);
      } else {
        await api.post<Account>("/accounts", payload);
      }
      setFormOpen(false);
      setForm(emptyForm);
      setEditingId(null);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save account");
    } finally {
      setBusy(false);
    }
  }

  async function toggleActive(account: Account) {
    try {
      await api.patch<Account>(`/accounts/${account.id}`, { is_active: !account.is_active });
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update account");
    }
  }

  async function remove(account: Account) {
    if (!window.confirm(`Delete “${account.name}”?`)) return;
    try {
      await api.delete(`/accounts/${account.id}`);
      await load();
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 409) {
        const confirmed = window.confirm(
          `${caught.message}. Delete the account and every transaction in it?`,
        );
        if (!confirmed) return;
        try {
          await api.delete(`/accounts/${account.id}?confirm_delete_transactions=true`);
          await load();
        } catch (nested) {
          setError(nested instanceof Error ? nested.message : "Could not delete account");
        }
        return;
      }
      setError(caught instanceof Error ? caught.message : "Could not delete account");
    }
  }

  const active = accounts.filter((account) => account.is_active);
  const cashTotal = active
    .filter((account) => account.account_type !== "credit_card")
    .reduce((sum, account) => sum + Number(account.derived_balance), 0);
  const cardTotal = active
    .filter((account) => account.account_type === "credit_card")
    .reduce((sum, account) => sum + Number(account.derived_balance), 0);

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Accounts</p>
          <h1>Your money map</h1>
          <p className="page-subtitle">
            Balances are derived from opening balances plus every imported transaction.
          </p>
        </div>
        <button type="button" className="button button-primary" onClick={openCreate}>
          Add account
        </button>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      <section className="stat-grid">
        <article className="stat-card">
          <span>Cash & bank</span>
          <Money value={cashTotal} />
          <small>{active.filter((a) => a.account_type !== "credit_card").length} active accounts</small>
        </article>
        <article className="stat-card">
          <span>Credit card balance</span>
          <Money value={cardTotal} />
          <small>{active.filter((a) => a.account_type === "credit_card").length} cards</small>
        </article>
        <article className="stat-card">
          <span>Transactions tracked</span>
          <strong>{accounts.reduce((sum, account) => sum + account.transaction_count, 0)}</strong>
          <small>Across all accounts</small>
        </article>
      </section>

      {formOpen && (
        <form className="panel stack" onSubmit={handleSubmit}>
          <div className="panel-header">
            <h2>{editingId ? "Edit account" : "New account"}</h2>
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
              <span>Name</span>
              <input
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
                required
                maxLength={120}
              />
            </label>
            <label className="field">
              <span>Type</span>
              <select
                value={form.account_type}
                onChange={(event) =>
                  setForm({ ...form, account_type: event.target.value as AccountType })
                }
              >
                {accountTypes.map((type) => (
                  <option key={type.value} value={type.value}>
                    {type.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Institution</span>
              <input
                value={form.institution_name}
                onChange={(event) =>
                  setForm({ ...form, institution_name: event.target.value })
                }
                maxLength={160}
                placeholder="HDFC Bank"
              />
            </label>
            <label className="field">
              <span>Masked number</span>
              <input
                value={form.masked_account_number}
                onChange={(event) =>
                  setForm({ ...form, masked_account_number: event.target.value })
                }
                maxLength={32}
                placeholder="XXXX1234"
              />
            </label>
            <label className="field">
              <span>Opening balance (₹)</span>
              <input
                type="number"
                step="0.0001"
                value={form.opening_balance}
                onChange={(event) =>
                  setForm({ ...form, opening_balance: event.target.value })
                }
                required
              />
            </label>
            <label className="field">
              <span>Opening balance date</span>
              <input
                type="date"
                value={form.opening_balance_date}
                onChange={(event) =>
                  setForm({ ...form, opening_balance_date: event.target.value })
                }
                required
              />
            </label>
          </div>
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? "Saving…" : editingId ? "Save changes" : "Create account"}
          </button>
        </form>
      )}

      {loading ? (
        <div className="centered">
          <div className="spinner" />
        </div>
      ) : accounts.length === 0 ? (
        <div className="empty-state">
          <h2>No accounts yet</h2>
          <p>Add your first bank account or credit card to start importing statements.</p>
          <button type="button" className="button button-primary" onClick={openCreate}>
            Add account
          </button>
        </div>
      ) : (
        <section className="account-grid">
          {accounts.map((account) => (
            <article
              key={account.id}
              className={`account-card ${account.is_active ? "" : "account-card-inactive"}`}
            >
              <div className="account-top">
                <div>
                  <h3>{account.name}</h3>
                  <small>
                    {account.institution_name ?? "No institution"}
                    {account.masked_account_number
                      ? ` · ${account.masked_account_number}`
                      : ""}
                  </small>
                </div>
                <span className={`badge badge-${account.account_type}`}>
                  {typeLabels[account.account_type]}
                </span>
              </div>
              <div className="account-balance">
                <span>Derived balance</span>
                <Money value={account.derived_balance} />
              </div>
              <div className="account-meta">
                <span>{account.transaction_count} transactions</span>
                <span>{account.is_active ? "Active" : "Archived"}</span>
              </div>
              <div className="account-actions">
                <button type="button" className="button button-ghost" onClick={() => openEdit(account)}>
                  Edit
                </button>
                <button
                  type="button"
                  className="button button-ghost"
                  onClick={() => void toggleActive(account)}
                >
                  {account.is_active ? "Archive" : "Restore"}
                </button>
                <button
                  type="button"
                  className="button button-danger"
                  onClick={() => void remove(account)}
                >
                  Delete
                </button>
              </div>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}
