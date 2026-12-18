import {
  Activity,
  Archive,
  Banknote,
  Building2,
  CalendarDays,
  CreditCard,
  Hash,
  Landmark,
  Pencil,
  Smartphone,
  Trash2,
  Wallet,
} from "lucide-react";

import { formatDate, formatMoney } from "../../lib/format";
import type { Account, AccountType } from "../../types";
import { Badge } from "../ui/badge";
import { Button } from "../ui/button";
import { ConfirmationDialog } from "./confirmation-dialog";

export const ACCOUNT_TYPE_LABELS: Record<AccountType, string> = {
  savings: "Savings",
  checking: "Checking",
  credit_card: "Credit card",
  cash: "Cash",
  wallet: "Wallet",
};

export function accountTypeIcon(accountType: AccountType) {
  if (accountType === "credit_card") return CreditCard;
  if (accountType === "wallet") return Wallet;
  if (accountType === "cash") return Banknote;
  if (accountType === "checking") return Smartphone;
  return Landmark;
}

export function AccountCard({
  account,
  onEdit,
  onToggleArchive,
  onDelete,
  archivePending = false,
}: {
  account: Account;
  onEdit: (account: Account) => void;
  onToggleArchive: (account: Account) => void;
  onDelete: (account: Account) => Promise<void>;
  archivePending?: boolean;
}) {
  const AccountIcon = accountTypeIcon(account.account_type);
  const balance = Number(account.derived_balance);

  return (
    <article
      className={`ui-card account-card ${account.is_active ? "" : "account-card-inactive"}`}
      aria-label={account.name}
    >
      <div className="account-top">
        <div className="account-identity">
          <span className="account-type-icon" aria-hidden="true">
            <AccountIcon size={20} />
          </span>
          <div className="account-name">
            <h3 title={account.name}>{account.name}</h3>
            <small title={account.institution_name ?? undefined}>
              <Building2 size={12} aria-hidden="true" />
              <span>{account.institution_name || "Not available"}</span>
            </small>
          </div>
        </div>
        <div className="account-badges">
          <Badge variant={account.account_type === "credit_card" ? "info" : "neutral"}>
            {ACCOUNT_TYPE_LABELS[account.account_type]}
          </Badge>
          {!account.is_active && <Badge variant="neutral">Archived</Badge>}
        </div>
      </div>

      <div className="account-balance">
        <span>Derived balance</span>
        <span className={`money ${balance < 0 ? "money-negative" : ""}`}>
          {formatMoney(account.derived_balance)}
        </span>
        <small className="account-balance-note">
          Opening balance {formatMoney(account.opening_balance)}
        </small>
      </div>

      <dl className="account-meta">
        <div className="account-meta-item">
          <dt>
            <Hash size={12} aria-hidden="true" />
            Identifier
          </dt>
          <dd>{account.masked_account_number || "Not available"}</dd>
        </div>
        <div className="account-meta-item">
          <dt>
            <Activity size={12} aria-hidden="true" />
            Activity
          </dt>
          <dd>{account.transaction_count} transactions</dd>
        </div>
        <div className="account-meta-item">
          <dt>
            <CalendarDays size={12} aria-hidden="true" />
            Opened
          </dt>
          <dd>{formatDate(account.opening_balance_date)}</dd>
        </div>
      </dl>

      <div className="account-actions">
        <Button variant="outline" size="sm" onClick={() => onEdit(account)}>
          <Pencil size={13} aria-hidden="true" />
          Edit
        </Button>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => onToggleArchive(account)}
          disabled={archivePending}
        >
          <Archive size={14} aria-hidden="true" />
          {account.is_active ? "Archive" : "Restore"}
        </Button>
        <ConfirmationDialog
          title="Delete this account?"
          description={`${account.name} will be removed. Accounts with transactions need a second confirmation. Archiving keeps history and hides the account from new imports.`}
          confirmLabel="Delete"
          destructive
          onConfirm={() => onDelete(account)}
          trigger={
            <Button variant="ghost" size="sm" className="account-delete-button">
              <Trash2 size={13} aria-hidden="true" />
              Delete
            </Button>
          }
        />
      </div>
    </article>
  );
}
