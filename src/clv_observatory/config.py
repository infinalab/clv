"""Run configuration loaded from TOML. All timestamps are naive datetimes interpreted as UTC."""

from __future__ import annotations

import tomllib
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from .contracts import TargetIdentity
from .hashing import sha256_json


def _dt(value: date | datetime) -> datetime:
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    return datetime(value.year, value.month, value.day)


@dataclass(frozen=True)
class RunCfg:
    name: str
    seed: int
    description: str


@dataclass(frozen=True)
class DataCfg:
    n_entities: int
    start: datetime
    end: datetime
    watermark: datetime
    max_ledger_events: int
    n_categories: int
    brands_per_category: int
    late_fraction: float
    revision_fraction: float


@dataclass(frozen=True)
class RegimeCfg:
    name: str
    years: tuple[int, ...]
    campaign_intensity: tuple[float, ...]
    amount_sigma: tuple[float, ...]
    rate_multiplier: tuple[float, ...]


@dataclass(frozen=True)
class CampaignWindow:
    name: str
    month: int
    start_day: int
    end_day: int
    boost: float


@dataclass(frozen=True)
class CalendarCfg:
    pre_days: int
    windows: tuple[CampaignWindow, ...]


@dataclass(frozen=True)
class SplitCfg:
    origin_start: datetime
    origin_step_months: int
    test_origins: tuple[datetime, ...]
    settlement_lag_days: int
    lookback_months: int


@dataclass(frozen=True)
class ModelCfg:
    seed: int
    cohort_prior_strength: float
    min_positive: int
    max_depth: tuple[int, ...]
    learning_rate: tuple[float, ...]
    max_iter: tuple[int, ...]
    bootstrap_resamples: int


@dataclass(frozen=True)
class Config:
    run: RunCfg
    data: DataCfg
    regime: RegimeCfg
    calendar: CalendarCfg
    target: TargetIdentity
    split: SplitCfg
    model: ModelCfg
    config_hash: str

    def to_jsonable(self) -> dict[str, Any]:
        def conv(o: Any) -> Any:
            if isinstance(o, datetime):
                return o.isoformat()
            if isinstance(o, dict):
                return {k: conv(v) for k, v in o.items()}
            if isinstance(o, (list, tuple)):
                return [conv(v) for v in o]
            return o

        d = asdict(self)
        d.pop("config_hash")
        return conv(d)


def load_config(path: str | Path) -> Config:
    raw = tomllib.loads(Path(path).read_text())
    years = tuple(raw["regime"]["years"])
    for key in ("campaign_intensity", "amount_sigma", "rate_multiplier"):
        if len(raw["regime"][key]) != len(years):
            raise ValueError(f"regime.{key} must have one value per regime.years entry")
    d = raw["data"]
    data = DataCfg(
        n_entities=d["n_entities"], start=_dt(d["start"]), end=_dt(d["end"]),
        watermark=_dt(d["watermark"]), max_ledger_events=d["max_ledger_events"],
        n_categories=d["n_categories"], brands_per_category=d["brands_per_category"],
        late_fraction=d["late_fraction"], revision_fraction=d["revision_fraction"],
    )
    covered = set(range(data.start.year, (data.end.year if (data.end.month, data.end.day) != (1, 1) else data.end.year - 1) + 1))
    if not covered <= set(years):
        raise ValueError(f"regime.years {years} does not cover data years {sorted(covered)}")
    s = raw["split"]
    cfg = Config(
        run=RunCfg(**raw["run"]),
        data=data,
        regime=RegimeCfg(
            name=raw["regime"]["name"], years=years,
            campaign_intensity=tuple(raw["regime"]["campaign_intensity"]),
            amount_sigma=tuple(raw["regime"]["amount_sigma"]),
            rate_multiplier=tuple(raw["regime"]["rate_multiplier"]),
        ),
        calendar=CalendarCfg(
            pre_days=raw["calendar"]["pre_days"],
            windows=tuple(CampaignWindow(**w) for w in raw["calendar"]["windows"]),
        ),
        target=TargetIdentity(**raw["target"]),
        split=SplitCfg(
            origin_start=_dt(s["origin_start"]), origin_step_months=s["origin_step_months"],
            test_origins=tuple(_dt(t) for t in s["test_origins"]),
            settlement_lag_days=s["settlement_lag_days"], lookback_months=s["lookback_months"],
        ),
        model=ModelCfg(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in raw["model"].items()}),
        config_hash="",
    )
    return Config(**{**cfg.__dict__, "config_hash": sha256_json(cfg.to_jsonable())})
