"""Data-derived, deployment-faithful temporal splits.

At simulated deployment time d (= fit_at = the test origin), a training origin u is eligible only if
    u + horizon + settlement_lag <= d
so that its label was fully known when the model was fit. Hyperparameters are chosen on an inner
split that obeys the same rule one step earlier; the test period is never used for selection.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from ..contracts import TargetIdentity
from ..timeutil import add_months, horizon_end


class InfeasibleSplitError(ValueError):
    pass


@dataclass(frozen=True)
class Fold:
    fold_id: str
    test_origin: datetime
    fit_at: datetime
    train_origins: tuple[datetime, ...]
    inner_train_origins: tuple[datetime, ...]
    inner_val_origin: datetime
    test_label_end: datetime
    test_maturity: datetime
    label_snapshot_at: datetime

    @property
    def all_origins(self) -> tuple[datetime, ...]:
        return tuple(sorted({*self.train_origins, self.test_origin}))


def origin_grid(start: datetime, step_months: int, until: datetime) -> list[datetime]:
    out, k = [], 0
    while (o := add_months(start, k * step_months)) <= until:
        out.append(o)
        k += 1
    return out


def label_known_by(origin: datetime, target: TargetIdentity, lag_days: int) -> datetime:
    return horizon_end(origin, target.horizon, target.horizon_unit) + timedelta(days=lag_days)


def derive_fold(
    fold_id: str, test_origin: datetime, *, target: TargetIdentity, origin_start: datetime,
    origin_step_months: int, lag_days: int, data_start: datetime, watermark: datetime,
) -> Fold:
    if origin_start < data_start:
        raise InfeasibleSplitError(f"origin_start {origin_start} precedes data start {data_start}")
    test_label_end = horizon_end(test_origin, target.horizon, target.horizon_unit)
    test_maturity = test_label_end + timedelta(days=lag_days)
    if test_maturity > watermark:
        raise InfeasibleSplitError(
            f"{fold_id}: test label for origin {test_origin:%Y-%m-%d} matures at {test_maturity:%Y-%m-%d}, "
            f"after the data watermark {watermark:%Y-%m-%d}. The holdout outcome is not yet observable.")
    fit_at = test_origin
    grid = origin_grid(origin_start, origin_step_months, fit_at)
    train = tuple(u for u in grid if label_known_by(u, target, lag_days) <= fit_at)
    if not train:
        raise InfeasibleSplitError(
            f"{fold_id}: no training origin has a mature label by fit_at {fit_at:%Y-%m-%d} "
            f"(first origin {origin_start:%Y-%m-%d}, horizon {target.horizon} {target.horizon_unit}, lag {lag_days}d)")
    inner_val = train[-1]
    inner_train = tuple(u for u in train if label_known_by(u, target, lag_days) <= inner_val)
    if not inner_train:
        raise InfeasibleSplitError(
            f"{fold_id}: no origin has a mature label before the inner validation origin {inner_val:%Y-%m-%d}; "
            "hyperparameters cannot be selected on earlier outcomes. Extend history or shorten the horizon.")
    return Fold(fold_id, test_origin, fit_at, train, inner_train, inner_val, test_label_end, test_maturity, watermark)


def assert_labels_known(label_snapshot_at: datetime, label_end: datetime, lag_days: int, fit_at: datetime, what: str) -> None:
    """Guard used at fit time: a label may be used only if it was mature and snapshotted by fit_at."""
    if label_snapshot_at > fit_at or label_end + timedelta(days=lag_days) > fit_at:
        raise InfeasibleSplitError(
            f"{what}: label ending {label_end:%Y-%m-%d} (snapshot {label_snapshot_at:%Y-%m-%d}) "
            f"is not known at fit_at {fit_at:%Y-%m-%d}")
