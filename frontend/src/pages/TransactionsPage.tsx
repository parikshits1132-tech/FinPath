import { zodResolver } from "@hookform/resolvers/zod";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { ArrowLeftRight, Download, Plus, RotateCcw, Trash2, TrendingDown, TrendingUp, Wallet } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useForm } from "react-hook-form";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";

import { api } from "../api";
import { TransactionActivityHeatmap } from "../components/charts/transaction-activity-heatmap";
import { DataTable } from "../components/tables/data-table";
import { ConfirmationDialog } from "../components/shared/confirmation-dialog";
import { DateRangeFilter } from "../components/shared/date-range-filter";
import { PageHeader } from "../components/shared/page-header";
import { TransactionSummaryCard } from "../components/shared/transaction-summary-card";
import { TransactionTabs, type TransactionTab } from "../components/shared/transaction-tabs";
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
import { ErrorState, LoadingState } from "../components/ui/states";
import { currentMonth, formatDate, formatMoney, monthEnd, monthStart } from "../lib/format";
import type { Account, Category, Transaction, TransactionList } from "../types";

const PAGE_SIZE = 25;

const transactionSchema = z.object({
  account_id: z.string().min(1, "Choose an account"),
  transaction_date: z.string().min(1, "Choose a date"),
  direction: z.enum(["debit", "credit"]),
  amount: z
    .string()
    .min(1, "Enter an amount")
    .refine((value) => Number(value) > 0, "Amount must be greater than zero"),
  description: z.string().trim().min(1, "Add a short description").max(1000),
  reference_number: z.string().max(200).optional(),
  category_id: z.string().optional(),
});

type FormValues = z.infer<typeof transactionSchema>;

interface Filters {
  month: string;
  accountId: string;
  categoryId: string;
  direction: string;
  transfer: string;
  search: string;
}

const emptyFilters: Filters = {
  month: currentMonth(),
  accountId: "",
  categoryId: "",
  direction: "",
  transfer: "",
  search: "",
};

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

const defaultForm: FormValues = {
  account_id: "",
  transaction_date: today(),
  direction: "debit",
  amount: "",
  description: "",
  reference_number: "",
  category_id: "",
};

export default function TransactionsPage() {
  const queryClient = useQueryClient();
  const [searchParams, setSearchParams] = useSearchParams();
  const createOpen = searchParams.get("new") === "1";
  const initialSearch = searchParams.get("search") ?? "";
  const [filters, setFilters] = useState<Filters>({ ...emptyFilters, search: initialSearch });
  const [applied, setApplied] = useState<Filters>({ ...emptyFilters, search: initialSearch });
  const [page, setPage] = useState(0);
  const [activeTab, setActiveTab] = useState<TransactionTab>("all");

  useEffect(() => {
    const querySearch = searchParams.get("search") ?? "";
    if (querySearch) {
      setFilters((prev) => ({ ...prev, search: querySearch }));
      setApplied((prev) => ({ ...prev, search: querySearch }));
      setPage(0);
    }
  }, [searchParams]);

  const accountsQuery = useQuery({
    queryKey: ["accounts", "active"],
    queryFn: () => api.get<Account[]>("/accounts?include_inactive=false"),
  });
  const categoriesQuery = useQuery({
    queryKey: ["categories"],
    queryFn: () => api.get<Category[]>("/categories"),
  });

  const accounts = accountsQuery.data ?? [];
  const categories = categoriesQuery.data ?? [];

  const listQuery = useQuery({
    queryKey: ["transactions", "ledger", applied, page],
    queryFn: () => {
      const params = new URLSearchParams({
        date_from: monthStart(applied.month),
        date_to: monthEnd(applied.month),
        limit: String(PAGE_SIZE),
        offset: String(page * PAGE_SIZE),
      });
      if (applied.accountId) params.set("account_id", applied.accountId);
      if (applied.categoryId) params.set("category_id", applied.categoryId);
      if (applied.direction) params.set("direction", applied.direction);
      if (applied.transfer) params.set("is_transfer", applied.transfer);
      if (applied.search.trim()) params.set("search", applied.search.trim());
      return api.get<TransactionList>(`/transactions?${params.toString()}`);
    },
    placeholderData: keepPreviousData,
  });
  const activityQuery = useQuery({
    queryKey: ["transactions", "activity-heatmap", applied],
    queryFn: async () => {
      const allTransactions: Transaction[] = [];
      let offset = 0;
      let total = Number.POSITIVE_INFINITY;

      while (offset < total) {
        const params = new URLSearchParams({
          date_from: monthStart(applied.month),
          date_to: monthEnd(applied.month),
          limit: "200",
          offset: String(offset),
        });
        if (applied.accountId) params.set("account_id", applied.accountId);
        if (applied.categoryId) params.set("category_id", applied.categoryId);
        if (applied.direction) params.set("direction", applied.direction);
        if (applied.transfer) params.set("is_transfer", applied.transfer);
        if (applied.search.trim()) params.set("search", applied.search.trim());

        const pageResult = await api.get<TransactionList>(`/transactions?${params.toString()}`);
        allTransactions.push(...pageResult.items);
        total = pageResult.total;
        if (pageResult.items.length === 0) break;
        offset += pageResult.items.length;
      }

      return allTransactions;
    },
  });

  const createMutation = useMutation({
    mutationFn: (values: FormValues) =>
      api.post<Transaction>("/transactions", {
        account_id: values.account_id,
        transaction_date: values.transaction_date,
        direction: values.direction,
        amount: Number(values.amount).toFixed(4),
        description: values.description.trim(),
        reference_number: values.reference_number?.trim() || null,
        category_id: values.category_id || null,
      }),
    onSuccess: () => {
      toast.success("Transaction recorded", {
        description: "Your ledger and cash-flow totals were refreshed.",
      });
      invalidateFinancialData();
      reset();
      setCreateOpen(false);
      setPage(0);
    },
    onError: (error) => {
      toast.error("Could not add transaction", {
        description: error instanceof Error ? error.message : "Please review the form and try again.",
      });
    },
  });

  const categoryMutation = useMutation({
    mutationFn: ({ id, categoryId }: { id: string; categoryId: string | null }) =>
      api.patch<Transaction>(`/transactions/${id}`, { category_id: categoryId }),
    onSuccess: () => {
      invalidateFinancialData();
      toast.success("Category updated");
    },
    onError: (error) => {
      toast.error("Could not update category", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const transferMutation = useMutation({
    mutationFn: ({ id, isTransfer }: { id: string; isTransfer: boolean }) =>
      api.patch<Transaction>(`/transactions/${id}`, { is_transfer: isTransfer }),
    onSuccess: () => {
      invalidateFinancialData();
      toast.success("Transfer flag updated");
    },
    onError: (error) => {
      toast.error("Could not update transfer flag", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/transactions/${id}`),
    onSuccess: () => {
      invalidateFinancialData();
      toast.success("Transaction deleted");
    },
    onError: (error) => {
      toast.error("Could not delete transaction", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  function invalidateFinancialData() {
    for (const key of [
      ["transactions"],
      ["cash-flow"],
      ["analytics"],
      ["budgets"],
      ["insights"],
      ["net-worth"],
      ["accounts"],
      ["goals"],
    ]) {
      void queryClient.invalidateQueries({ queryKey: key });
    }
  }

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(transactionSchema),
    defaultValues: defaultForm,
  });

  function setCreateOpen(open: boolean) {
    const next = new URLSearchParams(searchParams);
    if (open) next.set("new", "1");
    else next.delete("new");
    setSearchParams(next, { replace: true });
    if (open) reset({ ...defaultForm, transaction_date: today() });
  }

  function applyFilters(event: FormEvent) {
    event.preventDefault();
    setPage(0);
    setApplied({ ...filters });
  }

  function resetFilters() {
    const next = { ...emptyFilters, month: filters.month };
    setFilters(next);
    setApplied(next);
    setActiveTab("all");
    setPage(0);
  }

  function changeTransactionTab(tab: TransactionTab) {
    setActiveTab(tab);
    setPage(0);
    setFilters((previous) => {
      const next = {
        ...previous,
        direction: tab === "income" ? "credit" : tab === "spending" ? "debit" : "",
        transfer: tab === "transfers" ? "true" : tab === "all" ? "" : "false",
      };
      setApplied(next);
      return next;
    });
  }

  const groupedCategories = useMemo(
    () => ({
      expense: categories.filter((category) => category.kind === "expense"),
      income: categories.filter((category) => category.kind === "income"),
      transfer: categories.filter((category) => category.kind === "transfer"),
    }),
    [categories],
  );

  const categoryOptions = useMemo(
    () => (
      <>
        <option value="">Uncategorised</option>
        {(["expense", "income", "transfer"] as const).map((kind) =>
          groupedCategories[kind].length > 0 ? (
            <optgroup
              key={kind}
              label={kind === "expense" ? "Expenses" : kind === "income" ? "Income" : "Transfers"}
            >
              {groupedCategories[kind].map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </optgroup>
          ) : null,
        )}
      </>
    ),
    [groupedCategories],
  );

  const columns = useMemo<ColumnDef<Transaction, any>[]>(
    () => [
      {
        accessorKey: "transaction_date",
        header: "Date",
        cell: ({ row }) => <span className="nowrap">{formatDate(row.original.transaction_date)}</span>,
      },
      {
        accessorKey: "description_clean",
        header: "Description",
        cell: ({ row }) => (
          <div className="ui-table-description">
            <strong>{row.original.description_clean}</strong>
            <small>
              {row.original.description_raw !== row.original.description_clean
                ? row.original.description_raw
                : row.original.reference_number ?? "—"}
            </small>
          </div>
        ),
      },
      {
        accessorKey: "account_name",
        header: "Account",
        cell: ({ row }) => <span className="nowrap">{row.original.account_name}</span>,
      },
      {
        id: "category",
        header: "Category",
        enableSorting: false,
        cell: ({ row }) => (
          <div className="ui-table-category">
            <Select
              className="select-inline"
              value={row.original.category_id ?? ""}
              aria-label={`Category for ${row.original.description_clean}`}
              onChange={(event) =>
                categoryMutation.mutate({
                  id: row.original.id,
                  categoryId: event.target.value || null,
                })
              }
            >
              {categoryOptions}
            </Select>
            <span className={`source source-${row.original.categorisation_source}`}>
              {row.original.categorisation_source}
            </span>
          </div>
        ),
      },
      {
        accessorKey: "is_transfer",
        header: "Type",
        cell: ({ row }) => (
          <Button
            variant="ghost"
            size="sm"
            className={row.original.is_transfer ? "ui-toggle-on" : "ui-toggle-off"}
            onClick={() =>
              transferMutation.mutate({
                id: row.original.id,
                isTransfer: !row.original.is_transfer,
              })
            }
            title="Toggle the self-transfer flag"
          >
            <ArrowLeftRight size={13} aria-hidden="true" />
            {row.original.is_transfer ? "Transfer" : "Spend"}
          </Button>
        ),
      },
      {
        accessorKey: "amount",
        header: "Amount",
        cell: ({ row }) => (
          <span
            className={`nowrap ${row.original.direction === "credit" ? "amount-credit" : "amount-debit"}`}
          >
            {row.original.direction === "credit" ? "+" : "−"}
            {formatMoney(row.original.amount)}
          </span>
        ),
        meta: { align: "right" },
      },
      {
        id: "actions",
        header: "",
        enableSorting: false,
        cell: ({ row }) => (
          <ConfirmationDialog
            title="Delete this transaction?"
            description={`${row.original.description_clean} · ${formatMoney(row.original.amount)} will be removed from your ledger. A linked transfer counterpart is unlinked first.`}
            confirmLabel="Delete"
            destructive
            onConfirm={async () => {
              try {
                await deleteMutation.mutateAsync(row.original.id);
              } catch {
                // The mutation's onError handler already surfaced the failure.
              }
            }}
            trigger={
              <Button variant="ghost" size="icon" aria-label="Delete transaction">
                <Trash2 size={15} aria-hidden="true" />
              </Button>
            }
          />
        ),
      },
    ],
    [categoryOptions, categoryMutation, transferMutation, deleteMutation],
  );

  const data = listQuery.data;
  const items = data?.items ?? [];
  const total = data?.total ?? 0;

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Money"
        title="Every rupee, accounted for"
        description="Search, filter and categorise your ledger. Transfers are excluded from income, spending and budgets — but they still move account balances."
        actions={
          <>
            <Button
              variant="outline"
              onClick={() =>
                void api
                  .download("/exports/transactions.csv", "finpath-transactions.csv")
                  .then(() => toast.success("Export ready", { description: "Transactions CSV" }))
                  .catch((error: unknown) =>
                    toast.error("Export failed", {
                      description: error instanceof Error ? error.message : "Try again",
                    }),
                  )
              }
            >
              <Download size={15} aria-hidden="true" />
              Export CSV
            </Button>
            <Button onClick={() => setCreateOpen(true)}>
              <Plus size={15} aria-hidden="true" />
              Add transaction
            </Button>
          </>
        }
      />

      <section className="ui-metric-grid" aria-label="Ledger totals">
        <TransactionSummaryCard
          label="Income"
          value={formatMoney(data?.credits ?? "0")}
          hint="Transfers excluded"
          icon={TrendingUp}
          tone="positive"
        />
        <TransactionSummaryCard
          label="Spending"
          value={formatMoney(data?.debits ?? "0")}
          hint="Transfers excluded"
          icon={TrendingDown}
          tone="negative"
        />
        <TransactionSummaryCard
          label="Net cash flow"
          value={formatMoney(data?.net ?? "0")}
          hint="For the active filters"
          icon={Wallet}
        />
        <TransactionSummaryCard
          label="Transfers"
          value={formatMoney(data?.transfers ?? "0")}
          hint="Reported, never counted"
          icon={ArrowLeftRight}
        />
      </section>

      <TransactionTabs value={activeTab} onChange={changeTransactionTab} />

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Daily activity</CardTitle>
            <p className="ui-card-description">
              Counts use all ledger pages matching the active month and filters.
            </p>
          </div>
        </CardHeader>
        <CardContent>
          <TransactionActivityHeatmap
            month={applied.month}
            transactions={activityQuery.data ?? []}
            isLoading={activityQuery.isLoading}
            isError={activityQuery.isError}
            onRetry={() => void activityQuery.refetch()}
          />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Filters</CardTitle>
            <p className="ui-card-description">
              Narrow the ledger by month, account, category, direction or transfer status.
            </p>
          </div>
        </CardHeader>
        <CardContent>
          <form className="filters" onSubmit={applyFilters}>
            <DateRangeFilter
              value={filters.month}
              onChange={(month) => setFilters({ ...filters, month })}
              label="Month"
              required
            />
            <label className="ui-form-field">
              <span className="ui-form-label">Account</span>
              <Select
                value={filters.accountId}
                onChange={(event) => setFilters({ ...filters, accountId: event.target.value })}
              >
                <option value="">All accounts</option>
                {accounts.map((account) => (
                  <option key={account.id} value={account.id}>
                    {account.name}
                  </option>
                ))}
              </Select>
            </label>
            <label className="ui-form-field">
              <span className="ui-form-label">Category</span>
              <Select
                value={filters.categoryId}
                onChange={(event) => setFilters({ ...filters, categoryId: event.target.value })}
              >
                <option value="">All categories</option>
                {categories.map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                  </option>
                ))}
              </Select>
            </label>
            <label className="ui-form-field">
              <span className="ui-form-label">Direction</span>
              <Select
                value={filters.direction}
                onChange={(event) => setFilters({ ...filters, direction: event.target.value })}
              >
                <option value="">Both</option>
                <option value="credit">Credit</option>
                <option value="debit">Debit</option>
              </Select>
            </label>
            <label className="ui-form-field">
              <span className="ui-form-label">Transfers</span>
              <Select
                value={filters.transfer}
                onChange={(event) => setFilters({ ...filters, transfer: event.target.value })}
              >
                <option value="">Include</option>
                <option value="false">Exclude transfers</option>
                <option value="true">Only transfers</option>
              </Select>
            </label>
            <label className="ui-form-field ui-filter-search">
              <span className="ui-form-label">Search</span>
              <Input
                value={filters.search}
                onChange={(event) => setFilters({ ...filters, search: event.target.value })}
                placeholder="Description or reference"
                maxLength={200}
              />
            </label>
            <div className="filters-actions">
              <Button type="submit">Apply</Button>
              <Button type="button" variant="ghost" onClick={resetFilters}>
                <RotateCcw size={14} aria-hidden="true" />
                Reset
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle>Transactions</CardTitle>
            <p className="ui-card-description">
              Sorted by date within the active filters. Transfers can be reclassified inline.
            </p>
          </div>
        </CardHeader>
        <CardContent>
          {listQuery.isLoading ? (
            <LoadingState label="Loading transactions" rows={3} />
          ) : listQuery.isError ? (
            <ErrorState
              message={
                listQuery.error instanceof Error
                  ? listQuery.error.message
                  : "Could not load transactions"
              }
              onRetry={() => void listQuery.refetch()}
            />
          ) : (
            <>
              <DataTable
                columns={columns}
                data={items}
                getRowId={(row) => row.id}
                enableSearch={false}
                showPagination={false}
                initialPageSize={PAGE_SIZE}
                emptyTitle="No transactions found"
                emptyDescription="Try another month, clear a filter, or import a bank statement."
              />
              <div className="ui-datatable-footer">
                <small>
                  {total === 0
                    ? "No results"
                    : `${page * PAGE_SIZE + 1}–${page * PAGE_SIZE + items.length} of ${total}`}
                </small>
                <div className="ui-datatable-pages">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={page === 0}
                    onClick={() => setPage((value) => Math.max(0, value - 1))}
                  >
                    Previous
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={(page + 1) * PAGE_SIZE >= total}
                    onClick={() => setPage((value) => value + 1)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </CardContent>
      </Card>

      <Dialog open={createOpen} onOpenChange={setCreateOpen}>
        <DialogContent>
          <form onSubmit={handleSubmit((values) => createMutation.mutate(values))} noValidate>
            <DialogHeader>
              <DialogTitle>Record a transaction</DialogTitle>
              <DialogDescription>
                Add a ledger entry manually. Fingerprints are allocated automatically so imported
                rows are never duplicated.
              </DialogDescription>
            </DialogHeader>

            <div className="form-grid ui-dialog-form">
              <FormField
                label="Account"
                htmlFor="tx-account"
                required
                error={errors.account_id?.message}
              >
                <Select id="tx-account" {...register("account_id")}>
                  <option value="">Choose an account</option>
                  {accounts.map((account) => (
                    <option key={account.id} value={account.id}>
                      {account.name}
                    </option>
                  ))}
                </Select>
              </FormField>

              <FormField
                label="Date"
                htmlFor="tx-date"
                required
                error={errors.transaction_date?.message}
              >
                <Input id="tx-date" type="date" {...register("transaction_date")} />
              </FormField>

              <FormField
                label="Direction"
                htmlFor="tx-direction"
                required
                error={errors.direction?.message}
              >
                <Select id="tx-direction" {...register("direction")}>
                  <option value="debit">Money out (debit)</option>
                  <option value="credit">Money in (credit)</option>
                </Select>
              </FormField>

              <FormField
                label="Amount (INR)"
                htmlFor="tx-amount"
                required
                error={errors.amount?.message}
              >
                <Input
                  id="tx-amount"
                  type="number"
                  min="0.01"
                  step="0.01"
                  inputMode="decimal"
                  placeholder="0.00"
                  {...register("amount")}
                />
              </FormField>

              <TextField
                label="Description"
                placeholder="e.g. Grocery run"
                required
                error={errors.description?.message}
                fieldClassName="ui-span-2"
                {...register("description")}
              />

              <FormField
                label="Category"
                htmlFor="tx-category"
                error={errors.category_id?.message}
              >
                <Select id="tx-category" {...register("category_id")}>
                  {categoryOptions}
                </Select>
              </FormField>

              <TextField
                label="Reference"
                placeholder="Optional cheque / UPI reference"
                error={errors.reference_number?.message}
                {...register("reference_number")}
              />
            </div>

            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setCreateOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={isSubmitting || createMutation.isPending}>
                {createMutation.isPending ? "Saving…" : "Save transaction"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
