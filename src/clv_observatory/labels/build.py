"""Finite-horizon labels with explicit maturity.

Label window: (as_of, label_end]. Values are computed from the ledger as known at
`label_snapshot_at` (the snapshot cutoff). A label is mature only if
    label_end + settlement_lag <= label_snapshot_at
i.e. the per-component completeness watermark (snapshot cutoff minus the settlement lag; the same
lag for both components in this demo) covers the whole window. Immature labels carry a NULL value
and mature = False. They are never zero-filled.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from ..db import connect
from ..contracts import BASIS_GROSS, BASIS_NET, COMPONENT_ORDER, COMPONENT_REFUND, TargetIdentity
from ..data.snapshot import Snapshot
from ..timeutil import horizon_end

_SQL = """
WITH ent AS (SELECT entity_id FROM read_parquet($entities) WHERE known_at <= $as_of),
agg AS (
    SELECT entity_id,
        coalesce(sum(signed_amount) FILTER (WHERE component = $c_order), 0) AS gross,
        coalesce(sum(signed_amount) FILTER (WHERE component = $c_refund), 0) AS refunds
    FROM read_parquet($ledger)
    WHERE currency = $currency AND event_time > $as_of AND event_time <= $label_end
    GROUP BY entity_id
)
SELECT e.entity_id, coalesce(a.gross, 0) AS gross, coalesce(a.refunds, 0) AS refunds
FROM ent e LEFT JOIN agg a USING (entity_id) ORDER BY e.entity_id
"""


def is_mature(label_end: datetime, label_snapshot_at: datetime, settlement_lag_days: int) -> bool:
    return label_end + timedelta(days=settlement_lag_days) <= label_snapshot_at


def build_labels(snapshot: Snapshot, as_of: datetime, target: TargetIdentity, settlement_lag_days: int) -> pd.DataFrame:
    """One row per eligible entity with both bases: gross (nonnegative) and net (signed)."""
    label_end = horizon_end(as_of, target.horizon, target.horizon_unit)
    mature = is_mature(label_end, snapshot.cutoff, settlement_lag_days)
    con = connect()
    df = con.execute(_SQL, {
        "entities": snapshot.table("entities"), "ledger": snapshot.table("ledger_events"),
        "currency": target.currency, "as_of": as_of, "label_end": label_end,
        "c_order": COMPONENT_ORDER, "c_refund": COMPONENT_REFUND,
    }).df()
    con.close()
    df["entity_id"] = df["entity_id"].astype("object")
    out = pd.DataFrame({
        "entity_id": df["entity_id"],
        "as_of": pd.Timestamp(as_of),
        "horizon": f"{target.horizon}{target.horizon_unit}",
        "label_end": pd.Timestamp(label_end),
        "label_snapshot_at": pd.Timestamp(snapshot.cutoff),
        "label_snapshot_id": snapshot.snapshot_id,
        "mature": mature,
        BASIS_GROSS: df["gross"].round(2) if mature else np.nan,
        "refund_component": df["refunds"].round(2) if mature else np.nan,
        BASIS_NET: (df["gross"].round(2) + df["refunds"].round(2)).round(2) if mature else np.nan,
    })
    return out


def mature_only(labels: pd.DataFrame) -> pd.DataFrame:
    """Rows usable for fixed-horizon training/evaluation."""
    return labels.loc[labels["mature"]].reset_index(drop=True)
