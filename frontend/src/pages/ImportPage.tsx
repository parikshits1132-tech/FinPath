import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api } from "../api";
import { formatDate } from "../components/Money";
import type { Account, ImportBatch, ImportRowError } from "../types";

const statusLabels: Record<ImportBatch["status"], string> = {
  pending: "Pending",
  processing: "Processing",
  completed: "Completed",
  partial_failed: "Partial",
  failed: "Failed",
};

function statusClass(status: ImportBatch["status"]): string {
  if (status === "completed") return "badge-success";
  if (status === "partial_failed") return "badge-warning";
  if (status === "failed") return "badge-danger";
  return "badge-neutral";
}

interface ResolveFormProps {
  batchId: string;
  error: ImportRowError;
  onResolved: () => void;
}

function ResolveForm({ batchId, error, onResolved }: ResolveFormProps) {
  const [transactionDate, setTransactionDate] = useState("");
  const [direction, setDirection] = useState<"debit" | "credit">("debit");
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  async function submitCorrection(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setProblem(null);
    try {
      await api.post(`/imports/${batchId}/errors/${error.id}/resolve`, {
        resolution: "corrected",
        corrected_payload: {
          transaction_date: transactionDate,
          direction,
          amount,
          description_raw: description,
          reference_number: reference || null,
        },
      });
      onResolved();
    } catch (caught) {
      setProblem(caught instanceof Error ? caught.message : "Could not resolve row");
    } finally {
      setBusy(false);
    }
  }

  async function ignore() {
    if (!window.confirm("Ignore this row? It will not be imported.")) return;
    setBusy(true);
    setProblem(null);
    try {
      await api.post(`/imports/${batchId}/errors/${error.id}/resolve`, {
        resolution: "ignored",
      });
      onResolved();
    } catch (caught) {
      setProblem(caught instanceof Error ? caught.message : "Could not ignore row");
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="error-card">
      <header>
        <div>
          <strong>Row {error.row_number}</strong>
          <span className="badge badge-danger">{error.error_code}</span>
        </div>
        <small>{error.error_message}</small>
      </header>
      <pre className="raw-row">{JSON.stringify(error.raw_row, null, 2)}</pre>
      <form className="resolve-form" onSubmit={submitCorrection}>
        <label className="field">
          <span>Date</span>
          <input
            type="date"
            value={transactionDate}
            onChange={(event) => setTransactionDate(event.target.value)}
            required
          />
        </label>
        <label className="field">
          <span>Direction</span>
          <select
            value={direction}
            onChange={(event) => setDirection(event.target.value as "debit" | "credit")}
          >
            <option value="debit">Debit</option>
            <option value="credit">Credit</option>
          </select>
        </label>
        <label className="field">
          <span>Amount (₹)</span>
          <input
            type="number"
            step="0.0001"
            min="0.0001"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            required
          />
        </label>
        <label className="field field-grow">
          <span>Description</span>
          <input
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            required
          />
        </label>
        <label className="field">
          <span>Reference</span>
          <input value={reference} onChange={(event) => setReference(event.target.value)} />
        </label>
        <div className="resolve-actions">
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? "Saving…" : "Import corrected row"}
          </button>
          <button
            type="button"
            className="button button-ghost"
            onClick={() => void ignore()}
            disabled={busy}
          >
            Ignore row
          </button>
        </div>
      </form>
      {problem && <div className="alert alert-error">{problem}</div>}
    </article>
  );
}

export default function ImportPage() {
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [batches, setBatches] = useState<ImportBatch[]>([]);
  const [accountId, setAccountId] = useState("");
  const [parser, setParser] = useState("bank_csv");
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<ImportBatch | null>(null);
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);
  const [errors, setErrors] = useState<ImportRowError[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadBatches = useCallback(async () => {
    try {
      setBatches(await api.get<ImportBatch[]>("/imports?limit=50"));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load imports");
    }
  }, []);

  const loadErrors = useCallback(async (batchId: string) => {
    try {
      setErrors(await api.get<ImportRowError[]>(`/imports/${batchId}/errors`));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load row errors");
    }
  }, []);

  useEffect(() => {
    async function load() {
      try {
        const [accountList] = await Promise.all([
          api.get<Account[]>("/accounts?include_inactive=false"),
          loadBatches(),
        ]);
        setAccounts(accountList);
        if (accountList.length > 0) setAccountId((current) => current || accountList[0].id);
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Could not load accounts");
      }
    }
    void load();
  }, [loadBatches]);

  useEffect(() => {
    if (selectedBatchId) void loadErrors(selectedBatchId);
  }, [selectedBatchId, loadErrors]);

  async function upload(event: FormEvent) {
    event.preventDefault();
    if (!file || !accountId) {
      setError("Choose an account and a CSV file first.");
      return;
    }
    setBusy(true);
    setError(null);
    const form = new FormData();
    form.append("account_id", accountId);
    form.append("parser_name", parser);
    form.append("file", file);
    try {
      const batch = await api.upload<ImportBatch>("/imports", form);
      setResult(batch);
      setSelectedBatchId(batch.id);
      setFile(null);
      await loadBatches();
      await loadErrors(batch.id);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function refreshAfterResolution() {
    await loadBatches();
    if (selectedBatchId) await loadErrors(selectedBatchId);
  }

  const accountNames = new Map(accounts.map((account) => [account.id, account.name]));
  const selectedBatch = batches.find((batch) => batch.id === selectedBatchId) ?? result;
  const openErrors = errors.filter((item) => item.resolution_status === "open");

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Import</p>
          <h1>Bring in a bank statement</h1>
          <p className="page-subtitle">
            Raw CSV and a parsed Parquet copy are archived for every batch. Re-importing the same
            file is safe — duplicates are skipped.
          </p>
        </div>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      <form className="panel stack" onSubmit={upload}>
        <div className="form-grid">
          <label className="field">
            <span>Account</span>
            <select
              value={accountId}
              onChange={(event) => setAccountId(event.target.value)}
              required
            >
              <option value="" disabled>
                Select an account
              </option>
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name}
                </option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Parser</span>
            <select value={parser} onChange={(event) => setParser(event.target.value)}>
              <option value="bank_csv">Bank CSV (flexible headers)</option>
              <option value="indian_bank_csv">Indian bank CSV</option>
            </select>
          </label>
          <label className="field field-grow">
            <span>Statement file</span>
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
              required
            />
          </label>
        </div>
        <button type="submit" className="button button-primary" disabled={busy}>
          {busy ? "Importing…" : "Upload & import"}
        </button>
      </form>

      {result && (
        <section className="panel">
          <div className="panel-header">
            <h2>Latest import</h2>
            <span className={`badge ${statusClass(result.status)}`}>
              {statusLabels[result.status]}
            </span>
          </div>
          <div className="stat-grid stat-grid-4">
            <article className="stat-card">
              <span>Rows read</span>
              <strong>{result.total_rows}</strong>
            </article>
            <article className="stat-card">
              <span>Inserted</span>
              <strong>{result.inserted_rows}</strong>
            </article>
            <article className="stat-card">
              <span>Duplicates</span>
              <strong>{result.duplicate_rows}</strong>
            </article>
            <article className="stat-card">
              <span>Row errors</span>
              <strong>{result.error_rows}</strong>
            </article>
          </div>
          <small className="muted">
            Raw: {result.raw_object_key}
            {result.parsed_parquet_key ? ` · Parquet: ${result.parsed_parquet_key}` : ""}
          </small>
        </section>
      )}

      <section className="panel">
        <div className="panel-header">
          <h2>Import history</h2>
          <small className="muted">{batches.length} batches</small>
        </div>
        {batches.length === 0 ? (
          <div className="empty-state compact">
            <p>No statements imported yet.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>File</th>
                  <th>Account</th>
                  <th>Status</th>
                  <th>Inserted</th>
                  <th>Duplicates</th>
                  <th>Errors</th>
                  <th>Imported</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {batches.map((batch) => (
                  <tr
                    key={batch.id}
                    className={batch.id === selectedBatchId ? "row-selected" : ""}
                  >
                    <td>{batch.file_name}</td>
                    <td>{accountNames.get(batch.account_id) ?? "—"}</td>
                    <td>
                      <span className={`badge ${statusClass(batch.status)}`}>
                        {statusLabels[batch.status]}
                      </span>
                    </td>
                    <td>{batch.inserted_rows}</td>
                    <td>{batch.duplicate_rows}</td>
                    <td>{batch.error_rows}</td>
                    <td className="nowrap">{formatDate(batch.created_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="button button-ghost"
                        onClick={() => setSelectedBatchId(batch.id)}
                      >
                        Review
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {selectedBatch && (
        <section className="panel">
          <div className="panel-header">
            <h2>Row errors · {selectedBatch.file_name}</h2>
            <span className={`badge ${openErrors.length > 0 ? "badge-warning" : "badge-success"}`}>
              {openErrors.length} open
            </span>
          </div>
          {errors.length === 0 ? (
            <div className="empty-state compact">
              <p>No row errors for this batch.</p>
            </div>
          ) : (
            <div className="stack">
              {errors.map((item) =>
                item.resolution_status === "open" ? (
                  <ResolveForm
                    key={item.id}
                    batchId={selectedBatch.id}
                    error={item}
                    onResolved={() => void refreshAfterResolution()}
                  />
                ) : (
                  <article key={item.id} className="error-card error-card-resolved">
                    <header>
                      <strong>Row {item.row_number}</strong>
                      <span className="badge badge-neutral">{item.resolution_status}</span>
                    </header>
                    <small>{item.error_message}</small>
                  </article>
                ),
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
