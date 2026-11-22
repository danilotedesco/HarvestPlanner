"""Run the sweet-potato harvest engine on the supplied AREA_1 and AREA_2 grids."""
from pathlib import Path
import json
import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
import pandas as pd

from harvest_engine import (
    ScenarioConfig,
    load_yield_grid,
    run_field_scenarios,
    run_shared_crew_yield_scenario,
)

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "outputs"
OUT.mkdir(exist_ok=True)

# The supplied files do not document their yield units. This run uses kg/ha only
# as a provisional interpretation so that the user can inspect a worked example.
# Change this to "t/ha" if the source values are tonnes per hectare.
CONFIG = ScenarioConfig(
    workers=12,
    productivity_kg_per_person_day=400,
    working_days=5,
    yield_unit="kg/ha",  # PROVISIONAL: confirm the source yield unit before field use.
    quantiles=4,
    connectivity=8,
    row_sweep_direction="east-west",  # illustrative row-by-row proxy; verify row direction.
)

SOURCES = {
    "AREA_1": (DATA / "AREA_1" / "yieldkrig_a1.shp", "yield"),
    "AREA_2": (DATA / "AREA_2" / "krig2_A2.shp", "krig_YA2"),
}

field_grids = []
all_cells = []
all_daily = []
all_allocations = []
all_summaries = []
all_subareas = []

for area_name, (path, yield_field) in SOURCES.items():
    grid = load_yield_grid(path, area_name, yield_field, CONFIG)
    field_grids.append(grid)
    cells, daily, allocations, summary, subareas = run_field_scenarios(grid, CONFIG)
    all_cells.append(cells)
    all_daily.append(daily.assign(area_name=area_name))
    all_allocations.append(allocations)
    all_summaries.append(summary)
    all_subareas.append(subareas)

cells_all = gpd.GeoDataFrame(pd.concat(all_cells, ignore_index=True), crs=field_grids[0].crs)
daily_all = pd.concat(all_daily, ignore_index=True)
alloc_all = pd.concat(all_allocations, ignore_index=True)
summary_all = pd.concat(all_summaries, ignore_index=True)
subareas_all = pd.concat(all_subareas, ignore_index=True)

# Additional interpretation: one 12-person crew shared across both fields.
pooled_cells, pooled_daily, pooled_alloc, pooled_field_summary = run_shared_crew_yield_scenario(field_grids, CONFIG)

# Export tables.
summary_all.to_csv(OUT / "field_strategy_comparison.csv", index=False)
daily_all.to_csv(OUT / "daily_schedule_by_field.csv", index=False)
alloc_all.to_csv(OUT / "cell_day_allocations_by_field.csv", index=False)
subareas_all.to_csv(OUT / "yield_subarea_summary.csv", index=False)

# Yield-class summaries (four classes per field) with the selected harvest footprint.
class_summary = cells_all[cells_all["strategy"] == "yield_first"].groupby(
    ["area_name", "yield_class", "yield_class_label", "yield_class_num"], as_index=False
).agg(
    cells=("cell_id", "count"),
    area_ha=("area_ha", "sum"),
    min_yield_kg_ha=("yield_kg_ha", "min"),
    max_yield_kg_ha=("yield_kg_ha", "max"),
    mean_yield_kg_ha=("yield_kg_ha", "mean"),
    potential_production_kg=("estimated_production_kg", "sum"),
    planned_harvest_area_ha=("planned_harvest_area_ha", "sum"),
    planned_harvest_kg=("planned_harvest_kg", "sum"),
).sort_values(["area_name", "yield_class_num"], ascending=[True, False])
class_summary.to_csv(OUT / "yield_class_summary.csv", index=False)

# Which contiguous subareas are reached on each day under the yield-first plan.
yield_allocations = alloc_all[alloc_all["strategy"] == "yield_first"].copy()
daily_subarea = yield_allocations.groupby(["area_name", "day", "subarea_id"], as_index=False).agg(
    allocated_kg=("allocated_kg", "sum"),
    allocated_area_ha=("allocated_area_ha", "sum"),
    cells_touched=("cell_id", "nunique"),
    first_priority_rank=("priority_rank", "min"),
).sort_values(["area_name", "day", "first_priority_rank"])
daily_subarea.to_csv(OUT / "daily_subarea_schedule.csv", index=False)
pooled_daily.to_csv(OUT / "shared_crew_daily_schedule.csv", index=False)
pooled_alloc.to_csv(OUT / "shared_crew_cell_allocations.csv", index=False)
pooled_field_summary.to_csv(OUT / "shared_crew_allocation_by_field.csv", index=False)

# A compact, non-spatial cell table is useful for audit and downstream analysis.
cell_table = cells_all.drop(columns="geometry")
cell_table.to_csv(OUT / "cell_results_both_strategies.csv", index=False)

# GeoPackage: four layers for map inspection (one layer per area and strategy).
gpkg = OUT / "harvest_scenario_results.gpkg"
if gpkg.exists():
    gpkg.unlink()
for (area, strategy), sub in cells_all.groupby(["area_name", "strategy"]):
    layer = f"{area}_{'yield' if strategy == 'yield_first' else 'conventional'}"
    sub.to_file(gpkg, layer=layer, driver="GPKG")
pooled_cells.to_file(gpkg, layer="shared_crew_yield", driver="GPKG")

# Maps: yield-first footprint by field plus direct side-by-side comparison.
for area in ["AREA_1", "AREA_2"]:
    area_cells = cells_all[cells_all["area_name"] == area]
    fig, axes = plt.subplots(1, 2, figsize=(13, 6))
    for ax, strategy, label in [
        (axes[0], "yield_first", "Yield-first (Q4 to Q1)"),
        (axes[1], "conventional_sweep_proxy", "Conventional sweep proxy"),
    ]:
        sub = area_cells[area_cells["strategy"] == strategy].copy()
        sub.plot(column="yield_class_num", cmap="YlGn", linewidth=0, legend=(ax is axes[1]), ax=ax,
                 legend_kwds={"label": "Yield class (1 = lowest, 4 = highest)", "shrink": 0.7} if ax is axes[1] else None)
        harvested = sub[sub["planned_harvest_fraction"] > 0]
        if not harvested.empty:
            harvested.plot(ax=ax, color="#14213d", alpha=0.82, linewidth=0)
            harvested.boundary.plot(ax=ax, color="#14213d", linewidth=0.35)
        ax.set_title(label)
        ax.set_axis_off()
    fig.suptitle(f"{area}: areas harvested within {CONFIG.working_days} days\n"
                 f"{CONFIG.workers} workers × {CONFIG.productivity_kg_per_person_day:g} kg/person/day; yield assumed kg/ha",
                 fontsize=14)
    fig.legend(handles=[Patch(facecolor="#14213d", label="Area harvested within planning window")],
               loc="lower center", bbox_to_anchor=(0.5, 0.01), frameon=True, fontsize=9)
    fig.tight_layout(rect=[0, 0.05, 1, 0.93])
    fig.savefig(OUT / f"{area.lower()}_strategy_footprint_comparison.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Keep a single yield-first map as a farmer-facing quick view.
    sub = area_cells[area_cells["strategy"] == "yield_first"].copy()
    fig, ax = plt.subplots(figsize=(10, 7))
    sub.plot(column="yield_class_num", cmap="YlGn", linewidth=0, legend=True, ax=ax,
             legend_kwds={"label": "Yield class (1 = lowest, 4 = highest)", "shrink": 0.72})
    harvested = sub[sub["planned_harvest_fraction"] > 0]
    if not harvested.empty:
        harvested.plot(ax=ax, color="#14213d", alpha=0.82, linewidth=0)
        harvested.boundary.plot(ax=ax, color="#14213d", linewidth=0.4)
    ax.set_title(f"{area}: yield-first priority and {CONFIG.working_days}-day harvest footprint")
    ax.legend(handles=[Patch(facecolor="#14213d", label="Area harvested within planning window")],
              loc="lower right", frameon=True, fontsize=9)
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(OUT / f"{area.lower()}_yield_first_5day_map.png", dpi=220, bbox_inches="tight")
    plt.close(fig)

# Compare cumulative harvested area (the value that changes when yield is used to rank cells).
fig, axes = plt.subplots(1, 2, figsize=(12, 5))
for ax, area in zip(axes, ["AREA_1", "AREA_2"]):
    for strategy, style, color, label in [
        ("yield_first", "-", "#287271", "Yield-first"),
        ("conventional_sweep_proxy", "--", "#D1495B", "Conventional sweep proxy"),
    ]:
        d = daily_all[(daily_all["area_name"] == area) & (daily_all["strategy"] == strategy)].sort_values("day")
        ax.plot(d["day"], d["cumulative_harvested_area_ha"], marker="o", linestyle=style,
                color=color, label=label)
    ax.set_title(area)
    ax.set_xlabel("Working day")
    ax.set_ylabel("Cumulative area harvested (ha)")
    ax.set_xticks(range(1, CONFIG.working_days + 1))
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8)
fig.suptitle("Five-day scenario: cumulative area harvested")
fig.tight_layout()
fig.savefig(OUT / "five_day_area_strategy_comparison.png", dpi=220, bbox_inches="tight")
plt.close(fig)

# For the specified kg/person/day productivity, both strategies use the same mass capacity.
fig, ax = plt.subplots(figsize=(9, 5))
for area, color in [("AREA_1", "#287271"), ("AREA_2", "#D1495B")]:
    d = daily_all[(daily_all["area_name"] == area) & (daily_all["strategy"] == "yield_first")].sort_values("day")
    ax.plot(d["day"], d["cumulative_harvested_kg"], marker="o", color=color, label=area)
ax.set_xlabel("Working day")
ax.set_ylabel("Cumulative harvested production (kg)")
ax.set_title("Crew-limited production capacity (both strategies reach the same kg target)")
ax.set_xticks(range(1, CONFIG.working_days + 1))
ax.grid(alpha=0.25)
ax.legend()
fig.tight_layout()
fig.savefig(OUT / "five_day_production_capacity.png", dpi=220, bbox_inches="tight")
plt.close(fig)

# Direct strategy deltas: how much area is needed to harvest the same crew-limited mass.
delta_rows = []
for area in ["AREA_1", "AREA_2"]:
    f = summary_all[summary_all["scope"] == area].set_index("strategy")
    y = f.loc["yield_first"]
    c = f.loc["conventional_sweep_proxy"]
    area_diff = float(c["harvested_area_ha_in_planning_window"] - y["harvested_area_ha_in_planning_window"])
    delta_rows.append({
        "area_name": area,
        "yield_first_harvested_ha": y["harvested_area_ha_in_planning_window"],
        "conventional_proxy_harvested_ha": c["harvested_area_ha_in_planning_window"],
        "hectares_less_under_yield_first": area_diff,
        "area_reduction_pct_vs_conventional": 100 * area_diff / c["harvested_area_ha_in_planning_window"] if c["harvested_area_ha_in_planning_window"] else 0,
        "yield_first_selected_mean_kg_ha": y["mean_yield_of_harvested_portion_kg_ha"],
        "conventional_selected_mean_kg_ha": c["mean_yield_of_harvested_portion_kg_ha"],
        "yield_first_kg_harvested": y["harvested_kg_in_planning_window"],
        "conventional_kg_harvested": c["harvested_kg_in_planning_window"],
        "interpretation": "Same five-day mass capacity; yield-first changes hectares/locations selected, not kg capacity under fixed kg/person/day productivity."
    })
pd.DataFrame(delta_rows).to_csv(OUT / "strategy_area_comparison.csv", index=False)

# Write configuration and a reproducibility summary.
with open(OUT / "scenario_config.json", "w", encoding="utf-8") as f:
    json.dump({
        "workers": CONFIG.workers,
        "productivity_kg_per_person_day": CONFIG.productivity_kg_per_person_day,
        "working_days": CONFIG.working_days,
        "yield_unit_assumption": CONFIG.yield_unit,
        "yield_unit_confirmed": False,
        "daily_capacity_kg": CONFIG.daily_capacity_kg,
        "five_day_capacity_kg_per_crew": CONFIG.total_capacity_kg,
        "quantiles": CONFIG.quantiles,
        "connectivity": CONFIG.connectivity,
        "conventional_baseline": "illustrative serpentine sweep, east-west strips, north-to-south progression; confirm actual row direction",
        "partial_cell_assumption": "Harvest fraction within a grid cell is proportional to kg allocated; yield assumed uniform within cell.",
    }, f, indent=2)

# Print concise console report.
print("\nFIELD SCENARIO COMPARISON (provisional yield unit = kg/ha)\n")
cols = ["scope", "strategy", "field_area_ha", "mean_yield_kg_ha", "potential_production_kg",
        "five_day_crew_capacity_kg", "harvested_kg_in_planning_window",
        "harvested_area_ha_in_planning_window", "potential_production_harvested_pct"]
print(summary_all[cols].to_string(index=False, formatters={
    "field_area_ha": "{:,.2f}".format,
    "mean_yield_kg_ha": "{:,.0f}".format,
    "potential_production_kg": "{:,.0f}".format,
    "five_day_crew_capacity_kg": "{:,.0f}".format,
    "harvested_kg_in_planning_window": "{:,.0f}".format,
    "harvested_area_ha_in_planning_window": "{:.3f}".format,
    "potential_production_harvested_pct": "{:.2f}%".format,
}))
print("\nSHARED CREW (12 workers total across both fields)\n")
print("Five-day crew capacity:", f"{CONFIG.total_capacity_kg:,.0f} kg")
print("Total harvested:", f"{pooled_cells['planned_harvest_kg'].sum():,.0f} kg")
print("Total harvested area:", f"{pooled_cells['planned_harvest_area_ha'].sum():.3f} ha")
print(pooled_field_summary.to_string(index=False, formatters={
    "field_area_ha": "{:,.2f}".format,
    "potential_production_kg": "{:,.0f}".format,
    "harvested_area_ha_in_planning_window": "{:.3f}".format,
    "harvested_kg_in_planning_window": "{:,.0f}".format,
    "field_area_harvested_pct": "{:.2f}%".format,
    "potential_production_harvested_pct": "{:.2f}%".format,
}))
print("\nOutput folder:", OUT)
