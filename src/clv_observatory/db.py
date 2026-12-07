"""DuckDB connection factory.

Single-threaded on purpose: parallel aggregation changes floating-point summation order between
runs, and differences of 1e-13 in a feature are enough to move a tree split and break
reproducibility. At this data size the cost is negligible.
"""

from __future__ import annotations

import duckdb


def connect() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(config={"threads": 1})
