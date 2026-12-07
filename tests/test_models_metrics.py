"""Model and metric semantics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from clv_observatory.evaluation import metrics as M
from clv_observatory.features.cohorts import COHORTS, assign_cohort
from clv_observatory.models.naive import CohortMeanBaseline
from clv_observatory.models.status import FitStatus
from clv_observatory.models.two_stage import StageParams, TwoStageModel

P = StageParams(max_depth=3, learning_rate=0.1, max_iter=40)


def make(n: int = 600, seed: int = 0) -> tuple[pd.DataFrame, np.ndarray]:
    rng = np.random.default_rng(seed)
    x = rng.normal(size=n)
    X = pd.DataFrame({"x": x, "noise": rng.normal(size=n), "cohort": rng.choice(["a", "b"], n)})
    y = np.where(rng.random(n) < 1 / (1 + np.exp(-x)), np.exp(3 + 0.5 * x + rng.normal(0, 0.4, n)), 0.0)
    return X, y


def model(**kw) -> TwoStageModel:
    return TwoStageModel(("x", "noise"), ("cohort",), P, P, min_positive=kw.pop("min_positive", 30), **kw)


def test_two_stage_uses_every_probability_continuously():
    """Check 9a: E[Y] = p * amount for all rows, including rows a 0.5 threshold would zero out."""
    X, y = make()
    m = model().fit(X, y)
    p, amount = m.predict_components(X)
    pred = m.predict(X)
    assert m.status == FitStatus.OK
    assert np.allclose(pred, p * amount)
    low = p < 0.5
    assert low.any() and (pred[low] > 0).all()                 # low-probability rows keep nonzero expected value
    assert (amount > 0).all() and len(np.unique(np.round(p, 6))) > 20
    # A thresholded variant would be a different (and lower) total.
    assert pred.sum() > np.where(low, 0, pred).sum()
    # Gamma objective targets the original-scale mean: fitted conditional amounts are unbiased in-sample.
    assert amount[y > 0].mean() == pytest.approx(y[y > 0].mean(), rel=0.02)


def test_two_stage_degenerate_training_sets_are_explicit():
    """Check 9b."""
    X, y = make(200)
    zero = model().fit(X, np.zeros(len(X)))
    assert zero.status == FitStatus.NO_POSITIVE_LABELS and (zero.predict(X) == 0).all()

    allpos = model().fit(X, np.abs(y) + 1.0)
    p, _ = allpos.predict_components(X)
    assert allpos.status == FitStatus.ALL_POSITIVE_LABELS and (p == 1).all()

    few_y = np.zeros(len(X)); few_y[:5] = [10, 20, 30, 40, 50]
    few = model().fit(X, few_y)
    _, amount = few.predict_components(X)
    assert few.status == FitStatus.FEW_POSITIVES_CONSTANT_AMOUNT and np.allclose(amount, 30.0)

    unseen = model().fit(X, y).predict(X.assign(cohort="never_seen"))
    assert np.isfinite(unseen).all()

    with pytest.raises(ValueError, match="zero training rows"):
        model().fit(X.iloc[:0], y[:0])
    with pytest.raises(ValueError, match="nonnegative"):
        model().fit(X, y - 5.0)

    base = CohortMeanBaseline(prior_strength=10).fit(X, y)
    out = base.predict(pd.DataFrame({"cohort": ["a", "zzz"]}))
    assert out[1] == pytest.approx(base.global_mean_) and base.status == FitStatus.GLOBAL_FALLBACK_USED
    n_a, mean_a = (X["cohort"] == "a").sum(), y[X["cohort"] == "a"].mean()
    assert out[0] == pytest.approx((n_a * mean_a + 10 * y.mean()) / (n_a + 10))


def test_positive_rescaling_keeps_ranking_and_changes_calibration():
    """Check 10."""
    X, y = make()
    pred = model().fit(X, y).predict(X)
    for k in (0.5, 2.0, 7.3):
        assert M.top_fraction_capture(y, pred * k).value == pytest.approx(M.top_fraction_capture(y, pred).value)
        assert M.normalized_gini(y, pred * k).value == pytest.approx(M.normalized_gini(y, pred).value)
    assert M.aggregate_bias(y, pred * 2).value == pytest.approx(2 * M.aggregate_bias(y, pred).value + 1)
    assert M.mae(y, pred * 2).value > M.mae(y, pred).value


def test_zero_denominators_are_undefined_with_a_reason():
    """Check 11."""
    zeros = np.zeros(4)
    for fn in (M.wape, M.aggregate_bias, M.top_fraction_capture, M.normalized_gini):
        out = fn(zeros, np.array([1.0, 2.0, 3.0, 4.0]))
        assert out.value is None and out.reason
    assert M.normalized_gini(np.full(4, 5.0), np.arange(4.0)).value is None        # oracle Gini is zero
    assert M.mae([], []).value is None
    assert M.wape(zeros, zeros).to_json() == {"value": None, "reason": "sum(|y| ) is zero".replace("| )", "|)")}


def test_ranking_metrics_match_hand_computed_cases():
    y = np.array([10.0, 0.0, 30.0, 0.0])
    assert M.normalized_gini(y, y).value == pytest.approx(1.0)
    assert M.normalized_gini(np.array([1.0, 2.0, 3.0]), np.array([3.0, 2.0, 1.0])).value == pytest.approx(-1.0)
    # Order by prediction: 10, 30, 0, 0 -> Lorenz sums 0.25+1+1+1 = 3.25; G = 3.25/4 - 5/8 = 0.1875.
    # Oracle order 30, 10, 0, 0 -> 0.75+1+1+1 = 3.75; G = 0.3125. Ratio = 0.6.
    pred = np.array([3.0, 0.0, 2.0, 1.0])
    assert M.normalized_gini(y, pred).value == pytest.approx(0.6)
    assert M.top_fraction_capture(y, pred, 0.25).value == pytest.approx(0.25)
    assert M.top_fraction_capture(y, pred, 0.50).value == pytest.approx(1.0)
    # Constant prediction: tie-averaging makes it exactly uninformative, independent of row order.
    const = np.ones(4)
    assert M.normalized_gini(y, const).value == pytest.approx(0.0)
    assert M.top_fraction_capture(y, const, 0.25).value == pytest.approx(0.25)
    assert M.top_fraction_capture(y[::-1], const, 0.25).value == pytest.approx(0.25)
    # Hand-computed point metrics.
    assert M.wape([10, 0, 30], [5, 5, 30]).value == pytest.approx(10 / 40)
    assert M.aggregate_bias([10, 0, 30], [5, 5, 40]).value == pytest.approx(10 / 40)
    with pytest.raises(ValueError, match="nonnegative"):
        M.top_fraction_capture(np.array([-1.0, 2.0]), np.array([1.0, 2.0]))
    with pytest.raises(ValueError, match="nonnegative"):
        M.normalized_gini(np.array([-1.0, 2.0]), np.array([1.0, 2.0]))


def test_reliability_and_brier():
    pos = np.array([0, 0, 1, 1.0])
    p = np.array([0.05, 0.15, 0.95, 0.85])
    assert M.brier(pos, p).value == pytest.approx((0.05**2 + 0.15**2 + 0.05**2 + 0.15**2) / 4)
    bins = M.reliability_bins(pos, p)
    assert sum(b["n"] for b in bins) == 4 and bins[9]["observed_rate"] == 1.0 and bins[5]["mean_predicted"] is None


def test_cohorts_are_exclusive_exhaustive_and_follow_precedence():
    f = pd.DataFrame({
        "tenure_days":     [10, 10, 400, 400, 400, 400],
        "orders_lookback": [0, 9, 0, 9, 2, 5],
        "orders_365d":     [0, 9, 0, 9, 2, 0],
    })
    assert assign_cohort(f).tolist() == ["new", "new", "never_purchased", "high_frequency", "low_frequency", "low_frequency"]
    assert set(assign_cohort(f)) <= set(COHORTS)
