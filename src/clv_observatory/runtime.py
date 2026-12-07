"""Measured wall time and peak RSS per stage. Volatile: never part of any content hash."""

from __future__ import annotations

import json
import platform
import resource
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


def _peak_rss_mb() -> float:
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss / (1024 * 1024) if sys.platform == "darwin" else rss / 1024


@contextmanager
def stage_timer(run_dir: Path, stage: str) -> Iterator[dict]:
    extra: dict = {}
    t0 = time.perf_counter()
    yield extra
    record = {
        "stage": stage,
        "wall_seconds": round(time.perf_counter() - t0, 3),
        "process_peak_rss_mb": round(_peak_rss_mb(), 1),
        "machine": platform.machine(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        **extra,
    }
    out = run_dir / "runtime"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stage}.json").write_text(json.dumps(record, indent=2))


def read_runtime(run_dir: Path) -> list[dict]:
    order = ["generate", "build-data", "train", "evaluate"]
    files = {p.stem: p for p in (run_dir / "runtime").glob("*.json")}
    return [json.loads(files[s].read_text()) for s in order if s in files]
