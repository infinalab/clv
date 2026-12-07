from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest

from clv_observatory import pipeline
from clv_observatory.config import Config, load_config
from clv_observatory.contracts import empty_frame
from clv_observatory.data.ingest import ingest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def smoke_cfg() -> Config:
    return load_config(ROOT / "configs" / "smoke.toml")


def run_pipeline(cfg: Config, data_root: Path) -> None:
    pipeline.stage_generate(cfg, data_root)
    pipeline.stage_build_data(cfg, data_root)
    pipeline.stage_train(cfg, data_root)
    pipeline.stage_evaluate(cfg, data_root)


@pytest.fixture(scope="session")
def smoke_run(smoke_cfg: Config, tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_root = tmp_path_factory.mktemp("smoke_data")
    run_pipeline(smoke_cfg, data_root)
    return data_root


def ts(s: str) -> datetime:
    return datetime.fromisoformat(s)


def ledger_row(event_id: str, entity: str, event_time: str, amount: float, *, available_at: str | None = None,
               component: str = "order_gross", revision_id: int = 0, order_id: str | None = None,
               currency: str = "USD", category: str = "cat_00", brand: str = "brand_000", coupon: bool | None = False) -> dict:
    return {"event_id": event_id, "entity_id": entity, "event_time": ts(event_time),
            "available_at": ts(available_at or event_time), "component": component, "signed_amount": float(amount),
            "currency": currency, "revision_id": revision_id, "order_id": order_id or f"o_{event_id}",
            "category_id": category, "brand_id": brand, "coupon_used": coupon}


def write_raw(raw_dir: Path, ledger_rows: list[dict], entities: dict[str, str] | None = None) -> None:
    """Hand-built raw tables. `entities` maps entity_id -> first-seen timestamp."""
    ents = entities or {r["entity_id"]: "2020-01-01T00:00:00" for r in ledger_rows}
    ingest(raw_dir, "entities", pd.DataFrame([
        {"entity_id": e, "domain": "commerce", "observed_first_seen": ts(t), "known_at": ts(t)} for e, t in ents.items()]))
    ledger = pd.DataFrame(ledger_rows)
    ledger["coupon_used"] = ledger["coupon_used"].astype("boolean")
    ingest(raw_dir, "ledger_events", ledger)
    for name in ("activity_daily", "coupon_events"):
        ingest(raw_dir, name, empty_frame(name))
