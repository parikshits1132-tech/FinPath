import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { CheckCircle2, FileSpreadsheet, UploadCloud } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { api } from "../api";
import { ConfirmationDialog } from "../components/shared/confirmation-dialog";
import { PageHeader } from "../components/shared/page-header";
import { DataTable } from "../components/tables/data-table";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { FormField } from "../components/ui/form-field";
import { Input, Select } from "../components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/states";
import { formatDate } from "../lib/format";
import type { Account, ImportBatch, ImportRowError } from "../types";

const statusVariants: Record<
  ImportBatch["status"],
  "success" | "warning" | "danger" | "neutral"
> = {
  pending: "neutral",
  processing: "neutral",
  completed: "success",
  partial_failed: "warning",
  failed: "danger",
};

const statusLabels: Record<ImportBatch["status"], string> = {
  pending: "Pending",
  processing: "Processing",
  completed: "Completed",
  partial_failed: "Partial",
  failed: "Failed",
};

interface Preview {
  headers: string[];
  rows: string[][];
  delimiter: string;
}

function splitCsvLine(line: string, delimiter: string): string[] {
  const cells: string[] = [];
  let current = "";
  let quoted = false;
  for (let index = 0; index < line.length; index += 1) {
    const character = line[index];
    if (character === '"') {
      if (quoted && line[index + 1] === '"') {
        current += '"';
        index += 1;
      } else {
        quoted = !quoted;
      }
    } else if (character === delimiter && !quoted) {
      cells.push(current);
      current = "";
    } else {
      current += character;
    }
  }
  cells.push(current);
  return cells;
}

function parsePreview(text: string): Preview {
  const lines = text.split(/\r?\n/).filter((line) => line.trim().length > 0).slice(0, 6);
  const sample = lines[0] ?? "";
  const delimiter = sample.includes("\t")
    ? "\t"
    : sample.split(";").length > sample.split(",").length
      ? ";"
      : ",";
  const rows = lines.map((line) => splitCsvLine(line, delimiter));
  return { headers: rows[0] ?? [], rows: rows.slice(1), delimiter };
}

function ResolveForm({
  batchId,
  error,
  onResolved,
}: {
  batchId: string;
  error: ImportRowError;
  onResolved: () => void;
}) {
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
      toast.success("Row corrected", { description: "The corrected row was imported." });
      onResolved();
    } catch (caught) {
      setProblem(caught instanceof Error ? caught.message : "Could not resolve row");
    } finally {
      setBusy(false);
    }
  }

  async function ignore() {
    setBusy(true);
    setProblem(null);
    try {
      await api.post(`/imports/${batchId}/errors/${error.id}/resolve`, {
        resolution: "ignored",
      });
      toast.success("Row ignored");
      onResolved();
    } catch (caught) {
      setProblem(caught instanceof Error ? caught.message : "Could not ignore row");
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="ui-error-card">
      <header>
        <div>
          <strong>Row {error.row_number}</strong>
          <Badge variant="danger">{error.error_code}</Badge>
        </div>
        <small>{error.error_message}</small>
      </header>
      <pre className="ui-raw-row">{JSON.stringify(error.raw_row, null, 2)}</pre>
      <form className="form-grid" onSubmit={submitCorrection}>
        <FormField label="Date" htmlFor={`fix-date-${error.id}`} required>
          <Input
            id={`fix-date-${error.id}`}
            type="date"
            value={transactionDate}
            onChange={(event) => setTransactionDate(event.target.value)}
            required
          />
        </FormField>
        <FormField label="Direction" htmlFor={`fix-direction-${error.id}`} required>
          <Select
            id={`fix-direction-${error.id}`}
            value={direction}
            onChange={(event) => setDirection(event.target.value as "debit" | "credit")}
          >
            <option value="debit">Debit</option>
            <option value="credit">Credit</option>
          </Select>
        </FormField>
        <FormField label="Amount (INR)" htmlFor={`fix-amount-${error.id}`} required>
          <Input
            id={`fix-amount-${error.id}`}
            type="number"
            step="0.0001"
            min="0.0001"
            value={amount}
            onChange={(event) => setAmount(event.target.value)}
            required
          />
        </FormField>
        <FormField
          label="Description"
          htmlFor={`fix-description-${error.id}`}
          required
          className="ui-span-2"
        >
          <Input
            id={`fix-description-${error.id}`}
            value={description}
            onChange={(event) => setDescription(event.target.value)}
            required
          />
        </FormField>
        <FormField label="Reference" htmlFor={`fix-reference-${error.id}`}>
          <Input
            id={`fix-reference-${error.id}`}
            value={reference}
            onChange={(event) => setReference(event.target.value)}
          />
        </FormField>
        <div className="filters-actions">
          <Button type="submit" disabled={busy}>
            {busy ? "Saving…" : "Import corrected row"}
          </Button>
          <ConfirmationDialog
            title="Ignore this row?"
            description="It will not be imported, and the row stays in the error history as ignored."
            confirmLabel="Ignore row"
            onConfirm={ignore}
            trigger={
              <Button type="button" variant="ghost" disabled={busy}>
                Ignore row
              </Button>
            }
          />
        </div>
      </form>
      {problem && (
        <p className="ui-form-error" role="alert">
          {problem}
        </p>
      )}
    </article>
  );
}

export default function ImportPage() {
  const queryClient = useQueryClient();
  const [accountId, setAccountId] = useState("");
  const [parser, setParser] = useState("bank_csv");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [result, setResult] = useState<ImportBatch | null>(null);
  const [selectedBatchId, setSelectedBatchId] = useState<string | null>(null);

  const accountsQuery = useQuery({
    queryKey: ["accounts", "active"],
    queryFn: () => api.get<Account[]>("/accounts?include_inactive=false"),
  });
  const batchesQuery = useQuery({
    queryKey: ["imports"],
    queryFn: () => api.get<ImportBatch[]>("/imports?limit=50"),
  });
  const errorsQuery = useQuery({
    queryKey: ["imports", selectedBatchId, "errors"],
    queryFn: () => api.get<ImportRowError[]>(`/imports/${selectedBatchId}/errors`),
    enabled: Boolean(selectedBatchId),
  });

  const accounts = accountsQuery.data ?? [];
  const batches = batchesQuery.data ?? [];
  const errors = errorsQuery.data ?? [];
  const openErrors = errors.filter((item) => item.resolution_status === "open");
  const selectedBatch = batches.find((batch) => batch.id === selectedBatchId) ?? result;
  const effectiveAccountId = accountId || accounts[0]?.id || "";

  const uploadMutation = useMutation({
    mutationFn: (form: FormData) => api.upload<ImportBatch>("/imports", form),
    onSuccess: (batch) => {
      setResult(batch);
      setSelectedBatchId(batch.id);
      setFile(null);
      setPreview(null);
      void queryClient.invalidateQueries({ queryKey: ["imports"] });
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["accounts"] });
      void queryClient.invalidateQueries({ queryKey: ["cash-flow"] });
      void queryClient.invalidateQueries({ queryKey: ["analytics"] });
      toast.success("Statement imported", {
        description: `${batch.inserted_rows} inserted · ${batch.duplicate_rows} duplicates · ${batch.error_rows} row errors.`,
      });
    },
    onError: (error) => {
      toast.error("Import failed", {
        description: error instanceof Error ? error.message : "Check the file and try again.",
      });
    },
  });

  function handleFile(next: File | null) {
    setFile(next);
    setPreview(null);
    if (!next) return;
    if (/\.(xlsx)$/i.test(next.name)) {
      setParser("excel");
      return;
    }
    if (!/\.(csv|txt)$/i.test(next.name)) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        setPreview(parsePreview(String(reader.result ?? "")));
      } catch {
        setPreview(null);
      }
    };
    reader.readAsText(next);
  }

  function upload(event: FormEvent) {
    event.preventDefault();
    if (!file || !effectiveAccountId) {
      toast.error("Choose an account and a statement first");
      return;
    }
    const form = new FormData();
    form.append("account_id", effectiveAccountId);
    form.append("parser_name", parser);
    form.append("file", file);
    uploadMutation.mutate(form);
  }

  function refreshAfterResolution() {
    void queryClient.invalidateQueries({ queryKey: ["imports"] });
    void queryClient.invalidateQueries({ queryKey: ["transactions"] });
    void queryClient.invalidateQueries({ queryKey: ["accounts"] });
  }

  const accountNames = useMemo(
    () => new Map(accounts.map((account) => [account.id, account.name])),
    [accounts],
  );

  const historyColumns = useMemo<ColumnDef<ImportBatch, any>[]>(
    () => [
      {
        accessorKey: "file_name",
        header: "File",
        cell: ({ row }) => <span className="ui-file-name">{row.original.file_name}</span>,
      },
      {
        accessorKey: "account_id",
        header: "Account",
        cell: ({ row }) => accountNames.get(row.original.account_id) ?? "—",
      },
      {
        accessorKey: "status",
        header: "Status",
        cell: ({ row }) => (
          <Badge variant={statusVariants[row.original.status]}>
            {statusLabels[row.original.status]}
          </Badge>
        ),
      },
      { accessorKey: "inserted_rows", header: "Inserted" },
      { accessorKey: "duplicate_rows", header: "Duplicates" },
      { accessorKey: "error_rows", header: "Errors" },
      {
        accessorKey: "created_at",
        header: "Imported",
        cell: ({ row }) => <span className="nowrap">{formatDate(row.original.created_at)}</span>,
      },
      {
        id: "review",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <Button variant="ghost" size="sm" onClick={() => setSelectedBatchId(row.original.id)}>
            Review
          </Button>
        ),
      },
    ],
    [accountNames],
  );

  const step = result ? 3 : file ? 2 : 1;

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Data"
        title="Bring in a bank statement"
        description="CSV and Excel statements are archived as raw objects and parsed into your ledger. Re-importing the same file is safe — duplicates are skipped."
      />

      <section className="ui-steps" aria-label="Import progress">
        {[
          { number: 1, label: "Choose account" },
          { number: 2, label: "Upload & auto-map" },
          { number: 3, label: "Review results" },
        ].map((item) => (
          <div
            key={item.number}
            className={`ui-step ${
              step === item.number ? "ui-step-active" : step > item.number ? "ui-step-done" : ""
            }`}
          >
            <span className="ui-step-number">
              {step > item.number ? <CheckCircle2 size={15} aria-hidden="true" /> : item.number}
            </span>
            <span>{item.label}</span>
          </div>
        ))}
      </section>

      <div className="ui-module-grid">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Upload a statement</CardTitle>
              <p className="ui-card-description">
                Column headers are matched automatically; unsupported formats surface row-level
                errors you can correct.
              </p>
            </div>
            <FileSpreadsheet size={18} aria-hidden="true" className="ui-muted-icon" />
          </CardHeader>
          <CardContent>
            <form className="ui-stack" onSubmit={upload}>
              <FormField label="Account" htmlFor="import-account" required>
                <Select
                  id="import-account"
                  value={effectiveAccountId}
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
                </Select>
              </FormField>

              <FormField
                label="Parser"
                htmlFor="import-parser"
                hint="Excel workbooks are converted to canonical CSV before parsing."
              >
                <Select
                  id="import-parser"
                  value={parser}
                  onChange={(event) => setParser(event.target.value)}
                >
                  <option value="bank_csv">Bank CSV (flexible headers)</option>
                  <option value="indian_bank_csv">Indian bank CSV</option>
                  <option value="excel">Excel workbook (.xlsx)</option>
                </Select>
              </FormField>

              <FormField
                label="Statement file"
                htmlFor="import-file"
                required
                hint="Accepted: .csv, .txt, .xlsx. Legacy .xls must be saved as .xlsx or CSV."
              >
                <input
                  id="import-file"
                  className="ui-file-input"
                  type="file"
                  accept=".csv,.txt,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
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

              <Button type="submit" disabled={uploadMutation.isPending || !file}>
                <UploadCloud size={15} aria-hidden="true" />
                {uploadMutation.isPending ? "Importing…" : "Upload & import"}
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Source preview</CardTitle>
              <p className="ui-card-description">
                The first rows exactly as they appear in the file. No values are invented.
              </p>
            </div>
            <Badge variant="outline">{preview ? "CSV" : file ? "Excel" : "No file"}</Badge>
          </CardHeader>
          <CardContent>
            {!file ? (
              <EmptyState
                title="Nothing selected"
                description="Choose a statement to preview its first rows before importing."
              />
            ) : preview ? (
              <div className="ui-preview">
                <p className="ui-muted">
                  Detected delimiter: <strong>{preview.delimiter === "\t" ? "tab" : preview.delimiter}</strong>{" "}
                  · {preview.headers.length} columns
                </p>
                <div className="table-wrap">
                  <table className="ui-table ui-preview-table">
                    <thead>
                      <tr>
                        {preview.headers.map((header, index) => (
                          <th key={`${header}-${index}`}>{header || `Column ${index + 1}`}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {preview.rows.map((row, rowIndex) => (
                        <tr key={rowIndex}>
                          {preview.headers.map((_, cellIndex) => (
                            <td key={cellIndex}>{row[cellIndex] ?? ""}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="ui-muted">
                  Importing validates every row, skips duplicates, and reports errors you can correct
                  below.
                </p>
              </div>
            ) : (
              <EmptyState
                title="Excel preview unavailable in the browser"
                description="The workbook is converted and validated on the server after upload; results and row errors appear here."
              />
            )}
          </CardContent>
        </Card>
      </div>

      {result && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Latest import</CardTitle>
              <p className="ui-card-description">{result.file_name}</p>
            </div>
            <Badge variant={statusVariants[result.status]}>{statusLabels[result.status]}</Badge>
          </CardHeader>
          <CardContent>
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
            <p className="ui-chart-footnote">
              Raw: {result.raw_object_key}
              {result.parsed_parquet_key ? ` · Parquet: ${result.parsed_parquet_key}` : ""}
            </p>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Import history</CardTitle>
            <p className="ui-card-description">
              Every batch keeps its raw file, parsed copy, and row-level error history.
            </p>
          </div>
          <Badge variant="outline">{batches.length} batches</Badge>
        </CardHeader>
        <CardContent>
          {batchesQuery.isLoading ? (
            <LoadingState label="Loading imports" rows={2} />
          ) : batchesQuery.isError ? (
            <ErrorState
              message={
                batchesQuery.error instanceof Error
                  ? batchesQuery.error.message
                  : "Could not load imports"
              }
              onRetry={() => void batchesQuery.refetch()}
            />
          ) : (
            <DataTable
              columns={historyColumns}
              data={batches}
              getRowId={(row) => row.id}
              showPagination={false}
              initialPageSize={50}
              emptyTitle="No statements imported yet"
              emptyDescription="Upload a CSV or Excel statement to start."
            />
          )}
        </CardContent>
      </Card>

      {selectedBatch && (
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Row errors · {selectedBatch.file_name}</CardTitle>
              <p className="ui-card-description">
                Correct a row to import it, or ignore it. Nothing is imported twice.
              </p>
            </div>
            <Badge variant={openErrors.length > 0 ? "warning" : "success"}>
              {openErrors.length} open
            </Badge>
          </CardHeader>
          <CardContent>
            {errorsQuery.isLoading ? (
              <LoadingState label="Loading row errors" rows={1} />
            ) : errors.length === 0 ? (
              <EmptyState
                title="No row errors"
                description="Every row in this batch was parsed successfully or skipped as a duplicate."
              />
            ) : (
              <div className="ui-stack">
                {errors.map((item) =>
                  item.resolution_status === "open" ? (
                    <ResolveForm
                      key={item.id}
                      batchId={selectedBatch.id}
                      error={item}
                      onResolved={refreshAfterResolution}
                    />
                  ) : (
                    <article key={item.id} className="ui-error-card ui-error-card-resolved">
                      <header>
                        <strong>Row {item.row_number}</strong>
                        <Badge variant="neutral">{item.resolution_status}</Badge>
                      </header>
                      <small>{item.error_message}</small>
                    </article>
                  ),
                )}
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
