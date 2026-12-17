import {
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  CircleAlert,
  RefreshCw,
  Upload,
} from "lucide-react";
import { Link } from "react-router-dom";

import { formatDate, formatSignedMoney } from "../../lib/format";
import { cn } from "../../lib/cn";
import type { Account, Transaction } from "../../types";
import { CARD_BASE, FOCUS_RING } from "./helpers";

interface RecentTransactionsCardProps {
  accounts: Account[];
  accountFilter: string;
  onAccountFilterChange: (accountId: string) => void;
  transactions: Transaction[];
  loading: boolean;
  error: boolean;
  onRetry: () => void;
}

export function RecentTransactionsCard({
  accounts,
  accountFilter,
  onAccountFilterChange,
  transactions,
  loading,
  error,
  onRetry,
}: RecentTransactionsCardProps) {
  const selectedAccount = accounts.find((account) => account.id === accountFilter) ?? null;

  return (
    <article
      className={cn(
        CARD_BASE,
        "card-fade-rise md:col-span-8 lg:col-span-12 flex flex-col gap-gutter-md",
      )}
      style={{ animationDelay: "480ms" }}
      aria-labelledby="recent-transactions-title"
    >
      <header className="flex flex-wrap items-center justify-between gap-gutter-md">
        <div className="flex flex-col gap-0.5">
          <h2
            id="recent-transactions-title"
            className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface"
          >
            Recent transactions
          </h2>
          <p className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant">
            Latest ledger entries, transfers excluded from income and expense totals
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-gutter-sm">
          <label className="sr-only" htmlFor="recent-account-filter">
            Filter recent transactions by account
          </label>
          <select
            id="recent-account-filter"
            aria-label="Filter recent transactions by account"
            value={accountFilter}
            onChange={(event) => onAccountFilterChange(event.target.value)}
            className={cn(
              "min-h-target-min rounded-full bg-light-surface-container-lowest dark:bg-dark-surface-container-low border border-light-outline-variant dark:border-dark-outline-variant px-gutter-lg pr-8 font-label text-label-md text-light-on-surface dark:text-dark-on-surface shadow-sm",
              FOCUS_RING,
            )}
          >
            <option value="">All accounts</option>
            {accounts.map((account) => (
              <option key={account.id} value={account.id}>
                {account.name}
              </option>
            ))}
          </select>
          <Link
            to="/transactions"
            className={cn(
              "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm hover:opacity-90 transition-opacity",
              FOCUS_RING,
            )}
          >
            View ledger
            <ArrowRight size={15} aria-hidden="true" />
          </Link>
        </div>
      </header>

      {loading ? (
        <div className="flex flex-col gap-gutter-sm" role="status" aria-label="Loading recent transactions">
          {[0, 1, 2, 3].map((row) => (
            <div key={row} className="h-14 rounded skeleton-shimmer" />
          ))}
        </div>
      ) : error ? (
        <div className="flex flex-col items-center justify-center text-center gap-gutter-sm py-gutter-xl">
          <CircleAlert size={28} aria-hidden="true" className="text-light-error dark:text-dark-error" />
          <p className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
            Recent transactions unavailable
          </p>
          <button
            type="button"
            onClick={onRetry}
            className={cn(
              "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-on-surface font-label text-label-sm",
              FOCUS_RING,
            )}
          >
            <RefreshCw size={14} aria-hidden="true" /> Retry
          </button>
        </div>
      ) : transactions.length === 0 ? (
        <div className="flex flex-col items-center justify-center text-center gap-gutter-sm py-gutter-xl">
          <CircleAlert
            size={28}
            aria-hidden="true"
            className="text-light-on-surface-variant dark:text-dark-on-surface-variant"
          />
          <p className="font-title text-title-md text-light-on-surface dark:text-dark-on-surface">
            {selectedAccount
              ? `No recent entries for ${selectedAccount.name}`
              : "No transactions recorded yet"}
          </p>
          <p className="font-body text-body-md text-light-on-surface-variant dark:text-dark-on-surface-variant max-w-md">
            {selectedAccount
              ? "Choose another account or view the full ledger."
              : "Import a bank statement or add a transaction to start tracking income and spending."}
          </p>
          <Link
            to="/imports"
            className={cn(
              "inline-flex items-center gap-gutter-xs min-h-target-min px-gutter-lg py-gutter-xs rounded-full bg-light-inverse-surface dark:bg-dark-inverse-surface text-light-inverse-on-surface dark:text-dark-inverse-surface font-label text-label-sm",
              FOCUS_RING,
            )}
          >
            <Upload size={14} aria-hidden="true" /> Import a statement
          </Link>
        </div>
      ) : (
        <ul className="flex flex-col divide-y divide-light-outline-variant dark:divide-dark-outline-variant">
          {transactions.map((transaction) => {
            const isCredit = transaction.direction === "credit";
            const amount = Number(transaction.amount);
            const signedAmount = formatSignedMoney(isCredit ? Math.abs(amount) : -Math.abs(amount));
            const title = transaction.description_clean || transaction.description_raw;
            return (
              <li
                key={transaction.id}
                className="flex flex-wrap items-center justify-between gap-gutter-md py-gutter-sm"
              >
                <div className="flex items-center gap-gutter-md min-w-0">
                  <span
                    className={cn(
                      "inline-flex items-center justify-center w-10 h-10 rounded-full shrink-0",
                      isCredit
                        ? "bg-success-container text-on-success-container"
                        : "bg-light-surface-container dark:bg-dark-surface-container text-light-on-surface-variant dark:text-dark-on-surface-variant",
                    )}
                    aria-hidden="true"
                  >
                    {isCredit ? <ArrowDownLeft size={18} /> : <ArrowUpRight size={18} />}
                  </span>
                  <div className="min-w-0">
                    <p className="font-label text-label-md font-semibold text-light-on-surface dark:text-dark-on-surface truncate">
                      {title}
                    </p>
                    <p className="font-body text-label-sm text-light-on-surface-variant dark:text-dark-on-surface-variant truncate">
                      {transaction.category_name ?? "Uncategorised"}
                      {" · "}
                      {transaction.account_name}
                      {" · "}
                      {formatDate(transaction.transaction_date)}
                      {transaction.is_transfer ? " · Transfer" : ""}
                    </p>
                  </div>
                </div>
                <span
                  className={cn(
                    "font-title text-title-md tabular-nums shrink-0",
                    isCredit
                      ? "text-success dark:text-accent-green"
                      : "text-light-on-surface dark:text-dark-on-surface",
                  )}
                >
                  {signedAmount}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </article>
  );
}
