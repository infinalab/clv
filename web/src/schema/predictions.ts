/* Generated from the pipeline's pydantic models. Do not edit; run `npm run gen:types`. */

export type ActivityBucket = string[];
export type Cohort = string[];
export type CondAmount = number[];
export type EntityId = string[];
export type PPositive = number[];
export type TenureBucket = string[];
export type ValueSegment = string[];
export type Y = number[];
export type Fixture = boolean;
export type FoldId = string;
export type N = number;
export type RunId = string;
export type SchemaVersion = string;

export interface PredictionsArtifact {
  columns: PredictionColumns;
  fixture: Fixture;
  fold_id: FoldId;
  n: N;
  run_id: RunId;
  schema_version: SchemaVersion;
}
export interface PredictionColumns {
  activity_bucket: ActivityBucket;
  cohort: Cohort;
  cond_amount: CondAmount;
  entity_id: EntityId;
  p_positive: PPositive;
  pred: Pred;
  tenure_bucket: TenureBucket;
  value_segment: ValueSegment;
  y: Y;
}
export interface Pred {
  [k: string]: number[];
}
