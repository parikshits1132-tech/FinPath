export type Money = string;

export interface User {
  id: string;
  email: string;
  full_name: string;
  base_currency: string;
  is_active: boolean;
  is_demo: boolean;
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

export type ImportStatus =
  | "pending"
  | "processing"
  | "staged"
  | "validated"
  | "completed"
  | "partial_failed"
  | "failed"
  | "cancelled";

export interface ImportBatch {
  id: string;
  account_id: string | null;
  source_id: string | null;
  dataset_type: string;
  source_kind: string;
  idempotency_key: string | null;
  schema_version: string;
  is_demo: boolean;
  parser_name: string;
  file_name: string;
  file_sha256: string;
  raw_object_key: string;
  parsed_parquet_key: string | null;
  staging_object_key: string | null;
  file_size_bytes: number;
  status: ImportStatus;
  total_rows: number;
  inserted_rows: number;
  duplicate_rows: number;
  error_rows: number;
  finalized_rows: number;
  skipped_rows: number;
  error_summary: Record<string, unknown> | null;
  source_metadata: Record<string, unknown> | null;
  created_at: string;
  completed_at: string | null;
}

export interface DataSource {
  id: string;
  code: string;
  name: string;
  category: string;
  transport: string;
  dataset_types: string[];
  provider_name: string | null;
  is_enabled: boolean;
  is_demo: boolean;
  schema_version: string;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface MappingProfile {
  id: string;
  user_id: string | null;
  source_id: string | null;
  dataset_type: string;
  name: string;
  mapping: Record<string, unknown>;
  version: number;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface ImportParser {
  name: string;
  statement_type: string;
  supports_mapping: boolean;
}

export interface ImportPreviewTransaction {
  row_number: number;
  transaction_date: string;
  direction: "debit" | "credit";
  amount: Money;
  currency: string;
  description_raw: string;
  description_clean: string;
  reference_number: string | null;
  fingerprint: string;
  status: "ready" | "duplicate";
}

export interface ImportPreviewError {
  row_number: number;
  error_code: string;
  error_message: string;
  raw_row: Record<string, unknown>;
}

export interface ImportReconciliation {
  ledger_opening_balance: Money;
  ledger_closing_balance: Money;
  statement_opening_balance: Money | null;
  statement_closing_balance: Money | null;
  statement_net_movement: Money | null;
  difference: Money | null;
  is_consistent: boolean | null;
  balance_sign: number;
  note: string | null;
}

export interface ImportPreview {
  file_name: string;
  file_sha256: string;
  file_size_bytes: number;
  parser_name: string;
  statement_type: string;
  account_id: string;
  currency: string;
  total_rows: number;
  ready_rows: number;
  duplicate_rows: number;
  error_rows: number;
  rows: ImportPreviewTransaction[];
  errors: ImportPreviewError[];
  detected_columns: Record<string, string | null>;
  mapping: Record<string, string | boolean>;
  headers: string[];
  delimiter: string;
  header_line_number: number;
  warnings: string[];
  reconciliation: ImportReconciliation | null;
  existing_batch_id: string | null;
  preview_row_limit: number;
}

export type ResolutionStatus = "open" | "corrected" | "ignored";

export interface ImportRowError {
  id: string;
  import_batch_id: string;
  staging_row_id: string | null;
  dataset_type: string;
  severity: "error" | "warning" | "info";
  rule_code: string | null;
  row_number: number;
  error_code: string;
  error_message: string;
  raw_row: Record<string, string>;
  resolution_status: ResolutionStatus;
  corrected_payload: Record<string, string> | null;
  resolved_at: string | null;
}

export interface Budget {
  id: string;
  category_id: string;
  category_name: string;
  period_month: string;
  limit_amount: Money;
  spent_amount: Money;
  remaining_amount: Money;
  variance_amount: Money;
  percent_used: number;
  is_over_budget: boolean;
  currency: string;
  created_at: string;
  updated_at: string;
}

export type AssetClass =
  | "cash"
  | "fixed_deposit"
  | "epf_ppf"
  | "real_estate"
  | "gold"
  | "other";

export interface Asset {
  id: string;
  name: string;
  asset_class: AssetClass;
  current_value: Money;
  currency: string;
  valuation_date: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export type LiabilityType =
  | "home_loan"
  | "auto_loan"
  | "personal_loan"
  | "education_loan"
  | "other";

export interface Liability {
  id: string;
  name: string;
  liability_type: LiabilityType;
  principal_outstanding: Money;
  interest_rate_annual: string | null;
  emi_amount: Money | null;
  currency: string;
  as_of_date: string;
  secured_asset_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface NetWorthSnapshot {
  id: string;
  snapshot_month: string;
  currency: string;
  accounts_cash_total: Money;
  accounts_debt_total: Money;
  assets_total: Money;
  liabilities_total: Money;
  total_assets: Money;
  total_liabilities: Money;
  net_worth: Money;
  breakdown: Record<string, unknown>;
  is_estimated: boolean;
  is_incremental: boolean;
  computed_at: string;
}

export interface NetWorthTrend {
  start_month: string | null;
  end_month: string | null;
  start_net_worth: Money | null;
  end_net_worth: Money | null;
  change_amount: Money | null;
  change_percent: number | null;
  months: number;
  is_growth: boolean;
}

export interface NetWorthSeries {
  snapshots: NetWorthSnapshot[];
  latest: NetWorthSnapshot | null;
  trend: NetWorthTrend;
}

export interface AccountOverview {
  bank_balances: Money;
  cash_and_wallet: Money;
  cash_and_bank_total: Money;
  credit_card_outstanding: Money;
  account_count: number;
}

export interface DashboardOverview {
  month: string;
  income: Money;
  expenses: Money;
  net_cash_flow: Money;
  savings_rate: number;
  total_assets: Money | null;
  total_liabilities: Money | null;
  net_worth: Money | null;
  invested_value: Money | null;
  unrealised_gain: Money | null;
  accounts: AccountOverview;
}

export interface DashboardBudgets {
  month: string;
  total_limit: Money;
  total_spent: Money;
  total_remaining: Money;
  utilisation_percent: number;
  over_budget_count: number;
  budgets: Budget[];
}

export interface DashboardGoals {
  active_goals: number;
  total_target: Money;
  total_current: Money;
  total_monthly_contribution: Money;
  overall_progress_percent: number;
  goals: Goal[];
}

export type GoalType =
  | "emergency_fund"
  | "savings"
  | "retirement"
  | "education"
  | "home_purchase"
  | "debt_repayment"
  | "other";

export interface Goal {
  id: string;
  name: string;
  goal_type: GoalType;
  target_amount: Money;
  current_amount: Money;
  monthly_contribution: Money;
  remaining_amount: Money;
  progress_percent: number;
  months_remaining: number | null;
  projected_completion_date: string | null;
  is_complete: boolean;
  currency: string;
  target_date: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export type InsightSeverity = "positive" | "info" | "warning";

export interface Insight {
  key: string;
  category: string;
  severity: InsightSeverity;
  title: string;
  message: string;
  evidence: Record<string, string>;
}

export interface InsightsBundle {
  period_month: string;
  generated_at: string;
  provider: string;
  data_sources: string[];
  insights: Insight[];
}

export interface CashFlowPoint {
  month: string;
  income: Money;
  expenses: Money;
  net: Money;
  savings_rate: number;
  transfers_excluded: Money;
  income_change_percent: number | null;
  expenses_change_percent: number | null;
  savings_rate_change: number | null;
}

export interface CashFlowSeries {
  start_month: string | null;
  end_month: string | null;
  points: CashFlowPoint[];
  total_income: Money;
  total_expenses: Money;
  total_net: Money;
  savings_rate: number;
}

export interface AllocationSlice {
  label: string;
  amount: Money;
  percent: number;
}

export interface Allocation {
  as_of: string;
  accounts_cash_total: Money;
  accounts_debt_total: Money;
  assets_total: Money;
  liabilities_total: Money;
  investments_total: Money;
  total_assets: Money;
  total_liabilities: Money;
  net_worth: Money;
  asset_allocation: AllocationSlice[];
  liability_allocation: AllocationSlice[];
  recorded_asset_allocation: AllocationSlice[];
  recorded_liability_allocation: AllocationSlice[];
  debt_to_assets_percent: number | null;
  investments_note: string;
}

export interface CurrencyExposureBucket {
  currency: string;
  original_value: Money | null;
  exchange_rate: string | null;
  rate_provider: string | null;
  rate_timestamp: string | null;
  reporting_value_inr: Money | null;
  percent_of_financial_assets: number | null;
  holdings_count: number;
  unpriced_count: number;
  fx_unavailable_count: number;
}

export interface CurrencyExposure {
  reporting_currency: string;
  as_of: string;
  total_financial_assets_inr: Money | null;
  exposures: CurrencyExposureBucket[];
}

export type InvestmentAssetType = "equity" | "etf" | "mutual_fund" | "crypto" | "forex";
export type PriceStatus = "live" | "stale" | "unavailable" | "fx_unavailable";
export type ProviderStatus = "active" | "unverified" | "unavailable";
export type RefreshStatus = "running" | "success" | "partial" | "failed" | "skipped";

export interface InvestmentInstrument {
  id: string;
  symbol: string;
  name: string;
  asset_type: InvestmentAssetType;
  provider: string;
  provider_asset_id: string | null;
  quote_currency: string;
  isin: string | null;
  exchange: string | null;
  provider_status: ProviderStatus;
  created_at: string;
  updated_at: string;
}

export interface Holding {
  id: string;
  instrument_id: string;
  symbol: string;
  name: string;
  asset_type: InvestmentAssetType;
  provider: string;
  provider_asset_id: string | null;
  quote_currency: string;
  isin: string | null;
  exchange: string | null;
  provider_status: ProviderStatus;
  quantity: string;
  average_cost_per_unit: string;
  cost_currency: string;
  purchased_at: string | null;
  notes: string | null;
  is_simulated: boolean;
  created_at: string;
  updated_at: string;
}

export interface HoldingValuation {
  holding_id: string;
  instrument_id: string;
  symbol: string;
  name: string;
  asset_type: InvestmentAssetType;
  provider: string;
  provider_asset_id: string | null;
  exchange: string | null;
  provider_status: ProviderStatus;
  quote_currency: string;
  isin: string | null;
  quantity: string;
  average_cost_per_unit: string;
  cost_currency: string;
  purchased_at: string | null;
  notes: string | null;
  is_simulated: boolean;
  market_price: string | null;
  price_currency: string | null;
  price_timestamp: string | null;
  price_retrieved_at: string | null;
  price_status: PriceStatus;
  fx_rate: string | null;
  market_value: string | null;
  market_value_inr: Money | null;
  cost_basis: string;
  cost_basis_inr: Money | null;
  unrealised_gain_inr: Money | null;
  unrealised_gain_percent: number | null;
}

export interface Coverage {
  total_holdings: number;
  priced_holdings: number;
  stale_holdings: number;
  unpriced_holdings: number;
  fx_unavailable_holdings: number;
  priced_percent: number;
}

export interface PortfolioValuation {
  as_of: string;
  reporting_currency: string;
  holdings: HoldingValuation[];
  holdings_count: number;
  market_value_inr: Money | null;
  cost_basis_inr: Money | null;
  unrealised_gain_inr: Money | null;
  unrealised_gain_percent: number | null;
  coverage: Coverage;
  simulated_holdings: number;
  is_estimate: boolean;
  warnings: string[];
  methodology: string;
}

export interface InvestmentAllocationItem {
  key: string;
  label: string;
  market_value_inr: Money;
  percent: number;
  holdings_count: number;
}

export interface InvestmentAllocation {
  as_of: string;
  reporting_currency: string;
  total_market_value_inr: Money | null;
  by_asset_type: InvestmentAllocationItem[];
  by_holding: InvestmentAllocationItem[];
  coverage: Coverage;
  unpriced_symbols: string[];
  warnings: string[];
}

export interface PerformancePoint {
  as_of: string;
  market_value_inr: Money;
  covered_holdings: number;
  total_holdings: number;
  coverage_percent: number;
}

export interface InvestmentPerformance {
  start_date: string | null;
  end_date: string | null;
  start_value_inr: Money | null;
  end_value_inr: Money | null;
  change_amount_inr: Money | null;
  change_percent: number | null;
  cost_basis_inr: Money | null;
  points: PerformancePoint[];
  coverage: Coverage;
  is_estimate: boolean;
  methodology: string;
  warnings: string[];
}

export interface TargetAllocationRead {
  id: string;
  asset_type: InvestmentAssetType;
  target_weight: string;
  updated_at: string;
}

export interface RebalanceRow {
  asset_type: InvestmentAssetType;
  current_value_inr: Money;
  current_percent: number;
  target_percent: number;
  target_value_inr: Money;
  drift_percent: number;
  action: "buy" | "sell" | "hold";
  amount_inr: Money;
}

export interface SimulatedTrade {
  symbol: string;
  name: string;
  action: "buy" | "sell";
  amount_inr: Money;
  estimated_quantity: string | null;
  price_status: PriceStatus;
}

export interface RebalanceSimulation {
  as_of: string;
  reporting_currency: string;
  total_market_value_inr: Money | null;
  rows: RebalanceRow[];
  trades: SimulatedTrade[];
  coverage: Coverage;
  is_simulation: boolean;
  warnings: string[];
  methodology: string;
}

export interface RefreshResult {
  run_id: string | null;
  status: RefreshStatus;
  total: number;
  success: number;
  failed: number;
  timestamp: string;
}

export interface RefreshRun {
  id: string;
  scope: "manual" | "scheduled";
  status: RefreshStatus;
  total: number;
  success_count: number;
  failure_count: number;
  detail: Record<string, unknown>;
  started_at: string;
  completed_at: string | null;
}

export type HoldingAction = "create" | "update" | "no_change";

export interface HoldingPreviewRow {
  row_number: number;
  action: HoldingAction;
  symbol: string;
  name: string;
  asset_type: string;
  provider: string;
  quantity: string;
  current_quantity: string | null;
  average_cost_per_unit: string | null;
  current_average_cost_per_unit: string | null;
  market_value: string | null;
  as_of_date: string | null;
  isin: string | null;
  folio: string | null;
}

export interface HoldingsPreview {
  file_name: string;
  file_sha256: string;
  file_size_bytes: number;
  parser_name: string;
  source_code: string | null;
  total_rows: number;
  ready_rows: number;
  create_rows: number;
  update_rows: number;
  no_change_rows: number;
  error_rows: number;
  rows: HoldingPreviewRow[];
  errors: ImportPreviewError[];
  warnings: string[];
  detected_columns: Record<string, string | null>;
}

export type RecordDataset = "assets" | "liabilities" | "balances";

export type RecordAction = "create" | "update" | "no_change";

export interface MarketOverview {
  instruments: number;
  latest_prices: number;
  exchange_rate_rows: number;
  newest_price_at: string | null;
  oldest_price_at: string | null;
  providers: Array<{ name: string; configured: boolean }>;
  note: string;
}

export interface MarketQuote {
  id: string;
  asset_symbol: string;
  asset_type: InvestmentAssetType;
  provider: string;
  provider_asset_id: string | null;
  price: string;
  quote_currency: string;
  market_timestamp: string;
  retrieved_at: string;
  data_status: PriceStatus;
  open_price: string | null;
  high_price: string | null;
  low_price: string | null;
  volume: string | null;
}

export interface ProviderHealth {
  name: string;
  configured: boolean;
  available: boolean;
}

export interface RecordPreviewRow {
  row_number: number;
  action: RecordAction;
  label: string;
  fields: Record<string, string | null>;
  current: Record<string, string | null> | null;
  /** True when applying would shift an existing account's opening balance. */
  requires_confirmation: boolean;
}

export interface RecordsPreview {
  file_name: string;
  file_sha256: string;
  file_size_bytes: number;
  parser_name: string;
  source_code: string | null;
  dataset_type: RecordDataset;
  total_rows: number;
  ready_rows: number;
  create_rows: number;
  update_rows: number;
  no_change_rows: number;
  error_rows: number;
  /** Rows that change an existing account's opening balance and need confirming. */
  confirmation_required_rows: number;
  rows: RecordPreviewRow[];
  errors: ImportPreviewError[];
  warnings: string[];
  detected_columns: Record<string, string | null>;
}
