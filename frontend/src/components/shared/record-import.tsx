import { useMutation, useQueryClient } from "@tanstack/react-query";
import { FileSpreadsheet, ShieldCheck, UploadCloud } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { api } from "../../api";
import type {
  ImportBatch,
  RecordAction,
  RecordDataset,
  RecordPreviewRow,
  RecordsPreview,
} from "../../types";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../ui/card";
import { FormField } from "../ui/form-field";
import { EmptyState } from "../ui/states";
import { ConfirmationDialog } from "./confirmation-dialog";

const MAX_RECORD_FILE_BYTES = 10 * 1024 * 1024;

const ACTION_VARIANT: Record<RecordAction, "primary" | "info" | "neutral"> = {
  create: "primary",
  update: "info",
  no_change: "neutral",
};

const ACTION_LABEL: Record<RecordAction, string> = {
  create: "New",
  update: "Update",
  no_change: "No change",
};

const DATASET_LABELS: Record<RecordDataset, string> = {
  assets: "Assets",
  liabilities: "Liabilities",
  balances: "Balances",
};

/** Queries whose cached data the dataset feeds into. */
const DATASET_INVALIDATIONS: Record<RecordDataset, string[][]> = {
  assets: [["assets"], ["net-worth"], ["analytics"], ["insights"]],
  liabilities: [["liabilities"], ["net-worth"], ["analytics"], ["insights"]],
  balances: [["accounts"], ["net-worth"], ["analytics"], ["insights"]],
};

function fieldLabel(key: string): string {
  const text = key.replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "Current value: 50000 → 55000 · Valuation date: 2026-12-01" */
function describeRow(row: RecordPreviewRow): string {
  const parts: string[] = [];
  for (const [key, value] of Object.entries(row.fields)) {
    if (!value) continue;
    const before = row.current?.[key] ?? null;
    parts.push(
      before && before !== value
        ? `${fieldLabel(key)}: ${before} → ${value}`
        : `${fieldLabel(key)}: ${value}`,
    );
  }
  return parts.join(" · ");
}

export interface RecordImportCardProps {
  dataset: RecordDataset;
  title: string;
  description: string;
  /** Columns the export must carry, shown as the field hint. */
  columns: string;
}

/**
 * Three-step import for keyed record datasets (assets, liabilities, balances):
 * choose & preview, confirm the merge, review the result. Nothing is written
 * until the preview is confirmed, and a balances file that would shift an
 * existing opening balance needs an explicit acknowledgement first.
 */
export function RecordImportCard({ dataset, title, description, columns }: RecordImportCardProps) {
  const queryClient = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<RecordsPreview | null>(null);
  const [result, setResult] = useState<ImportBatch | null>(null);
  const [openingConfirmed, setOpeningConfirmed] = useState(false);

  const label = DATASET_LABELS[dataset];

  const previewMutation = useMutation({
    mutationFn: (form: FormData) => api.upload<RecordsPreview>(`/imports/${dataset}/preview`, form),
    onSuccess: (data) => {
      setPreview(data);
      setResult(null);
      setOpeningConfirmed(false);
    },
    onError: (error) => {
      setPreview(null);
      toast.error("Preview failed", {
        description: error instanceof Error ? error.message : "Check the file and try again.",
      });
    },
  });

  const uploadMutation = useMutation({
    mutationFn: (form: FormData) => api.upload<ImportBatch>(`/imports/${dataset}`, form),
    onSuccess: (batch) => {
      setResult(batch);
      setPreview(null);
      setFile(null);
      setOpeningConfirmed(false);
      for (const key of [["imports"], ...DATASET_INVALIDATIONS[dataset]]) {
        void queryClient.invalidateQueries({ queryKey: key });
      }
      const actions = (batch.source_metadata?.actions ?? null) as
        | Record<string, number>
        | null;
      toast.success(`${label} imported`, {
        description: actions
          ? `${actions.create ?? 0} created · ${actions.update ?? 0} updated · ${actions.no_change ?? 0} unchanged · ${batch.error_rows} row errors.`
          : `${batch.inserted_rows} rows written · ${batch.error_rows} row errors.`,
      });
    },
    onError: (error) => {
      toast.error("Import failed", {
        description: error instanceof Error ? error.message : "Check the file and try again.",
      });
    },
  });

  function buildForm(selected: File, confirmOpeningBalance: boolean): FormData {
    const form = new FormData();
    form.append("file", selected);
    if (confirmOpeningBalance) form.append("confirm_opening_balance", "true");
    return form;
  }

  function handleFile(next: File | null): void {
    setPreview(null);
    setResult(null);
    setOpeningConfirmed(false);
    if (next && next.size > MAX_RECORD_FILE_BYTES) {
      toast.error("File too large", { description: "Record files must be 10 MB or smaller." });
      setFile(null);
      return;
    }
    setFile(next);
  }

  function analyse(event: FormEvent): void {
    event.preventDefault();
    if (!file) return;
    previewMutation.mutate(buildForm(file, false));
  }

  const step = result ? 3 : preview ? 2 : 1;
  const applyCount = preview ? preview.create_rows + preview.update_rows : 0;
  const needsOpeningConfirm =
    dataset === "balances" && (preview?.confirmation_required_rows ?? 0) > 0;

  return (
    <div className="ui-module-grid">
      <Card id={`${dataset}-import`}>
        <CardHeader>
          <div>
            <CardTitle>{title}</CardTitle>
            <p className="ui-card-description">{description}</p>
          </div>
          <FileSpreadsheet size={18} aria-hidden="true" className="ui-muted-icon" />
        </CardHeader>
        <CardContent>
          <div className="ui-steps" aria-label="Import progress">
            {[
              { number: 1, label: "Choose & preview" },
              { number: 2, label: "Confirm merge" },
              { number: 3, label: "Review results" },
            ].map((item) => (
              <div
                key={item.number}
                className={`ui-step ${
                  step === item.number
                    ? "ui-step-active"
                    : step > item.number
                      ? "ui-step-done"
                      : ""
                }`}
              >
                <span className="ui-step-number">{item.number}</span>
                <span>{item.label}</span>
              </div>
            ))}
          </div>

          <form className="ui-stack" onSubmit={analyse}>
            <FormField
              label={`${label} file`}
              htmlFor={`${dataset}-file`}
              required
              hint={`Columns: ${columns}. Accepted: .csv or .xlsx up to 10 MB.`}
            >
              <input
                id={`${dataset}-file`}
                className="ui-file-input"
                type="file"
                accept=".csv,.xlsx,.xls,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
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

            {needsOpeningConfirm && (
              <label className="ui-check">
                <input
                  type="checkbox"
                  checked={openingConfirmed}
                  onChange={(event) => setOpeningConfirmed(event.target.checked)}
                />
                <span>
                  I understand this changes opening balances and rewrites every derived balance
                  for those accounts.
                </span>
              </label>
            )}

            <div className="filters-actions">
              <Button
                type="submit"
                variant={preview ? "outline" : "primary"}
                disabled={previewMutation.isPending || !file}
              >
                <ShieldCheck size={15} aria-hidden="true" />
                {previewMutation.isPending
                  ? "Analysing…"
                  : preview
                    ? "Re-run preview"
                    : `Preview ${label.toLowerCase()}`}
              </Button>

              {preview && (
                <ConfirmationDialog
                  title={`Apply these ${label.toLowerCase()}?`}
                  description={`${preview.create_rows} new, ${preview.update_rows} updated, ${preview.no_change_rows} unchanged. ${preview.error_rows} rows will be kept as errors. Records not in this file are left untouched.`}
                  confirmLabel="Confirm import"
                  onConfirm={async () => {
                    if (!file) return;
                    await uploadMutation.mutateAsync(buildForm(file, openingConfirmed));
                  }}
                  trigger={
                    <Button
                      type="button"
                      disabled={uploadMutation.isPending || applyCount === 0}
                    >
                      <UploadCloud size={15} aria-hidden="true" />
                      {uploadMutation.isPending
                        ? "Importing…"
                        : applyCount === 0
                          ? "Nothing to apply"
                          : `Apply ${applyCount} changes`}
                    </Button>
                  }
                />
              )}
            </div>

            {needsOpeningConfirm && (
              <label className="ui-check">
                <input
                  type="checkbox"
                  checked={openingConfirmed}
                  onChange={(event) => setOpeningConfirmed(event.target.checked)}
                />
                <span>
                  I understand this changes opening balances and rewrites every derived balance
                  for those accounts.
                </span>
              </label>
            )}

            {previewMutation.isError && (
              <p className="ui-form-error" role="alert">
                {previewMutation.error instanceof Error
                  ? previewMutation.error.message
                  : `The ${label.toLowerCase()} file could not be previewed.`}
              </p>
            )}
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>
              {result ? "Import result" : preview ? "Validated preview" : "Source preview"}
            </CardTitle>
            <p className="ui-card-description">
              {preview
                ? "Each row's action before anything is written. Confirm to merge."
                : "Nothing is written until you confirm a preview."}
            </p>
          </div>
          <Badge variant="outline">
            {preview
              ? `${preview.ready_rows} ready`
              : result
                ? result.status
                : file
                  ? (file.name.split(".").pop()?.toUpperCase() ?? "File")
                  : "No file"}
          </Badge>
        </CardHeader>
        <CardContent>
          {result ? (
            <div className="ui-stack">
              <div className="stat-grid stat-grid-4">
                <article className="stat-card">
                  <span>Created</span>
                  <strong>{result.inserted_rows}</strong>
                </article>
                <article className="stat-card">
                  <span>Updated</span>
                  <strong>
                    {((result.source_metadata?.actions as Record<string, number> | null)
                      ?.update ?? 0)}
                  </strong>
                </article>
                <article className="stat-card">
                  <span>Unchanged</span>
                  <strong>{result.duplicate_rows}</strong>
                </article>
                <article className="stat-card">
                  <span>Errors</span>
                  <strong>{result.error_rows}</strong>
                </article>
              </div>
              <div className="ui-preview">
                <div className="filters-actions">
                  <strong>{result.file_name}</strong>
                  <Badge
                    variant={
                      result.status === "completed"
                        ? "success"
                        : result.status === "partial_failed"
                          ? "warning"
                          : "danger"
                    }
                  >
                    {result.status}
                  </Badge>
                </div>
                <p className="ui-muted">
                  {result.error_rows > 0
                    ? "Row errors are saved for review on the Imports page. Nothing invalid was written."
                    : "Every row applied cleanly. Re-importing this file will be a no-op."}
                </p>
              </div>
              <div className="filters-actions">
                <Button asChild variant="outline" size="sm">
                  <Link to="/imports">Review row errors</Link>
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setResult(null)}>
                  Import another
                </Button>
              </div>
            </div>
          ) : preview ? (
            <div className="ui-stack">
              <div className="stat-grid stat-grid-4">
                <article className="stat-card">
                  <span>New</span>
                  <strong>{preview.create_rows}</strong>
                </article>
                <article className="stat-card">
                  <span>Update</span>
                  <strong>{preview.update_rows}</strong>
                </article>
                <article className="stat-card">
                  <span>No change</span>
                  <strong>{preview.no_change_rows}</strong>
                </article>
                <article className="stat-card">
                  <span>Errors</span>
                  <strong>{preview.error_rows}</strong>
                </article>
              </div>

              {preview.warnings.length > 0 && (
                <div className="ui-preview">
                  <strong>Parser notes</strong>
                  <ul className="ui-muted">
                    {preview.warnings.map((warning) => (
                      <li key={warning}>{warning}</li>
                    ))}
                  </ul>
                </div>
              )}

              {preview.rows.length > 0 && (
                <div className="table-wrap">
                  <table className="ui-table ui-preview-table">
                    <thead>
                      <tr>
                        <th>Record</th>
                        <th>Details</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {preview.rows.map((row) => (
                        <tr key={`${row.row_number}-${row.label}`}>
                          <td className="nowrap">
                            <strong>{row.label}</strong>
                          </td>
                          <td>{describeRow(row) || "—"}</td>
                          <td>
                            <Badge variant={ACTION_VARIANT[row.action]}>
                              {ACTION_LABEL[row.action]}
                            </Badge>
                            {row.requires_confirmation && (
                              <Badge variant="warning">Needs confirmation</Badge>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {preview.errors.length > 0 && (
                <div className="ui-stack">
                  <strong>Rows that cannot be applied</strong>
                  {preview.errors.slice(0, 5).map((error) => (
                    <article
                      key={`${error.row_number}-${error.error_code}`}
                      className="ui-error-card"
                    >
                      <header>
                        <div>
                          <strong>Row {error.row_number}</strong>
                          <Badge variant="danger">{error.error_code}</Badge>
                        </div>
                        <small>{error.error_message}</small>
                      </header>
                    </article>
                  ))}
                  {preview.errors.length > 5 && (
                    <p className="ui-muted">
                      …and {preview.errors.length - 5} more on the Imports page after applying.
                    </p>
                  )}
                </div>
              )}
            </div>
          ) : (
            <EmptyState
              icon={<FileSpreadsheet size={22} aria-hidden="true" />}
              title="No file analysed yet"
              description="Choose a CSV or Excel export. Every row is previewed as create, update, or no-change before anything is written."
            />
          )}
        </CardContent>
      </Card>
    </div>
  );
}
