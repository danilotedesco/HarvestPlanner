"""Yield-based progressive-harvest scenario engine (spatial priority + capacity allocation).

This module preserves the methods of the original ``harvest_engine.py`` (kept unchanged
in ``legacy/``) and reproduces its AREA_1/AREA_2 results exactly under the legacy
settings (see ``tests/test_legacy_reproduction.py``). Changes are additive:

* works on a plain DataFrame of cells (no GeoPandas needed for the maths);
* optional second daily constraint: digging capacity in ha/day (area-limited work);
* optional run to completion of the whole field (not only an N-day window);
* configurable conventional baseline: any row bearing, pass width and start edge;
* optional row-sweep order *within* each priority zone (operationally contiguous);
* shared-crew scenarios that respect connected zones and count field moves.

Scientific boundary: the yield values are an ESTIMATED yield surface (field inspection samples,
interpolated). Ordering cells by that map is a spatial demonstration of priority and capacity accounting. It is
not a crop-readiness diagnosis and it does not model growth during the harvest window.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass, field, replace
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy import ndimage

EPS = 1e-9
CLASS_LABELS = {1: "Lowest", 2: "Medium-low", 3: "Medium-high", 4: "Highest"}


# ============================================================================ config
@dataclass(frozen=True)
class ScenarioConfig:
    # --- legacy parameters (same names and defaults as the original engine)
    workers: int = 12
    productivity_kg_per_person_day: float = 400.0
    working_days: int = 5
    yield_unit: str = "kg/ha"
    nodata_values: Tuple[float, ...] = (-9999.0,)
    quantiles: int = 4
    connectivity: int = 8
    row_sweep_direction: str = "east-west"   # legacy proxy; superseded by row_bearing_deg if set
    # --- new, all optional; defaults reproduce the legacy behaviour
    yield_unit_confirmed: bool = False
    dig_capacity_ha_per_day: Optional[float] = None   # None = no area limit (legacy)
    run_to_completion: bool = False                   # schedule the whole field
    max_days: int = 400                               # safety cap for run_to_completion
    within_zone_order: str = "yield"                  # "yield" (legacy) or "rows"
    row_bearing_deg: Optional[float] = None           # 0=N-S rows, 90=E-W rows; None -> legacy
    pass_width_m: Optional[float] = None              # strip width; None -> cell size
    start_far_side: bool = False                      # reverse the strip progression

    @property
    def daily_capacity_kg(self) -> float:
        return self.workers * self.productivity_kg_per_person_day

    @property
    def total_capacity_kg(self) -> float:
        return self.daily_capacity_kg * self.working_days

    @property
    def horizon_days(self) -> int:
        return self.max_days if self.run_to_completion else self.working_days

    @property
    def effective_row_bearing(self) -> float:
        if self.row_bearing_deg is not None:
            return float(self.row_bearing_deg) % 180.0
        if self.row_sweep_direction == "east-west":
            return 90.0
        if self.row_sweep_direction == "north-south":
            return 0.0
        raise ValueError("row_sweep_direction must be 'east-west' or 'north-south'")

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2)

    @classmethod
    def from_dict(cls, d: Dict) -> "ScenarioConfig":
        known = {f for f in cls.__dataclass_fields__}
        d = {k: v for k, v in d.items() if k in known}
        if "nodata_values" in d:
            d["nodata_values"] = tuple(d["nodata_values"])
        return cls(**d)

    def with_(self, **kw) -> "ScenarioConfig":
        return replace(self, **kw)


# ============================================================================ classes & zones
def classify_yield_quantiles(cells: pd.DataFrame, q: int = 4) -> pd.DataFrame:
    """Equal-count within-field yield classes (1 = lowest ... q = highest). Legacy method."""
    out = cells.copy()
    rank = out["yield_kg_ha"].rank(method="first")
    out["yield_class_num"] = pd.qcut(rank, q=q, labels=False, duplicates="drop").astype(int) + 1
    out["yield_class"] = "Q" + out["yield_class_num"].astype(str)
    labels = CLASS_LABELS if q == 4 else {}
    out["yield_class_label"] = out["yield_class_num"].map(labels).fillna(out["yield_class"])
    return out


def class_thresholds(cells: pd.DataFrame) -> pd.DataFrame:
    return (cells.groupby("yield_class_num")["yield_kg_ha"].agg(["min", "max", "mean", "count"])
            .reset_index().sort_values("yield_class_num", ascending=False))


def assign_connected_subareas(cells: pd.DataFrame, connectivity: int = 8) -> pd.DataFrame:
    """Label connected cells of the same class (4- or 8-neighbour) and rank the zones.

    Component numbering follows the first appearance in the current row order, which
    reproduces the legacy flood-fill IDs (e.g. ``AREA_1_Q4_002``). Zones are ranked by
    class (high first), then mean yield, then production - the legacy priority rule.
    """
    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8")
    out = cells.copy().reset_index(drop=True)
    ix, iy = out["ix"].to_numpy(), out["iy"].to_numpy()
    shape = (int(iy.max()) + 1, int(ix.max()) + 1)
    structure = ndimage.generate_binary_structure(2, 2 if connectivity == 8 else 1)
    comp = np.zeros(len(out), dtype=int)
    names = np.empty(len(out), dtype=object)
    for cls in sorted(out["yield_class_num"].unique()):
        mask_rows = out["yield_class_num"].to_numpy() == cls
        raster = np.zeros(shape, dtype=bool)
        raster[iy[mask_rows], ix[mask_rows]] = True
        lab, _n = ndimage.label(raster, structure=structure)
        comp[mask_rows] = lab[iy[mask_rows], ix[mask_rows]]
        # renumber by first appearance in row order (legacy flood-fill seed order)
        order: Dict[int, int] = {}
        for r in np.flatnonzero(mask_rows):
            c = comp[r]
            if c not in order:
                order[c] = len(order) + 1
            names[r] = f"Q{int(cls)}_{order[c]:03d}"
    out["subarea_id"] = out["field"].astype(str) + "_" + names.astype(str)
    zone = out.groupby("subarea_id", as_index=False).agg(
        yield_class_num=("yield_class_num", "first"),
        mean_yield_kg_ha=("yield_kg_ha", "mean"),
        production_kg=("production_kg", "sum"),
    ).sort_values(["yield_class_num", "mean_yield_kg_ha", "production_kg"],
                  ascending=[False, False, False]).reset_index(drop=True)
    zone["subarea_priority"] = np.arange(1, len(zone) + 1)
    return out.merge(zone[["subarea_id", "subarea_priority"]], on="subarea_id", how="left")


def prepare_field(cells: pd.DataFrame, cfg: ScenarioConfig) -> pd.DataFrame:
    return assign_connected_subareas(classify_yield_quantiles(cells, cfg.quantiles), cfg.connectivity)


# ============================================================================ orders
def _strip_coordinates(cells: pd.DataFrame, bearing_deg: float, pass_width: float,
                       far_side: bool) -> Tuple[np.ndarray, np.ndarray]:
    """Return (strip index, along-row coordinate) for a row bearing (0 = N, 90 = E)."""
    b = math.radians(bearing_deg)
    ux, uy = math.sin(b), math.cos(b)          # along-row unit vector
    vx, vy = math.cos(b), -math.sin(b)         # across-row unit vector (right of travel)
    along = cells["cx"].to_numpy() * ux + cells["cy"].to_numpy() * uy
    across = cells["cx"].to_numpy() * vx + cells["cy"].to_numpy() * vy
    if far_side:
        across = -across
    strip = np.floor((across - across.min()) / pass_width + 1e-6).astype(int)
    return strip, along


def start_edge_name(bearing_deg: float, far_side: bool) -> str:
    """Compass name of the field edge where the sweep begins (for UI labels)."""
    b = math.radians(bearing_deg)
    vx, vy = math.cos(b), -math.sin(b)
    dx, dy = (vx, vy) if far_side else (-vx, -vy)
    ang = (math.degrees(math.atan2(dx, dy)) + 360) % 360
    return ["north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"][
        int((ang + 22.5) // 45) % 8]


def serpentine_order(cells: pd.DataFrame, bearing_deg: float, pass_width: float,
                     far_side: bool = False) -> List[str]:
    strip, along = _strip_coordinates(cells, bearing_deg, pass_width, far_side)
    df = pd.DataFrame({"cell_id": cells["cell_id"].to_numpy(), "strip": strip, "along": along})
    order: List[str] = []
    for n, sid in enumerate(sorted(df["strip"].unique())):
        row = df[df["strip"] == sid].sort_values("along", ascending=(n % 2 == 0), kind="mergesort")
        order.extend(row["cell_id"].tolist())
    return order


def conventional_order(cells: pd.DataFrame, cfg: ScenarioConfig, cell_size: float) -> List[str]:
    """Illustrative serpentine sweep baseline (NOT the grower's confirmed practice)."""
    width = cfg.pass_width_m or cell_size
    return serpentine_order(cells, cfg.effective_row_bearing, width, cfg.start_far_side)


def yield_first_order(cells: pd.DataFrame, cfg: Optional[ScenarioConfig] = None,
                      cell_size: Optional[float] = None) -> List[str]:
    """Highest class first, connected zones by priority, then cells within each zone.

    within_zone_order="yield" is the legacy rule (cells by descending yield).
    within_zone_order="rows" sweeps each zone row-by-row so the daily footprint is
    contiguous for a digger; zone totals are identical, only the in-zone order changes.
    """
    mode = cfg.within_zone_order if cfg else "yield"
    if mode == "yield":
        ordered = cells.sort_values(["yield_class_num", "subarea_priority", "yield_kg_ha", "cell_id"],
                                    ascending=[False, True, False, True])
        return ordered["cell_id"].tolist()
    if mode != "rows":
        raise ValueError("within_zone_order must be 'yield' or 'rows'")
    width = (cfg.pass_width_m if cfg and cfg.pass_width_m else cell_size) or 10.0
    order: List[str] = []
    for zid in cells.sort_values("subarea_priority")["subarea_id"].unique():
        z = cells[cells["subarea_id"] == zid]
        order.extend(serpentine_order(z, cfg.effective_row_bearing, width, cfg.start_far_side))
    return order


# ============================================================================ allocation
DAILY_COLUMNS = ["strategy", "day", "workers_available", "daily_capacity_kg", "dig_capacity_ha",
                 "harvested_kg", "harvested_area_ha", "equivalent_workers_used",
                 "whole_workers_at_productivity", "cells_touched", "cumulative_harvested_kg",
                 "cumulative_harvested_area_ha", "capacity_utilization", "binding_constraint"]


def allocate_capacity(cells: pd.DataFrame, order: Sequence[str], cfg: ScenarioConfig,
                      strategy: str) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Allocate daily capacity to ordered cells; a cell may be split across days.

    Daily limits: picking mass (workers x kg/person/day) and, optionally, digging area
    (ha/day). Within a cell, yield is assumed uniform, so the harvested area fraction
    equals the harvested mass fraction. Returns (cells, daily, allocations).
    """
    out = cells.copy().set_index("cell_id", drop=False)
    pos = {cid: i for i, cid in enumerate(out.index)}
    idx = np.array([pos[c] for c in order], dtype=int)
    kg = out["production_kg"].to_numpy(dtype=float)
    ha = out["area_ha"].to_numpy(dtype=float)
    n = len(out)
    planned_kg, planned_ha = np.zeros(n), np.zeros(n)
    first_day = np.full(n, -1)
    last_day = np.full(n, -1)
    rank = np.full(n, np.nan)
    cap_kg = cfg.daily_capacity_kg
    cap_ha = cfg.dig_capacity_ha_per_day if cfg.dig_capacity_ha_per_day else math.inf
    horizon = cfg.horizon_days

    daily, alloc = [], []
    day, rem_kg, rem_ha = 1, cap_kg, cap_ha
    d_kg = d_ha = 0.0
    d_cells: set = set()
    cum_kg = cum_ha = 0.0
    binding = "none"

    def close_day():
        nonlocal cum_kg, cum_ha
        cum_kg += d_kg
        cum_ha += d_ha
        daily.append({
            "strategy": strategy, "day": day, "workers_available": cfg.workers,
            "daily_capacity_kg": cap_kg, "dig_capacity_ha": None if math.isinf(cap_ha) else cap_ha,
            "harvested_kg": d_kg, "harvested_area_ha": d_ha,
            "equivalent_workers_used": d_kg / cfg.productivity_kg_per_person_day,
            "whole_workers_at_productivity": int(math.ceil(d_kg / cfg.productivity_kg_per_person_day - EPS)) if d_kg > 0 else 0,
            "cells_touched": len(d_cells), "cumulative_harvested_kg": cum_kg,
            "cumulative_harvested_area_ha": cum_ha, "capacity_utilization": d_kg / cap_kg if cap_kg else 0.0,
            "binding_constraint": binding,
        })

    done = False
    for r, i in enumerate(idx, start=1):
        rank[i] = r
        rem_cell = 1.0  # remaining fraction of this cell
        if kg[i] <= EPS and ha[i] <= EPS:
            continue
        while rem_cell > EPS:
            if rem_kg <= EPS or rem_ha <= EPS:
                binding = "picking (kg)" if rem_kg <= EPS else "digging (ha)"
                close_day()
                day += 1
                rem_kg, rem_ha, d_kg, d_ha, d_cells, binding = cap_kg, cap_ha, 0.0, 0.0, set(), "none"
                if day > horizon:
                    done = True
                    break
            f_kg = rem_kg / kg[i] if kg[i] > EPS else math.inf
            f_ha = rem_ha / ha[i] if ha[i] > EPS else math.inf
            f = min(rem_cell, f_kg, f_ha)
            take_kg, take_ha = f * kg[i], f * ha[i]
            if first_day[i] < 0:
                first_day[i] = day
            last_day[i] = day
            planned_kg[i] += take_kg
            planned_ha[i] += take_ha
            alloc.append({"strategy": strategy, "day": day, "cell_id": out.index[i],
                          "field": out["field"].iat[i],
                          "subarea_id": out["subarea_id"].iat[i] if "subarea_id" in out else None,
                          "priority_rank": r, "allocated_kg": take_kg, "allocated_area_ha": take_ha,
                          "allocated_fraction": f})
            d_kg += take_kg
            d_ha += take_ha
            d_cells.add(i)
            rem_kg -= take_kg
            rem_ha -= take_ha
            rem_cell -= f
        if done:
            break

    if not done and day <= horizon and (d_kg > 0 or not daily):
        binding = "field complete" if rank[~np.isnan(rank)].size == n and rem_kg > EPS and rem_ha > EPS else binding
        close_day()
    daily_df = pd.DataFrame(daily, columns=DAILY_COLUMNS)
    if not cfg.run_to_completion and not daily_df.empty:
        last = daily_df.iloc[-1]
        pad = [{**{c: None for c in DAILY_COLUMNS}, "strategy": strategy, "day": d, "workers_available": cfg.workers,
                "daily_capacity_kg": cap_kg, "dig_capacity_ha": None if math.isinf(cap_ha) else cap_ha,
                "harvested_kg": 0.0, "harvested_area_ha": 0.0, "equivalent_workers_used": 0.0,
                "whole_workers_at_productivity": 0, "cells_touched": 0,
                "cumulative_harvested_kg": last["cumulative_harvested_kg"],
                "cumulative_harvested_area_ha": last["cumulative_harvested_area_ha"],
                "capacity_utilization": 0.0, "binding_constraint": "field complete"}
               for d in range(1, cfg.working_days + 1) if d not in set(daily_df["day"])]
        if pad:
            daily_df = pd.concat([daily_df, pd.DataFrame(pad)], ignore_index=True)
        daily_df = daily_df.sort_values("day").reset_index(drop=True)

    out["strategy"] = strategy
    out["priority_rank"] = rank
    out["planned_harvest_kg"] = planned_kg
    out["planned_harvest_area_ha"] = planned_ha
    out["planned_harvest_fraction"] = np.where(ha > 0, planned_ha / np.where(ha > 0, ha, 1), 0.0)
    out["first_harvest_day"] = pd.array(np.where(first_day > 0, first_day, -1), dtype="Int64")
    out.loc[out["first_harvest_day"] < 0, "first_harvest_day"] = pd.NA
    out["last_harvest_day"] = pd.array(np.where(last_day > 0, last_day, -1), dtype="Int64")
    out.loc[out["last_harvest_day"] < 0, "last_harvest_day"] = pd.NA
    return out.reset_index(drop=True), daily_df, pd.DataFrame(alloc)


# ============================================================================ summaries
def summarize_subareas(cells: pd.DataFrame, cfg: ScenarioConfig) -> pd.DataFrame:
    out = cells.groupby(["field", "subarea_id", "yield_class", "yield_class_label", "subarea_priority"],
                        as_index=False).agg(
        cells=("cell_id", "count"), area_ha=("area_ha", "sum"),
        mean_yield_kg_ha=("yield_kg_ha", "mean"), min_yield_kg_ha=("yield_kg_ha", "min"),
        max_yield_kg_ha=("yield_kg_ha", "max"), potential_production_kg=("production_kg", "sum"),
        planned_harvest_area_ha=("planned_harvest_area_ha", "sum"),
        planned_harvest_kg=("planned_harvest_kg", "sum"),
        first_harvest_day=("first_harvest_day", "min"), last_harvest_day=("last_harvest_day", "max"),
    ).sort_values(["field", "subarea_priority"])
    p = cfg.productivity_kg_per_person_day
    out["worker_days_to_harvest_full_subarea"] = out["potential_production_kg"] / p
    out["workers_needed_if_subarea_harvested_in_one_day"] = np.ceil(out["potential_production_kg"] / p - EPS).astype(int)
    out["workers_needed_if_subarea_harvested_in_planning_window"] = np.ceil(
        out["potential_production_kg"] / (p * cfg.working_days) - EPS).astype(int)
    out["days_for_current_crew_to_harvest_full_subarea"] = out["potential_production_kg"] / cfg.daily_capacity_kg
    return out.reset_index(drop=True)


def summarize_scenario(cells: pd.DataFrame, daily: pd.DataFrame, cfg: ScenarioConfig,
                       strategy: str, scope: Optional[str] = None) -> Dict[str, object]:
    total_area = float(cells["area_ha"].sum())
    total_prod = float(cells["production_kg"].sum())
    h_area = float(cells["planned_harvest_area_ha"].sum())
    h_kg = float(cells["planned_harvest_kg"].sum())
    days_used = int((daily["harvested_kg"] > 0).sum()) if not daily.empty else 0
    if cfg.dig_capacity_ha_per_day:
        days_full = max(total_prod / cfg.daily_capacity_kg, total_area / cfg.dig_capacity_ha_per_day)
    else:
        days_full = total_prod / cfg.daily_capacity_kg if cfg.daily_capacity_kg else float("nan")
    return {
        "scope": scope or str(cells["field"].iloc[0]), "strategy": strategy,
        "yield_unit_assumption": cfg.yield_unit, "yield_unit_confirmed": cfg.yield_unit_confirmed,
        "cells": int(len(cells)), "field_area_ha": total_area,
        "mean_yield_kg_ha": float(np.average(cells["yield_kg_ha"], weights=cells["area_ha"])),
        "potential_production_kg": total_prod, "workers_available": cfg.workers,
        "productivity_kg_person_day": cfg.productivity_kg_per_person_day,
        "dig_capacity_ha_per_day": cfg.dig_capacity_ha_per_day, "working_days": cfg.working_days,
        "daily_crew_capacity_kg": cfg.daily_capacity_kg, "window_crew_capacity_kg": cfg.total_capacity_kg,
        "harvested_kg_in_planning_window": h_kg, "harvested_area_ha_in_planning_window": h_area,
        "field_area_harvested_pct": 100 * h_area / total_area if total_area else 0.0,
        "potential_production_harvested_pct": 100 * h_kg / total_prod if total_prod else 0.0,
        "mean_yield_of_harvested_portion_kg_ha": h_kg / h_area if h_area else 0.0,
        "worker_days_used": h_kg / cfg.productivity_kg_per_person_day,
        "total_worker_days_available": cfg.workers * cfg.working_days, "days_with_harvest": days_used,
        "estimated_days_to_harvest_entire_field_at_this_crew_capacity": days_full,
        "workers_needed_to_harvest_entire_field_in_planning_window": math.ceil(
            total_prod / (cfg.productivity_kg_per_person_day * cfg.working_days) - EPS),
        "daily_schedule_harvested_kg": float(daily["harvested_kg"].sum()) if not daily.empty else 0.0,
    }


# ============================================================================ runners
@dataclass
class FieldResult:
    field: str
    prepared: pd.DataFrame
    cells: Dict[str, pd.DataFrame]
    daily: Dict[str, pd.DataFrame]
    allocations: Dict[str, pd.DataFrame]
    summary: pd.DataFrame
    subareas: pd.DataFrame
    config: ScenarioConfig

    def daily_all(self) -> pd.DataFrame:
        return pd.concat([d.assign(field=self.field) for d in self.daily.values()], ignore_index=True)


STRATEGY_LABELS = {"yield_first": "Progressive (yield-priority zones)",
                   "conventional_sweep_proxy": "Conventional sweep (proxy)",
                   "shared_crew": "Shared crew"}


def run_field(cells: pd.DataFrame, cfg: ScenarioConfig, cell_size: float = 10.0) -> FieldResult:
    prepared = prepare_field(cells, cfg)
    orders = {"yield_first": yield_first_order(prepared, cfg, cell_size),
              "conventional_sweep_proxy": conventional_order(prepared, cfg, cell_size)}
    res_cells, res_daily, res_alloc, rows = {}, {}, {}, []
    for name, order in orders.items():
        c, d, a = allocate_capacity(prepared, order, cfg, name)
        res_cells[name], res_daily[name], res_alloc[name] = c, d, a
        rows.append(summarize_scenario(c, d, cfg, name))
    return FieldResult(str(cells["field"].iloc[0]), prepared, res_cells, res_daily, res_alloc,
                       pd.DataFrame(rows), summarize_subareas(res_cells["yield_first"], cfg), cfg)


def run_shared_crew(prepared_fields: Sequence[pd.DataFrame], cfg: ScenarioConfig,
                    mode: str = "zones", field_sequence: Optional[Sequence[str]] = None,
                    cell_size: float = 10.0) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """One crew shared by several fields.

    mode="cells_legacy": every cell of every field ranked by absolute yield (original
        method; produces scattered single cells and ignores field moves).
    mode="zones": connected zones of all fields ranked by their absolute mean yield,
        each zone harvested completely before the next (within-zone rule from cfg).
    mode="sequence": fields in the order given; yield-first order inside each field.
    Absolute ranking across fields is only meaningful if all maps share unit & definition.
    """
    combined = pd.concat(prepared_fields, ignore_index=True)
    if mode == "cells_legacy":
        combined = combined.sort_values("yield_kg_ha", ascending=False).reset_index(drop=True)
        order = combined["cell_id"].tolist()
    elif mode == "zones":
        z = combined.groupby("subarea_id").agg(m=("yield_kg_ha", "mean"), p=("production_kg", "sum")) \
            .sort_values(["m", "p"], ascending=False)
        order = []
        for zid in z.index:
            sub = combined[combined["subarea_id"] == zid]
            if cfg.within_zone_order == "rows":
                order.extend(serpentine_order(sub, cfg.effective_row_bearing, cfg.pass_width_m or cell_size,
                                              cfg.start_far_side))
            else:
                order.extend(sub.sort_values(["yield_kg_ha", "cell_id"], ascending=[False, True])["cell_id"])
    elif mode == "sequence":
        seq = list(field_sequence or combined["field"].unique())
        order = []
        for f in seq:
            order.extend(yield_first_order(combined[combined["field"] == f], cfg, cell_size))
    else:
        raise ValueError("mode must be 'cells_legacy', 'zones' or 'sequence'")
    cells, daily, alloc = allocate_capacity(combined, order, cfg, f"shared_crew_{mode}")
    by_field = cells.groupby("field", as_index=False).agg(
        field_area_ha=("area_ha", "sum"), potential_production_kg=("production_kg", "sum"),
        harvested_area_ha_in_planning_window=("planned_harvest_area_ha", "sum"),
        harvested_kg_in_planning_window=("planned_harvest_kg", "sum"))
    by_field["field_area_harvested_pct"] = 100 * by_field["harvested_area_ha_in_planning_window"] / by_field["field_area_ha"]
    by_field["potential_production_harvested_pct"] = 100 * by_field["harvested_kg_in_planning_window"] / by_field["potential_production_kg"]
    if not alloc.empty:
        seq_fields = alloc["field"].to_numpy()
        moves = int((seq_fields[1:] != seq_fields[:-1]).sum())
        per_day = alloc.groupby("day")["field"].nunique()
        daily = daily.merge(per_day.rename("fields_worked").reset_index(), on="day", how="left")
        daily["fields_worked"] = daily["fields_worked"].fillna(0).astype(int)
    else:
        moves = 0
    by_field.attrs["crew_moves_between_fields"] = moves
    return cells, daily, alloc, by_field


def strategy_comparison(fr: FieldResult) -> Dict[str, float]:
    s = fr.summary.set_index("strategy")
    y, c = s.loc["yield_first"], s.loc["conventional_sweep_proxy"]
    ya, ca = y["harvested_area_ha_in_planning_window"], c["harvested_area_ha_in_planning_window"]
    return {"yield_first_area_ha": ya, "conventional_area_ha": ca, "area_difference_ha": ca - ya,
            "area_reduction_pct": 100 * (ca - ya) / ca if ca else float("nan"),
            "yield_first_kg": y["harvested_kg_in_planning_window"], "conventional_kg": c["harvested_kg_in_planning_window"],
            "kg_difference": y["harvested_kg_in_planning_window"] - c["harvested_kg_in_planning_window"],
            "yield_first_mean_kg_ha": y["mean_yield_of_harvested_portion_kg_ha"],
            "conventional_mean_kg_ha": c["mean_yield_of_harvested_portion_kg_ha"]}


def cumulative_curve(cells: pd.DataFrame, order: Sequence[str]) -> pd.DataFrame:
    """Cumulative production vs cumulative area along an order (whole field)."""
    s = cells.set_index("cell_id").loc[list(order)]
    return pd.DataFrame({"cum_area_ha": s["area_ha"].cumsum().to_numpy(),
                         "cum_kg": s["production_kg"].cumsum().to_numpy()})
