"""Where has the crop already been harvested? Progress per block and an approximate map.

Actual-harvest records report the AREA harvested per block and date, not its exact
position. To show progress on the map, the harvested area is laid out inside the block
row by row from the block's starting edge (the same serpentine sweep used elsewhere),
in date order. The map therefore shows HOW MUCH of each block is done and roughly where;
positions are marked "approximate" everywhere they are shown.

Only records dated BEFORE the assessment date count as done, so the plan for the
assessment day itself is not double counted.
"""
from __future__ import annotations

from typing import Dict, Optional

import numpy as np
import pandas as pd

from .engine import serpentine_order


def harvested_to_date(actual: pd.DataFrame, as_of) -> pd.DataFrame:
    """Actual records strictly before ``as_of`` (the day being planned)."""
    if actual is None or actual.empty:
        return pd.DataFrame(columns=["field", "block", "harvest_date", "area_ha", "total_kg"])
    a = actual[actual["harvest_date"] < pd.Timestamp(as_of).normalize()].copy()
    return a.sort_values("harvest_date")


def block_progress(blocks: pd.DataFrame, done: pd.DataFrame) -> pd.DataFrame:
    """Harvested and remaining area per block. ``blocks`` needs field, block, area_ha."""
    b = blocks[["field", "block", "area_ha"]].copy()
    b["area_ha"] = pd.to_numeric(b["area_ha"], errors="coerce")
    if done is None or done.empty:
        h = pd.DataFrame(columns=["field", "block", "harvested_area_ha", "harvested_kg", "last_harvest"])
    else:
        h = done.groupby(["field", "block"], as_index=False).agg(
            harvested_area_ha=("area_ha", "sum"), harvested_kg=("total_kg", "sum"),
            last_harvest=("harvest_date", "max"))
    out = b.merge(h, on=["field", "block"], how="left")
    out["harvested_area_ha"] = out["harvested_area_ha"].fillna(0.0)
    out["harvested_kg"] = out["harvested_kg"].fillna(0.0)
    out["remaining_area_ha"] = (out["area_ha"] - out["harvested_area_ha"]).clip(lower=0.0)
    out["harvested_pct"] = np.where(out["area_ha"] > 0,
                                    100 * np.minimum(out["harvested_area_ha"] / out["area_ha"], 1.0), np.nan)
    out["status"] = np.select([out["harvested_pct"] >= 99.0, out["harvested_area_ha"] > 0],
                              ["Harvested", "Partly harvested"], default="Not started")
    return out


def harvested_cells(cells: pd.DataFrame, done: pd.DataFrame, row_bearing_deg: float = 90.0,
                    cell_size: Optional[float] = None) -> pd.DataFrame:
    """Per-cell harvested flag and date for one field (approximate positions).

    ``cells`` must carry field, block, cell_id, cx, cy, area_ha. Returns cell_id,
    harvested (bool), harvest_date.
    """
    out = pd.DataFrame({"cell_id": cells["cell_id"].to_numpy(), "harvested": False,
                        "harvest_date": pd.NaT})
    if done is None or done.empty or "block" not in cells:
        return out
    size = cell_size or float(np.sqrt(cells["area_ha"].iloc[0] * 10000))
    pos = {c: i for i, c in enumerate(out["cell_id"])}
    field_name = str(cells["field"].iloc[0])
    d = done[done["field"].astype(str) == field_name]
    for blk, recs in d.groupby("block"):
        bc = cells[cells["block"] == blk]
        if bc.empty:
            continue
        order = serpentine_order(bc, row_bearing_deg, size)
        area = bc.set_index("cell_id").loc[order, "area_ha"].to_numpy()
        cum = np.cumsum(area)
        start = 0.0
        for _, r in recs.sort_values("harvest_date").iterrows():
            a = float(r.get("area_ha") or 0.0)
            if a <= 0:
                continue
            end = start + a
            # a cell counts as harvested when at least half of it lies in the harvested span
            mid = cum - area / 2
            sel = (mid > start) & (mid <= end)
            for cid in np.asarray(order)[sel]:
                out.at[pos[cid], "harvested"] = True
                out.at[pos[cid], "harvest_date"] = r["harvest_date"]
            start = end
    return out
