"""Naive baselines. All statistics are fit on training rows only."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .status import FitStatus


@dataclass
class RunRateBaseline:
    """Next-horizon spend = trailing-365-day gross spend scaled to the horizon length. No fitting.

    Deliberately crude: customers with under a year of tenure are not annualized, so their forecast
    is biased low. That bias is part of what the baseline is meant to expose.
    """

    horizon_years: float
    name: str = "naive_run_rate"
    status: FitStatus = FitStatus.OK

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "RunRateBaseline":
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return X["spend_365d"].to_numpy(dtype=float) * self.horizon_years


@dataclass
class CohortMeanBaseline:
    """Training mean of the cohort, shrunk toward the global training mean.

    shrunk_c = (n_c * mean_c + m * global) / (n_c + m). Sparse cohorts lean on the global mean;
    cohorts unseen in training fall back to it entirely.
    """

    prior_strength: float = 50.0
    name: str = "naive_cohort_mean"
    status: FitStatus = FitStatus.OK
    global_mean_: float = 0.0
    cohort_means_: dict[str, float] = field(default_factory=dict)
    cohort_n_: dict[str, int] = field(default_factory=dict)

    def fit(self, X: pd.DataFrame, y: np.ndarray) -> "CohortMeanBaseline":
        if len(y) == 0:
            raise ValueError("cannot fit a baseline on zero training rows")
        y = np.asarray(y, dtype=float)
        self.global_mean_ = float(y.mean())
        grouped = pd.DataFrame({"cohort": X["cohort"].to_numpy(), "y": y}).groupby("cohort")["y"].agg(["sum", "count"])
        m = self.prior_strength
        self.cohort_means_ = {c: float((r["sum"] + m * self.global_mean_) / (r["count"] + m)) for c, r in grouped.iterrows()}
        self.cohort_n_ = {c: int(r["count"]) for c, r in grouped.iterrows()}
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        mapped = X["cohort"].map(self.cohort_means_)
        if mapped.isna().any():
            self.status = FitStatus.GLOBAL_FALLBACK_USED
        return mapped.fillna(self.global_mean_).to_numpy(dtype=float)
