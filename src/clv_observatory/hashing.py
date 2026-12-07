"""Deterministic content hashes for configs, code, tables and artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Sequence

import pandas as pd


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def sha256_json(obj: Any) -> str:
    return sha256_bytes(canonical_json(obj).encode())


def hash_frame(df: pd.DataFrame, sort_by: Sequence[str]) -> str:
    """Order-independent content hash: rows are sorted by `sort_by` (a unique key) first."""
    ordered = df.sort_values(list(sort_by), kind="mergesort").reset_index(drop=True)
    h = hashlib.sha256()
    h.update(",".join(f"{c}:{ordered[c].dtype}" for c in ordered.columns).encode())
    h.update(pd.util.hash_pandas_object(ordered, index=False).to_numpy().tobytes())
    return h.hexdigest()


def hash_source_tree(root: Path, pattern: str = "**/*.py") -> str:
    h = hashlib.sha256()
    for path in sorted(root.glob(pattern)):
        if "__pycache__" in path.parts:
            continue
        h.update(path.relative_to(root).as_posix().encode())
        h.update(b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def hash_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())
