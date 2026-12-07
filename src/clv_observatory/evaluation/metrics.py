"""Holdout metrics. Undefined cases return value=None with a reason; nothing returns NaN.

Ranking metrics (captured value, normalized Gini) are defined for NONNEGATIVE outcomes only and
raise on signed targets. Ties in predictions are handled by tie-averaging: outcomes inside a group
of equal predictions are replaced by the group mean, which equals the expectation under uniformly
random tie-breaking and makes the result independent of row order.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Metric:
    value: float | None
    reason: str | None = None

    def to_json(self, digits: int = 6) -> dict[str, Any]:
        return {"value": None if self.value is None else round(float(self.value), digits), "reason": self.reason}


def _arr(y: Any, yhat: Any) -> tuple[np.ndarray, np.ndarray]:
    y, yhat = np.asarray(y, dtype=float), np.asarray(yhat, dtype=float)
    if y.shape != yhat.shape:
        raise ValueError("y and yhat must have the same shape")
    return y, yhat


def mae(y: Any, yhat: Any) -> Metric:
    y, yhat = _arr(y, yhat)
    return Metric(None, "no rows") if len(y) == 0 else Metric(float(np.abs(y - yhat).mean()))


def rmse(y: Any, yhat: Any) -> Metric:
    y, yhat = _arr(y, yhat)
    return Metric(None, "no rows") if len(y) == 0 else Metric(float(np.sqrt(((y - yhat) ** 2).mean())))


def wape(y: Any, yhat: Any) -> Metric:
    """sum(|y - yhat|) / sum(|y|)."""
    y, yhat = _arr(y, yhat)
    denom = float(np.abs(y).sum())
    if denom == 0:
        return Metric(None, "sum(|y|) is zero")
    return Metric(float(np.abs(y - yhat).sum()) / denom)


def aggregate_bias(y: Any, yhat: Any) -> Metric:
    """Signed aggregate bias: sum(yhat - y) / sum(|y|). Positive means over-forecast."""
    y, yhat = _arr(y, yhat)
    denom = float(np.abs(y).sum())
    if denom == 0:
        return Metric(None, "sum(|y|) is zero")
    return Metric(float((yhat - y).sum()) / denom)


def tie_averaged_outcomes(y: np.ndarray, yhat: np.ndarray) -> np.ndarray:
    """Outcomes ordered by descending prediction, with tied-prediction groups replaced by their mean."""
    order = np.argsort(-yhat, kind="stable")
    ys, ps = y[order], yhat[order]
    starts = np.r_[0, np.nonzero(ps[1:] != ps[:-1])[0] + 1]
    sizes = np.diff(np.r_[starts, len(ps)])
    return np.repeat(np.add.reduceat(ys, starts) / sizes, sizes)


def _require_nonnegative(y: np.ndarray, name: str) -> None:
    if (y < 0).any():
        raise ValueError(f"{name} is defined for nonnegative outcomes only; got a signed target")


def top_fraction_capture(y: Any, yhat: Any, fraction: float = 0.10) -> Metric:
    """Share of realized value held by the top `fraction` of rows ranked by prediction."""
    y, yhat = _arr(y, yhat)
    _require_nonnegative(y, "captured value")
    if len(y) == 0:
        return Metric(None, "no rows")
    total = float(y.sum())
    if total == 0:
        return Metric(None, "realized value sums to zero")
    k = int(np.ceil(fraction * len(y)))
    return Metric(float(tie_averaged_outcomes(y, yhat)[:k].sum()) / total)


def _gini(y: np.ndarray, yhat: np.ndarray) -> float:
    ys = tie_averaged_outcomes(y, yhat)
    n = len(ys)
    return float(np.cumsum(ys).sum() / ys.sum() / n - (n + 1) / (2 * n))


def normalized_gini(y: Any, yhat: Any) -> Metric:
    """Gini of the prediction ordering divided by the Gini of the oracle ordering (y ranked by y).

    1 = perfect ordering, 0 = uninformative (e.g. constant prediction), negative = worse than random.
    """
    y, yhat = _arr(y, yhat)
    _require_nonnegative(y, "normalized Gini")
    if len(y) == 0:
        return Metric(None, "no rows")
    if y.sum() == 0:
        return Metric(None, "realized value sums to zero")
    oracle = _gini(y, y)
    if oracle == 0:
        return Metric(None, "all outcomes are equal; oracle Gini is zero")
    return Metric(_gini(y, yhat) / oracle)


def brier(positive: Any, p: Any) -> Metric:
    positive, p = _arr(positive, p)
    return Metric(None, "no rows") if len(p) == 0 else Metric(float(((p - positive) ** 2).mean()))


def reliability_bins(positive: Any, p: Any, n_bins: int = 10) -> list[dict[str, Any]]:
    """Equal-width probability bins: count, mean predicted probability, observed positive rate."""
    positive, p = _arr(positive, p)
    idx = np.minimum((p * n_bins).astype(int), n_bins - 1)
    out = []
    for b in range(n_bins):
        mask = idx == b
        n = int(mask.sum())
        out.append({
            "bin": b, "lower": b / n_bins, "upper": (b + 1) / n_bins, "n": n,
            "mean_predicted": round(float(p[mask].mean()), 6) if n else None,
            "observed_rate": round(float(positive[mask].mean()), 6) if n else None,
        })
    return out


def decile_table(y: Any, yhat: Any, tie_key: Any, n_bins: int = 10) -> list[dict[str, Any]]:
    """Equal-count bins by ascending prediction (bin 1 = lowest). Ties are ordered by `tie_key`
    (entity_id, which is random by construction), so the table is deterministic."""
    y, yhat = _arr(y, yhat)
    n = len(y)
    tie_rank = np.unique(np.asarray(tie_key, dtype=str), return_inverse=True)[1]
    order = np.lexsort((tie_rank, yhat))
    bins = (np.arange(n) * n_bins) // max(n, 1)
    out = []
    for b in range(n_bins):
        rows = order[bins == b]
        if len(rows) == 0:
            continue
        out.append({"bin": b + 1, "n": int(len(rows)),
                    "mean_predicted": round(float(yhat[rows].mean()), 4),
                    "mean_observed": round(float(y[rows].mean()), 4),
                    "sum_predicted": round(float(yhat[rows].sum()), 2),
                    "sum_observed": round(float(y[rows].sum()), 2)})
    return out


def point_metrics(y: Any, yhat: Any) -> dict[str, dict[str, Any]]:
    return {
        "mae": mae(y, yhat).to_json(), "rmse": rmse(y, yhat).to_json(), "wape": wape(y, yhat).to_json(),
        "aggregate_bias": aggregate_bias(y, yhat).to_json(),
        "top10_capture": top_fraction_capture(y, yhat, 0.10).to_json(),
        "normalized_gini": normalized_gini(y, yhat).to_json(),
    }


METRIC_UNITS = {
    "mae": "USD per customer", "rmse": "USD per customer", "wape": "ratio", "aggregate_bias": "ratio",
    "top10_capture": "share of realized value", "normalized_gini": "ratio", "brier": "probability^2",
}
