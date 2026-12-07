"""Fold training (labels known at fit_at only) and holdout evaluation (labels from the later snapshot).

`train_fold` never receives test labels. It writes test-origin predictions; `evaluate_fold` joins
them to independently matured outcomes afterwards.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product
from typing import Any, Callable

import numpy as np
import pandas as pd
from sklearn.metrics import log_loss, mean_gamma_deviance

from ..config import Config
from ..contracts import BASIS_GROSS, BASIS_NET
from ..features.asof import CATEGORICAL_FEATURES, NUMERIC_FEATURES
from ..features.cohorts import COHORTS
from ..models.naive import CohortMeanBaseline, RunRateBaseline
from ..models.two_stage import StageParams, TwoStageModel
from . import metrics as M
from .slices import add_segments, fit_value_edges, slice_table
from .splits import Fold, assert_labels_known

MODEL_ORDER = ("naive_run_rate", "naive_cohort_mean", "two_stage")
MODEL_LABELS = {
    "naive_run_rate": "Naive: trailing-12-month run rate",
    "naive_cohort_mean": "Naive: shrunk cohort mean",
    "two_stage": "Two-stage: P(Y>0) x E[Y|Y>0]",
}


def horizon_years(cfg: Config) -> float:
    t = cfg.target
    return t.horizon / 12.0 if t.horizon_unit == "calendar_month" else t.horizon / 365.0


def assemble(features: pd.DataFrame, labels: pd.DataFrame, fold: Fold, lag_days: int, what: str) -> pd.DataFrame:
    """Join one origin's features to its labels, refusing immature or not-yet-known labels."""
    usable = labels.loc[labels["mature"]]
    if len(usable) != len(labels):
        raise ValueError(f"{what}: immature labels reached model fitting")
    for (snap_at, end), _ in usable.groupby(["label_snapshot_at", "label_end"]):
        assert_labels_known(snap_at.to_pydatetime(), end.to_pydatetime(), lag_days, fold.fit_at, what)
    df = features.merge(usable[["entity_id", "as_of", BASIS_GROSS]], on=["entity_id", "as_of"], how="inner", validate="one_to_one")
    if len(df) != len(features):
        raise ValueError(f"{what}: {len(features) - len(df)} feature rows have no label")
    return df.rename(columns={BASIS_GROSS: "y"})


def _grid(cfg: Config) -> list[StageParams]:
    m = cfg.model
    return [StageParams(d, lr, it) for d, lr, it in product(m.max_depth, m.learning_rate, m.max_iter)]


def _model(cfg: Config, clf: StageParams, amt: StageParams) -> TwoStageModel:
    return TwoStageModel(NUMERIC_FEATURES, CATEGORICAL_FEATURES, clf, amt, seed=cfg.model.seed, min_positive=cfg.model.min_positive)


def select_hyperparameters(cfg: Config, inner_train: pd.DataFrame, inner_val: pd.DataFrame) -> dict[str, Any]:
    """Stage-wise selection on the inner validation origin with proper scores:
    classifier by log loss on all validation rows, amount model by mean Gamma deviance on positives."""
    grid = _grid(cfg)
    yv = inner_val["y"].to_numpy()
    pos = yv > 0
    candidates = []
    for params in grid:
        model = _model(cfg, params, params).fit(inner_train, inner_train["y"].to_numpy())
        p, amount = model.predict_components(inner_val)
        clf_score = float(log_loss(pos.astype(int), np.clip(p, 1e-9, 1 - 1e-9), labels=[0, 1])) if model.clf_ is not None else None
        amt_score = float(mean_gamma_deviance(yv[pos], amount[pos])) if model.amt_ is not None and pos.any() else None
        candidates.append({"params": params.as_dict(), "status": str(model.status),
                           "classifier_log_loss": None if clf_score is None else round(clf_score, 6),
                           "amount_gamma_deviance": None if amt_score is None else round(amt_score, 6)})

    def best(key: str) -> StageParams:
        scored = [(c[key], i) for i, c in enumerate(candidates) if c[key] is not None]
        return grid[min(scored)[1]] if scored else grid[0]

    return {"classifier": best("classifier_log_loss"), "amount": best("amount_gamma_deviance"), "candidates": candidates,
            "n_inner_train": int(len(inner_train)), "n_inner_val": int(len(inner_val))}


@dataclass
class FoldTraining:
    predictions: pd.DataFrame
    info: dict[str, Any]


def train_fold(cfg: Config, fold: Fold, load_features: Callable, load_train_labels: Callable) -> FoldTraining:
    lag = cfg.split.settlement_lag_days
    per_origin = {u: assemble(load_features(u), load_train_labels(fold, u), fold, lag, f"{fold.fold_id} train origin {u:%Y-%m-%d}")
                  for u in fold.train_origins}
    train = pd.concat([per_origin[u] for u in fold.train_origins], ignore_index=True)
    inner_train = pd.concat([per_origin[u] for u in fold.inner_train_origins], ignore_index=True)
    inner_val = per_origin[fold.inner_val_origin]

    sel = select_hyperparameters(cfg, inner_train, inner_val)
    y = train["y"].to_numpy()
    two_stage = _model(cfg, sel["classifier"], sel["amount"]).fit(train, y)
    run_rate = RunRateBaseline(horizon_years(cfg)).fit(train, y)
    cohort_mean = CohortMeanBaseline(cfg.model.cohort_prior_strength).fit(train, y)
    value_edges = fit_value_edges(train["spend_365d"].to_numpy())

    test = load_features(fold.test_origin)
    p, amount = two_stage.predict_components(test)
    pred = pd.concat([test.reset_index(drop=True), add_segments(test, value_edges).reset_index(drop=True)], axis=1)
    pred["p_positive"] = np.round(p, 6)
    pred["cond_amount"] = np.round(amount, 4)
    pred["pred_two_stage"] = np.round(p * amount, 4)
    pred["pred_naive_run_rate"] = np.round(run_rate.predict(test), 4)
    pred["pred_naive_cohort_mean"] = np.round(cohort_mean.predict(test), 4)

    info = {
        "fold_id": fold.fold_id,
        "n_train_rows": int(len(train)),
        "n_train_entities": int(train["entity_id"].nunique()),
        "train_rows_by_origin": {f"{u:%Y-%m-%d}": int(len(per_origin[u])) for u in fold.train_origins},
        "train_positive_rate": round(float((y > 0).mean()), 6),
        "train_mean_label": round(float(y.mean()), 4),
        "train_label_snapshot_at": f"{fold.fit_at:%Y-%m-%d}",
        "n_test_rows": int(len(test)),
        "value_segment_edges": value_edges,
        "feature_names": list(NUMERIC_FEATURES + CATEGORICAL_FEATURES),
        "selection": {"criterion": "stage-wise on inner validation: classifier log loss; amount Gamma deviance on positives",
                      "classifier": sel["classifier"].as_dict(), "amount": sel["amount"].as_dict(),
                      "candidates": sel["candidates"], "n_inner_train": sel["n_inner_train"], "n_inner_val": sel["n_inner_val"]},
        "models": {
            "naive_run_rate": {"status": str(run_rate.status), "params": {"horizon_years": round(run_rate.horizon_years, 6)}},
            "naive_cohort_mean": {"status": str(cohort_mean.status),
                                  "params": {"prior_strength": cohort_mean.prior_strength,
                                             "global_mean": round(cohort_mean.global_mean_, 4),
                                             "cohort_means": {c: round(v, 4) for c, v in sorted(cohort_mean.cohort_means_.items())},
                                             "cohort_n": dict(sorted(cohort_mean.cohort_n_.items()))}},
            "two_stage": {"status": str(two_stage.status),
                          "params": {"classifier": sel["classifier"].as_dict(), "amount": sel["amount"].as_dict(),
                                     "amount_loss": "gamma (log link)", "min_samples_leaf": 20, "l2_regularization": 1.0,
                                     "seed": cfg.model.seed}},
        },
    }
    return FoldTraining(pred, info)


def _bootstrap(y: np.ndarray, preds: dict[str, np.ndarray], n_resamples: int, seed: int) -> list[dict[str, Any]]:
    """Percentile intervals for (two_stage - baseline) from resampling test customers.

    One row per customer per fold, so resampling rows resamples customers. This quantifies sampling
    noise within one test origin only; it says nothing about variation across time periods.
    """
    rng = np.random.default_rng(seed)
    fns = {"mae": M.mae, "wape": M.wape, "top10_capture": M.top_fraction_capture}
    draws: dict[tuple[str, str], list[float]] = {(b, m): [] for b in preds if b != "two_stage" for m in fns}
    n = len(y)
    for _ in range(n_resamples):
        idx = rng.integers(0, n, n)
        yb = y[idx]
        vals = {name: {m: fn(yb, p[idx]).value for m, fn in fns.items()} for name, p in preds.items()}
        for (b, m), acc in draws.items():
            if vals["two_stage"][m] is not None and vals[b][m] is not None:
                acc.append(vals["two_stage"][m] - vals[b][m])
    out = []
    for (b, m), acc in draws.items():
        point = fns[m](y, preds["two_stage"]).value
        base = fns[m](y, preds[b]).value
        ok = len(acc) >= max(10, n_resamples // 2) and point is not None and base is not None
        out.append({
            "metric": m, "model": "two_stage", "baseline": b,
            "difference": round(point - base, 6) if ok else None,
            "ci_low": round(float(np.quantile(acc, 0.025)), 6) if ok else None,
            "ci_high": round(float(np.quantile(acc, 0.975)), 6) if ok else None,
            "n_resamples": len(acc), "level": 0.95,
        })
    return out


def evaluate_fold(cfg: Config, fold: Fold, predictions: pd.DataFrame, test_labels: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    if not test_labels["mature"].all():
        raise ValueError(f"{fold.fold_id}: holdout labels are not mature; refusing to evaluate")
    df = predictions.merge(test_labels[["entity_id", "as_of", BASIS_GROSS, "refund_component", BASIS_NET]],
                           on=["entity_id", "as_of"], how="inner", validate="one_to_one")
    if len(df) != len(predictions):
        raise ValueError(f"{fold.fold_id}: {len(predictions) - len(df)} predictions have no holdout label")
    df = df.rename(columns={BASIS_GROSS: "y", BASIS_NET: "y_net"}).sort_values("entity_id").reset_index(drop=True)
    y = df["y"].to_numpy()
    preds = {m: df[f"pred_{m}"].to_numpy() for m in MODEL_ORDER}
    positive = (y > 0).astype(float)
    p = df["p_positive"].to_numpy()
    scale = 2.0
    result = {
        "fold_id": fold.fold_id,
        "n_test": int(len(df)),
        "test_positive_rate": round(float(positive.mean()), 6),
        "test_mean_observed": round(float(y.mean()), 4),
        "test_sum_observed": round(float(y.sum()), 2),
        "metrics": {m: M.point_metrics(y, preds[m]) for m in MODEL_ORDER},
        "deciles": {m: M.decile_table(y, preds[m], df["entity_id"].to_numpy()) for m in MODEL_ORDER},
        "probability": {"model": "two_stage", "brier": M.brier(positive, p).to_json(),
                        "base_rate_brier": M.brier(positive, np.full(len(y), positive.mean())).to_json(),
                        "reliability": M.reliability_bins(positive, p)},
        "slices": slice_table(df, "y", {m: f"pred_{m}" for m in MODEL_ORDER}),
        "bootstrap": _bootstrap(y, preds, cfg.model.bootstrap_resamples, cfg.model.seed),
        "rescale_demo": {
            "note": "Educational transformation of existing two-stage predictions. Not a trained model.",
            "factor": scale, "base_model": "two_stage",
            "original": M.point_metrics(y, preds["two_stage"]), "rescaled": M.point_metrics(y, preds["two_stage"] * scale),
        },
        "reconciliation": {
            "gross_recorded_spend": round(float(y.sum()), 2),
            "refund_component": round(float(df["refund_component"].sum()), 2),
            "net_recorded_value": round(float(df["y_net"].sum()), 2),
            "residual": round(float(y.sum() + df["refund_component"].sum() - df["y_net"].sum()), 2),
            "customers_with_negative_net": int((df["y_net"] < 0).sum()),
        },
        "cohort_counts": {c: int((df["cohort"] == c).sum()) for c in COHORTS},
    }
    return df, result
