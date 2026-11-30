export type Money = string;

export interface User {
  id: string;
  email: string;
  full_name: string;
  base_currency: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export type AccountType = "checking" | "savings" | "credit_card" | "cash" | "wallet";

export interface Account {
  id: string;
  name: string;
  account_type: AccountType;
  institution_name: string | null;
  masked_account_number: string | null;
  currency: string;
  opening_balance: Money;
  opening_balance_date: string;
  is_active: boolean;
  derived_balance: Money;
  transaction_count: number;
  created_at: string;
  updated_at: string;
}

export type CategoryKind = "income" | "expense" | "transfer";

export interface Category {
  id: string;
  name: string;
  kind: CategoryKind;
  is_system: boolean;
  parent_id: string | null;
  created_at: string;
}

export interface Rule {
  id: string;
  keyword: string;
  match_type: "contains" | "exact";
  category_id: string;
  category_name: string;
  category_kind: CategoryKind;
  priority: number;
  is_active: boolean;
  created_at: string;
}

export type Direction = "debit" | "credit";
export type CategorisationSource = "uncategorised" | "rule" | "manual";

export interface Transaction {
  id: string;
  account_id: string;
  account_name: string;
  transaction_date: string;
  direction: Direction;
  amount: Money;
  currency: string;
  description_raw: string;
  description_clean: string;
  reference_number: string | null;
  category_id: string | null;
  category_name: string | null;
  category_kind: CategoryKind | null;
  categorisation_source: CategorisationSource;
  is_transfer: boolean;
  import_batch_id: string | null;
  created_at: string;
}

export interface TransactionList {
  items: Transaction[];
  total: number;
  limit: number;
  offset: number;
  credits: Money;
  debits: Money;
  net: Money;
  transfers: Money;
}

export interface CashFlowCategory {
  category_id: string | null;
  category_name: string;
  kind: CategoryKind;
  amount: Money;
  transaction_count: number;
}

export interface CashFlow {
  period_month: string;
  income: Money;
  expenses: Money;
  net: Money;
  savings_rate: number;
  transfers_excluded: Money;
  by_category: CashFlowCategory[];
}

export type ImportStatus = "pending" | "processing" | "completed" | "partial_failed" | "failed";

export interface ImportBatch {
  id: string;
  account_id: string;
  parser_name: string;
  file_name: string;
  file_sha256: string;
  raw_object_key: string;
  parsed_parquet_key: string | null;
  file_size_bytes: number;
  status: ImportStatus;
  total_rows: number;
  inserted_rows: number;
  duplicate_rows: number;
  error_rows: number;
  error_summary: Record<string, unknown> | null;
  created_at: string;
  completed_at: string | null;
}

export type ResolutionStatus = "open" | "corrected" | "ignored";

export interface ImportRowError {
  id: string;
  import_batch_id: string;
  row_number: number;
  error_code: string;
  error_message: string;
  raw_row: Record<string, string>;
  resolution_status: ResolutionStatus;
  corrected_payload: Record<string, string> | null;
  resolved_at: string | null;
}
