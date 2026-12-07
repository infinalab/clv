"""End-to-end properties on the smoke run: reproducibility, isolation, artifact validity."""

from __future__ import annotations

import json
import shutil
from dataclasses import replace
from pathlib import Path

import pandas as pd
import pytest

from clv_observatory import pipeline
from clv_observatory.artifacts import schema as S
from clv_observatory.artifacts.export_web import export_web
from clv_observatory.config import load_config
from clv_observatory.data.generate import GenerationCapExceeded, generate
from clv_observatory.features.asof import MODEL_FEATURES, build_features
from clv_observatory.data.snapshot import materialize

from conftest import ROOT, run_pipeline

SRC = ROOT / "src" / "clv_observatory"


def _files(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_same_inputs_give_identical_artifacts(smoke_cfg, smoke_run, tmp_path):
    """Check 5: a second run from scratch reproduces every hash and file except volatile runtime."""
    second = tmp_path / "data2"
    run_pipeline(smoke_cfg, second)
    a, b = tmp_path / "art_a", tmp_path / "art_b"
    ia = export_web([smoke_cfg], smoke_run, a)
    ib = export_web([smoke_cfg], second, b)
    assert ia == ib
    fa, fb = _files(a), _files(b)
    assert fa.keys() == fb.keys()
    volatile = {"web/runtime.json"}
    differing = {k for k in fa if fa[k] != fb[k] and not k.endswith(".parquet")}
    assert differing <= volatile
    for k in (k for k in fa if k.endswith(".parquet")):
        pd.testing.assert_frame_equal(pd.read_parquet(a / k), pd.read_parquet(b / k))
    run_id = ia["runs"][0]["run_id"]
    ma, mb = (json.loads((r / "manifests" / f"{run_id}.json").read_text()) for r in (a, b))
    assert ma["hashes"] == mb["hashes"] and ma["artifact_hashes"] == mb["artifact_hashes"]


def test_exported_artifacts_validate_and_are_traceable(smoke_cfg, smoke_run, tmp_path):
    index = export_web([smoke_cfg], smoke_run, tmp_path / "art")
    web = tmp_path / "art" / "web"
    S.WebIndex.model_validate_json((web / "index.json").read_text())
    entry = index["runs"][0]
    run = S.RunArtifact.model_validate_json((web / entry["path"] / "run.json").read_text())
    assert run.fixture is False and run.data_origin == "synthetic" and run.result_origin == "measured"
    assert run.target.horizon == 90 and run.target.horizon_unit == "day"
    for fold in run.folds:
        preds = S.PredictionsArtifact.model_validate_json((web / entry["path"] / fold.predictions_file).read_text())
        custs = S.CustomersArtifact.model_validate_json((web / entry["path"] / fold.customers_file).read_text())
        assert preds.run_id == run.run_id == custs.run_id and preds.n == fold.n_test == len(preds.columns.y)
        assert fold.split.train_label_maturity_boundary <= fold.split.fit_at == fold.split.test_origin
        assert fold.split.test_maturity <= fold.split.label_snapshot_at
        # The bounded sample never exposes future events as history.
        for c in custs.customers:
            assert all(o.t <= custs.as_of for o in c.history_orders)
            assert all(custs.as_of < o.t <= custs.label_end for o in c.outcome.orders)
            assert sum(o.amount for o in c.outcome.orders) == pytest.approx(c.outcome.gross_recorded_spend, abs=0.01)
        assert {c.cohort for c in custs.customers} <= {"new", "never_purchased", "high_frequency", "low_frequency"}


def test_feature_pipeline_cannot_see_the_oracle(smoke_cfg, smoke_run, tmp_path):
    """Latents live in a separate namespace: features are identical without it, and no modelling
    module references it. Entity IDs are not model inputs."""
    work = tmp_path / "copy"
    shutil.copytree(smoke_run / smoke_cfg.run.name / "raw", work / "raw")
    as_of = smoke_cfg.split.test_origins[0]
    kw = dict(currency="USD", lookback_months=smoke_cfg.split.lookback_months, calendar=smoke_cfg.calendar)
    without_oracle = build_features(materialize(work / "raw", work / "s", as_of), as_of, **kw)
    original = pd.read_parquet(smoke_run / smoke_cfg.run.name / "features" / f"as_of={as_of:%Y-%m-%d}.parquet")
    pd.testing.assert_frame_equal(without_oracle, original, check_dtype=False)
    for pkg in ("features", "labels", "models", "evaluation"):
        for path in (SRC / pkg).glob("*.py"):
            assert "oracle" not in path.read_text().lower().replace("oracle ordering", "").replace("oracle gini", "").replace("oracle = ", "").replace("/ oracle", "").replace("oracle ==", "").replace("(y ranked by y)", ""), path
    assert "entity_id" not in MODEL_FEATURES
    assert not (set(original.columns) & {"latent_segment", "annual_order_rate", "latent_alive"})


def test_generation_cap_fails_loudly(smoke_cfg):
    with pytest.raises(GenerationCapExceeded):
        generate(replace(smoke_cfg, data=replace(smoke_cfg.data, max_ledger_events=100)))


def test_export_refuses_to_mix_target_identities(smoke_cfg, smoke_run, tmp_path):
    annual = load_config(ROOT / "configs" / "default.toml")
    with pytest.raises(ValueError, match="different target identities"):
        export_web([smoke_cfg, annual], smoke_run, tmp_path / "art")
