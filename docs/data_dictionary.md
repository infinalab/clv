# Data dictionary

Schemas are enforced by `contracts.py::conform` on every write. All timestamps are UTC.

## Raw tables (`data/<run>/raw/`)

**entities** — PK `entity_id`

| Column | Type | Meaning |
|---|---|---|
| entity_id | string | random identifier; carries no signal and is never a feature |
| domain | string | `commerce` |
| observed_first_seen | timestamp | first time the customer is observed (not a claimed acquisition date) |
| known_at | timestamp | when the entity row became available |

**ledger_events** — PK `(event_id, revision_id)`; one row per order line or refund

| Column | Type | Meaning |
|---|---|---|
| event_id | string | stable across revisions |
| entity_id | string | |
| event_time | timestamp | when the order/refund happened |
| available_at | timestamp | when this row became known to the platform |
| component | string | `order_gross` (≥ 0) or `refund` (≤ 0) |
| signed_amount | double | sign enforced per component |
| currency | string | `USD` |
| revision_id | int32 | 0 = original; a higher id **replaces** earlier revisions of the same event |
| order_id | string | groups lines into one order; refunds reference their order |
| category_id, brand_id | string | the category × brand cell of the line (a brand belongs to one category) |
| coupon_used | bool | order used a coupon; null for refunds |

**activity_daily** — PK `(entity_id, event_time)`; only active days are stored.
`active` (bool), `available_at` (day end + 6 h). `watch_seconds` and `ad_impressions` exist for the
future Streaming domain and are null for Commerce.

**coupon_events** — PK `(coupon_id, event_type)`; `event_type` ∈ `issued`, `redeemed`; redeemed
rows carry `order_id`.

**subscription_events** — contract defined (`entity_id, subscription_id, event_time,
available_at, event_type`); Commerce generates no rows.

## Oracle (`data/<run>/oracle/`) — never read downstream

`latent_params` (latent segment, purchase rate, spend scale, dormancy/reactivation hazards, campaign
sensitivity, …) and `latent_monthly_states`. Auditable, physically separate, and covered by a test
that features are identical when the directory is absent.

## Derived

**snapshots/as_known_<cutoff>/** — write-once views: rows with `available_at <= cutoff`, latest
revision per `event_id`. `snapshot.json` holds the content-hash id.

**features/as_of=<d>.parquet** — `entity_id, as_of, feature_set_version, data_snapshot_id` + 21
numeric features + `cohort`. Definitions and units: `features/asof.py::FEATURE_DOCS` (also shown in
the app).

**labels/known_at=<k>/as_of=<d>.parquet** — `entity_id, as_of, horizon, label_end,
label_snapshot_at, label_snapshot_id, mature, gross_recorded_spend, refund_component,
net_recorded_value`. `k` is `fit_at` for training labels and the data watermark for holdout labels.

**train/<fold>/predictions.parquet** — features at the test origin plus `p_positive`,
`cond_amount`, `pred_two_stage`, `pred_naive_run_rate`, `pred_naive_cohort_mean`, slice labels.
Written before any holdout label is read.

**eval/<fold>/metrics.json** — run_id-traceable metrics with sample sizes; units in
`evaluation/metrics.py::METRIC_UNITS`.

## Exported (`artifacts/`)

`manifests/<run_id>.json` (schema version, seeds, code/config/data/model hashes, fit_at, split
boundaries, target contract, artifact hashes), `metrics/`, `predictions/`, and `web/`
(`index.json`, `runtime.json`, per run `run.json`, `predictions_<fold>.json`,
`customers_<fold>.json`). Schemas: `src/clv_observatory/artifacts/schema.py` →
`web/src/schema/*.schema.json`.
