"""Yield-based progressive harvest scenario engine for sweet-potato grids.

The module works with polygon grid shapefiles containing one observed/interpolated
yield value per cell. It does NOT predict future crop growth or infer below-ground
root readiness from remote sensing.

Important: the supplied source shapefiles do not declare the yield unit. The demo
runner therefore asks the user to choose a unit. The included example is run with
an explicitly provisional kg/ha assumption; confirm this before operational use.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
import math

import geopandas as gpd
import numpy as np
import pandas as pd


@dataclass(frozen=True)
class ScenarioConfig:
    workers: int = 12
    productivity_kg_per_person_day: float = 400.0
    working_days: int = 5
    yield_unit: str = "kg/ha"  # kg/ha or t/ha; must be checked against source metadata
    nodata_values: Tuple[float, ...] = (-9999.0,)
    quantiles: int = 4
    connectivity: int = 8  # 4 or 8 cell-neighbour connectivity
    row_sweep_direction: str = "east-west"  # conventional proxy: east-west or north-south

    @property
    def daily_capacity_kg(self) -> float:
        return self.workers * self.productivity_kg_per_person_day

    @property
    def total_capacity_kg(self) -> float:
        return self.daily_capacity_kg * self.working_days

    @property
    def unit_scale_to_kg_ha(self) -> float:
        unit = self.yield_unit.strip().lower()
        if unit in {"kg/ha", "kg ha-1", "kg ha^-1", "kg per ha"}:
            return 1.0
        if unit in {"t/ha", "tonne/ha", "tonnes/ha", "t ha-1", "t ha^-1"}:
            return 1000.0
        raise ValueError(f"Unsupported yield unit: {self.yield_unit!r}. Use kg/ha or t/ha.")


def _guess_cell_dimensions(gdf: gpd.GeoDataFrame) -> Tuple[float, float]:
    """Estimate regular grid cell width and height from polygon bounds."""
    widths = (gdf.geometry.bounds.maxx - gdf.geometry.bounds.minx).to_numpy()
    heights = (gdf.geometry.bounds.maxy - gdf.geometry.bounds.miny).to_numpy()
    w = float(np.nanmedian(widths[widths > 0]))
    h = float(np.nanmedian(heights[heights > 0]))
    if not np.isfinite(w) or not np.isfinite(h):
        raise ValueError("Could not determine grid cell dimensions from polygon geometry.")
    return w, h


def load_yield_grid(
    path: str | Path,
    area_name: str,
    yield_field: str,
    config: ScenarioConfig,
) -> gpd.GeoDataFrame:
    """Load valid grid cells, remove nodata records, and calculate area/production.

    Source AREA_1 and AREA_2 kriging shapefiles store two temporal records per
    ObjectId: one valid 2001 record and one -9999 record. The latter is excluded.
    """
    path = Path(path)
    gdf = gpd.read_file(path)
    if yield_field not in gdf.columns:
        raise KeyError(f"Yield field {yield_field!r} not found in {path.name}; columns={list(gdf.columns)}")
    if gdf.crs is None:
        raise ValueError(f"{path} has no CRS. Define its coordinate system before calculating area.")
    if not gdf.crs.is_projected:
        raise ValueError(f"{path} uses a geographic CRS ({gdf.crs}); reproject to a suitable metric CRS first.")

    gdf = gdf.copy()
    gdf["yield_raw"] = pd.to_numeric(gdf[yield_field], errors="coerce")
    valid = np.isfinite(gdf["yield_raw"].to_numpy()) & (gdf["yield_raw"].to_numpy() > 0)
    for nd in config.nodata_values:
        valid &= ~np.isclose(gdf["yield_raw"].to_numpy(), nd)
    gdf = gdf.loc[valid].copy()

    if gdf.empty:
        raise ValueError(f"No valid yield rows found in {path}.")

    # The input contains repeated geometries because the second time record is NoData.
    # After filtering, retain one valid yield record per source object/geometry.
    if "ObjectId" in gdf.columns:
        gdf = gdf.sort_values("yield_raw", ascending=False).drop_duplicates("ObjectId", keep="first")
    else:
        gdf = gdf.loc[~gdf.geometry.duplicated(keep="first")].copy()

    gdf = gdf.reset_index(drop=True)
    gdf["cell_id"] = [f"{area_name}_C{i+1:04d}" for i in range(len(gdf))]
    gdf["area_name"] = area_name
    gdf["area_m2"] = gdf.geometry.area.astype(float)
    gdf["area_ha"] = gdf["area_m2"] / 10000.0
    gdf["yield_kg_ha"] = gdf["yield_raw"] * config.unit_scale_to_kg_ha
    gdf["estimated_production_kg"] = gdf["yield_kg_ha"] * gdf["area_ha"]

    if (gdf["area_m2"] <= 0).any():
        raise ValueError(f"{area_name} contains zero/negative grid-cell area.")
    if gdf.geometry.is_empty.any() or (~gdf.geometry.is_valid).any():
        raise ValueError(f"{area_name} contains empty or invalid grid geometries; repair them before simulation.")

    return gdf


def classify_yield_quartiles(gdf: gpd.GeoDataFrame, q: int = 4) -> gpd.GeoDataFrame:
    """Classify cells into equal-count yield classes (Q1 lowest ... Q4 highest)."""
    out = gdf.copy()
    # Rank first avoids qcut failures from repeated values at class boundaries.
    rank = out["yield_kg_ha"].rank(method="first")
    class_num = pd.qcut(rank, q=q, labels=False, duplicates="drop").astype(int) + 1
    out["yield_class_num"] = class_num
    out["yield_class"] = "Q" + out["yield_class_num"].astype(str)
    label_map = {1: "Lowest", 2: "Medium-low", 3: "Medium-high", 4: "Highest"}
    out["yield_class_label"] = out["yield_class_num"].map(label_map).fillna(out["yield_class"])
    return out


def assign_contiguous_subareas(
    gdf: gpd.GeoDataFrame,
    connectivity: int = 8,
) -> gpd.GeoDataFrame:
    """Label connected components within each yield class on a regular polygon grid.

    Four-neighbour connectivity shares an edge. Eight-neighbour connectivity also
    joins diagonal cells. The default is 8 to avoid fragmenting diagonal patches.
    """
    if connectivity not in (4, 8):
        raise ValueError("connectivity must be 4 or 8")
    out = gdf.copy().reset_index(drop=True)
    cell_w, cell_h = _guess_cell_dimensions(out)
    cents = out.geometry.centroid
    min_x = float(cents.x.min())
    min_y = float(cents.y.min())
    ix = np.rint((cents.x.to_numpy() - min_x) / cell_w).astype(int)
    iy = np.rint((cents.y.to_numpy() - min_y) / cell_h).astype(int)
    coord_to_idx = {(int(ix[i]), int(iy[i])): i for i in range(len(out))}

    neighbours = [(-1, 0), (1, 0), (0, -1), (0, 1)]
    if connectivity == 8:
        neighbours += [(-1, -1), (-1, 1), (1, -1), (1, 1)]

    subarea = np.full(len(out), "", dtype=object)
    component_counter: Dict[int, int] = {}
    visited = np.zeros(len(out), dtype=bool)
    class_values = out["yield_class_num"].to_numpy()

    for seed in range(len(out)):
        if visited[seed]:
            continue
        class_num = int(class_values[seed])
        component_counter[class_num] = component_counter.get(class_num, 0) + 1
        component_id = f"Q{class_num}_{component_counter[class_num]:03d}"
        stack = [seed]
        visited[seed] = True
        while stack:
            current = stack.pop()
            subarea[current] = component_id
            cx, cy = int(ix[current]), int(iy[current])
            for dx, dy in neighbours:
                nxt = coord_to_idx.get((cx + dx, cy + dy))
                if nxt is not None and not visited[nxt] and int(class_values[nxt]) == class_num:
                    visited[nxt] = True
                    stack.append(nxt)

    out["subarea_id"] = out["area_name"].astype(str) + "_" + subarea.astype(str)

    # Rank contiguous units by yield class first, then mean yield within the zone.
    zone = out.groupby("subarea_id", as_index=False).agg(
        yield_class_num=("yield_class_num", "first"),
        mean_yield_kg_ha=("yield_kg_ha", "mean"),
        area_ha=("area_ha", "sum"),
        production_kg=("estimated_production_kg", "sum"),
        cell_count=("cell_id", "count"),
    )
    zone = zone.sort_values(
        ["yield_class_num", "mean_yield_kg_ha", "production_kg"],
        ascending=[False, False, False],
    ).reset_index(drop=True)
    zone["subarea_priority"] = np.arange(1, len(zone) + 1)
    out = out.merge(zone[["subarea_id", "subarea_priority"]], on="subarea_id", how="left")
    return out


def make_yield_first_order(gdf: gpd.GeoDataFrame) -> List[str]:
    """Order contiguous subareas from highest to lowest yield, then cells within zone.

    This creates a spatially practical variant of yield-first harvesting: process
    the highest-yield class first, prioritize the strongest connected zones within
    that class, and harvest higher-yield cells first within each zone.
    """
    ordered = gdf.sort_values(
        ["yield_class_num", "subarea_priority", "yield_kg_ha", "cell_id"],
        ascending=[False, True, False, True],
    )
    return ordered["cell_id"].tolist()


def make_conventional_sweep_order(
    gdf: gpd.GeoDataFrame,
    direction: str = "east-west",
) -> List[str]:
    """Create an illustrative serpentine row-by-row baseline.

    Because row bearings were not supplied with the shapefiles, this is a spatial
    sweep proxy, not a claim about the growers' actual conventional practice.
    For east-west rows, strips proceed north-to-south, alternating travel direction.
    """
    out = gdf.copy()
    cent = out.geometry.centroid
    out["_cx"] = cent.x
    out["_cy"] = cent.y
    _, cell_h = _guess_cell_dimensions(out)
    if direction == "east-west":
        out["_row"] = np.rint((out["_cy"] - out["_cy"].min()) / cell_h).astype(int)
        row_ids = sorted(out["_row"].unique(), reverse=True)
        order = []
        for n, rid in enumerate(row_ids):
            row = out[out["_row"] == rid].sort_values("_cx", ascending=(n % 2 == 0))
            order.extend(row["cell_id"].tolist())
        return order
    if direction == "north-south":
        cell_w, _ = _guess_cell_dimensions(out)
        out["_col"] = np.rint((out["_cx"] - out["_cx"].min()) / cell_w).astype(int)
        col_ids = sorted(out["_col"].unique())
        order = []
        for n, cid in enumerate(col_ids):
            col = out[out["_col"] == cid].sort_values("_cy", ascending=(n % 2 == 0))
            order.extend(col["cell_id"].tolist())
        return order
    raise ValueError("direction must be 'east-west' or 'north-south'")


def allocate_harvest_capacity(
    gdf: gpd.GeoDataFrame,
    ordered_cell_ids: Sequence[str],
    config: ScenarioConfig,
    strategy_name: str,
) -> Tuple[gpd.GeoDataFrame, pd.DataFrame, pd.DataFrame]:
    """Allocate daily kg capacity to ordered cells, allowing partial-cell harvest.

    If capacity ends part-way through a grid cell, the corresponding fraction of
    that cell's area is treated as harvested. This assumes yield is uniform within
    each grid cell. The assumption is explicit and can be refined with finer grids.
    """
    out = gdf.copy().set_index("cell_id", drop=False)
    out["strategy"] = strategy_name
    out["priority_rank"] = np.nan
    out["planned_harvest_kg"] = 0.0
    out["planned_harvest_area_ha"] = 0.0
    out["planned_harvest_fraction"] = 0.0
    out["first_harvest_day"] = pd.Series([pd.NA] * len(out), index=out.index, dtype="Int64")
    out["last_harvest_day"] = pd.Series([pd.NA] * len(out), index=out.index, dtype="Int64")

    daily_rows = []
    allocation_rows = []
    day = 1
    remaining_daily_capacity = config.daily_capacity_kg
    daily_harvested = 0.0
    daily_area = 0.0
    daily_cells = set()
    cumulative_kg = 0.0
    cumulative_area = 0.0

    for rank, cell_id in enumerate(ordered_cell_ids, start=1):
        row = out.loc[cell_id]
        full_kg = float(row["estimated_production_kg"])
        full_area = float(row["area_ha"])
        remaining_cell_kg = full_kg
        out.at[cell_id, "priority_rank"] = rank

        while remaining_cell_kg > 1e-9 and day <= config.working_days:
            if remaining_daily_capacity <= 1e-9:
                cumulative_kg += daily_harvested
                cumulative_area += daily_area
                daily_rows.append({
                    "strategy": strategy_name,
                    "day": day,
                    "workers_available": config.workers,
                    "daily_capacity_kg": config.daily_capacity_kg,
                    "harvested_kg": daily_harvested,
                    "harvested_area_ha": daily_area,
                    "equivalent_workers_used": daily_harvested / config.productivity_kg_per_person_day,
                    "whole_workers_at_productivity": int(math.ceil(daily_harvested / config.productivity_kg_per_person_day - 1e-9)) if daily_harvested > 0 else 0,
                    "cells_touched": len(daily_cells),
                    "cumulative_harvested_kg": cumulative_kg,
                    "cumulative_harvested_area_ha": cumulative_area,
                    "capacity_utilization": daily_harvested / config.daily_capacity_kg,
                })
                day += 1
                remaining_daily_capacity = config.daily_capacity_kg
                daily_harvested = 0.0
                daily_area = 0.0
                daily_cells = set()
                if day > config.working_days:
                    break

            take_kg = min(remaining_cell_kg, remaining_daily_capacity)
            take_area = full_area * (take_kg / full_kg) if full_kg > 0 else 0.0
            if pd.isna(out.at[cell_id, "first_harvest_day"]):
                out.at[cell_id, "first_harvest_day"] = day
            out.at[cell_id, "last_harvest_day"] = day
            out.at[cell_id, "planned_harvest_kg"] += take_kg
            out.at[cell_id, "planned_harvest_area_ha"] += take_area
            out.at[cell_id, "planned_harvest_fraction"] += take_kg / full_kg if full_kg > 0 else 0.0

            allocation_rows.append({
                "strategy": strategy_name,
                "day": day,
                "cell_id": cell_id,
                "area_name": row["area_name"],
                "subarea_id": row.get("subarea_id", None),
                "priority_rank": rank,
                "allocated_kg": take_kg,
                "allocated_area_ha": take_area,
            })
            daily_harvested += take_kg
            daily_area += take_area
            daily_cells.add(cell_id)
            remaining_daily_capacity -= take_kg
            remaining_cell_kg -= take_kg

        if day > config.working_days:
            break

    # Flush the partially/fully used final day.
    if day <= config.working_days and (daily_harvested > 0 or not daily_rows):
        cumulative_kg += daily_harvested
        cumulative_area += daily_area
        daily_rows.append({
            "strategy": strategy_name,
            "day": day,
            "workers_available": config.workers,
            "daily_capacity_kg": config.daily_capacity_kg,
            "harvested_kg": daily_harvested,
            "harvested_area_ha": daily_area,
            "equivalent_workers_used": daily_harvested / config.productivity_kg_per_person_day,
            "whole_workers_at_productivity": int(math.ceil(daily_harvested / config.productivity_kg_per_person_day - 1e-9)) if daily_harvested > 0 else 0,
            "cells_touched": len(daily_cells),
            "cumulative_harvested_kg": cumulative_kg,
            "cumulative_harvested_area_ha": cumulative_area,
            "capacity_utilization": daily_harvested / config.daily_capacity_kg,
        })

    # Always return one row per planning day, including a zero-harvest day if capacity was exhausted.
    daily_df = pd.DataFrame(daily_rows)
    if not daily_df.empty:
        for d in range(1, config.working_days + 1):
            if d not in set(daily_df["day"]):
                last_kg = float(daily_df["cumulative_harvested_kg"].iloc[-1])
                last_area = float(daily_df["cumulative_harvested_area_ha"].iloc[-1])
                daily_df = pd.concat([daily_df, pd.DataFrame([{
                    "strategy": strategy_name, "day": d, "workers_available": config.workers,
                    "daily_capacity_kg": config.daily_capacity_kg, "harvested_kg": 0.0,
                    "harvested_area_ha": 0.0, "equivalent_workers_used": 0.0,
                    "whole_workers_at_productivity": 0, "cells_touched": 0,
                    "cumulative_harvested_kg": last_kg, "cumulative_harvested_area_ha": last_area,
                    "capacity_utilization": 0.0,
                }])], ignore_index=True)
        daily_df = daily_df.sort_values("day").reset_index(drop=True)

    out = out.reset_index(drop=True)
    allocations = pd.DataFrame(allocation_rows)
    return out, daily_df, allocations


def summarize_subareas(gdf: gpd.GeoDataFrame, config: ScenarioConfig) -> pd.DataFrame:
    """Summarize connected yield-class subareas and their planned harvest amount."""
    out = gdf.groupby(
        ["area_name", "subarea_id", "yield_class", "yield_class_label", "subarea_priority"],
        as_index=False,
    ).agg(
        cells=("cell_id", "count"),
        area_ha=("area_ha", "sum"),
        mean_yield_kg_ha=("yield_kg_ha", "mean"),
        min_yield_kg_ha=("yield_kg_ha", "min"),
        max_yield_kg_ha=("yield_kg_ha", "max"),
        potential_production_kg=("estimated_production_kg", "sum"),
        planned_harvest_area_ha=("planned_harvest_area_ha", "sum"),
        planned_harvest_kg=("planned_harvest_kg", "sum"),
    ).sort_values(["area_name", "subarea_priority"])
    out["worker_days_to_harvest_full_subarea"] = out["potential_production_kg"] / config.productivity_kg_per_person_day
    out["workers_needed_if_subarea_harvested_in_one_day"] = np.ceil(
        out["potential_production_kg"] / config.productivity_kg_per_person_day - 1e-9
    ).astype(int)
    out["workers_needed_if_subarea_harvested_in_planning_window"] = np.ceil(
        out["potential_production_kg"] /
        (config.productivity_kg_per_person_day * config.working_days) - 1e-9
    ).astype(int)
    out["days_for_current_crew_to_harvest_full_subarea"] = (
        out["potential_production_kg"] / config.daily_capacity_kg
    )
    return out


def summarize_scenario(
    gdf: gpd.GeoDataFrame,
    daily_df: pd.DataFrame,
    config: ScenarioConfig,
    strategy_name: str,
    scope_name: Optional[str] = None,
) -> Dict[str, object]:
    """Create a compact scenario-level performance summary."""
    total_area = float(gdf["area_ha"].sum())
    total_prod = float(gdf["estimated_production_kg"].sum())
    harvested_area = float(gdf["planned_harvest_area_ha"].sum())
    harvested_kg = float(gdf["planned_harvest_kg"].sum())
    return {
        "scope": scope_name or str(gdf["area_name"].iloc[0]),
        "strategy": strategy_name,
        "yield_unit_assumption": config.yield_unit,
        "cells": int(len(gdf)),
        "field_area_ha": total_area,
        "mean_yield_kg_ha": float(np.average(gdf["yield_kg_ha"], weights=gdf["area_ha"])),
        "potential_production_kg": total_prod,
        "workers_available": config.workers,
        "productivity_kg_person_day": config.productivity_kg_per_person_day,
        "working_days": config.working_days,
        "daily_crew_capacity_kg": config.daily_capacity_kg,
        "five_day_crew_capacity_kg": config.total_capacity_kg,
        "harvested_kg_in_planning_window": harvested_kg,
        "harvested_area_ha_in_planning_window": harvested_area,
        "field_area_harvested_pct": 100 * harvested_area / total_area if total_area else 0.0,
        "potential_production_harvested_pct": 100 * harvested_kg / total_prod if total_prod else 0.0,
        "mean_yield_of_harvested_portion_kg_ha": harvested_kg / harvested_area if harvested_area else 0.0,
        "worker_days_used": harvested_kg / config.productivity_kg_per_person_day,
        "total_worker_days_available": config.workers * config.working_days,
        "estimated_days_to_harvest_entire_field_at_this_crew_capacity": total_prod / config.daily_capacity_kg if config.daily_capacity_kg else np.nan,
        "workers_needed_to_harvest_entire_field_in_planning_window": math.ceil(total_prod / (config.productivity_kg_per_person_day * config.working_days)),
        "daily_schedule_harvested_kg": float(daily_df["harvested_kg"].sum()) if not daily_df.empty else 0.0,
    }


def run_field_scenarios(
    gdf: gpd.GeoDataFrame,
    config: ScenarioConfig,
) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run yield-first and conventional-sweep scenarios for one field."""
    classified = classify_yield_quartiles(gdf, q=config.quantiles)
    classified = assign_contiguous_subareas(classified, connectivity=config.connectivity)

    yield_order = make_yield_first_order(classified)
    yield_cells, yield_daily, yield_alloc = allocate_harvest_capacity(
        classified, yield_order, config, "yield_first"
    )
    conventional_order = make_conventional_sweep_order(classified, direction=config.row_sweep_direction)
    conventional_cells, conventional_daily, conventional_alloc = allocate_harvest_capacity(
        classified, conventional_order, config, "conventional_sweep_proxy"
    )

    yield_summary = summarize_scenario(yield_cells, yield_daily, config, "yield_first")
    conventional_summary = summarize_scenario(conventional_cells, conventional_daily, config, "conventional_sweep_proxy")
    summary = pd.DataFrame([yield_summary, conventional_summary])
    daily = pd.concat([yield_daily, conventional_daily], ignore_index=True)
    allocations = pd.concat([yield_alloc, conventional_alloc], ignore_index=True)
    cells = pd.concat([yield_cells, conventional_cells], ignore_index=True)
    subareas = summarize_subareas(yield_cells, config)
    return cells, daily, allocations, summary, subareas


def run_shared_crew_yield_scenario(
    field_grids: Sequence[gpd.GeoDataFrame],
    config: ScenarioConfig,
) -> Tuple[gpd.GeoDataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run one yield-first schedule where the same crew is shared across all fields.

    The pooled order is based on a common raw yield scale; therefore the output is
    only comparable when both fields' yield data use the same unit and definition.
    """
    combined = gpd.GeoDataFrame(pd.concat(field_grids, ignore_index=True), crs=field_grids[0].crs)
    combined = combined.sort_values("yield_kg_ha", ascending=False).reset_index(drop=True)
    combined["pool_priority_rank"] = np.arange(1, len(combined) + 1)
    combined["strategy"] = "shared_crew_global_yield_first"
    ordered = combined["cell_id"].tolist()
    pooled_cells, daily, allocations = allocate_harvest_capacity(
        combined, ordered, config, "shared_crew_global_yield_first"
    )
    # Add a per-field view of where the shared workforce was allocated.
    field_summary = pooled_cells.groupby("area_name", as_index=False).agg(
        field_area_ha=("area_ha", "sum"),
        potential_production_kg=("estimated_production_kg", "sum"),
        harvested_area_ha_in_planning_window=("planned_harvest_area_ha", "sum"),
        harvested_kg_in_planning_window=("planned_harvest_kg", "sum"),
    )
    field_summary["field_area_harvested_pct"] = (
        100 * field_summary["harvested_area_ha_in_planning_window"] / field_summary["field_area_ha"]
    )
    field_summary["potential_production_harvested_pct"] = (
        100 * field_summary["harvested_kg_in_planning_window"] / field_summary["potential_production_kg"]
    )
    return pooled_cells, daily, allocations, field_summary
