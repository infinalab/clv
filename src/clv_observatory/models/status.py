"""Explicit fit statuses. Degenerate training sets return a documented fallback, never NaN."""

from __future__ import annotations

from enum import StrEnum


class FitStatus(StrEnum):
    OK = "ok"
    NO_POSITIVE_LABELS = "no_positive_labels"            # P(Y>0) := 0, expected value := 0
    ALL_POSITIVE_LABELS = "all_positive_labels"          # P(Y>0) := 1, classifier not fit
    FEW_POSITIVES_CONSTANT_AMOUNT = "few_positives_constant_amount"  # E[Y|Y>0] := train mean of positives
    GLOBAL_FALLBACK_USED = "global_fallback_used"        # some rows scored with the global mean
