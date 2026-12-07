"""Point-in-time feature snapshots.

Every input row must satisfy BOTH predicates:
  event time:      as_of - lookback <  event_time   <= as_of
  knowledge time:                      available_at <= knowledge_cutoff   (default: as_of)
An event that happened before as_of but was recorded after it is therefore invisible, exactly as it
was to a system scoring on that day. Inputs come from a knowledge-time snapshot directory only.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from ..config import CalendarCfg
from ..db import connect
from ..contracts import COMPONENT_ORDER, COMPONENT_REFUND, FEATURE_SET_VERSION
from ..data.snapshot import Snapshot
from ..timeutil import add_months
from .cohorts import assign_cohort

NUMERIC_FEATURES = (
    "tenure_days", "recency_days",
    "orders_30d", "orders_90d", "orders_365d", "orders_lookback",
    "spend_30d", "spend_90d", "spend_365d", "spend_lookback",
    "aov_365d", "active_months_365d", "category_breadth_365d", "top_brand_share_365d",
    "coupon_order_ratio_365d", "campaign_spend_share_365d", "coupons_issued_90d",
    "refund_count_365d", "refund_amount_365d", "active_days_30d", "active_days_90d",
)
CATEGORICAL_FEATURES = ("cohort",)
MODEL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

FEATURE_DOCS = {
    "tenure_days": ("days", "as_of minus observed_first_seen"),
    "recency_days": ("days", "as_of minus latest known order; null if no known order"),
    "orders_30d": ("orders", "distinct orders in (as_of-30d, as_of]"),
    "orders_90d": ("orders", "distinct orders in (as_of-90d, as_of]"),
    "orders_365d": ("orders", "distinct orders in (as_of-365d, as_of]"),
    "orders_lookback": ("orders", "distinct orders in the full lookback window"),
    "spend_30d": ("USD", "gross order value in (as_of-30d, as_of]"),
    "spend_90d": ("USD", "gross order value in (as_of-90d, as_of]"),
    "spend_365d": ("USD", "gross order value in (as_of-365d, as_of]"),
    "spend_lookback": ("USD", "gross order value in the full lookback window"),
    "aov_365d": ("USD/order", "spend_365d / orders_365d; null if no order"),
    "active_months_365d": ("months", "calendar months with at least one order, trailing 365d"),
    "category_breadth_365d": ("categories", "distinct categories purchased, trailing 365d"),
    "top_brand_share_365d": ("share", "largest brand's share of gross spend, trailing 365d; null if none"),
    "coupon_order_ratio_365d": ("share", "orders using a coupon / orders, trailing 365d; null if none"),
    "campaign_spend_share_365d": ("share", "spend inside public campaign windows / spend, trailing 365d"),
    "coupons_issued_90d": ("coupons", "coupons issued in (as_of-90d, as_of]"),
    "refund_count_365d": ("events", "refund events, trailing 365d"),
    "refund_amount_365d": ("USD", "absolute refunded amount, trailing 365d"),
    "active_days_30d": ("days", "days with a recorded site visit in (as_of-30d, as_of]"),
    "active_days_90d": ("days", "days with a recorded site visit in (as_of-90d, as_of]"),
    "cohort": ("category", "demo cohort from as-of rules (see cohorts.py)"),
}

_SQL = """
WITH ent AS (
    SELECT entity_id, observed_first_seen FROM read_parquet($entities) WHERE known_at <= $kc
),
led AS (
    SELECT * FROM read_parquet($ledger)
    WHERE currency = $currency AND event_time > $lb AND event_time <= $as_of AND available_at <= $kc
),
orders AS (
    SELECT entity_id, order_id, min(event_time) AS order_time, sum(signed_amount) AS amount,
           coalesce(bool_or(coupon_used), false) AS coupon_used
    FROM led WHERE component = $c_order GROUP BY entity_id, order_id
),
orders_c AS (
    SELECT o.*, EXISTS (SELECT 1 FROM campaign_windows w
                        WHERE o.order_time >= w.start_ts AND o.order_time < w.end_ts) AS in_campaign
    FROM orders o
),
oagg AS (
    SELECT entity_id,
        count(*) FILTER (WHERE order_time > $d30) AS orders_30d,
        count(*) FILTER (WHERE order_time > $d90) AS orders_90d,
        count(*) FILTER (WHERE order_time > $d365) AS orders_365d,
        count(*) AS orders_lookback,
        coalesce(sum(amount) FILTER (WHERE order_time > $d30), 0) AS spend_30d,
        coalesce(sum(amount) FILTER (WHERE order_time > $d90), 0) AS spend_90d,
        coalesce(sum(amount) FILTER (WHERE order_time > $d365), 0) AS spend_365d,
        sum(amount) AS spend_lookback,
        max(order_time) AS last_order_time,
        count(DISTINCT date_trunc('month', order_time)) FILTER (WHERE order_time > $d365) AS active_months_365d,
        count(*) FILTER (WHERE coupon_used AND order_time > $d365) AS coupon_orders_365d,
        coalesce(sum(amount) FILTER (WHERE in_campaign AND order_time > $d365), 0) AS campaign_spend_365d
    FROM orders_c GROUP BY entity_id
),
cells AS (
    SELECT entity_id, category_id, brand_id, sum(signed_amount) AS amt
    FROM led WHERE component = $c_order AND event_time > $d365 GROUP BY entity_id, category_id, brand_id
),
cat AS (SELECT entity_id, count(DISTINCT category_id) AS category_breadth_365d FROM cells GROUP BY entity_id),
brand AS (
    SELECT entity_id, round(max(b_amt), 2) / nullif(round(sum(b_amt), 2), 0) AS top_brand_share_365d
    FROM (SELECT entity_id, brand_id, sum(amt) AS b_amt FROM cells GROUP BY entity_id, brand_id)
    GROUP BY entity_id
),
ref AS (
    SELECT entity_id, count(*) AS refund_count_365d, -sum(signed_amount) AS refund_amount_365d
    FROM led WHERE component = $c_refund AND event_time > $d365 GROUP BY entity_id
),
act AS (
    SELECT entity_id,
        count(*) FILTER (WHERE event_time > $d30) AS active_days_30d,
        count(*) AS active_days_90d
    FROM read_parquet($activity)
    WHERE active AND event_time > $d90 AND event_time <= $as_of AND available_at <= $kc
    GROUP BY entity_id
),
cp AS (
    SELECT entity_id, count(*) AS coupons_issued_90d FROM read_parquet($coupons)
    WHERE event_type = 'issued' AND event_time > $d90 AND event_time <= $as_of AND available_at <= $kc
    GROUP BY entity_id
)
SELECT
    e.entity_id,
    date_diff('second', e.observed_first_seen, $as_of) / 86400.0 AS tenure_days,
    date_diff('second', o.last_order_time, $as_of) / 86400.0 AS recency_days,
    coalesce(o.orders_30d, 0) AS orders_30d, coalesce(o.orders_90d, 0) AS orders_90d,
    coalesce(o.orders_365d, 0) AS orders_365d, coalesce(o.orders_lookback, 0) AS orders_lookback,
    round(coalesce(o.spend_30d, 0), 2) AS spend_30d, round(coalesce(o.spend_90d, 0), 2) AS spend_90d,
    round(coalesce(o.spend_365d, 0), 2) AS spend_365d, round(coalesce(o.spend_lookback, 0), 2) AS spend_lookback,
    round(round(o.spend_365d, 2) / nullif(o.orders_365d, 0), 4) AS aov_365d,
    coalesce(o.active_months_365d, 0) AS active_months_365d,
    coalesce(c.category_breadth_365d, 0) AS category_breadth_365d,
    round(b.top_brand_share_365d, 6) AS top_brand_share_365d,
    round(o.coupon_orders_365d / nullif(o.orders_365d, 0), 6) AS coupon_order_ratio_365d,
    round(round(o.campaign_spend_365d, 2) / nullif(round(o.spend_365d, 2), 0), 6) AS campaign_spend_share_365d,
    coalesce(cp.coupons_issued_90d, 0) AS coupons_issued_90d,
    coalesce(r.refund_count_365d, 0) AS refund_count_365d,
    round(coalesce(r.refund_amount_365d, 0), 2) AS refund_amount_365d,
    coalesce(a.active_days_30d, 0) AS active_days_30d, coalesce(a.active_days_90d, 0) AS active_days_90d
FROM ent e
LEFT JOIN oagg o USING (entity_id) LEFT JOIN cat c USING (entity_id) LEFT JOIN brand b USING (entity_id)
LEFT JOIN ref r USING (entity_id) LEFT JOIN act a USING (entity_id) LEFT JOIN cp USING (entity_id)
ORDER BY e.entity_id
"""


def campaign_windows(calendar: CalendarCfg, first: datetime, last: datetime) -> pd.DataFrame:
    """Public campaign calendar as [start_ts, end_ts) intervals. Observable, not a latent."""
    rows = []
    for year in range(first.year, last.year + 1):
        for w in calendar.windows:
            rows.append({"start_ts": datetime(year, w.month, w.start_day),
                         "end_ts": datetime(year, w.month, w.end_day) + timedelta(days=1)})
    return pd.DataFrame(rows)


def build_features(
    snapshot: Snapshot,
    as_of: datetime,
    *,
    currency: str,
    lookback_months: int,
    calendar: CalendarCfg,
    knowledge_cutoff: datetime | None = None,
) -> pd.DataFrame:
    kc = knowledge_cutoff or as_of
    if snapshot.cutoff < kc:
        raise ValueError(f"snapshot cutoff {snapshot.cutoff} is earlier than requested knowledge cutoff {kc}")
    lb = add_months(as_of, -lookback_months)
    con = connect()
    con.register("campaign_windows", campaign_windows(calendar, lb, as_of))
    df = con.execute(_SQL, {
        "entities": snapshot.table("entities"), "ledger": snapshot.table("ledger_events"),
        "activity": snapshot.table("activity_daily"), "coupons": snapshot.table("coupon_events"),
        "currency": currency, "as_of": as_of, "kc": kc, "lb": lb,
        "d30": as_of - timedelta(days=30), "d90": as_of - timedelta(days=90), "d365": as_of - timedelta(days=365),
        "c_order": COMPONENT_ORDER, "c_refund": COMPONENT_REFUND,
    }).df()
    con.close()
    for col in NUMERIC_FEATURES:
        df[col] = df[col].astype("float64")
    df["entity_id"] = df["entity_id"].astype("object")
    df["cohort"] = assign_cohort(df)
    df.insert(1, "as_of", pd.Timestamp(as_of))
    df.insert(2, "feature_set_version", FEATURE_SET_VERSION)
    df.insert(3, "data_snapshot_id", snapshot.snapshot_id)
    return df
