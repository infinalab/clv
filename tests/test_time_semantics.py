"""Knowledge-time, revision, boundary and maturity semantics on hand-built ledgers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from clv_observatory.contracts import BASIS_GROSS, BASIS_NET
from clv_observatory.data.ingest import IngestConflictError, ingest, read_table
from clv_observatory.data.snapshot import SnapshotImmutableError, materialize
from clv_observatory.evaluation.backtest import assemble
from clv_observatory.evaluation.splits import InfeasibleSplitError, assert_labels_known, derive_fold
from clv_observatory.features.asof import build_features
from clv_observatory.labels.build import build_labels, mature_only
from clv_observatory.timeutil import add_months, horizon_end

from conftest import ledger_row, ts, write_raw


def feats(cfg, snap, as_of, **kw):
    return build_features(snap, as_of, currency="USD", lookback_months=18, calendar=cfg.calendar, **kw).set_index("entity_id")


def test_late_arriving_event_is_excluded_from_earlier_features(tmp_path, smoke_cfg):
    """Check 1: event_time before as_of, available_at after as_of -> invisible at as_of."""
    raw = tmp_path / "raw"
    write_raw(raw, [
        ledger_row("a", "c1", "2021-03-01T10:00:00", 40.0),
        ledger_row("b", "c1", "2021-03-10T10:00:00", 60.0, available_at="2021-05-20T00:00:00"),
    ])
    as_of = ts("2021-04-01T00:00:00")
    strict = feats(smoke_cfg, materialize(raw, tmp_path / "s", as_of), as_of).loc["c1"]
    assert strict["orders_lookback"] == 1 and strict["spend_lookback"] == 40.0

    later = materialize(raw, tmp_path / "s", ts("2021-06-01T00:00:00"))
    # Even when handed a later snapshot, the default knowledge cutoff (= as_of) still hides the late event.
    assert feats(smoke_cfg, later, as_of).loc["c1", "spend_lookback"] == 40.0
    # Only an explicit restated view (knowledge cutoff after arrival) sees it.
    restated = feats(smoke_cfg, later, as_of, knowledge_cutoff=later.cutoff).loc["c1"]
    assert restated["orders_lookback"] == 2 and restated["spend_lookback"] == 100.0


def test_later_revision_does_not_change_the_original_snapshot(tmp_path):
    """Check 2: replacement revisions create a new snapshot; the old one is immutable."""
    raw, snaps = tmp_path / "raw", tmp_path / "s"
    write_raw(raw, [ledger_row("a", "c1", "2021-03-01T10:00:00", 40.0)])
    k1, k2 = ts("2021-04-01T00:00:00"), ts("2021-07-01T00:00:00")
    first = materialize(raw, snaps, k1)
    before = pd.read_parquet(first.table("ledger_events"))

    ingest(raw, "ledger_events", pd.DataFrame([
        ledger_row("a", "c1", "2021-03-01T10:00:00", 25.0, revision_id=1, available_at="2021-05-15T00:00:00")
    ]).astype({"coupon_used": "boolean"}))
    again = materialize(raw, snaps, k1)
    assert again.snapshot_id == first.snapshot_id
    pd.testing.assert_frame_equal(pd.read_parquet(again.table("ledger_events")), before)

    restated = materialize(raw, snaps, k2)
    led = pd.read_parquet(restated.table("ledger_events"))
    assert restated.snapshot_id != first.snapshot_id
    # Replacement, not replacement-plus-reversal: exactly one row, carrying the revised amount.
    assert len(led) == 1 and led["signed_amount"].iloc[0] == 25.0 and led["revision_id"].iloc[0] == 1

    # A backdated rewrite (new content claiming to have been known before k1) cannot overwrite history.
    ingest(raw, "ledger_events", pd.DataFrame([
        ledger_row("z", "c1", "2021-02-01T10:00:00", 999.0, available_at="2021-02-01T10:00:00")
    ]).astype({"coupon_used": "boolean"}))
    with pytest.raises(SnapshotImmutableError):
        materialize(raw, snaps, k1)


def test_immature_label_is_excluded_not_zero_filled(tmp_path, smoke_cfg):
    """Check 3: a window that the snapshot does not fully cover has no value at all."""
    raw = tmp_path / "raw"
    write_raw(raw, [ledger_row("a", "c1", "2021-01-10T00:00:00", 40.0), ledger_row("b", "c1", "2021-02-10T00:00:00", 60.0)])
    as_of = ts("2021-01-01T00:00:00")          # 90-day window ends 2021-04-01; mature from 2021-05-01
    early = build_labels(materialize(raw, tmp_path / "s", ts("2021-03-01T00:00:00")), as_of, smoke_cfg.target, 30)
    assert not early["mature"].any()
    assert early[BASIS_GROSS].isna().all() and not (early[BASIS_GROSS] == 0).any()
    assert mature_only(early).empty

    boundary = build_labels(materialize(raw, tmp_path / "s", ts("2021-05-01T00:00:00")), as_of, smoke_cfg.target, 30)
    assert boundary["mature"].all() and boundary[BASIS_GROSS].iloc[0] == 100.0

    fold = derive_fold("F", ts("2022-01-01T00:00:00"), target=smoke_cfg.target, origin_start=ts("2020-07-01T00:00:00"),
                       origin_step_months=1, lag_days=30, data_start=ts("2020-01-01T00:00:00"), watermark=ts("2022-07-01T00:00:00"))
    features = pd.DataFrame({"entity_id": ["c1"], "as_of": [pd.Timestamp(as_of)]})
    with pytest.raises(ValueError, match="immature"):
        assemble(features, early, fold, 30, "test")


def test_training_labels_are_known_at_fit_and_impossible_splits_fail(smoke_cfg, smoke_run):
    """Check 4."""
    cfg = smoke_cfg
    kw = dict(target=cfg.target, origin_start=cfg.split.origin_start, origin_step_months=1, lag_days=30,
              data_start=cfg.data.start, watermark=cfg.data.watermark)
    fold = derive_fold("F1", cfg.split.test_origins[0], **kw)
    lag = pd.Timedelta(days=30)
    for u in fold.train_origins:
        assert horizon_end(u, cfg.target.horizon, cfg.target.horizon_unit) + lag <= fold.fit_at
    for u in fold.inner_train_origins:
        assert horizon_end(u, cfg.target.horizon, cfg.target.horizon_unit) + lag <= fold.inner_val_origin
    assert fold.inner_val_origin in fold.train_origins and fold.test_origin not in fold.train_origins

    # Every label file the training stage can reach was snapshotted at fit_at and is mature there.
    label_dir = smoke_run / cfg.run.name / "labels" / f"known_at={fold.fit_at:%Y-%m-%d}"
    files = sorted(label_dir.glob("*.parquet"))
    assert len(files) == len(fold.train_origins)
    for f in files:
        lab = pd.read_parquet(f)
        assert lab["mature"].all() and (lab["label_snapshot_at"] <= pd.Timestamp(fold.fit_at)).all()
        assert (lab["label_end"] + lag <= pd.Timestamp(fold.fit_at)).all()

    with pytest.raises(InfeasibleSplitError, match="not yet observable"):
        derive_fold("late", ts("2022-06-01T00:00:00"), **kw)                      # holdout cannot mature
    with pytest.raises(InfeasibleSplitError, match="no training origin"):
        derive_fold("early", ts("2020-08-01T00:00:00"), **kw)                     # nothing mature by fit_at
    with pytest.raises(InfeasibleSplitError, match="inner validation"):
        derive_fold("thin", ts("2020-12-01T00:00:00"), **kw)                      # one mature origin, none before it
    with pytest.raises(InfeasibleSplitError):
        assert_labels_known(ts("2022-07-01T00:00:00"), ts("2021-06-01T00:00:00"), 30, fold.fit_at, "x")  # future snapshot


def test_duplicate_ingestion_does_not_double_count(tmp_path, smoke_cfg):
    """Check 6: a retried batch is a no-op; a conflicting rewrite is an error."""
    raw = tmp_path / "raw"
    rows = [ledger_row("a", "c1", "2021-01-10T00:00:00", 40.0), ledger_row("b", "c1", "2021-02-10T00:00:00", 60.0)]
    write_raw(raw, rows)
    batch = pd.DataFrame(rows).astype({"coupon_used": "boolean"})
    ingest(raw, "ledger_events", batch)
    ingest(raw, "ledger_events", batch.iloc[::-1])
    led = read_table(raw, "ledger_events")
    assert len(led) == 2 and led["signed_amount"].sum() == 100.0
    labels = build_labels(materialize(raw, tmp_path / "s", ts("2021-06-01T00:00:00")), ts("2021-01-01T00:00:00"), smoke_cfg.target, 30)
    assert labels[BASIS_GROSS].iloc[0] == 100.0
    with pytest.raises(IngestConflictError):
        ingest(raw, "ledger_events", batch.assign(signed_amount=1.0))


def test_boundaries_order_aggregation_and_currency_separation(tmp_path, smoke_cfg):
    """Check 7: (start, end] on both windows; lines roll up to orders; currencies never mix."""
    raw = tmp_path / "raw"
    as_of = ts("2021-04-01T00:00:00")
    label_end = horizon_end(as_of, 90, "day")
    lookback_start = add_months(as_of, -18)
    iso = lambda d: d.isoformat()
    write_raw(raw, [
        ledger_row("at_lb", "c1", iso(lookback_start), 1.0),                       # exactly at window start: excluded
        ledger_row("l1", "c1", "2021-03-01T10:00:00", 10.0, order_id="o1", category="cat_00", brand="brand_000"),
        ledger_row("l2", "c1", "2021-03-01T10:00:00", 20.0, order_id="o1", category="cat_01", brand="brand_006"),
        ledger_row("l3", "c1", "2021-03-01T10:00:00", 30.0, order_id="o1", category="cat_01", brand="brand_007"),
        ledger_row("at_asof", "c1", iso(as_of), 5.0),                              # exactly at as_of: history, not label
        ledger_row("gbp", "c1", "2021-03-05T00:00:00", 1000.0, currency="GBP"),    # other currency: ignored
        ledger_row("f1", "c1", "2021-04-01T00:00:01", 7.0),                        # first second of the label window
        ledger_row("at_end", "c1", iso(label_end), 11.0),                          # exactly at label_end: included
        ledger_row("after", "c1", "2021-06-30T00:00:01", 13.0),                    # one second after: excluded
        ledger_row("gbp_f", "c1", "2021-05-01T00:00:00", 500.0, currency="GBP"),
    ])
    snap = materialize(raw, tmp_path / "s", ts("2021-09-01T00:00:00"))
    f = feats(smoke_cfg, snap, as_of, knowledge_cutoff=snap.cutoff).loc["c1"]
    assert f["orders_lookback"] == 2                       # o1 (3 lines) + the at_asof order
    assert f["spend_lookback"] == 65.0                     # 10+20+30+5; at_lb and GBP excluded
    assert f["aov_365d"] == 32.5 and f["category_breadth_365d"] == 2
    assert f["top_brand_share_365d"] == pytest.approx(30 / 65, abs=1e-6)
    assert f["recency_days"] == 0.0

    lab = build_labels(snap, as_of, smoke_cfg.target, 30).iloc[0]
    assert lab["label_end"] == pd.Timestamp(label_end) and lab[BASIS_GROSS] == 18.0   # 7 + 11

    # Calendar months are not fixed days.
    assert horizon_end(ts("2023-12-01T00:00:00"), 12, "calendar_month") == ts("2024-12-01T00:00:00")
    assert horizon_end(ts("2023-12-01T00:00:00"), 365, "day") == ts("2024-11-30T00:00:00")   # 2024 is a leap year
    assert add_months(ts("2024-01-31T00:00:00"), 1) == ts("2024-02-29T00:00:00")


def test_components_reconcile_and_signed_adjustments_are_preserved(tmp_path, smoke_cfg, smoke_run):
    """Check 8: gross + refunds == net row by row; a refund of an earlier order can make net negative."""
    raw = tmp_path / "raw"
    write_raw(raw, [
        ledger_row("o_old", "c1", "2020-12-20T00:00:00", 80.0),
        ledger_row("r_old", "c1", "2021-01-05T00:00:00", -80.0, component="refund", order_id="o_o_old", coupon=None),
        ledger_row("o_new", "c1", "2021-02-01T00:00:00", 30.0),
    ])
    lab = build_labels(materialize(raw, tmp_path / "s", ts("2021-06-01T00:00:00")), ts("2021-01-01T00:00:00"), smoke_cfg.target, 30).iloc[0]
    assert lab[BASIS_GROSS] == 30.0 and lab["refund_component"] == -80.0 and lab[BASIS_NET] == -50.0

    for f in (smoke_run / smoke_cfg.run.name / "labels").rglob("*.parquet"):
        l = pd.read_parquet(f)
        assert np.allclose(l[BASIS_GROSS] + l["refund_component"], l[BASIS_NET], atol=1e-9)
        assert (l[BASIS_GROSS] >= 0).all() and (l["refund_component"] <= 0).all()

    with pytest.raises(ValueError, match="wrong sign"):
        ingest(raw, "ledger_events", pd.DataFrame([ledger_row("bad", "c1", "2021-01-05T00:00:00", 5.0, component="refund")]).astype({"coupon_used": "boolean"}))
