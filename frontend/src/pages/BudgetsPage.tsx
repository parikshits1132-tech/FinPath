import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PiggyBank, Plus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { api } from "../api";
import { ChartSurface } from "../components/charts/chart-surface";
import { DotMatrixProgress } from "../components/charts/dot-matrix-progress";
import { ConfirmationDialog } from "../components/shared/confirmation-dialog";
import { PageHeader } from "../components/shared/page-header";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../components/ui/dialog";
import { FormField } from "../components/ui/form-field";
import { Input, Select } from "../components/ui/input";
import { EmptyState, ErrorState, LoadingState, MetricSkeleton } from "../components/ui/states";
import { currentMonth, formatMoney, formatPercent, formatMonth } from "../lib/format";
import type { Budget, Category, DashboardBudgets } from "../types";

const budgetSchema = z.object({
  category_id: z.string().min(1, "Choose a category"),
  limit_amount: z
    .string()
    .min(1, "Enter a monthly limit")
    .refine((value) => !Number.isNaN(Number(value)) && Number(value) >= 0, "Use a valid amount"),
});

type BudgetForm = z.infer<typeof budgetSchema>;

export default function BudgetsPage() {
  const queryClient = useQueryClient();
  const [month, setMonth] = useState(currentMonth());
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Budget | null>(null);

  const budgetsQuery = useQuery({
    queryKey: ["budgets", month],
    queryFn: () => api.get<DashboardBudgets>(`/dashboard/budgets?month=${month}-01`),
  });
  const categoriesQuery = useQuery({
    queryKey: ["categories"],
    queryFn: () => api.get<Category[]>("/categories"),
  });

  const budgetData = budgetsQuery.data;
  const budgets = budgetData?.budgets ?? [];
  const categories = (categoriesQuery.data ?? []).filter(
    (category) => category.kind === "expense",
  );

  const { register, handleSubmit, reset, formState: { errors } } = useForm<BudgetForm>({
    resolver: zodResolver(budgetSchema),
    defaultValues: { category_id: "", limit_amount: "0.0000" },
  });

  function invalidate() {
    for (const key of [["budgets"], ["insights"], ["analytics"], ["cash-flow"]]) {
      void queryClient.invalidateQueries({ queryKey: key });
    }
  }

  const saveMutation = useMutation({
    mutationFn: (values: BudgetForm) =>
      editing
        ? api.patch<Budget>(`/budgets/${editing.id}`, { limit_amount: values.limit_amount })
        : api.post<Budget>("/budgets", {
            category_id: values.category_id,
            period_month: `${month}-01`,
            limit_amount: values.limit_amount,
          }),
    onSuccess: () => {
      toast.success(editing ? "Budget updated" : "Budget created", {
        description: `For ${formatMonth(`${month}-01`)}.`,
      });
      invalidate();
      setFormOpen(false);
      setEditing(null);
      reset({ category_id: "", limit_amount: "0.0000" });
    },
    onError: (error) => {
      toast.error("Could not save budget", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (budget: Budget) => api.delete(`/budgets/${budget.id}`),
    onSuccess: () => {
      toast.success("Budget deleted");
      invalidate();
    },
    onError: (error) => {
      toast.error("Could not delete budget", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const budgeted = Number(budgetData?.total_limit ?? 0);
  const spent = Number(budgetData?.total_spent ?? 0);
  const overCount = budgetData?.over_budget_count ?? 0;
  const unbudgeted = categories.filter(
    (category) => !budgets.some((budget) => budget.category_id === category.id),
  );
  const utilisation = budgetData?.utilisation_percent ?? 0;

  function openCreate() {
    setEditing(null);
    reset({ category_id: "", limit_amount: "0.0000" });
    setFormOpen(true);
  }

  function openEdit(budget: Budget) {
    setEditing(budget);
    reset({ category_id: budget.category_id, limit_amount: budget.limit_amount });
    setFormOpen(true);
  }

  const categoryChoices = editing
    ? categories
    : unbudgeted.filter((category) => category.kind === "expense");

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Money"
        title="Spend with a ceiling"
        description="Monthly limits per expense category. Spend is derived from your ledger, with transfers excluded."
        actions={
          <>
            <Input
              type="month"
              className="ui-month-input"
              value={month}
              onChange={(event) => setMonth(event.target.value)}
              aria-label="Budget month"
            />
            <Button onClick={openCreate}>
              <Plus size={15} aria-hidden="true" />
              Add budget
            </Button>
          </>
        }
      />

      {budgetsQuery.isError ? (
        <ErrorState
          message={
            budgetsQuery.error instanceof Error
              ? budgetsQuery.error.message
              : "Could not load budgets"
          }
          onRetry={() => void budgetsQuery.refetch()}
        />
      ) : budgetsQuery.isLoading ? (
        <MetricSkeleton />
      ) : (
        <>
          <section className="ui-metric-grid" aria-label="Budget summary">
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Budgeted</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <PiggyBank size={17} />
                </span>
              </div>
              <div className="ui-metric-value">{formatMoney(budgeted)}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">{budgets.length} categories</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Spent</span>
              </div>
              <div className="ui-metric-value">{formatMoney(spent)}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">Transfers excluded</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Remaining</span>
              </div>
              <div className="ui-metric-value">{formatMoney(budgeted - spent)}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">{formatPercent(utilisation)} of limits used</span>
              </div>
            </article>
            <article className={`ui-metric ${overCount > 0 ? "ui-metric-negative" : "ui-metric-positive"}`}>
              <div className="ui-metric-top">
                <span className="ui-metric-label">Over budget</span>
              </div>
              <div className="ui-metric-value">{overCount}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">
                  {overCount === 0 ? "All under control" : "Categories overspent"}
                </span>
              </div>
            </article>
          </section>

          {budgetsQuery.isLoading ? (
            <LoadingState rows={2} />
          ) : budgets.length === 0 ? (
            <EmptyState
              title="No budgets for this month"
              description="Set a limit on an expense category to start tracking utilisation."
              action={<Button onClick={openCreate}>Add budget</Button>}
            />
          ) : (
            <div className="ui-module-grid">
              {budgets.map((budget) => {
                const percent = Math.max(0, budget.percent_used);
                const near = !budget.is_over_budget && percent > 80;
                return (
                  <Card key={budget.id}>
                    <CardHeader>
                      <div>
                        <CardTitle>{budget.category_name}</CardTitle>
                        <p className="ui-card-description">
                          {formatMoney(budget.spent_amount)} of {formatMoney(budget.limit_amount)}
                        </p>
                      </div>
                      <Badge
                        variant={budget.is_over_budget ? "danger" : near ? "warning" : "success"}
                      >
                        {budget.is_over_budget
                          ? "Over budget"
                          : near
                            ? `${percent.toFixed(0)}% · near limit`
                            : `${percent.toFixed(0)}% used`}
                      </Badge>
                    </CardHeader>
                    <CardContent>
                      <ChartSurface
                        ariaLabel={`${budget.category_name} budget utilisation`}
                        className="budget-category-progress"
                      >
                        <DotMatrixProgress
                          value={percent}
                          label={`${budget.category_name} budget utilisation`}
                          dots={20}
                        />
                      </ChartSurface>
                      <dl className="ui-detail-list ui-budget-detail">
                        <div>
                          <dt>Remaining</dt>
                          <dd>{formatMoney(budget.remaining_amount)}</dd>
                        </div>
                        <div>
                          <dt>Variance</dt>
                          <dd>{formatMoney(budget.variance_amount)}</dd>
                        </div>
                      </dl>
                      <div className="ui-inline-actions">
                        <Button variant="outline" size="sm" onClick={() => openEdit(budget)}>
                          Edit limit
                        </Button>
                        <ConfirmationDialog
                          title="Delete this budget?"
                          description={`The ${budget.category_name} limit for ${formatMonth(budget.period_month)} will be removed. Transactions are not affected.`}
                          confirmLabel="Delete"
                          destructive
                          onConfirm={async () => {
                            try {
                              await deleteMutation.mutateAsync(budget);
                            } catch {
                              // onError already surfaced the problem.
                            }
                          }}
                          trigger={
                            <Button variant="danger" size="sm">
                              Delete
                            </Button>
                          }
                        />
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}

          {unbudgeted.length > 0 && (
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Not budgeted yet</CardTitle>
                  <p className="ui-card-description">
                    Expense categories without a limit this month. Their spending is not capped.
                  </p>
                </div>
              </CardHeader>
              <CardContent>
                <div className="ui-chip-row">
                  {unbudgeted.map((category) => (
                    <Badge key={category.id} variant="outline">
                      {category.name}
                    </Badge>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}

      <Dialog
        open={formOpen}
        onOpenChange={(open) => {
          setFormOpen(open);
          if (!open) setEditing(null);
        }}
      >
        <DialogContent>
          <form onSubmit={handleSubmit((values) => saveMutation.mutate(values))} noValidate>
            <DialogHeader>
              <DialogTitle>{editing ? "Edit budget" : "New budget"}</DialogTitle>
              <DialogDescription>
                Limits apply to {formatMonth(`${month}-01`)}. Spend is computed from your ledger,
                never entered by hand.
              </DialogDescription>
            </DialogHeader>

            <div className="form-grid ui-dialog-form">
              <FormField
                label="Category"
                htmlFor="budget-category"
                required
                error={errors.category_id?.message}
                className="ui-span-2"
              >
                <Select id="budget-category" disabled={Boolean(editing)} {...register("category_id")}>
                  <option value="">Select an expense category</option>
                  {categoryChoices.map((category) => (
                    <option key={category.id} value={category.id}>
                      {category.name}
                    </option>
                  ))}
                </Select>
              </FormField>
              <FormField
                label="Monthly limit (INR)"
                htmlFor="budget-limit"
                required
                error={errors.limit_amount?.message}
                className="ui-span-2"
              >
                <Input
                  id="budget-limit"
                  type="number"
                  step="0.0001"
                  min="0"
                  inputMode="decimal"
                  {...register("limit_amount")}
                />
              </FormField>
            </div>

            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setFormOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Saving…" : editing ? "Save changes" : "Create budget"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
