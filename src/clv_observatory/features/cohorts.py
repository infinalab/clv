"""Four DEMO cohorts defined only from information visible at as_of.

These are illustrative rules for this independent project. They are not the cohort definitions of
any production system. Rules are evaluated in precedence order, so the cohorts are mutually
exclusive and jointly exhaustive over the eligible population.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

NEW_TENURE_DAYS = 90
HIGH_FREQ_MIN_ORDERS_365D = 4

COHORTS = ("new", "never_purchased", "high_frequency", "low_frequency")
COHORT_RULES = (
    {"cohort": "new", "precedence": 1, "rule": f"tenure_days < {NEW_TENURE_DAYS}"},
    {"cohort": "never_purchased", "precedence": 2, "rule": "no known order inside the lookback window"},
    {"cohort": "high_frequency", "precedence": 3, "rule": f"orders_365d >= {HIGH_FREQ_MIN_ORDERS_365D}"},
    {"cohort": "low_frequency", "precedence": 4, "rule": "everyone else (sparse or lapsed purchasers)"},
)


def assign_cohort(features: pd.DataFrame) -> pd.Series:
    conditions = [
        features["tenure_days"] < NEW_TENURE_DAYS,
        features["orders_lookback"] == 0,
        features["orders_365d"] >= HIGH_FREQ_MIN_ORDERS_365D,
    ]
    return pd.Series(np.select(conditions, COHORTS[:3], default=COHORTS[3]), index=features.index, dtype="object")
