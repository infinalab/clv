"""Target identity and logical table contracts shared by every stage."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd
import pyarrow as pa

SCHEMA_VERSION = "1.0.0"
FEATURE_SET_VERSION = "commerce-asof-v1"

# Ledger components. Credits and debits are separate nonnegative-magnitude streams;
# `signed_amount` carries the sign (order_gross >= 0, refund <= 0).
COMPONENT_ORDER = "order_gross"
COMPONENT_REFUND = "refund"
COMPONENT_SIGN = {COMPONENT_ORDER: 1, COMPONENT_REFUND: -1}

BASIS_GROSS = "gross_recorded_spend"   # sum of order_gross, nonnegative
BASIS_NET = "net_recorded_value"       # order_gross + refund, signed


@dataclass(frozen=True)
class TargetIdentity:
    """Everything that must match before two numbers called 'CLV' may be compared.

    `as_of` is supplied per prediction row/fold; the remaining fields are fixed per run.
    """

    domain: str
    entity_type: str
    horizon: int
    horizon_unit: str            # "calendar_month" | "day"
    currency: str
    target_basis: str
    recognition_policy: str
    refund_policy: str
    discount_policy: str
    population: str

    def with_as_of(self, as_of_iso: str) -> dict[str, Any]:
        return {**asdict(self), "as_of": as_of_iso}

    @property
    def key(self) -> str:
        return f"{self.domain}/{self.entity_type}/{self.horizon}{self.horizon_unit}/{self.currency}/{self.target_basis}"


_TS = pa.timestamp("us")

TABLE_SCHEMAS: dict[str, pa.Schema] = {
    "entities": pa.schema([
        ("entity_id", pa.string()), ("domain", pa.string()),
        ("observed_first_seen", _TS), ("known_at", _TS),
    ]),
    "ledger_events": pa.schema([
        ("event_id", pa.string()), ("entity_id", pa.string()), ("event_time", _TS),
        ("available_at", _TS), ("component", pa.string()), ("signed_amount", pa.float64()),
        ("currency", pa.string()), ("revision_id", pa.int32()),
        # Commerce extensions: order grouping and the category x brand cell of each order line.
        ("order_id", pa.string()), ("category_id", pa.string()), ("brand_id", pa.string()),
        ("coupon_used", pa.bool_()),
    ]),
    "activity_daily": pa.schema([
        ("entity_id", pa.string()), ("event_time", _TS), ("available_at", _TS),
        ("active", pa.bool_()), ("watch_seconds", pa.float64()), ("ad_impressions", pa.float64()),
    ]),
    "coupon_events": pa.schema([
        ("coupon_id", pa.string()), ("entity_id", pa.string()), ("event_time", _TS),
        ("available_at", _TS), ("event_type", pa.string()), ("order_id", pa.string()),
    ]),
    "subscription_events": pa.schema([
        ("entity_id", pa.string()), ("subscription_id", pa.string()), ("event_time", _TS),
        ("available_at", _TS), ("event_type", pa.string()),
    ]),
}

PRIMARY_KEYS: dict[str, tuple[str, ...]] = {
    "entities": ("entity_id",),
    "ledger_events": ("event_id", "revision_id"),
    "activity_daily": ("entity_id", "event_time"),
    "coupon_events": ("coupon_id", "event_type"),
    "subscription_events": ("subscription_id", "event_time", "event_type"),
}


def conform(name: str, df: pd.DataFrame) -> pa.Table:
    """Cast a frame to the contract schema; missing/extra columns or sign violations raise."""
    schema = TABLE_SCHEMAS[name]
    missing = [f.name for f in schema if f.name not in df.columns]
    extra = [c for c in df.columns if c not in schema.names]
    if missing or extra:
        raise ValueError(f"{name}: contract violation, missing={missing} extra={extra}")
    table = pa.Table.from_pandas(df[schema.names], schema=schema, preserve_index=False)
    if name == "ledger_events" and len(df):
        sign = df["component"].map(COMPONENT_SIGN)
        if sign.isna().any():
            raise ValueError(f"ledger_events: unknown component(s) {sorted(df.loc[sign.isna(), 'component'].unique())}")
        if ((df["signed_amount"] * sign) < 0).any():
            raise ValueError("ledger_events: signed_amount has the wrong sign for its component")
    return table


def empty_frame(name: str) -> pd.DataFrame:
    return TABLE_SCHEMAS[name].empty_table().to_pandas()
