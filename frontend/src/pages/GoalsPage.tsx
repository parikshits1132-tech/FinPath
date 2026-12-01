import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Plus, Target, Trophy } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { api } from "../api";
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
import { FormField, TextField } from "../components/ui/form-field";
import { Input, Select } from "../components/ui/input";
import { Progress } from "../components/ui/feedback";
import { EmptyState, ErrorState, MetricSkeleton } from "../components/ui/states";
import { formatDate, formatMoney, formatPercent } from "../lib/format";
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

const goalSchema = z.object({
  name: z.string().trim().min(1, "Name the goal").max(120),
  goal_type: z.enum([
    "emergency_fund",
    "savings",
    "retirement",
    "education",
    "home_purchase",
    "debt_repayment",
    "other",
  ]),
  target_amount: z
    .string()
    .min(1, "Enter a target amount")
    .refine((value) => Number(value) > 0, "Target must be greater than zero"),
  current_amount: z
    .string()
    .refine((value) => Number(value) >= 0, "Saved amount cannot be negative"),
  monthly_contribution: z
    .string()
    .refine((value) => Number(value) >= 0, "Contribution cannot be negative"),
  target_date: z.string().optional(),
  notes: z.string().max(1000).optional(),
});

type GoalForm = z.infer<typeof goalSchema>;

const EMPTY_FORM: GoalForm = {
  name: "",
  goal_type: "savings",
  target_amount: "",
  current_amount: "0",
  monthly_contribution: "0",
  target_date: "",
  notes: "",
};

function toPayload(form: GoalForm) {
  return {
    name: form.name.trim(),
    goal_type: form.goal_type,
    target_amount: form.target_amount,
    current_amount: form.current_amount || "0",
    monthly_contribution: form.monthly_contribution || "0",
    target_date: form.target_date || null,
    notes: form.notes?.trim() || null,
  };
}

export default function GoalsPage() {
  const queryClient = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);

  const goalsQuery = useQuery({
    queryKey: ["goals"],
    queryFn: () => api.get<Goal[]>("/goals"),
  });

  const { register, handleSubmit, reset, formState: { errors } } = useForm<GoalForm>({
    resolver: zodResolver(goalSchema),
    defaultValues: EMPTY_FORM,
  });

  const saveMutation = useMutation({
    mutationFn: (values: GoalForm) =>
      editingId
        ? api.patch<Goal>(`/goals/${editingId}`, toPayload(values))
        : api.post<Goal>("/goals", toPayload(values)),
    onSuccess: () => {
      toast.success(editingId ? "Goal updated" : "Goal created");
      void queryClient.invalidateQueries({ queryKey: ["goals"] });
      setFormOpen(false);
      setEditingId(null);
      reset(EMPTY_FORM);
    },
    onError: (error) => {
      toast.error("Could not save goal", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (goal: Goal) => api.delete(`/goals/${goal.id}`),
    onSuccess: () => {
      toast.success("Goal deleted");
      void queryClient.invalidateQueries({ queryKey: ["goals"] });
    },
    onError: (error) => {
      toast.error("Could not delete goal", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const goals = goalsQuery.data ?? [];
  const target = goals.reduce((sum, goal) => sum + Number(goal.target_amount), 0);
  const saved = goals.reduce((sum, goal) => sum + Number(goal.current_amount), 0);
  const completed = goals.filter((goal) => goal.is_complete).length;
  const overall = target > 0 ? Math.min(100, (saved / target) * 100) : 0;

  function openCreate() {
    setEditingId(null);
    reset(EMPTY_FORM);
    setFormOpen(true);
  }

  function openEdit(goal: Goal) {
    setEditingId(goal.id);
    reset({
      name: goal.name,
      goal_type: goal.goal_type,
      target_amount: goal.target_amount,
      current_amount: goal.current_amount,
      monthly_contribution: goal.monthly_contribution,
      target_date: goal.target_date ?? "",
      notes: goal.notes ?? "",
    });
    setFormOpen(true);
  }

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Plan & grow"
        title="Financial goals"
        description="Track savings targets and see a deterministic completion estimate from your current monthly contribution. Estimates assume no investment return."
        actions={
          <Button onClick={openCreate}>
            <Plus size={15} aria-hidden="true" />
            New goal
          </Button>
        }
      />

      {goalsQuery.isError ? (
        <ErrorState
          message={
            goalsQuery.error instanceof Error ? goalsQuery.error.message : "Could not load goals"
          }
          onRetry={() => void goalsQuery.refetch()}
        />
      ) : goalsQuery.isLoading ? (
        <MetricSkeleton />
      ) : (
        <>
          <section className="ui-metric-grid" aria-label="Goal summary">
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Total target</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <Target size={17} />
                </span>
              </div>
              <div className="ui-metric-value">{formatMoney(target)}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">{goals.length} goals tracked</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Saved so far</span>
              </div>
              <div className="ui-metric-value">{formatMoney(saved)}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">{formatPercent(overall)} of all targets</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Overall progress</span>
              </div>
              <div className="ui-metric-value">{formatPercent(overall)}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">Across every active goal</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Completed</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <Trophy size={17} />
                </span>
              </div>
              <div className="ui-metric-value">{completed}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">
                  {goals.length === 0 ? "Create your first goal" : "Targets fully funded"}
                </span>
              </div>
            </article>
          </section>

          {goals.length === 0 ? (
            <EmptyState
              icon={<Target size={22} />}
              title="No goals yet"
              description="Create a savings target to track progress and see a projected completion date."
              action={<Button onClick={openCreate}>Create a goal</Button>}
            />
          ) : (
            <div className="ui-module-grid">
              {goals.map((goal) => {
                const percent = Math.max(0, Math.min(100, goal.progress_percent));
                const typeLabel =
                  GOAL_TYPES.find((type) => type.value === goal.goal_type)?.label ?? goal.goal_type;
                return (
                  <Card key={goal.id}>
                    <CardHeader>
                      <div>
                        <CardTitle>{goal.name}</CardTitle>
                        <p className="ui-card-description">
                          {typeLabel} · {formatMoney(goal.current_amount)} of{" "}
                          {formatMoney(goal.target_amount)}
                        </p>
                      </div>
                      <Badge variant={goal.is_complete ? "success" : "primary"}>
                        {goal.is_complete ? "Complete" : formatPercent(percent)}
                      </Badge>
                    </CardHeader>
                    <CardContent>
                      <Progress value={percent} tone={goal.is_complete ? "success" : "primary"} />
                      <dl className="ui-detail-list ui-budget-detail">
                        <div>
                          <dt>Remaining</dt>
                          <dd>{formatMoney(goal.remaining_amount)}</dd>
                        </div>
                        <div>
                          <dt>Monthly contribution</dt>
                          <dd>{formatMoney(goal.monthly_contribution)}</dd>
                        </div>
                        <div>
                          <dt>Projection</dt>
                          <dd>
                            {goal.is_complete ? (
                              "Target reached"
                            ) : goal.projected_completion_date ? (
                              <span className="ui-inline-icon">
                                <CalendarClock size={14} aria-hidden="true" />
                                {formatDate(goal.projected_completion_date)}
                              </span>
                            ) : (
                              "Add a monthly contribution"
                            )}
                          </dd>
                        </div>
                        {goal.target_date && (
                          <div>
                            <dt>Chosen target date</dt>
                            <dd>{formatDate(goal.target_date)}</dd>
                          </div>
                        )}
                      </dl>
                      {goal.notes && <p className="ui-muted">{goal.notes}</p>}
                      <p className="ui-chart-footnote">
                        Projection assumes a flat monthly contribution and no investment return.
                      </p>
                      <div className="ui-inline-actions">
                        <Button variant="outline" size="sm" onClick={() => openEdit(goal)}>
                          Edit
                        </Button>
                        <ConfirmationDialog
                          title="Delete this goal?"
                          description={`${goal.name} and its projection will be removed. Your transactions are not affected.`}
                          confirmLabel="Delete"
                          destructive
                          onConfirm={async () => {
                            try {
                              await deleteMutation.mutateAsync(goal);
                            } catch {
                              // onError already surfaced the failure.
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
        </>
      )}

      <Dialog
        open={formOpen}
        onOpenChange={(open) => {
          setFormOpen(open);
          if (!open) setEditingId(null);
        }}
      >
        <DialogContent>
          <form onSubmit={handleSubmit((values) => saveMutation.mutate(values))} noValidate>
            <DialogHeader>
              <DialogTitle>{editingId ? "Edit goal" : "New goal"}</DialogTitle>
              <DialogDescription>
                Progress is derived from the amounts you record. Nothing is invested or projected
                beyond a flat monthly contribution.
              </DialogDescription>
            </DialogHeader>

            <div className="form-grid ui-dialog-form">
              <TextField
                label="Goal name"
                placeholder="Emergency fund"
                required
                error={errors.name?.message}
                fieldClassName="ui-span-2"
                {...register("name")}
              />
              <FormField label="Type" htmlFor="goal-type" required error={errors.goal_type?.message}>
                <Select id="goal-type" {...register("goal_type")}>
                  {GOAL_TYPES.map((type) => (
                    <option key={type.value} value={type.value}>
                      {type.label}
                    </option>
                  ))}
                </Select>
              </FormField>
              <TextField
                label="Target amount (INR)"
                type="number"
                min="0.0001"
                step="0.0001"
                required
                error={errors.target_amount?.message}
                {...register("target_amount")}
              />
              <TextField
                label="Saved so far (INR)"
                type="number"
                min="0"
                step="0.0001"
                error={errors.current_amount?.message}
                {...register("current_amount")}
              />
              <TextField
                label="Monthly contribution (INR)"
                type="number"
                min="0"
                step="0.0001"
                hint="Used for the completion estimate."
                error={errors.monthly_contribution?.message}
                {...register("monthly_contribution")}
              />
              <FormField
                label="Target date (optional)"
                htmlFor="goal-target-date"
                error={errors.target_date?.message}
              >
                <Input id="goal-target-date" type="date" {...register("target_date")} />
              </FormField>
              <TextField
                label="Notes"
                placeholder="Optional context"
                error={errors.notes?.message}
                fieldClassName="ui-span-2"
                {...register("notes")}
              />
            </div>

            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setFormOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Saving…" : editingId ? "Save changes" : "Create goal"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
