"""Evaluation slices built from predictors available at as_of (never from the future label)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .metrics import aggregate_bias, mae, wape

TENURE_EDGES = (90.0, 365.0, 730.0)
TENURE_LABELS = ("<90d", "90-365d", "1-2y", "2y+")
ACTIVITY_EDGES = (1.0, 6.0, 21.0)
ACTIVITY_LABELS = ("0 days", "1-5 days", "6-20 days", "21+ days")
VALUE_LABELS = ("zero", "low", "mid", "high")

SLICE_DIMENSIONS = {
    "cohort": "Demo cohort at as_of",
    "tenure_bucket": "Tenure at as_of",
    "activity_bucket": "Active days in the trailing 90 days",
    "value_segment": "Trailing-365-day spend (positive spend split at training terciles)",
}


def fit_value_edges(train_spend_365d: np.ndarray) -> list[float]:
    """Tercile edges of positive trailing spend, fit on TRAINING rows only."""
    pos = train_spend_365d[train_spend_365d > 0]
    if len(pos) < 3:
        return []
    return [round(float(q), 2) for q in np.quantile(pos, [1 / 3, 2 / 3])]


def add_segments(features: pd.DataFrame, value_edges: list[float]) -> pd.DataFrame:
    out = pd.DataFrame(index=features.index)
    out["tenure_bucket"] = np.array(TENURE_LABELS, dtype=object)[np.searchsorted(TENURE_EDGES, features["tenure_days"], side="right")]
    out["activity_bucket"] = np.array(ACTIVITY_LABELS, dtype=object)[np.searchsorted(ACTIVITY_EDGES, features["active_days_90d"], side="right")]
    spend = features["spend_365d"].to_numpy()
    if value_edges:
        seg = np.where(spend <= 0, 0, 1 + np.searchsorted(value_edges, spend, side="right"))
    else:
        seg = np.where(spend <= 0, 0, 2)
    out["value_segment"] = np.array(VALUE_LABELS, dtype=object)[seg]
    return out


def slice_table(df: pd.DataFrame, y_col: str, pred_cols: dict[str, str]) -> list[dict[str, Any]]:
    rows = []
    for dim in SLICE_DIMENSIONS:
        for segment, g in df.groupby(dim, sort=True):
            y = g[y_col].to_numpy()
            rows.append({
                "dimension": dim, "segment": str(segment), "n": int(len(g)),
                "mean_observed": round(float(y.mean()), 4), "sum_observed": round(float(y.sum()), 2),
                "positive_rate": round(float((y > 0).mean()), 6),
                "models": {
                    name: {"mean_predicted": round(float(g[col].mean()), 4), "mae": mae(y, g[col]).to_json(),
                           "wape": wape(y, g[col]).to_json(), "aggregate_bias": aggregate_bias(y, g[col]).to_json()}
                    for name, col in pred_cols.items()
                },
            })
    return rows
