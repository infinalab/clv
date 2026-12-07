/* Generated from the pipeline's pydantic models. Do not edit; run `npm run gen:types`. */

export type AsOf = string;
export type AbsErrorPercentile = number;
export type Cohort = string;
export type CondAmount = number;
export type EntityId = string;
export type GrossAmount = number;
export type NLedgerRows = number;
export type Amount = number;
export type Brands = string[];
export type Categories = string[];
export type Coupon = boolean;
export type Lines = number;
export type T = string;
export type HistoryOrders = OrderEvent[];
export type Amount1 = number;
export type T1 = string;
export type HistoryRefunds = RefundEvent[];
export type HistoryTruncated = boolean;
export type ObservedFirstSeen = string;
export type GrossRecordedSpend = number;
export type NetRecordedValue = number;
export type Orders = OrderEvent[];
export type RefundComponent = number;
export type Refunds = RefundEvent[];
export type PPositive = number;
export type SelectionRule = string;
export type Customers = Customer[];
export type Fixture = boolean;
export type FoldId = string;
export type LabelEnd = string;
export type RunId = string;
export type SchemaVersion = string;
export type SelectionMethod = string;

export interface CustomersArtifact {
  as_of: AsOf;
  customers: Customers;
  fixture: Fixture;
  fold_id: FoldId;
  label_end: LabelEnd;
  run_id: RunId;
  schema_version: SchemaVersion;
  selection_method: SelectionMethod;
}
export interface Customer {
  abs_error_percentile: AbsErrorPercentile;
  cohort: Cohort;
  cond_amount: CondAmount;
  entity_id: EntityId;
  features: Features;
  hidden_at_as_of: HiddenAtAsOf;
  history_orders: HistoryOrders;
  history_refunds: HistoryRefunds;
  history_truncated: HistoryTruncated;
  observed_first_seen: ObservedFirstSeen;
  outcome: CustomerOutcome;
  p_positive: PPositive;
  predictions: Predictions;
  selection_rule: SelectionRule;
}
export interface Features {
  [k: string]: number | string | null;
}
export interface HiddenAtAsOf {
  gross_amount: GrossAmount;
  n_ledger_rows: NLedgerRows;
}
export interface OrderEvent {
  amount: Amount;
  brands: Brands;
  categories: Categories;
  coupon: Coupon;
  lines: Lines;
  t: T;
}
export interface RefundEvent {
  amount: Amount1;
  t: T1;
}
export interface CustomerOutcome {
  gross_recorded_spend: GrossRecordedSpend;
  net_recorded_value: NetRecordedValue;
  orders: Orders;
  refund_component: RefundComponent;
  refunds: Refunds;
}
export interface Predictions {
  [k: string]: number;
}
