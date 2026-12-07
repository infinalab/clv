"""Command line entry point: `clv <stage> --config configs/default.toml`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .config import load_config
from . import pipeline

DEMO_CONFIGS = ("configs/default.toml", "configs/drift.toml")


def _summarize_eval(results: list[dict]) -> None:
    for r in results:
        print(f"  {r['fold_id']}: n_test={r['n_test']} positive_rate={r['test_positive_rate']:.3f}")
        for model, m in r["metrics"].items():
            vals = " ".join(f"{k}={'n/a' if v['value'] is None else format(v['value'], '.4g')}" for k, v in m.items())
            print(f"    {model:<18} {vals}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clv", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_ in [
        ("generate", "generate deterministic synthetic raw tables (+ oracle namespace)"),
        ("build-data", "snapshots, as-of features and maturity-checked labels"),
        ("train", "fit baselines and the two-stage model per fold; write holdout-origin predictions"),
        ("evaluate", "score predictions against independently matured holdout labels"),
        ("run", "generate + build-data + train + evaluate for one config"),
    ]:
        p = sub.add_parser(name, help=help_)
        p.add_argument("--config", default="configs/default.toml")
        p.add_argument("--data-root", default="data")
    p = sub.add_parser("export-web", help="write schema-validated artifacts for the web app")
    p.add_argument("--config", action="append", help="repeatable; defaults to the demo configs")
    p.add_argument("--data-root", default="data")
    p.add_argument("--artifacts-root", default="artifacts")
    p = sub.add_parser("export-schema", help="write JSON Schema files for the web artifacts")
    p.add_argument("--out", default="web/src/schema")
    p = sub.add_parser("demo", help="run every demo config end to end and export web artifacts")
    p.add_argument("--data-root", default="data")
    p.add_argument("--artifacts-root", default="artifacts")
    args = parser.parse_args(argv)
    if args.command == "export-schema":
        from .artifacts.export_web import export_schemas
        print("\n".join(export_schemas(Path(args.out))))
        return 0
    data_root = Path(args.data_root)

    def run_all(cfg) -> None:
        print(f"[{cfg.run.name}] generate"); print("  rows:", pipeline.stage_generate(cfg, data_root))
        print(f"[{cfg.run.name}] build-data"); s = pipeline.stage_build_data(cfg, data_root)
        print("  features by origin:", s["feature_rows_by_origin"])
        print(f"[{cfg.run.name}] train"); pipeline.stage_train(cfg, data_root)
        print(f"[{cfg.run.name}] evaluate"); _summarize_eval(pipeline.stage_evaluate(cfg, data_root))

    if args.command in ("export-web", "demo"):
        from .artifacts.export_web import export_web
        configs = [load_config(c) for c in (getattr(args, "config", None) or DEMO_CONFIGS)]
        if args.command == "demo":
            for cfg in configs:
                run_all(cfg)
        index = export_web(configs, data_root, Path(args.artifacts_root))
        print("exported runs:", ", ".join(r["run_id"] for r in index["runs"]))
        return 0

    cfg = load_config(args.config)
    if args.command == "generate":
        print(json.dumps(pipeline.stage_generate(cfg, data_root), indent=2))
    elif args.command == "build-data":
        s = pipeline.stage_build_data(cfg, data_root)
        print(json.dumps({k: s[k] for k in ("row_counts", "feature_rows_by_origin", "label_rows_written", "data_hash")}, indent=2))
    elif args.command == "train":
        for info in pipeline.stage_train(cfg, data_root):
            print(info["fold_id"], "train rows", info["n_train_rows"], "selected", info["selection"]["classifier"], info["selection"]["amount"])
    elif args.command == "evaluate":
        _summarize_eval(pipeline.stage_evaluate(cfg, data_root))
    elif args.command == "run":
        run_all(cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
