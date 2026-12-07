"""Export bounded, schema-validated artifacts for the static web app.

Only aggregates, per-row holdout predictions (one row per test customer) and a small rule-selected
customer sample leave the pipeline. Raw event tables are not shipped. Volatile runtime metadata goes
to `runtime.json`, which is excluded from every content hash.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .. import pipeline
from ..config import Config
from ..contracts import COMPONENT_ORDER, COMPONENT_REFUND, FEATURE_SET_VERSION, SCHEMA_VERSION
from ..evaluation.backtest import MODEL_LABELS, MODEL_ORDER
from ..evaluation.metrics import METRIC_UNITS
from ..evaluation.slices import SLICE_DIMENSIONS
from ..evaluation.splits import Fold, label_known_by
from ..features.asof import FEATURE_DOCS, MODEL_FEATURES
from ..features.cohorts import COHORT_RULES, COHORTS
from ..hashing import canonical_json, hash_frame, hash_source_tree, sha256_bytes, sha256_json
from ..runtime import read_runtime
from ..timeutil import add_months, day_tag, horizon_end, iso
from . import schema as S

MAX_HISTORY_ORDERS = 400
SELECTION_QUANTILES = (0.10, 0.50, 0.90)
RANDOM_PICKS_PER_COHORT = 2

MODEL_DESCRIPTIONS = {
    "naive_run_rate": "Trailing-365-day gross spend scaled to the horizon. No fitting. Not annualized for short tenure.",
    "naive_cohort_mean": "Training-set mean of the customer's demo cohort, shrunk toward the global training mean.",
    "two_stage": "Gradient-boosted classifier for P(Y>0) times a Gamma-deviance regressor for E[Y|Y>0]; "
                 "both scored for every customer, no probability threshold.",
}
TIME_CONVENTIONS = [
    "All timestamps are UTC.",
    "History window: (as_of - lookback, as_of]. Label window: (as_of, label_end].",
    "An event is usable only if available_at <= knowledge cutoff, regardless of its event_time.",
    "Revisions replace: for each event_id the latest revision known at the cutoff is used.",
    "A label is mature only if label_end + settlement lag <= label snapshot time. Immature labels are excluded, never zero-filled.",
    "A training origin u is eligible at fit_at only if u + horizon + settlement lag <= fit_at.",
    "Calendar-month horizons use calendar arithmetic; fixed-day horizons are a different target identity.",
]
LIMITATIONS = [
    "All data is synthetic. Results are measured on this synthetic data and are not evidence of performance on any production system.",
    "The target is gross recorded spend over a finite horizon. It is not profit, not net of refunds, not discounted and not a lifetime value.",
    "Gross-versus-net recognition is a demo assumption; a signed net value is reconciled alongside but no model is evaluated against it.",
    "The four cohorts are illustrative as-of rules written for this demo.",
    "Existing customers recur across folds and origins; entity IDs are never features. A separate cold-start evaluation is not implemented.",
    "Intervals are bootstrap intervals over test customers within one origin. They do not capture period-to-period variation; two folds are not a distribution over time.",
    "Point forecasts only: no predictive intervals are shown because none are estimated.",
    "Customer history is left-truncated at the dataset start and at the feature lookback window.",
    "Probabilities are uncalibrated model outputs; reliability is reported, not corrected.",
]


def _code_hash() -> str:
    return hash_source_tree(Path(__file__).resolve().parents[1])


def _write(path: Path, model: S.Strict) -> str:
    """Validate through the pydantic model, write canonical JSON, return its sha256."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = canonical_json(model.model_dump(mode="json"))
    path.write_text(text)
    return sha256_bytes(text.encode())


def _orders(ledger: pd.DataFrame) -> list[dict[str, Any]]:
    o = ledger.loc[ledger["component"] == COMPONENT_ORDER]
    out = []
    for _, g in o.groupby("order_id", sort=False):
        out.append({"t": iso(g["event_time"].iloc[0].to_pydatetime()), "amount": round(float(g["signed_amount"].sum()), 2),
                    "lines": int(len(g)), "categories": sorted(g["category_id"].unique().tolist()),
                    "brands": sorted(g["brand_id"].unique().tolist()), "coupon": bool(g["coupon_used"].fillna(False).any())})
    return sorted(out, key=lambda r: r["t"])


def _refunds(ledger: pd.DataFrame) -> list[dict[str, Any]]:
    r = ledger.loc[ledger["component"] == COMPONENT_REFUND].sort_values("event_time")
    return [{"t": iso(t.to_pydatetime()), "amount": round(float(a), 2)} for t, a in zip(r["event_time"], r["signed_amount"])]


def select_customers(scored: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Transparent, outcome-agnostic-in-direction sample: for each cohort, the customers at fixed
    quantiles of two-stage absolute error (good, typical and bad forecasts), plus seeded random picks."""
    rng = np.random.default_rng(seed)
    picks = []
    df = scored.assign(abs_error=(scored["y"] - scored["pred_two_stage"]).abs())
    for cohort in COHORTS:
        g = df.loc[df["cohort"] == cohort].sort_values(["abs_error", "entity_id"]).reset_index(drop=True)
        if g.empty:
            continue
        g["abs_error_percentile"] = (np.arange(len(g)) / max(len(g) - 1, 1)).round(4)
        chosen: dict[int, str] = {}
        for q in SELECTION_QUANTILES:
            chosen.setdefault(int(round(q * (len(g) - 1))), f"cohort '{cohort}': customer at the {int(q * 100)}th percentile of absolute forecast error")
        rest = [i for i in range(len(g)) if i not in chosen]
        for i in rng.choice(rest, size=min(RANDOM_PICKS_PER_COHORT, len(rest)), replace=False) if rest else []:
            chosen[int(i)] = f"cohort '{cohort}': seeded random pick"
        for i, rule in sorted(chosen.items()):
            picks.append(g.iloc[i].to_dict() | {"selection_rule": rule})
    return pd.DataFrame(picks)


def _customers(cfg: Config, rd: Path, fold: Fold, scored: pd.DataFrame, run_id: str) -> S.CustomersArtifact:
    sample = select_customers(scored, cfg.model.seed + int(fold.fold_id[1:]))
    ids = sample["entity_id"].tolist()
    snaps = rd / "snapshots"
    hist_all = pd.read_parquet(snaps / f"as_known_{fold.test_origin:%Y%m%dT%H%M%S}" / "ledger_events.parquet")
    final_all = pd.read_parquet(snaps / f"as_known_{fold.label_snapshot_at:%Y%m%dT%H%M%S}" / "ledger_events.parquet")
    ents = pd.read_parquet(rd / "raw" / "entities.parquet").set_index("entity_id")
    as_of, lb = pd.Timestamp(fold.test_origin), pd.Timestamp(add_months(fold.test_origin, -cfg.split.lookback_months))
    label_end = pd.Timestamp(fold.test_label_end)
    customers = []
    for row in sample.to_dict("records"):
        eid = row["entity_id"]
        hist = hist_all.loc[(hist_all["entity_id"] == eid) & (hist_all["event_time"] > lb) & (hist_all["event_time"] <= as_of)]
        fin = final_all.loc[final_all["entity_id"] == eid]
        fin_hist = fin.loc[(fin["event_time"] > lb) & (fin["event_time"] <= as_of)]
        future = fin.loc[(fin["event_time"] > as_of) & (fin["event_time"] <= label_end)]
        # Ledger rows whose content at the final snapshot differs from what was known at as_of.
        merged = fin_hist.merge(hist[["event_id", "revision_id"]], on=["event_id", "revision_id"], how="left", indicator=True)
        hidden = merged.loc[merged["_merge"] == "left_only"]
        orders = _orders(hist)
        feats = {k: (None if isinstance(row[k], float) and np.isnan(row[k]) else (row[k] if isinstance(row[k], str) else round(float(row[k]), 4)))
                 for k in MODEL_FEATURES}
        customers.append(S.Customer(
            entity_id=eid, cohort=row["cohort"], selection_rule=row["selection_rule"],
            abs_error_percentile=float(row["abs_error_percentile"]),
            observed_first_seen=iso(ents.loc[eid, "observed_first_seen"].to_pydatetime()),
            features=feats, p_positive=float(row["p_positive"]), cond_amount=float(row["cond_amount"]),
            predictions={m: float(row[f"pred_{m}"]) for m in MODEL_ORDER},
            history_orders=orders[-MAX_HISTORY_ORDERS:], history_refunds=_refunds(hist),
            history_truncated=len(orders) > MAX_HISTORY_ORDERS,
            hidden_at_as_of=S.HiddenAtAsOf(
                n_ledger_rows=int(len(hidden)),
                gross_amount=round(float(hidden.loc[hidden["component"] == COMPONENT_ORDER, "signed_amount"].sum()), 2)),
            outcome=S.CustomerOutcome(
                gross_recorded_spend=float(row["y"]), refund_component=float(row["refund_component"]),
                net_recorded_value=float(row["y_net"]), orders=_orders(future), refunds=_refunds(future)),
        ))
    assert set(ids) == {c.entity_id for c in customers}
    return S.CustomersArtifact(
        schema_version=SCHEMA_VERSION, fixture=False, run_id=run_id, fold_id=fold.fold_id,
        as_of=iso(fold.test_origin), label_end=iso(fold.test_label_end),
        selection_method=(
            f"Per demo cohort: the customers at the {', '.join(str(int(q * 100)) for q in SELECTION_QUANTILES)}th percentiles of "
            f"two-stage absolute forecast error, plus {RANDOM_PICKS_PER_COHORT} seeded random customers. "
            "Selection is rule-based so that well-forecast and badly-forecast customers both appear."),
        customers=customers)


def _split_info(cfg: Config, fold: Fold, summary: dict[str, Any]) -> S.SplitInfo:
    lag = cfg.split.settlement_lag_days
    snap = summary["snapshots"]
    return S.SplitInfo(
        fold_id=fold.fold_id, event_time_min=summary["event_time_min"], event_time_max=summary["event_time_max"],
        feature_cutoff=iso(fold.test_origin), lookback_start=iso(add_months(fold.test_origin, -cfg.split.lookback_months)),
        train_origins=[iso(u) for u in fold.train_origins], inner_train_origins=[iso(u) for u in fold.inner_train_origins],
        inner_val_origin=iso(fold.inner_val_origin),
        last_train_label_end=iso(horizon_end(fold.train_origins[-1], cfg.target.horizon, cfg.target.horizon_unit)),
        train_label_maturity_boundary=iso(label_known_by(fold.train_origins[-1], cfg.target, lag)),
        fit_at=iso(fold.fit_at), test_origin=iso(fold.test_origin), test_label_end=iso(fold.test_label_end),
        test_maturity=iso(fold.test_maturity), label_snapshot_at=iso(fold.label_snapshot_at), settlement_lag_days=lag,
        feature_snapshot_id=snap[day_tag(fold.test_origin)]["snapshot_id"],
        train_label_snapshot_id=snap[day_tag(fold.fit_at)]["snapshot_id"],
        test_label_snapshot_id=snap[day_tag(fold.label_snapshot_at)]["snapshot_id"])


def export_run(cfg: Config, data_root: Path, artifacts_root: Path, code_hash: str) -> S.RunIndexEntry:
    rd = pipeline.run_dir(cfg, data_root)
    summary = json.loads((rd / "data_summary.json").read_text())
    folds = pipeline.derive_folds(cfg)
    run_id = f"{cfg.run.name}-{sha256_json({'config': cfg.config_hash, 'code': code_hash, 'data': summary['data_hash']})[:10]}"
    web_dir = artifacts_root / "web" / "runs" / run_id
    target = S.TargetContract(**cfg.target.__dict__)

    fold_results, artifact_hashes, model_parts, splits = [], {}, {}, []
    for fold in folds:
        info = json.loads((rd / "train" / fold.fold_id / "model.json").read_text())
        ev = json.loads((rd / "eval" / fold.fold_id / "metrics.json").read_text())
        scored = pd.read_parquet(rd / "eval" / fold.fold_id / "scored.parquet")
        split = _split_info(cfg, fold, summary)
        splits.append(split)

        pred_file, cust_file = f"predictions_{fold.fold_id}.json", f"customers_{fold.fold_id}.json"
        predictions = S.PredictionsArtifact(
            schema_version=SCHEMA_VERSION, fixture=False, run_id=run_id, fold_id=fold.fold_id, n=len(scored),
            columns=S.PredictionColumns(
                entity_id=scored["entity_id"].tolist(), cohort=scored["cohort"].tolist(),
                tenure_bucket=scored["tenure_bucket"].tolist(), activity_bucket=scored["activity_bucket"].tolist(),
                value_segment=scored["value_segment"].tolist(), y=scored["y"].round(2).tolist(),
                p_positive=scored["p_positive"].tolist(), cond_amount=scored["cond_amount"].tolist(),
                pred={m: scored[f"pred_{m}"].tolist() for m in MODEL_ORDER}))
        artifact_hashes[f"web/{pred_file}"] = _write(web_dir / pred_file, predictions)
        artifact_hashes[f"web/{cust_file}"] = _write(web_dir / cust_file, _customers(cfg, rd, fold, scored, run_id))

        # Suggested-layout copies for non-web consumers.
        (artifacts_root / "metrics" / run_id).mkdir(parents=True, exist_ok=True)
        (artifacts_root / "metrics" / run_id / f"{fold.fold_id}.json").write_text(canonical_json(ev))
        (artifacts_root / "predictions" / run_id).mkdir(parents=True, exist_ok=True)
        keep = ["entity_id", "as_of", "cohort", "p_positive", "cond_amount", *[f"pred_{m}" for m in MODEL_ORDER], "y", "y_net"]
        scored[keep].to_parquet(artifacts_root / "predictions" / run_id / f"{fold.fold_id}.parquet", index=False)

        model_parts[fold.fold_id] = {
            "predictions": hash_frame(scored[["entity_id", "p_positive", "cond_amount", *[f"pred_{m}" for m in MODEL_ORDER]]], ["entity_id"]),
            "models": info["models"]}
        models = [S.ModelInfo(name=m, label=MODEL_LABELS[m], kind="trained" if m == "two_stage" else "baseline",
                              status=info["models"][m]["status"], description=MODEL_DESCRIPTIONS[m],
                              params_json=canonical_json(info["models"][m]["params"])) for m in MODEL_ORDER]
        fold_results.append(S.FoldResult(
            fold_id=fold.fold_id, split=split,
            n_train_rows=info["n_train_rows"], n_train_entities=info["n_train_entities"],
            train_rows_by_origin=info["train_rows_by_origin"], train_positive_rate=info["train_positive_rate"],
            train_mean_label=info["train_mean_label"], n_test=ev["n_test"], test_positive_rate=ev["test_positive_rate"],
            test_mean_observed=ev["test_mean_observed"], test_sum_observed=ev["test_sum_observed"],
            value_segment_edges=info["value_segment_edges"], models=models, selection=S.Selection(**info["selection"]),
            metrics=ev["metrics"], deciles=ev["deciles"], probability=ev["probability"], slices=ev["slices"],
            bootstrap=ev["bootstrap"], rescale_demo=ev["rescale_demo"], reconciliation=ev["reconciliation"],
            cohort_counts=ev["cohort_counts"], predictions_file=pred_file, customers_file=cust_file))

    manifest = S.Manifest(
        schema_version=SCHEMA_VERSION, run_id=run_id, seed=cfg.run.seed, model_seed=cfg.model.seed,
        hashes=S.Hashes(code=code_hash, config=cfg.config_hash, data=summary["data_hash"], model=sha256_json(model_parts)),
        fit_at={f.fold_id: iso(f.fit_at) for f in folds}, splits=splits, target=target,
        feature_set_version=FEATURE_SET_VERSION, artifact_hashes=dict(sorted(artifact_hashes.items())),
        runtime_file="runtime.json")
    run = S.RunArtifact(
        schema_version=SCHEMA_VERSION, fixture=False, run_id=run_id, name=cfg.run.name, description=cfg.run.description,
        data_origin="synthetic", result_origin="measured", target=target,
        dataset=S.DatasetSummary(
            **{k: summary[k] for k in ("n_entities", "row_counts", "event_time_min", "event_time_max", "n_orders",
                                       "n_revision_rows", "n_late_order_lines_over_4d", "ledger_rows_not_known_at_watermark",
                                       "gross_recorded_total_at_watermark", "refund_total_at_watermark", "currencies")},
            watermark=iso(cfg.data.watermark), regime_name=cfg.regime.name, regime_years=list(cfg.regime.years),
            regime_campaign_intensity=list(cfg.regime.campaign_intensity), regime_amount_sigma=list(cfg.regime.amount_sigma),
            regime_rate_multiplier=list(cfg.regime.rate_multiplier)),
        cohort_rules=[S.CohortRule(**r) for r in COHORT_RULES],
        features=[S.FeatureDoc(name=n, unit=FEATURE_DOCS[n][0], description=FEATURE_DOCS[n][1]) for n in MODEL_FEATURES],
        metric_units=METRIC_UNITS, slice_dimensions=SLICE_DIMENSIONS, time_conventions=TIME_CONVENTIONS,
        limitations=LIMITATIONS, manifest=manifest, folds=fold_results)
    run_hash = _write(web_dir / "run.json", run)
    _write(artifacts_root / "manifests" / f"{run_id}.json", manifest)
    return S.RunIndexEntry(run_id=run_id, name=cfg.run.name, regime=cfg.regime.name, description=cfg.run.description,
                           path=f"runs/{run_id}", n_entities=summary["n_entities"], folds=[f.fold_id for f in folds],
                           run_file_sha256=run_hash)


def export_web(configs: list[Config], data_root: Path, artifacts_root: Path) -> dict[str, Any]:
    identities = {c.target.key for c in configs}
    if len(identities) != 1:
        raise ValueError(f"refusing to export runs with different target identities side by side: {sorted(identities)}")
    for sub in ("web", "manifests", "metrics", "predictions"):
        shutil.rmtree(artifacts_root / sub, ignore_errors=True)  # derived output; rebuilt in full
    code_hash = _code_hash()
    entries = [export_run(cfg, data_root, artifacts_root, code_hash) for cfg in configs]
    index = S.WebIndex(schema_version=SCHEMA_VERSION, fixture=False, data_origin="synthetic", result_origin="measured",
                       runs=entries, runtime_file="runtime.json")
    _write(artifacts_root / "web" / "index.json", index)
    runtime = S.RuntimeArtifact(
        schema_version=SCHEMA_VERSION,
        note="Volatile: measured wall time and process peak RSS per stage on the machine that produced these artifacts. Not hashed.",
        generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        runs={e.run_id: [S.StageRuntime(**r) for r in read_runtime(pipeline.run_dir(c, data_root))] for e, c in zip(entries, configs)})
    _write(artifacts_root / "web" / "runtime.json", runtime)
    return index.model_dump(mode="json")


def export_schemas(out_dir: Path) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, model in S.SCHEMAS.items():
        path = out_dir / f"{name}.schema.json"
        path.write_text(json.dumps(model.model_json_schema(), indent=2, sort_keys=True) + "\n")
        written.append(str(path))
    return written
