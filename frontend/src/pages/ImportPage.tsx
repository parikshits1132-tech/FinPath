import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { CheckCircle2, FileSpreadsheet, ShieldCheck, UploadCloud } from "lucide-react";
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
import { formatDate, formatMoney } from "../lib/format";
import type {
  Account,
  ImportBatch,
  ImportPreview,
  ImportRowError,
  MappingProfile,
} from "../types";

const MAX_IMPORT_BYTES = 10 * 1024 * 1024;

const MAPPING_FIELDS: ReadonlyArray<{ key: string; label: string; required?: boolean }> = [
  { key: "date", label: "Transaction date", required: true },
  { key: "description", label: "Description / narration", required: true },
  { key: "debit", label: "Debit / spend column" },
  { key: "credit", label: "Credit / payment column" },
  { key: "amount", label: "Single signed amount column" },
  { key: "type", label: "DR/CR indicator column" },
  { key: "reference", label: "Reference number" },
  { key: "balance", label: "Running / closing balance" },
];

function buildMappingPayload(mapping: Record<string, string>): Record<string, string> {
  const payload: Record<string, string> = {};
  for (const field of MAPPING_FIELDS) {
    const value = mapping[field.key]?.trim();
    if (value) payload[field.key] = value;
  }
  // The backend rejects a mapping that supplies both conventions at once.
  if ((payload.debit || payload.credit) && payload.amount) delete payload.amount;
  return payload;
}

function mappingFromProfile(profile: MappingProfile): Record<string, string> {
  const mapping: Record<string, string> = {};
  for (const field of MAPPING_FIELDS) {
    const value = profile.mapping[field.key];
    if (typeof value === "string" && value.trim()) mapping[field.key] = value;
  }
  return mapping;
}

const statusVariants: Record<
  ImportBatch["status"],
  "success" | "warning" | "danger" | "neutral"
> = {
  pending: "neutral",
  processing: "neutral",
  staged: "neutral",
  validated: "neutral",
  completed: "success",
  partial_failed: "warning",
  failed: "danger",
  cancelled: "neutral",
};

const statusLabels: Record<ImportBatch["status"], string> = {
  pending: "Pending",
  processing: "Processing",
  staged: "Staged",
  validated: "Validated",
  completed: "Completed",
  partial_failed: "Partial",
  failed: "Failed",
  cancelled: "Cancelled",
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
  const [parsedPreview, setParsedPreview] = useState<ImportPreview | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [mappingTouched, setMappingTouched] = useState(false);
  const [mappingDirty, setMappingDirty] = useState(false);
  const [mappingProfileId, setMappingProfileId] = useState("");
  const [profileName, setProfileName] = useState("");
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
  const mappingProfilesQuery = useQuery({
    queryKey: ["mapping-profiles", "transactions"],
    queryFn: () =>
      api.get<MappingProfile[]>("/mapping-profiles?dataset_type=transactions"),
  });
  const errorsQuery = useQuery({
    queryKey: ["imports", selectedBatchId, "errors"],
    queryFn: () => api.get<ImportRowError[]>(`/imports/${selectedBatchId}/errors`),
    enabled: Boolean(selectedBatchId),
  });

  const accounts = accountsQuery.data ?? [];
  const batches = batchesQuery.data ?? [];
  const mappingProfiles = mappingProfilesQuery.data ?? [];
  const errors = errorsQuery.data ?? [];
  const openErrors = errors.filter((item) => item.resolution_status === "open");
  const selectedBatch = batches.find((batch) => batch.id === selectedBatchId) ?? result;
  const effectiveAccountId = accountId || accounts[0]?.id || "";

  function buildForm(): FormData {
    const form = new FormData();
    form.append("account_id", effectiveAccountId);
    form.append("parser_name", parser);
    if (file) form.append("file", file);
    if (parser !== "excel") {
      const mappingPayload = buildMappingPayload(mapping);
      if (Object.keys(mappingPayload).length > 0) {
        form.append("mapping", JSON.stringify(mappingPayload));
      }
      if (mappingProfileId) {
        form.append("mapping_profile_id", mappingProfileId);
      }
    }
    return form;
  }

  const previewMutation = useMutation({
    mutationFn: (form: FormData) => api.upload<ImportPreview>("/imports/preview", form),
    onSuccess: (data) => {
      setParsedPreview(data);
      setMappingDirty(false);
      if (!mappingTouched) {
        const detected: Record<string, string> = {};
        for (const field of MAPPING_FIELDS) {
          const header = data.detected_columns[field.key];
          if (header) detected[field.key] = header;
        }
        setMapping(detected);
      }
      if (data.reconciliation && data.reconciliation.is_consistent === false) {
        toast.warning("Statement balance does not match the ledger", {
          description: `Difference: ${formatMoney(data.reconciliation.difference ?? "0")}. Review the preview before importing.`,
        });
      }
    },
    onError: (error) => {
      setParsedPreview(null);
      toast.error("Preview failed", {
        description: error instanceof Error ? error.message : "Check the file and try again.",
      });
    },
  });

  const uploadMutation = useMutation({
    mutationFn: (form: FormData) => api.upload<ImportBatch>("/imports", form),
    onSuccess: (batch) => {
      setResult(batch);
      setSelectedBatchId(batch.id);
      setFile(null);
      setPreview(null);
      setParsedPreview(null);
      setMapping({});
      setMappingTouched(false);
      setMappingDirty(false);
      setMappingProfileId("");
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

  const retryMutation = useMutation({
    mutationFn: (batchId: string) => api.post<ImportBatch>(`/imports/${batchId}/retry`),
    onSuccess: (batch) => {
      setResult(batch);
      setSelectedBatchId(batch.id);
      void queryClient.invalidateQueries({ queryKey: ["imports"] });
      void queryClient.invalidateQueries({ queryKey: ["transactions"] });
      void queryClient.invalidateQueries({ queryKey: ["accounts"] });
      toast.success("Statement reprocessed", {
        description: `${batch.inserted_rows} inserted · ${batch.duplicate_rows} duplicates · ${batch.error_rows} row errors.`,
      });
    },
    onError: (error) => {
      toast.error("Retry failed", {
        description: error instanceof Error ? error.message : "The archived file could not be reprocessed.",
      });
    },
  });

  const saveProfileMutation = useMutation({
    mutationFn: (payload: {
      source_code: string;
      dataset_type: string;
      name: string;
      mapping: Record<string, string>;
    }) => api.post<MappingProfile>("/mapping-profiles", payload),
    onSuccess: (profile) => {
      setMappingProfileId(profile.id);
      setProfileName("");
      void queryClient.invalidateQueries({ queryKey: ["mapping-profiles"] });
      toast.success("Mapping saved", {
        description: `“${profile.name}” is available for future statements from this source.`,
      });
    },
    onError: (error) => {
      toast.error("Could not save mapping", {
        description:
          error instanceof Error ? error.message : "Give the mapping a unique name and try again.",
      });
    },
  });

  function handleFile(next: File | null) {
    if (next && next.size > MAX_IMPORT_BYTES) {
      toast.error("File is too large", {
        description: "The upload limit is 10 MB. Split the statement and try again.",
      });
      setFile(null);
      setPreview(null);
      setParsedPreview(null);
      return;
    }
    setFile(next);
    setPreview(null);
    setParsedPreview(null);
    setResult(null);
    setMapping({});
    setMappingTouched(false);
    setMappingDirty(false);
    setMappingProfileId("");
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

  function analyse(event: FormEvent) {
    event.preventDefault();
    if (!file || !effectiveAccountId) {
      toast.error("Choose an account and a statement first");
      return;
    }
    previewMutation.mutate(buildForm());
  }

  function updateMapping(field: string, value: string) {
    setMapping((current) => {
      const next = { ...current, [field]: value };
      // A file can expose both conventions; the backend accepts only one.
      if (field === "amount" && value) {
        next.debit = "";
        next.credit = "";
      }
      if ((field === "debit" || field === "credit") && value) {
        next.amount = "";
      }
      return next;
    });
    setMappingTouched(true);
    setMappingDirty(true);
  }

  function resetMapping() {
    setMapping({});
    setMappingTouched(false);
    setMappingDirty(true);
    setMappingProfileId("");
  }

  function selectProfile(profileId: string) {
    setMappingProfileId(profileId);
    const profile = mappingProfiles.find((item) => item.id === profileId);
    if (!profile) return;
    setMapping(mappingFromProfile(profile));
    setMappingTouched(true);
    // The columns came from a saved template, not this file, so re-parse first.
    setMappingDirty(true);
  }

  function saveProfile(event: FormEvent) {
    event.preventDefault();
    const name = profileName.trim();
    if (!name) {
      toast.error("Name this mapping", {
        description: "Give the saved mapping a name you will recognise later.",
      });
      return;
    }
    const payload = buildMappingPayload(mapping);
    if (Object.keys(payload).length === 0) {
      toast.error("Nothing to save", {
        description: "Set the date and description columns before saving a mapping.",
      });
      return;
    }
    saveProfileMutation.mutate({
      source_code: parser,
      dataset_type: "transactions",
      name,
      mapping: payload,
    });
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
        cell: ({ row }) =>
          row.original.account_id
            ? accountNames.get(row.original.account_id) ?? "—"
            : "—",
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
          <div className="filters-actions">
            <Button variant="ghost" size="sm" onClick={() => setSelectedBatchId(row.original.id)}>
              Review
            </Button>
            {(row.original.status === "failed" ||
              row.original.status === "partial_failed") && (
              <Button
                variant="ghost"
                size="sm"
                disabled={retryMutation.isPending}
                onClick={() => retryMutation.mutate(row.original.id)}
              >
                Retry
              </Button>
            )}
          </div>
        ),
      },
    ],
    [accountNames, retryMutation],
  );

  const step = result ? 3 : parsedPreview ? 2 : 1;

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Data"
        title="Import a statement safely"
        description="Preview every parsed row, review duplicates and statement-balance reconciliation, then confirm. Re-importing the same file is safe — duplicates are skipped."
      />

      <section className="ui-steps" aria-label="Import progress">
        {[
          { number: 1, label: "Choose & preview" },
          { number: 2, label: "Confirm import" },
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
            <form className="ui-stack" onSubmit={analyse}>
              <FormField label="Account" htmlFor="import-account" required>
                <Select
                  id="import-account"
                  value={effectiveAccountId}
                  onChange={(event) => {
                    setAccountId(event.target.value);
                    setParsedPreview(null);
                  }}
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
                label="Statement type"
                htmlFor="import-parser"
                hint="Credit-card exports use purchases as debit and payments/refunds as credit."
              >
                <Select
                  id="import-parser"
                  value={parser}
                  onChange={(event) => {
                    setParser(event.target.value);
                    setParsedPreview(null);
                  }}
                >
                  <option value="bank_csv">Bank CSV (flexible headers)</option>
                  <option value="indian_bank_csv">Indian bank CSV</option>
                  <option value="credit_card_csv">Credit-card CSV</option>
                  <option value="excel">Excel workbook (.xlsx)</option>
                </Select>
              </FormField>

              <FormField
                label="Statement file"
                htmlFor="import-file"
                required
                hint="Accepted: .csv, .txt, .xlsx, up to 10 MB. Legacy .xls must be saved as .xlsx or CSV."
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

              <div className="filters-actions">
                <Button
                  type="submit"
                  variant={parsedPreview ? "outline" : "primary"}
                  disabled={previewMutation.isPending || !file}
                >
                  <ShieldCheck size={15} aria-hidden="true" />
                  {previewMutation.isPending
                    ? "Analysing…"
                    : parsedPreview
                      ? "Re-run preview"
                      : "Preview statement"}
                </Button>
                {parsedPreview && (
                  <ConfirmationDialog
                    title="Import this statement?"
                    description={
                      mappingDirty
                        ? "Re-run the preview after changing the column mapping before importing."
                        : `${parsedPreview.ready_rows} ready rows will be imported. ${parsedPreview.duplicate_rows} duplicates will be skipped. ${parsedPreview.error_rows} rows will be kept as errors for correction.`
                    }
                    confirmLabel="Confirm import"
                    onConfirm={async () => {
                      await uploadMutation.mutateAsync(buildForm());
                    }}
                    trigger={
                      <Button
                        type="button"
                        disabled={uploadMutation.isPending || !file || mappingDirty}
                      >
                        <UploadCloud size={15} aria-hidden="true" />
                        {uploadMutation.isPending
                          ? "Importing…"
                          : `Import ${parsedPreview.ready_rows} rows`}
                      </Button>
                    }
                  />
                )}
              </div>

              {previewMutation.isError && (
                <p className="ui-form-error" role="alert">
                  {previewMutation.error instanceof Error
                    ? previewMutation.error.message
                    : "The statement could not be previewed."}
                </p>
              )}
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>{parsedPreview ? "Validated preview" : "Source preview"}</CardTitle>
              <p className="ui-card-description">
                {parsedPreview
                  ? "Parsed rows, duplicates, and row errors. Nothing is written until you confirm."
                  : "The first rows exactly as they appear in the file. No values are invented."}
              </p>
            </div>
            <Badge variant="outline">
              {parsedPreview
                ? `${parsedPreview.ready_rows} ready`
                : preview
                  ? "CSV"
                  : file
                    ? "Excel"
                    : "No file"}
            </Badge>
          </CardHeader>
          <CardContent>
            {!file ? (
              <EmptyState
                title="Nothing selected"
                description="Choose a statement to preview its rows before importing."
              />
            ) : parsedPreview ? (
              <div className="ui-stack">
                <div className="stat-grid stat-grid-4">
                  <article className="stat-card">
                    <span>Ready</span>
                    <strong>{parsedPreview.ready_rows}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Duplicates</span>
                    <strong>{parsedPreview.duplicate_rows}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Errors</span>
                    <strong>{parsedPreview.error_rows}</strong>
                  </article>
                  <article className="stat-card">
                    <span>Rows read</span>
                    <strong>{parsedPreview.total_rows}</strong>
                  </article>
                </div>

                {parsedPreview.reconciliation && (
                  <div className="ui-preview">
                    <div className="filters-actions">
                      <strong>Statement balance check</strong>
                      <Badge
                        variant={
                          parsedPreview.reconciliation.is_consistent === false
                            ? "danger"
                            : "success"
                        }
                      >
                        {parsedPreview.reconciliation.is_consistent === false
                          ? "Mismatch"
                          : "Reconciled"}
                      </Badge>
                    </div>
                    <p className="ui-muted">
                      Closing balance on statement:{" "}
                      <strong>
                        {parsedPreview.reconciliation.statement_closing_balance
                          ? formatMoney(parsedPreview.reconciliation.statement_closing_balance)
                          : "not provided"}
                      </strong>
                      {" · "}Derived ledger closing:{" "}
                      <strong>
                        {formatMoney(parsedPreview.reconciliation.ledger_closing_balance)}
                      </strong>
                      {parsedPreview.reconciliation.difference !== null
                        ? ` · Difference: ${formatMoney(parsedPreview.reconciliation.difference)}`
                        : ""}
                    </p>
                    {parsedPreview.reconciliation.note && (
                      <p className="ui-muted">{parsedPreview.reconciliation.note}</p>
                    )}
                  </div>
                )}

                {parsedPreview.warnings.length > 0 && (
                  <div className="ui-preview">
                    <strong>Mapping notes</strong>
                    <ul className="ui-muted">
                      {parsedPreview.warnings.map((warning) => (
                        <li key={warning}>{warning}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="table-wrap">
                  <table className="ui-table ui-preview-table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Description</th>
                        <th>Direction</th>
                        <th>Amount</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {parsedPreview.rows.map((row) => (
                        <tr key={row.fingerprint}>
                          <td className="nowrap">{row.transaction_date}</td>
                          <td>{row.description_clean}</td>
                          <td>
                            <Badge variant={row.direction === "credit" ? "success" : "neutral"}>
                              {row.direction}
                            </Badge>
                          </td>
                          <td className="nowrap">{formatMoney(row.amount)}</td>
                          <td>
                            <Badge variant={row.status === "duplicate" ? "warning" : "success"}>
                              {row.status}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {parsedPreview.errors.length > 0 && (
                  <div className="ui-stack">
                    <strong>Rows needing correction</strong>
                    {parsedPreview.errors.slice(0, 5).map((error) => (
                      <article key={`${error.row_number}-${error.error_code}`} className="ui-error-card">
                        <header>
                          <div>
                            <strong>Row {error.row_number}</strong>
                            <Badge variant="danger">{error.error_code}</Badge>
                          </div>
                          <small>{error.error_message}</small>
                        </header>
                      </article>
                    ))}
                    {parsedPreview.error_rows > parsedPreview.errors.length && (
                      <p className="ui-muted">
                        Showing {parsedPreview.errors.length} of {parsedPreview.error_rows} errors.
                        All row errors are saved after import for correction.
                      </p>
                    )}
                  </div>
                )}

                {parser !== "excel" && (
                  <details className="ui-preview" open={mappingDirty}>
                    <summary>
                      Column mapping{mappingDirty ? " · preview is stale" : " · auto-detected"}
                    </summary>
                    <div className="ui-stack">
                      <FormField
                        label="Saved mapping"
                        htmlFor="mapping-profile"
                        hint="Apply a template you saved before, then re-run the preview."
                      >
                        <Select
                          id="mapping-profile"
                          value={mappingProfileId}
                          onChange={(event) => selectProfile(event.target.value)}
                        >
                          <option value="">Auto-detect from this file</option>
                          {mappingProfiles.map((profile) => (
                            <option key={profile.id} value={profile.id}>
                              {profile.name}
                              {profile.user_id === null ? " (system)" : ""}
                            </option>
                          ))}
                        </Select>
                      </FormField>
                    </div>
                    <div className="form-grid">
                      {MAPPING_FIELDS.map((field) => (
                        <FormField
                          key={field.key}
                          label={field.label}
                          htmlFor={`mapping-${field.key}`}
                          required={field.required}
                        >
                          <Select
                            id={`mapping-${field.key}`}
                            value={mapping[field.key] ?? ""}
                            onChange={(event) => updateMapping(field.key, event.target.value)}
                          >
                            <option value="">Auto-detect</option>
                            {parsedPreview.headers.map((header) => (
                              <option key={header} value={header}>
                                {header}
                              </option>
                            ))}
                          </Select>
                        </FormField>
                      ))}
                    </div>
                    <form className="form-grid" onSubmit={saveProfile}>
                      <FormField
                        label="Save as"
                        htmlFor="mapping-profile-name"
                        hint="Reuses this column layout on the next statement from the same source."
                        className="ui-span-2"
                      >
                        <Input
                          id="mapping-profile-name"
                          value={profileName}
                          placeholder="e.g. HDFC savings"
                          onChange={(event) => setProfileName(event.target.value)}
                        />
                      </FormField>
                      <div className="filters-actions ui-span-2">
                        <Button
                          type="submit"
                          variant="outline"
                          size="sm"
                          disabled={saveProfileMutation.isPending}
                        >
                          {saveProfileMutation.isPending ? "Saving…" : "Save mapping"}
                        </Button>
                      </div>
                    </form>
                    <div className="filters-actions">
                      <Button type="button" variant="ghost" size="sm" onClick={resetMapping}>
                        Reset to auto-detect
                      </Button>
                      {mappingDirty && (
                        <Button
                          type="button"
                          size="sm"
                          onClick={() => previewMutation.mutate(buildForm())}
                          disabled={previewMutation.isPending}
                        >
                          {previewMutation.isPending ? "Re-running…" : "Apply mapping"}
                        </Button>
                      )}
                    </div>
                  </details>
                )}

                <p className="ui-muted">
                  Showing {parsedPreview.rows.length} of {parsedPreview.total_rows} rows. Validation
                  repeats on the server when you confirm.
                </p>
              </div>
            ) : preview ? (
              <div className="ui-preview">
                <p className="ui-muted">
                  Detected delimiter:{" "}
                  <strong>{preview.delimiter === "\t" ? "tab" : preview.delimiter}</strong> ·{" "}
                  {preview.headers.length} columns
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
                  Select “Preview statement” to parse, deduplicate, and reconcile every row before
                  importing.
                </p>
              </div>
            ) : (
              <EmptyState
                title="Excel preview unavailable in the browser"
                description="Select “Preview statement” to parse the workbook on the server and review rows before importing."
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
