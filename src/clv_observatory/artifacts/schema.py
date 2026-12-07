"""Typed, versioned web artifacts. These pydantic models are the single source of truth:
JSON Schema files for the frontend are generated from them (`clv export-schema`)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..contracts import SCHEMA_VERSION


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MetricValue(Strict):
    value: float | None
    reason: str | None = None


class TargetContract(Strict):
    domain: str
    entity_type: str
    horizon: int
    horizon_unit: Literal["calendar_month", "day"]
    currency: str
    target_basis: str
    recognition_policy: str
    refund_policy: str
    discount_policy: str
    population: str


class PointMetrics(Strict):
    mae: MetricValue
    rmse: MetricValue
    wape: MetricValue
    aggregate_bias: MetricValue
    top10_capture: MetricValue
    normalized_gini: MetricValue


class DecileRow(Strict):
    bin: int
    n: int
    mean_predicted: float
    mean_observed: float
    sum_predicted: float
    sum_observed: float


class ReliabilityBin(Strict):
    bin: int
    lower: float
    upper: float
    n: int
    mean_predicted: float | None
    observed_rate: float | None


class ProbabilityEval(Strict):
    model: str
    brier: MetricValue
    base_rate_brier: MetricValue
    reliability: list[ReliabilityBin]


class SliceModel(Strict):
    mean_predicted: float
    mae: MetricValue
    wape: MetricValue
    aggregate_bias: MetricValue


class SliceRow(Strict):
    dimension: str
    segment: str
    n: int
    mean_observed: float
    sum_observed: float
    positive_rate: float
    models: dict[str, SliceModel]


class BootstrapRow(Strict):
    metric: str
    model: str
    baseline: str
    difference: float | None
    ci_low: float | None
    ci_high: float | None
    n_resamples: int
    level: float


class RescaleDemo(Strict):
    note: str
    factor: float
    base_model: str
    original: PointMetrics
    rescaled: PointMetrics


class Reconciliation(Strict):
    gross_recorded_spend: float
    refund_component: float
    net_recorded_value: float
    residual: float
    customers_with_negative_net: int


class StageParamsModel(Strict):
    max_depth: int
    learning_rate: float
    max_iter: int


class Candidate(Strict):
    params: StageParamsModel
    status: str
    classifier_log_loss: float | None
    amount_gamma_deviance: float | None


class Selection(Strict):
    criterion: str
    classifier: StageParamsModel
    amount: StageParamsModel
    candidates: list[Candidate]
    n_inner_train: int
    n_inner_val: int


class ModelInfo(Strict):
    name: str
    label: str
    kind: Literal["baseline", "trained"]
    status: str
    description: str
    params_json: str  # canonical JSON of the fitted/selected parameters


class SplitInfo(Strict):
    fold_id: str
    event_time_min: str
    event_time_max: str
    feature_cutoff: str
    lookback_start: str
    train_origins: list[str]
    inner_train_origins: list[str]
    inner_val_origin: str
    last_train_label_end: str
    train_label_maturity_boundary: str
    fit_at: str
    test_origin: str
    test_label_end: str
    test_maturity: str
    label_snapshot_at: str
    settlement_lag_days: int
    feature_snapshot_id: str
    train_label_snapshot_id: str
    test_label_snapshot_id: str


class FoldResult(Strict):
    fold_id: str
    split: SplitInfo
    n_train_rows: int
    n_train_entities: int
    train_rows_by_origin: dict[str, int]
    train_positive_rate: float
    train_mean_label: float
    n_test: int
    test_positive_rate: float
    test_mean_observed: float
    test_sum_observed: float
    value_segment_edges: list[float]
    models: list[ModelInfo]
    selection: Selection
    metrics: dict[str, PointMetrics]
    deciles: dict[str, list[DecileRow]]
    probability: ProbabilityEval
    slices: list[SliceRow]
    bootstrap: list[BootstrapRow]
    rescale_demo: RescaleDemo
    reconciliation: Reconciliation
    cohort_counts: dict[str, int]
    predictions_file: str
    customers_file: str


class DatasetSummary(Strict):
    n_entities: int
    row_counts: dict[str, int]
    event_time_min: str
    event_time_max: str
    watermark: str
    n_orders: int
    n_revision_rows: int
    n_late_order_lines_over_4d: int
    ledger_rows_not_known_at_watermark: int
    gross_recorded_total_at_watermark: float
    refund_total_at_watermark: float
    currencies: list[str]
    regime_name: str
    regime_years: list[int]
    regime_campaign_intensity: list[float]
    regime_amount_sigma: list[float]
    regime_rate_multiplier: list[float]


class CohortRule(Strict):
    cohort: str
    precedence: int
    rule: str


class FeatureDoc(Strict):
    name: str
    unit: str
    description: str


class Hashes(Strict):
    code: str
    config: str
    data: str
    model: str


class Manifest(Strict):
    schema_version: str
    run_id: str
    seed: int
    model_seed: int
    hashes: Hashes
    fit_at: dict[str, str]
    splits: list[SplitInfo]
    target: TargetContract
    feature_set_version: str
    artifact_hashes: dict[str, str]
    runtime_file: str  # volatile metadata lives in a separate, unhashed file


class RunArtifact(Strict):
    schema_version: str
    fixture: bool
    run_id: str
    name: str
    description: str
    data_origin: Literal["synthetic"]
    result_origin: Literal["measured"]
    target: TargetContract
    dataset: DatasetSummary
    cohort_rules: list[CohortRule]
    features: list[FeatureDoc]
    metric_units: dict[str, str]
    slice_dimensions: dict[str, str]
    time_conventions: list[str]
    limitations: list[str]
    manifest: Manifest
    folds: list[FoldResult]


class PredictionColumns(Strict):
    entity_id: list[str]
    cohort: list[str]
    tenure_bucket: list[str]
    activity_bucket: list[str]
    value_segment: list[str]
    y: list[float]
    p_positive: list[float]
    cond_amount: list[float]
    pred: dict[str, list[float]]


class PredictionsArtifact(Strict):
    schema_version: str
    fixture: bool
    run_id: str
    fold_id: str
    n: int
    columns: PredictionColumns


class OrderEvent(Strict):
    t: str
    amount: float
    lines: int
    categories: list[str]
    brands: list[str]
    coupon: bool


class RefundEvent(Strict):
    t: str
    amount: float


class CustomerOutcome(Strict):
    gross_recorded_spend: float
    refund_component: float
    net_recorded_value: float
    orders: list[OrderEvent]
    refunds: list[RefundEvent]


class HiddenAtAsOf(Strict):
    n_ledger_rows: int
    gross_amount: float


class Customer(Strict):
    entity_id: str
    cohort: str
    selection_rule: str
    abs_error_percentile: float
    observed_first_seen: str
    features: dict[str, float | str | None]
    p_positive: float
    cond_amount: float
    predictions: dict[str, float]
    history_orders: list[OrderEvent]
    history_refunds: list[RefundEvent]
    history_truncated: bool
    hidden_at_as_of: HiddenAtAsOf
    outcome: CustomerOutcome


class CustomersArtifact(Strict):
    schema_version: str
    fixture: bool
    run_id: str
    fold_id: str
    as_of: str
    label_end: str
    selection_method: str
    customers: list[Customer]


class RunIndexEntry(Strict):
    run_id: str
    name: str
    regime: str
    description: str
    path: str
    n_entities: int
    folds: list[str]
    run_file_sha256: str


class WebIndex(Strict):
    schema_version: str
    fixture: bool
    data_origin: Literal["synthetic"]
    result_origin: Literal["measured"]
    runs: list[RunIndexEntry]
    runtime_file: str


class StageRuntime(Strict):
    stage: str
    wall_seconds: float
    process_peak_rss_mb: float
    machine: str
    platform: str
    python: str
    rows: dict[str, object] | None = None


class RuntimeArtifact(Strict):
    schema_version: str
    note: str
    generated_at: str
    runs: dict[str, list[StageRuntime]]


SCHEMAS = {
    "index": WebIndex, "run": RunArtifact, "predictions": PredictionsArtifact,
    "customers": CustomersArtifact, "runtime": RuntimeArtifact,
}
__all__ = ["SCHEMA_VERSION", "SCHEMAS"]
