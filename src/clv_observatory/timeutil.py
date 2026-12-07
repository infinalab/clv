"""Time conventions. Naive datetimes are UTC. Windows are half-open on the left: (start, end]."""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta


def add_months(ts: datetime, months: int) -> datetime:
    """Calendar-month arithmetic with end-of-month clamping (Jan 31 + 1 month = Feb 28/29)."""
    total = ts.year * 12 + (ts.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    day = min(ts.day, calendar.monthrange(year, month)[1])
    return ts.replace(year=year, month=month, day=day)


def horizon_end(as_of: datetime, horizon: int, unit: str) -> datetime:
    """End of the label window (as_of, horizon_end]. Calendar months and fixed days are distinct units."""
    if unit == "calendar_month":
        return add_months(as_of, horizon)
    if unit == "day":
        return as_of + timedelta(days=horizon)
    raise ValueError(f"unsupported horizon unit: {unit!r}")


def iso(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


def day_tag(ts: datetime) -> str:
    return ts.strftime("%Y-%m-%d")
