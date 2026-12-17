import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Banknote, CreditCard, Landmark, Plus, Smartphone, Wallet } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { ApiError, api } from "../api";
import { ChartSurface } from "../components/charts/chart-surface";
import { ConfirmationDialog } from "../components/shared/confirmation-dialog";
import { PageHeader } from "../components/shared/page-header";
import { RecordImportCard } from "../components/shared/record-import";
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
import { EmptyState, ErrorState, LoadingState, MetricSkeleton } from "../components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { formatDate, formatMoney } from "../lib/format";
import type { Account, AccountType, DashboardOverview } from "../types";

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

const accountSchema = z.object({
  name: z.string().trim().min(1, "Give the account a name").max(120),
  account_type: z.enum(["savings", "checking", "credit_card", "cash", "wallet"]),
  institution_name: z.string().max(160).optional(),
  masked_account_number: z.string().max(32).optional(),
  opening_balance: z
    .string()
    .min(1, "Enter the opening balance")
    .refine((value) => !Number.isNaN(Number(value)), "Use a valid number"),
  opening_balance_date: z.string().min(1, "Choose the opening date"),
});

type AccountForm = z.infer<typeof accountSchema>;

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

function accountTypeIcon(accountType: AccountType) {
  if (accountType === "credit_card") return CreditCard;
  if (accountType === "wallet") return Wallet;
  if (accountType === "cash") return Banknote;
  if (accountType === "checking") return Smartphone;
  return Landmark;
}

export default function AccountsPage() {
  const queryClient = useQueryClient();
  const [accountTab, setAccountTab] = useState("all");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Account | null>(null);
  const [forceDeletePrompt, setForceDeletePrompt] = useState<{
    account: Account;
    message: string;
  } | null>(null);
  const [shiftAcknowledged, setShiftAcknowledged] = useState(false);
  const [shiftError, setShiftError] = useState<string | null>(null);

  const accountsQuery = useQuery({
    queryKey: ["accounts", "all"],
    queryFn: () => api.get<Account[]>("/accounts"),
  });
  const overviewQuery = useQuery({
    queryKey: ["dashboard", "overview", "accounts"],
    queryFn: () => api.get<DashboardOverview>("/dashboard/overview"),
  });

  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors },
  } = useForm<AccountForm>({
    resolver: zodResolver(accountSchema),
    defaultValues: emptyForm,
  });

  // The API rejects opening-balance shifts unless they are confirmed, so the
  // form asks for that confirmation before the request is ever sent.
  const watchedOpeningBalance = watch("opening_balance");
  const watchedOpeningDate = watch("opening_balance_date");
  const openingShifted =
    editing !== null &&
    (watchedOpeningBalance !== editing.opening_balance ||
      watchedOpeningDate !== editing.opening_balance_date);

  function invalidateAccounts() {
    for (const key of [["accounts"], ["net-worth"], ["analytics"], ["insights"], ["dashboard"]]) {
      void queryClient.invalidateQueries({ queryKey: key });
    }
  }

  const saveMutation = useMutation({
    mutationFn: (values: AccountForm) => {
      const shifted =
        editing !== null &&
        (values.opening_balance !== editing.opening_balance ||
          values.opening_balance_date !== editing.opening_balance_date);
      const payload = {
        name: values.name.trim(),
        account_type: values.account_type,
        institution_name: values.institution_name?.trim() || null,
        masked_account_number: values.masked_account_number?.trim() || null,
        opening_balance: values.opening_balance,
        opening_balance_date: values.opening_balance_date,
        ...(shifted ? { confirm_opening_balance: true } : {}),
      };
      return editing
        ? api.patch<Account>(`/accounts/${editing.id}`, payload)
        : api.post<Account>("/accounts", payload);
    },
    onSuccess: () => {
      toast.success(editing ? "Account updated" : "Account added");
      invalidateAccounts();
      setFormOpen(false);
      setEditing(null);
      reset(emptyForm);
    },
    onError: (error) => {
      toast.error("Could not save account", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const archiveMutation = useMutation({
    mutationFn: (account: Account) =>
      api.patch<Account>(`/accounts/${account.id}`, { is_active: !account.is_active }),
    onSuccess: (_, account) => {
      toast.success(account.is_active ? "Account archived" : "Account restored", {
        description: "Balances and imports keep their history.",
      });
      invalidateAccounts();
    },
    onError: (error) => {
      toast.error("Could not update account", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: ({ id, force }: { id: string; force: boolean }) =>
      api.delete(`/accounts/${id}${force ? "?confirm_delete_transactions=true" : ""}`),
    onSuccess: () => {
      toast.success("Account deleted");
      invalidateAccounts();
    },
    onError: (error) => {
      toast.error("Could not delete account", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  function openCreate() {
    setEditing(null);
    setShiftAcknowledged(false);
    setShiftError(null);
    reset({ ...emptyForm, opening_balance_date: today() });
    setFormOpen(true);
  }

  function openEdit(account: Account) {
    setEditing(account);
    setShiftAcknowledged(false);
    setShiftError(null);
    reset({
      name: account.name,
      account_type: account.account_type,
      institution_name: account.institution_name ?? "",
      masked_account_number: account.masked_account_number ?? "",
      opening_balance: account.opening_balance,
      opening_balance_date: account.opening_balance_date,
    });
    setFormOpen(true);
  }

  async function removeAccount(account: Account) {
    try {
      await deleteMutation.mutateAsync({ id: account.id, force: false });
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        setForceDeletePrompt({ account, message: error.message });
        return;
      }
      // onError already reported the failure.
    }
  }

  const accounts = accountsQuery.data ?? [];
  const active = accounts.filter((account) => account.is_active);
  const cashAccounts = active.filter((account) => account.account_type !== "credit_card");
  const cardAccounts = active.filter((account) => account.account_type === "credit_card");
  const allCardAccounts = accounts.filter((account) => account.account_type === "credit_card");
  const overview = overviewQuery.data?.accounts;
  const cashTotal = Number(overview?.cash_and_bank_total ?? 0);
  const cardTotal = Number(overview?.credit_card_outstanding ?? 0);
  const bankAccounts = accounts.filter(
    (account) => account.account_type === "savings" || account.account_type === "checking",
  );
  const walletAccounts = accounts.filter((account) => account.account_type === "wallet");
  const accountTabs = [
    { value: "all", label: "All", accounts },
    { value: "banks", label: "Bank accounts", accounts: bankAccounts },
    { value: "cards", label: "Cards", accounts: allCardAccounts },
    { value: "wallets", label: "UPI & Wallets", accounts: walletAccounts },
  ];

  function renderAccountCards(items: Account[]) {
    if (items.length === 0) {
      return (
        <EmptyState
          title="No accounts in this group"
          description="Choose another account type or add an account to see it here."
        />
      );
    }

    return (
      <section className="account-grid" aria-label="Accounts">
        {items.map((account) => {
          const AccountIcon = accountTypeIcon(account.account_type);
          return (
            <article
              key={account.id}
              className={`ui-card account-card ${account.is_active ? "" : "account-card-inactive"}`}
            >
              <div className="account-top">
                <div className="account-identity">
                  <span className="account-type-icon" aria-hidden="true">
                    <AccountIcon size={20} />
                  </span>
                  <div className="account-name">
                    <h3>{account.name}</h3>
                    <small>{account.institution_name || "Institution not available"}</small>
                  </div>
                </div>
                <div className="account-badges">
                  <Badge variant={account.account_type === "credit_card" ? "info" : "neutral"}>
                    {typeLabels[account.account_type]}
                  </Badge>
                  {!account.is_active && <Badge variant="neutral">Archived</Badge>}
                </div>
              </div>
              <div className="account-balance">
                <span>Derived balance</span>
                <span
                  className={`money ${Number(account.derived_balance) < 0 ? "money-negative" : ""}`}
                >
                  {formatMoney(account.derived_balance)}
                </span>
              </div>
              <div className="account-meta">
                <span>{account.masked_account_number ?? "Identifier not available"}</span>
                <span>{account.transaction_count} transactions</span>
                <span>Opened {formatDate(account.opening_balance_date)}</span>
              </div>
              <div className="account-actions">
                <Button variant="outline" size="sm" onClick={() => openEdit(account)}>
                  Edit
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => archiveMutation.mutate(account)}
                  disabled={archiveMutation.isPending}
                >
                  <Archive size={14} aria-hidden="true" />
                  {account.is_active ? "Archive" : "Restore"}
                </Button>
                <ConfirmationDialog
                  title="Delete this account?"
                  description={`${account.name} will be removed. Accounts with transactions need a second confirmation. Archiving keeps history and hides the account from new imports.`}
                  confirmLabel="Delete"
                  destructive
                  onConfirm={async () => {
                    await removeAccount(account);
                  }}
                  trigger={
                    <Button variant="ghost" size="sm" className="account-delete-button">
                      Delete
                    </Button>
                  }
                />
              </div>
            </article>
          );
        })}
      </section>
    );
  }

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Money"
        title="Your money map"
        description="Balances are derived from the opening balance plus every credit and debit on the account. Credit cards live here as debt — never as a liability and an account at the same time."
        actions={
          <Button onClick={openCreate}>
            <Plus size={15} aria-hidden="true" />
            Add account
          </Button>
        }
      />

      {accountsQuery.isError ? (
        <ErrorState
          message={
            accountsQuery.error instanceof Error
              ? accountsQuery.error.message
              : "Could not load accounts"
          }
          onRetry={() => void accountsQuery.refetch()}
        />
      ) : accountsQuery.isLoading ? (
        <MetricSkeleton count={3} />
      ) : (
        <>
          <section className="ui-metric-grid" aria-label="Account summary">
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Cash &amp; bank</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <Landmark size={17} />
                </span>
              </div>
              <div className="ui-metric-value">{formatMoney(cashTotal)}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">{cashAccounts.length} active accounts</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Credit card balance</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <CreditCard size={17} />
                </span>
              </div>
              <div className="ui-metric-value">{formatMoney(cardTotal)}</div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">{cardAccounts.length} cards counted as debt</span>
              </div>
            </article>
            <article className="ui-metric">
              <div className="ui-metric-top">
                <span className="ui-metric-label">Transactions tracked</span>
                <span className="ui-metric-icon" aria-hidden="true">
                  <Wallet size={17} />
                </span>
              </div>
              <div className="ui-metric-value">
                {accounts.reduce((sum, account) => sum + account.transaction_count, 0)}
              </div>
              <div className="ui-metric-bottom">
                <span className="ui-metric-hint">Across all accounts</span>
              </div>
            </article>
          </section>

          <section className="account-balance-split-section" aria-label="Balance split">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Balance split</CardTitle>
                  <p className="ui-card-description">
                    Cash and bank balances compared with credit card debt.
                  </p>
                </div>
              </CardHeader>
              <CardContent>
                {overviewQuery.isLoading ? (
                  <LoadingState label="Loading account balance split" rows={1} />
                ) : overviewQuery.isError ? (
                  <ErrorState
                    message="Account balance split could not be loaded."
                    onRetry={() => void overviewQuery.refetch()}
                  />
                ) : Math.abs(cashTotal) + Math.abs(cardTotal) === 0 ? (
                  <EmptyState
                    title="No balances to compare"
                    description="Account balance values will appear here once they are available."
                  />
                ) : (
                  <ChartSurface
                    ariaLabel="Cash and bank balance compared with credit card debt"
                    className="account-balance-chart"
                  >
                    <div className="account-balance-bars">
                      {[
                        {
                          label: "Cash & bank",
                          amount: cashTotal,
                          color: "var(--chart-income)",
                        },
                        {
                          label: "Credit card debt",
                          amount: -Math.abs(cardTotal),
                          color: "var(--chart-expense)",
                        },
                      ].map((item) => {
                        const width =
                          (Math.abs(item.amount) / Math.max(Math.abs(cashTotal), Math.abs(cardTotal))) *
                          100;
                        return (
                          <div className="account-balance-row" key={item.label}>
                            <span>{item.label}</span>
                            <div
                              className="account-balance-track"
                              role="img"
                              aria-label={`${item.label}: ${formatMoney(item.amount)}`}
                            >
                              <span
                                style={{
                                  width: `${width}%`,
                                  background: item.color,
                                }}
                              />
                            </div>
                            <strong>{formatMoney(item.amount)}</strong>
                          </div>
                        );
                      })}
                    </div>
                  </ChartSurface>
                )}
              </CardContent>
            </Card>
          </section>

          {accounts.length === 0 ? (
            <EmptyState
              title="No accounts yet"
              description="Add your first bank account or credit card to start importing statements."
              action={<Button onClick={openCreate}>Add account</Button>}
            />
          ) : (
            <Tabs value={accountTab} onValueChange={setAccountTab}>
              <TabsList aria-label="Filter accounts">
                {accountTabs.map((tab) => (
                  <TabsTrigger key={tab.value} value={tab.value}>
                    {tab.label}
                    <span className="account-tab-count">{tab.accounts.length}</span>
                  </TabsTrigger>
                ))}
              </TabsList>
              <TabsContent value="all">{renderAccountCards(accounts)}</TabsContent>
              <TabsContent value="banks">{renderAccountCards(bankAccounts)}</TabsContent>
              <TabsContent value="cards">{renderAccountCards(allCardAccounts)}</TabsContent>
              <TabsContent value="wallets">{renderAccountCards(walletAccounts)}</TabsContent>
            </Tabs>
          )}

          <RecordImportCard
            dataset="balances"
            title="Import opening balances"
            description="Create accounts from a CSV or Excel list of opening balances. New accounts need an account type; rows that would change an existing account's opening balance are blocked until you confirm them. Nothing else about the account is touched."
            columns="Account Name, Account Type, Institution, Opening Balance, Opening Balance Date"
          />
        </>
      )}

      <Dialog
        open={formOpen}
        onOpenChange={(open) => {
          setFormOpen(open);
          if (!open) {
            setEditing(null);
            setShiftAcknowledged(false);
            setShiftError(null);
          }
        }}
      >
        <DialogContent>
          <form
            onSubmit={handleSubmit((values) => {
              if (openingShifted && !shiftAcknowledged) {
                setShiftError("Confirm the opening-balance change before saving.");
                return;
              }
              setShiftError(null);
              saveMutation.mutate(values);
            })}
            noValidate
          >
            <DialogHeader>
              <DialogTitle>{editing ? "Edit account" : "New account"}</DialogTitle>
              <DialogDescription>
                Opening balance and date anchor the derived balance. Changing them rewrites every
                balance shown for this account.
              </DialogDescription>
            </DialogHeader>

            <div className="form-grid ui-dialog-form">
              <TextField
                label="Name"
                placeholder="HDFC savings"
                required
                error={errors.name?.message}
                fieldClassName="ui-span-2"
                {...register("name")}
              />
              <FormField
                label="Account type"
                htmlFor="account-type"
                required
                error={errors.account_type?.message}
              >
                <Select id="account-type" {...register("account_type")}>
                  {accountTypes.map((type) => (
                    <option key={type.value} value={type.value}>
                      {type.label}
                    </option>
                  ))}
                </Select>
              </FormField>
              <TextField
                label="Institution"
                placeholder="HDFC Bank"
                error={errors.institution_name?.message}
                {...register("institution_name")}
              />
              <TextField
                label="Masked number"
                placeholder="XXXX1234"
                error={errors.masked_account_number?.message}
                {...register("masked_account_number")}
              />
              <TextField
                label="Opening balance (INR)"
                type="number"
                step="0.0001"
                required
                error={errors.opening_balance?.message}
                {...register("opening_balance")}
              />
              <FormField
                label="Opening balance date"
                htmlFor="account-opening-date"
                required
                error={errors.opening_balance_date?.message}
              >
                <Input id="account-opening-date" type="date" {...register("opening_balance_date")} />
              </FormField>

              {openingShifted && (
                <div className="ui-span-2">
                  <label className="ui-check">
                    <input
                      type="checkbox"
                      checked={shiftAcknowledged}
                      onChange={(event) => {
                        setShiftAcknowledged(event.target.checked);
                        if (event.target.checked) setShiftError(null);
                      }}
                    />
                    <span>
                      I understand this rewrites every derived balance shown for this account.
                    </span>
                  </label>
                  {shiftError && (
                    <p className="ui-form-error" role="alert">
                      {shiftError}
                    </p>
                  )}
                </div>
              )}
            </div>

            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setFormOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saveMutation.isPending}>
                {saveMutation.isPending ? "Saving…" : editing ? "Save changes" : "Create account"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog
        open={Boolean(forceDeletePrompt)}
        onOpenChange={(open) => {
          if (!open) setForceDeletePrompt(null);
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete account and transactions?</DialogTitle>
            <DialogDescription>
              {forceDeletePrompt?.message} Deleting{" "}
              <strong>{forceDeletePrompt?.account.name}</strong> permanently removes every
              transaction recorded in it.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button variant="outline" onClick={() => setForceDeletePrompt(null)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={deleteMutation.isPending}
              onClick={async () => {
                if (!forceDeletePrompt) return;
                try {
                  await deleteMutation.mutateAsync({
                    id: forceDeletePrompt.account.id,
                    force: true,
                  });
                  setForceDeletePrompt(null);
                } catch {
                  // onError already reported the failure.
                }
              }}
            >
              {deleteMutation.isPending ? "Deleting…" : "Delete permanently"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
