"""Two-stage estimator for a nonnegative target:  E[Y|X] = P(Y>0|X) * E[Y|Y>0,X].

* The classifier is trained on ALL training rows.
* The amount model is trained on rows with an observed positive label, with a Gamma deviance and
  log link. That objective estimates the conditional MEAN on the original currency scale, so there
  is no log-target retransformation bias to correct.
* Both components are scored for every row and multiplied. No 0.5 threshold is applied anywhere.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

from .status import FitStatus


@dataclass(frozen=True)
class StageParams:
    max_depth: int
    learning_rate: float
    max_iter: int

    def as_dict(self) -> dict[str, Any]:
        return {"max_depth": self.max_depth, "learning_rate": self.learning_rate, "max_iter": self.max_iter}


@dataclass
class TwoStageModel:
    numeric_features: tuple[str, ...]
    categorical_features: tuple[str, ...]
    clf_params: StageParams
    amt_params: StageParams
    seed: int = 7
    min_positive: int = 30
    name: str = "two_stage"
    status: FitStatus = FitStatus.OK
    categories_: dict[str, list[str]] = field(default_factory=dict)
    clf_: HistGradientBoostingClassifier | None = None
    amt_: HistGradientBoostingRegressor | None = None
    const_p_: float | None = None
    const_amount_: float | None = None

    # -- encoding ------------------------------------------------------------------------------
    def _matrix(self, X: pd.DataFrame, fit: bool) -> np.ndarray:
        cols = [X[c].to_numpy(dtype=float) for c in self.numeric_features]
        for c in self.categorical_features:
            if fit:
                self.categories_[c] = sorted(pd.unique(X[c].dropna()))
            codes = {v: float(i) for i, v in enumerate(self.categories_[c])}
            # Categories unseen in training become NaN and follow the model's missing-value path.
            cols.append(X[c].map(codes).to_numpy(dtype=float))
        return np.column_stack(cols)

    def _common(self, p: StageParams) -> dict[str, Any]:
        n_num = len(self.numeric_features)
        cat_idx = list(range(n_num, n_num + len(self.categorical_features)))
        return dict(max_depth=p.max_depth, learning_rate=p.learning_rate, max_iter=p.max_iter,
                    min_samples_leaf=20, l2_regularization=1.0, early_stopping=False,
                    categorical_features=cat_idx or None, random_state=self.seed)

    # -- fit / predict -------------------------------------------------------------------------
    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "TwoStageModel":
        y = np.asarray(y, dtype=float)
        if len(y) == 0:
            raise ValueError("cannot fit the two-stage model on zero training rows")
        if (y < 0).any():
            raise ValueError("two-stage model requires a nonnegative target; got negative labels "
                             "(a signed net target needs a different model)")
        M = self._matrix(X, fit=True)
        pos = y > 0
        n_pos = int(pos.sum())
        self.status = FitStatus.OK
        if n_pos == 0:
            self.status, self.const_p_, self.const_amount_ = FitStatus.NO_POSITIVE_LABELS, 0.0, 0.0
            return self
        if n_pos == len(y):
            self.status, self.const_p_ = FitStatus.ALL_POSITIVE_LABELS, 1.0
        else:
            self.clf_ = HistGradientBoostingClassifier(**self._common(self.clf_params)).fit(M, pos.astype(int))
        if n_pos < self.min_positive:
            self.const_amount_ = float(y[pos].mean())
            if self.status == FitStatus.OK:
                self.status = FitStatus.FEW_POSITIVES_CONSTANT_AMOUNT
        else:
            self.amt_ = HistGradientBoostingRegressor(loss="gamma", **self._common(self.amt_params)).fit(M[pos], y[pos])
        return self

    def predict_components(self, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        """(P(Y>0|X), E[Y|Y>0,X]) for every row."""
        M = self._matrix(X, fit=False)
        n = len(X)
        p = np.full(n, self.const_p_) if self.clf_ is None else self.clf_.predict_proba(M)[:, 1]
        amount = np.full(n, self.const_amount_) if self.amt_ is None else self.amt_.predict(M)
        if not (np.isfinite(p).all() and np.isfinite(amount).all()):
            raise FloatingPointError("two-stage model produced non-finite predictions")
        return p.astype(float), amount.astype(float)

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        p, amount = self.predict_components(X)
        return p * amount
