# Methodology

## Synthetic data

`data/generate.py` draws, per customer, a latent segment, purchase rate, order-value scale,
monthly dormancy and reactivation hazards, campaign sensitivity, category and brand preferences,
coupon, refund and visit propensities. Orders are Poisson per day with intensity shaped by the
latent alive/dormant state, 618 / 11.11-style campaign windows and a pre-campaign deferral dip.
Outcomes are zero-heavy and right-skewed. Settlement delay sets `available_at`; ~1.5% of orders
arrive 5–75 days late; ~0.4% of order lines later receive a replacing revision. Refunds are
separate debit events.

Two regimes share one contract and split design: `default` (stationary) and `drift` (from 2023,
stronger campaigns, heavier-tailed order values, weaker off-campaign demand). The mechanisms are
illustrative and estimate no real population.

## As-of processing

A snapshot at cutoff `k` contains only rows with `available_at <= k` and the latest known revision
of each event. Features for origin `d` read the snapshot at `d` and additionally filter
`available_at <= d` in SQL, so the knowledge-time predicate holds even if a later snapshot is
passed by mistake. Snapshots are write-once and content-hashed: a different result for an existing
cutoff raises. A restated view is simply a later snapshot under its own id.

## Splits

`evaluation/splits.py` derives each fold from the data rather than from hard-coded dates:

- `fit_at` = test origin `d`.
- Training origins: every grid origin `u` with `u + horizon + 30 d <= d`. Their labels are read from
  the snapshot at `d`.
- Hyperparameter selection: validate on the latest training origin `v`, fitting on origins `u` with
  `u + horizon + 30 d <= v`. The holdout is never touched.
- Holdout labels come from the watermark snapshot and must be mature there.

Any infeasible request (holdout not yet mature, no mature training origin, no earlier origin for
selection) raises `InfeasibleSplitError`. The `train` stage writes holdout-origin predictions
without opening the holdout label directory; `evaluate` joins them afterwards.

Customers recur across origins and folds, as they do in a deployed existing-customer model. Entity
IDs are not features.

## Models

- **Run rate**: trailing-365-day spend × horizon in years. No fitting, not annualised for short
  tenure.
- **Cohort mean**: training mean per demo cohort, shrunk to the global mean
  `(n·mean_c + m·global)/(n + m)`, `m = 50`; unseen cohorts fall back to the global mean.
- **Two-stage**: `E[Y|X] = P(Y>0|X) · E[Y|Y>0,X]`. A `HistGradientBoostingClassifier` on all
  rows and a `HistGradientBoostingRegressor(loss="gamma")` on positive rows. The Gamma deviance
  with log link targets the original-scale conditional mean, so no log-retransformation correction
  is needed. Both parts are scored for every row; no threshold. Stage-wise selection over an
  8-point grid: classifier by log loss, amount model by Gamma deviance on positives.
- Degenerate fits return a documented `FitStatus` (no positives → 0; all positive → p = 1; fewer
  than 30 positives → constant amount) instead of NaN.

## Evaluation

MAE, RMSE, WAPE `Σ|y−ŷ|/Σ|y|`, signed aggregate bias `Σ(ŷ−y)/Σ|y|`; top-10% captured value and
normalized Gini for the nonnegative target (ties averaged, so results do not depend on row order;
hand-computed cases are tested); decile predicted-vs-observed; Brier score and reliability bins for
`P(Y>0)`. Undefined metrics return `null` with a reason. Slices (cohort, tenure, recent activity,
trailing-spend segment) use only as-of predictors; trailing-spend terciles are fit on training rows.

Model differences carry 95% percentile bootstrap intervals over holdout customers (1,000
resamples). They describe sampling noise within one origin only.

The "multiply by a constant" comparison in the app is an analytic transformation of existing
predictions, labelled as such. It is not a model.

## Reproducibility

Same code + config → identical data, model and artifact hashes (tested). DuckDB runs
single-threaded and monetary features are rounded to cents because parallel floating-point
summation order otherwise moves tree splits. Wall time and peak RSS are written to `runtime.json`,
which is excluded from hashes.
