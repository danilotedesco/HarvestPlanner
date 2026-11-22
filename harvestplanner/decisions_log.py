"""Decision log: what was recommended, what the grower decided, and when.

Each "Record decisions" press appends a snapshot (one row per block) to a CSV log. The
log is the link between a recommendation and the actual harvest records later imported,
so that outcomes can be compared with the plan that was in force at the time.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

LOG_COLUMNS = ["plan_id", "recorded_at", "as_of", "field", "block", "season", "rank", "recommended_action",
               "final_action", "decided_by", "grower_priority", "grower_note", "rank_basis",
               "us1_share", "est_marketable_kg_ha", "estimate_source", "area_ha", "est_production_kg",
               "worker_days_needed", "planned_start", "planned_end", "planned_kg", "planned_area_ha",
               "data_source"]


def snapshot(table: pd.DataFrame, block_plan: pd.DataFrame, as_of, synthetic: bool,
             plan_id: Optional[str] = None) -> pd.DataFrame:
    d = table.copy()
    if not block_plan.empty:
        d = d.merge(block_plan[["field", "block", "planned_start", "planned_end", "planned_kg", "planned_area_ha"]],
                    on=["field", "block"], how="left")
    else:
        for c in ("planned_start", "planned_end", "planned_kg", "planned_area_ha"):
            d[c] = pd.NA
    d["plan_id"] = plan_id or uuid.uuid4().hex[:8]
    d["recorded_at"] = datetime.now().isoformat(timespec="seconds")
    d["as_of"] = pd.Timestamp(as_of).date().isoformat()
    d["recommended_action"] = d["state"]
    d["data_source"] = "synthetic demo" if synthetic else "field"
    for c in LOG_COLUMNS:
        if c not in d:
            d[c] = pd.NA
    return d[LOG_COLUMNS]


def append(path: Path, snap: pd.DataFrame) -> pd.DataFrame:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    old = load(path)
    new = pd.concat([old, snap], ignore_index=True) if not old.empty else snap
    new.to_csv(path, index=False)
    return new


def load(path: Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame(columns=LOG_COLUMNS)
    return pd.read_csv(path)


def latest_plan(log: pd.DataFrame) -> pd.DataFrame:
    """Rows of the most recently recorded plan."""
    if log.empty:
        return log
    pid = log.sort_values("recorded_at")["plan_id"].iloc[-1]
    return log[log["plan_id"] == pid].reset_index(drop=True)
