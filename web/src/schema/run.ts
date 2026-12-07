/* Generated from the pipeline's pydantic models. Do not edit; run `npm run gen:types`. */

export type Cohort = string;
export type Precedence = number;
export type Rule = string;
export type CohortRules = CohortRule[];
export type DataOrigin = "synthetic";
export type Currencies = string[];
export type EventTimeMax = string;
export type EventTimeMin = string;
export type GrossRecordedTotalAtWatermark = number;
export type LedgerRowsNotKnownAtWatermark = number;
export type NEntities = number;
export type NLateOrderLinesOver4D = number;
export type NOrders = number;
export type NRevisionRows = number;
export type RefundTotalAtWatermark = number;
export type RegimeAmountSigma = number[];
export type RegimeCampaignIntensity = number[];
export type RegimeName = string;
export type RegimeRateMultiplier = number[];
export type RegimeYears = number[];
export type Watermark = string;
export type Description = string;
export type Description1 = string;
export type Name = string;
export type Unit = string;
export type Features = FeatureDoc[];
export type Fixture = boolean;
export type Baseline = string;
export type CiHigh = number | null;
export type CiLow = number | null;
export type Difference = number | null;
export type Level = number;
export type Metric = string;
export type Model = string;
export type NResamples = number;
export type Bootstrap = BootstrapRow[];
export type CustomersFile = string;
export type Bin = number;
export type MeanObserved = number;
export type MeanPredicted = number;
export type N = number;
export type SumObserved = number;
export type SumPredicted = number;
export type FoldId = string;
export type Reason = string | null;
export type Value = number | null;
export type Description2 = string;
export type Kind = "baseline" | "trained";
export type Label = string;
export type Name1 = string;
export type ParamsJson = string;
export type Status = string;
export type Models = ModelInfo[];
export type NTest = number;
export type NTrainEntities = number;
export type NTrainRows = number;
export type PredictionsFile = string;
export type Model1 = string;
export type Bin1 = number;
export type Lower = number;
export type MeanPredicted1 = number | null;
export type N1 = number;
export type ObservedRate = number | null;
export type Upper = number;
export type Reliability = ReliabilityBin[];
export type CustomersWithNegativeNet = number;
export type GrossRecordedSpend = number;
export type NetRecordedValue = number;
export type RefundComponent = number;
export type Residual = number;
export type BaseModel = string;
export type Factor = number;
export type Note = string;
export type LearningRate = number;
export type MaxDepth = number;
export type MaxIter = number;
export type AmountGammaDeviance = number | null;
export type ClassifierLogLoss = number | null;
export type Status1 = string;
export type Candidates = Candidate[];
export type Criterion = string;
export type NInnerTrain = number;
export type NInnerVal = number;
export type Dimension = string;
export type MeanObserved1 = number;
export type MeanPredicted2 = number;
export type N2 = number;
export type PositiveRate = number;
export type Segment = string;
export type SumObserved1 = number;
export type Slices = SliceRow[];
export type EventTimeMax1 = string;
export type EventTimeMin1 = string;
export type FeatureCutoff = string;
export type FeatureSnapshotId = string;
export type FitAt = string;
export type FoldId1 = string;
export type InnerTrainOrigins = string[];
export type InnerValOrigin = string;
export type LabelSnapshotAt = string;
export type LastTrainLabelEnd = string;
export type LookbackStart = string;
export type SettlementLagDays = number;
export type TestLabelEnd = string;
export type TestLabelSnapshotId = string;
export type TestMaturity = string;
export type TestOrigin = string;
export type TrainLabelMaturityBoundary = string;
export type TrainLabelSnapshotId = string;
export type TrainOrigins = string[];
export type TestMeanObserved = number;
export type TestPositiveRate = number;
export type TestSumObserved = number;
export type TrainMeanLabel = number;
export type TrainPositiveRate = number;
export type ValueSegmentEdges = number[];
export type Folds = FoldResult[];
export type Limitations = string[];
export type FeatureSetVersion = string;
export type Code = string;
export type Config = string;
export type Data = string;
export type Model2 = string;
export type ModelSeed = number;
export type RunId = string;
export type RuntimeFile = string;
export type SchemaVersion = string;
export type Seed = number;
export type Splits = SplitInfo[];
export type Currency = string;
export type DiscountPolicy = string;
export type Domain = string;
export type EntityType = string;
export type Horizon = number;
export type HorizonUnit = "calendar_month" | "day";
export type Population = string;
export type RecognitionPolicy = string;
export type RefundPolicy = string;
export type TargetBasis = string;
export type Name2 = string;
export type ResultOrigin = "measured";
export type RunId1 = string;
export type SchemaVersion1 = string;
export type TimeConventions = string[];

export interface RunArtifact {
  cohort_rules: CohortRules;
  data_origin: DataOrigin;
  dataset: DatasetSummary;
  description: Description;
  features: Features;
  fixture: Fixture;
  folds: Folds;
  limitations: Limitations;
  manifest: Manifest;
  metric_units: MetricUnits;
  name: Name2;
  result_origin: ResultOrigin;
  run_id: RunId1;
  schema_version: SchemaVersion1;
  slice_dimensions: SliceDimensions;
  target: TargetContract;
  time_conventions: TimeConventions;
}
export interface CohortRule {
  cohort: Cohort;
  precedence: Precedence;
  rule: Rule;
}
export interface DatasetSummary {
  currencies: Currencies;
  event_time_max: EventTimeMax;
  event_time_min: EventTimeMin;
  gross_recorded_total_at_watermark: GrossRecordedTotalAtWatermark;
  ledger_rows_not_known_at_watermark: LedgerRowsNotKnownAtWatermark;
  n_entities: NEntities;
  n_late_order_lines_over_4d: NLateOrderLinesOver4D;
  n_orders: NOrders;
  n_revision_rows: NRevisionRows;
  refund_total_at_watermark: RefundTotalAtWatermark;
  regime_amount_sigma: RegimeAmountSigma;
  regime_campaign_intensity: RegimeCampaignIntensity;
  regime_name: RegimeName;
  regime_rate_multiplier: RegimeRateMultiplier;
  regime_years: RegimeYears;
  row_counts: RowCounts;
  watermark: Watermark;
}
export interface RowCounts {
  [k: string]: number;
}
export interface FeatureDoc {
  description: Description1;
  name: Name;
  unit: Unit;
}
export interface FoldResult {
  bootstrap: Bootstrap;
  cohort_counts: CohortCounts;
  customers_file: CustomersFile;
  deciles: Deciles;
  fold_id: FoldId;
  metrics: Metrics;
  models: Models;
  n_test: NTest;
  n_train_entities: NTrainEntities;
  n_train_rows: NTrainRows;
  predictions_file: PredictionsFile;
  probability: ProbabilityEval;
  reconciliation: Reconciliation;
  rescale_demo: RescaleDemo;
  selection: Selection;
  slices: Slices;
  split: SplitInfo;
  test_mean_observed: TestMeanObserved;
  test_positive_rate: TestPositiveRate;
  test_sum_observed: TestSumObserved;
  train_mean_label: TrainMeanLabel;
  train_positive_rate: TrainPositiveRate;
  train_rows_by_origin: TrainRowsByOrigin;
  value_segment_edges: ValueSegmentEdges;
}
export interface BootstrapRow {
  baseline: Baseline;
  ci_high: CiHigh;
  ci_low: CiLow;
  difference: Difference;
  level: Level;
  metric: Metric;
  model: Model;
  n_resamples: NResamples;
}
export interface CohortCounts {
  [k: string]: number;
}
export interface Deciles {
  [k: string]: DecileRow[];
}
export interface DecileRow {
  bin: Bin;
  mean_observed: MeanObserved;
  mean_predicted: MeanPredicted;
  n: N;
  sum_observed: SumObserved;
  sum_predicted: SumPredicted;
}
export interface Metrics {
  [k: string]: PointMetrics;
}
export interface PointMetrics {
  aggregate_bias: MetricValue;
  mae: MetricValue;
  normalized_gini: MetricValue;
  rmse: MetricValue;
  top10_capture: MetricValue;
  wape: MetricValue;
}
export interface MetricValue {
  reason?: Reason;
  value: Value;
}
export interface ModelInfo {
  description: Description2;
  kind: Kind;
  label: Label;
  name: Name1;
  params_json: ParamsJson;
  status: Status;
}
export interface ProbabilityEval {
  base_rate_brier: MetricValue;
  brier: MetricValue;
  model: Model1;
  reliability: Reliability;
}
export interface ReliabilityBin {
  bin: Bin1;
  lower: Lower;
  mean_predicted: MeanPredicted1;
  n: N1;
  observed_rate: ObservedRate;
  upper: Upper;
}
export interface Reconciliation {
  customers_with_negative_net: CustomersWithNegativeNet;
  gross_recorded_spend: GrossRecordedSpend;
  net_recorded_value: NetRecordedValue;
  refund_component: RefundComponent;
  residual: Residual;
}
export interface RescaleDemo {
  base_model: BaseModel;
  factor: Factor;
  note: Note;
  original: PointMetrics;
  rescaled: PointMetrics;
}
export interface Selection {
  amount: StageParamsModel;
  candidates: Candidates;
  classifier: StageParamsModel;
  criterion: Criterion;
  n_inner_train: NInnerTrain;
  n_inner_val: NInnerVal;
}
export interface StageParamsModel {
  learning_rate: LearningRate;
  max_depth: MaxDepth;
  max_iter: MaxIter;
}
export interface Candidate {
  amount_gamma_deviance: AmountGammaDeviance;
  classifier_log_loss: ClassifierLogLoss;
  params: StageParamsModel;
  status: Status1;
}
export interface SliceRow {
  dimension: Dimension;
  mean_observed: MeanObserved1;
  models: Models1;
  n: N2;
  positive_rate: PositiveRate;
  segment: Segment;
  sum_observed: SumObserved1;
}
export interface Models1 {
  [k: string]: SliceModel;
}
export interface SliceModel {
  aggregate_bias: MetricValue;
  mae: MetricValue;
  mean_predicted: MeanPredicted2;
  wape: MetricValue;
}
export interface SplitInfo {
  event_time_max: EventTimeMax1;
  event_time_min: EventTimeMin1;
  feature_cutoff: FeatureCutoff;
  feature_snapshot_id: FeatureSnapshotId;
  fit_at: FitAt;
  fold_id: FoldId1;
  inner_train_origins: InnerTrainOrigins;
  inner_val_origin: InnerValOrigin;
  label_snapshot_at: LabelSnapshotAt;
  last_train_label_end: LastTrainLabelEnd;
  lookback_start: LookbackStart;
  settlement_lag_days: SettlementLagDays;
  test_label_end: TestLabelEnd;
  test_label_snapshot_id: TestLabelSnapshotId;
  test_maturity: TestMaturity;
  test_origin: TestOrigin;
  train_label_maturity_boundary: TrainLabelMaturityBoundary;
  train_label_snapshot_id: TrainLabelSnapshotId;
  train_origins: TrainOrigins;
}
export interface TrainRowsByOrigin {
  [k: string]: number;
}
export interface Manifest {
  artifact_hashes: ArtifactHashes;
  feature_set_version: FeatureSetVersion;
  fit_at: FitAt1;
  hashes: Hashes;
  model_seed: ModelSeed;
  run_id: RunId;
  runtime_file: RuntimeFile;
  schema_version: SchemaVersion;
  seed: Seed;
  splits: Splits;
  target: TargetContract;
}
export interface ArtifactHashes {
  [k: string]: string;
}
export interface FitAt1 {
  [k: string]: string;
}
export interface Hashes {
  code: Code;
  config: Config;
  data: Data;
  model: Model2;
}
export interface TargetContract {
  currency: Currency;
  discount_policy: DiscountPolicy;
  domain: Domain;
  entity_type: EntityType;
  horizon: Horizon;
  horizon_unit: HorizonUnit;
  population: Population;
  recognition_policy: RecognitionPolicy;
  refund_policy: RefundPolicy;
  target_basis: TargetBasis;
}
export interface MetricUnits {
  [k: string]: string;
}
export interface SliceDimensions {
  [k: string]: string;
}
