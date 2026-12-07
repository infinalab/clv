"""Pipeline stages. Each stage reads the previous stage's files, so stages can be re-run alone.

Layout under <data_root>/<run name>/:
  raw/        observable tables            oracle/     generator latents (never read downstream)
  snapshots/  write-once knowledge-time views
  features/as_of=<d>.parquet
  labels/known_at=<k>/as_of=<d>.parquet    labels as known at k (k = fit_at for training, watermark for holdout)
  train/<fold>/{predictions.parquet,model.json}
  eval/<fold>/{scored.parquet,metrics.json}
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .config import Config
from .contracts import PRIMARY_KEYS
from .data import generate as gen
from .data.ingest import ingest, read_table
from .data.oracle import write_oracle
from .data.snapshot import Snapshot, materialize
from .evaluation.backtest import evaluate_fold, train_fold
from .evaluation.splits import Fold, derive_fold
from .features.asof import build_features
from .hashing import hash_frame, sha256_json
from .labels.build import build_labels
from .runtime import stage_timer
from .timeutil import day_tag, iso

RAW_TABLES = ("entities", "ledger_events", "activity_daily", "coupon_events", "subscription_events")


def run_dir(cfg: Config, data_root: Path) -> Path:
    return data_root / cfg.run.name


def derive_folds(cfg: Config) -> list[Fold]:
    return [
        derive_fold(f"F{i + 1}", origin, target=cfg.target, origin_start=cfg.split.origin_start,
                    origin_step_months=cfg.split.origin_step_months, lag_days=cfg.split.settlement_lag_days,
                    data_start=cfg.data.start, watermark=cfg.data.watermark)
        for i, origin in enumerate(sorted(cfg.split.test_origins))
    ]


# ---- stage: generate -----------------------------------------------------------------------------
def stage_generate(cfg: Config, data_root: Path) -> dict[str, Any]:
    rd = run_dir(cfg, data_root)
    if rd.exists():
        shutil.rmtree(rd)  # a run directory is a pure function of (config, code); rebuild from scratch
    with stage_timer(rd, "generate") as extra:
        g = gen.generate(cfg)
        raw = rd / "raw"
        counts = {}
        for name in RAW_TABLES:
            frame = getattr(g, name, None)
            if frame is None:  # subscription_events: contract exists, Commerce generates no rows
                from .contracts import empty_frame
                frame = empty_frame(name)
            counts[name] = int(len(ingest(raw, name, frame)))
        write_oracle(rd, g.oracle_params, g.oracle_states)
        extra["rows"] = counts
    return counts


# ---- stage: build-data ---------------------------------------------------------------------------
def _feature_path(rd: Path, as_of: datetime) -> Path:
    return rd / "features" / f"as_of={day_tag(as_of)}.parquet"


def _label_path(rd: Path, known_at: datetime, as_of: datetime) -> Path:
    return rd / "labels" / f"known_at={day_tag(known_at)}" / f"as_of={day_tag(as_of)}.parquet"


def stage_build_data(cfg: Config, data_root: Path) -> dict[str, Any]:
    rd = run_dir(cfg, data_root)
    raw = rd / "raw"
    with stage_timer(rd, "build-data") as extra:
        folds = derive_folds(cfg)
        origins = sorted({o for f in folds for o in f.all_origins})
        cutoffs = sorted({*origins, *(f.fit_at for f in folds), cfg.data.watermark})
        snaps: dict[datetime, Snapshot] = {c: materialize(raw, rd / "snapshots", c) for c in cutoffs}

        (rd / "features").mkdir(exist_ok=True)
        feature_rows = {}
        for o in origins:
            feats = build_features(snaps[o], o, currency=cfg.target.currency,
                                   lookback_months=cfg.split.lookback_months, calendar=cfg.calendar)
            feats.to_parquet(_feature_path(rd, o), index=False)
            feature_rows[day_tag(o)] = int(len(feats))

        label_rows = 0
        for f in folds:
            jobs = [(f.fit_at, u) for u in f.train_origins] + [(f.label_snapshot_at, f.test_origin)]
            for known_at, as_of in jobs:
                path = _label_path(rd, known_at, as_of)
                path.parent.mkdir(parents=True, exist_ok=True)
                labels = build_labels(snaps[known_at], as_of, cfg.target, cfg.split.settlement_lag_days)
                labels.to_parquet(path, index=False)
                label_rows += len(labels)

        tables = {n: read_table(raw, n) for n in RAW_TABLES}
        ledger = tables["ledger_events"]
        final = pd.read_parquet(snaps[cfg.data.watermark].table("ledger_events"))
        table_hashes = {n: hash_frame(t, PRIMARY_KEYS[n]) for n, t in tables.items()}
        summary = {
            "row_counts": {n: int(len(t)) for n, t in tables.items()},
            "n_entities": int(len(tables["entities"])),
            "event_time_min": iso(ledger["event_time"].min().to_pydatetime()),
            "event_time_max": iso(ledger["event_time"].max().to_pydatetime()),
            "available_at_max": iso(ledger["available_at"].max().to_pydatetime()),
            "n_orders": int(ledger.loc[ledger["component"] == "order_gross", "order_id"].nunique()),
            "n_revision_rows": int((ledger["revision_id"] > 0).sum()),
            "n_late_order_lines_over_4d": int(((ledger["available_at"] - ledger["event_time"]).dt.days > 4).sum()),
            "ledger_rows_not_known_at_watermark": int((ledger["available_at"] > pd.Timestamp(cfg.data.watermark)).sum()),
            "gross_recorded_total_at_watermark": round(float(final.loc[final["component"] == "order_gross", "signed_amount"].sum()), 2),
            "refund_total_at_watermark": round(float(final.loc[final["component"] == "refund", "signed_amount"].sum()), 2),
            "currencies": sorted(ledger["currency"].unique().tolist()),
            "table_hashes": table_hashes,
            "data_hash": sha256_json(table_hashes),
            "snapshots": {day_tag(c): {"snapshot_id": s.snapshot_id, "row_counts": s.row_counts} for c, s in snaps.items()},
            "feature_rows_by_origin": feature_rows,
            "label_rows_written": int(label_rows),
        }
        (rd / "data_summary.json").write_text(json.dumps(summary, indent=2))
        extra["rows"] = {"feature_rows": sum(feature_rows.values()), "label_rows": int(label_rows), "snapshots": len(snaps)}
    return summary


# ---- stage: train --------------------------------------------------------------------------------
def stage_train(cfg: Config, data_root: Path) -> list[dict[str, Any]]:
    rd = run_dir(cfg, data_root)
    infos = []
    with stage_timer(rd, "train") as extra:
        for fold in derive_folds(cfg):
            # Only labels snapshotted at fit_at are reachable from here; the holdout label directory
            # (known_at=<watermark>) is never opened by this stage.
            result = train_fold(
                cfg, fold,
                load_features=lambda as_of: pd.read_parquet(_feature_path(rd, as_of)),
                load_train_labels=lambda f, u: pd.read_parquet(_label_path(rd, f.fit_at, u)),
            )
            out = rd / "train" / fold.fold_id
            out.mkdir(parents=True, exist_ok=True)
            result.predictions.to_parquet(out / "predictions.parquet", index=False)
            (out / "model.json").write_text(json.dumps(result.info, indent=2))
            infos.append(result.info)
        extra["rows"] = {i["fold_id"]: {"train": i["n_train_rows"], "test": i["n_test_rows"]} for i in infos}
    return infos


# ---- stage: evaluate -----------------------------------------------------------------------------
def stage_evaluate(cfg: Config, data_root: Path) -> list[dict[str, Any]]:
    rd = run_dir(cfg, data_root)
    results = []
    with stage_timer(rd, "evaluate") as extra:
        for fold in derive_folds(cfg):
            preds = pd.read_parquet(rd / "train" / fold.fold_id / "predictions.parquet")
            labels = pd.read_parquet(_label_path(rd, fold.label_snapshot_at, fold.test_origin))
            scored, result = evaluate_fold(cfg, fold, preds, labels)
            out = rd / "eval" / fold.fold_id
            out.mkdir(parents=True, exist_ok=True)
            scored.to_parquet(out / "scored.parquet", index=False)
            (out / "metrics.json").write_text(json.dumps(result, indent=2))
            results.append(result)
        extra["rows"] = {r["fold_id"]: r["n_test"] for r in results}
    return results
