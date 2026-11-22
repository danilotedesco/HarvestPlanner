"""Interactive Streamlit prototype for the sweet-potato progressive-harvest engine.

Run from this folder with: streamlit run app.py
"""
from pathlib import Path
import matplotlib.pyplot as plt
import streamlit as st
import geopandas as gpd
import pandas as pd

from harvest_engine import ScenarioConfig, load_yield_grid, run_field_scenarios, run_shared_crew_yield_scenario

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

st.set_page_config(page_title="Sweet Potato Harvest Planner", page_icon="🍠", layout="wide")
st.title("Sweet Potato Progressive Harvest Planner")
st.caption("Yield-based scenario demonstrator using AREA_1 and AREA_2 grid data")

st.warning(
    "The source shapefiles do not document the yield unit. Select the correct unit below. "
    "The current example values appear compatible with kg/ha, but this must be verified "
    "against the original field-data records before operational use."
)

with st.sidebar:
    st.header("Harvest assumptions")
    workers = st.number_input("Workers available", min_value=1, max_value=500, value=12, step=1)
    productivity = st.number_input("Productivity (kg/person/day)", min_value=1.0, max_value=10000.0, value=400.0, step=25.0)
    days = st.number_input("Working days", min_value=1, max_value=90, value=5, step=1)
    yield_unit = st.selectbox("Yield unit in source data", ["kg/ha", "t/ha"], index=0)
    connectivity = st.selectbox("Contiguous zone connectivity", [8, 4], index=0,
                                format_func=lambda x: "8-neighbour (diagonal cells connected)" if x == 8 else "4-neighbour (edge-sharing only)")
    row_direction = st.selectbox("Conventional sweep direction (proxy)", ["east-west", "north-south"], index=0)
    run = st.button("Run harvesting scenarios", type="primary", use_container_width=True)

if "results" not in st.session_state:
    st.session_state.results = None

if run or st.session_state.results is None:
    cfg = ScenarioConfig(
        workers=int(workers),
        productivity_kg_per_person_day=float(productivity),
        working_days=int(days),
        yield_unit=yield_unit,
        connectivity=int(connectivity),
        row_sweep_direction=row_direction,
    )
    sources = {
        "AREA_1": (DATA / "AREA_1" / "yieldkrig_a1.shp", "yield"),
        "AREA_2": (DATA / "AREA_2" / "krig2_A2.shp", "krig_YA2"),
    }
    results = {"config": cfg, "fields": {}}
    try:
        field_grids = []
        summaries = []
        for area, (path, field) in sources.items():
            grid = load_yield_grid(path, area, field, cfg)
            field_grids.append(grid)
            cells, daily, allocations, summary, subareas = run_field_scenarios(grid, cfg)
            results["fields"][area] = {
                "grid": grid, "cells": cells, "daily": daily,
                "allocations": allocations, "summary": summary, "subareas": subareas,
            }
            summaries.append(summary)
        results["summary"] = pd.concat(summaries, ignore_index=True)
        results["pooled"] = run_shared_crew_yield_scenario(field_grids, cfg)
        st.session_state.results = results
    except Exception as exc:
        st.error(f"The simulation could not be completed: {exc}")
        st.stop()

res = st.session_state.results
cfg = res["config"]

m1, m2, m3, m4 = st.columns(4)
m1.metric("Crew size", f"{cfg.workers} people")
m2.metric("Daily capacity", f"{cfg.daily_capacity_kg:,.0f} kg")
m3.metric("Planning window", f"{cfg.working_days} days")
m4.metric("Total crew capacity", f"{cfg.total_capacity_kg:,.0f} kg")

st.subheader("Field comparison")
summary = res["summary"].copy()
show_cols = ["scope", "strategy", "field_area_ha", "mean_yield_kg_ha", "potential_production_kg",
             "harvested_kg_in_planning_window", "harvested_area_ha_in_planning_window",
             "mean_yield_of_harvested_portion_kg_ha", "potential_production_harvested_pct"]
st.dataframe(summary[show_cols].round(3), use_container_width=True, hide_index=True)
st.caption(
    "With productivity fixed in kg/person/day, both strategies reach the same crew-limited kg capacity. "
    "The main yield-first difference in this scenario is the area needed to obtain that amount, not an "
    "automatically demonstrated labor saving."
)

tabs = st.tabs(["AREA_1", "AREA_2", "Shared crew", "Method and limitations"])
for area, tab in zip(["AREA_1", "AREA_2"], tabs[:2]):
    with tab:
        field = res["fields"][area]
        f1, f2 = st.columns([1.3, 1])
        with f1:
            cells = field["cells"]
            y = cells[cells["strategy"] == "yield_first"]
            fig, ax = plt.subplots(figsize=(8, 5.5))
            y.plot(column="yield_class_num", cmap="YlGn", linewidth=0, legend=True, ax=ax,
                   legend_kwds={"label": "Yield class (1 = lowest, 4 = highest)", "shrink": 0.75})
            harvested = y[y["planned_harvest_fraction"] > 0]
            if not harvested.empty:
                harvested.plot(ax=ax, color="#14213d", linewidth=0, alpha=0.8)
                harvested.boundary.plot(ax=ax, color="#14213d", linewidth=0.3)
            ax.set_title(f"{area}: yield-first footprint in {cfg.working_days} days")
            ax.set_axis_off()
            fig.tight_layout()
            st.pyplot(fig, use_container_width=True)
            plt.close(fig)
        with f2:
            yield_row = field["summary"].iloc[0]
            st.metric("Potential field production*", f"{yield_row['potential_production_kg']:,.0f} kg")
            st.metric("Harvested in planning window", f"{yield_row['harvested_kg_in_planning_window']:,.0f} kg")
            st.metric("Area harvested", f"{yield_row['harvested_area_ha_in_planning_window']:.3f} ha")
            st.metric("Yield of selected area", f"{yield_row['mean_yield_of_harvested_portion_kg_ha']:,.0f} kg/ha")
        st.markdown("**Daily schedule**")
        st.dataframe(field["daily"].round(3), use_container_width=True, hide_index=True)
        st.markdown("**Connected yield subareas**")
        st.dataframe(field["subareas"].round(3), use_container_width=True, hide_index=True)
        csv = field["summary"].to_csv(index=False).encode("utf-8")
        st.download_button(f"Download {area} strategy summary CSV", csv, file_name=f"{area.lower()}_scenario_summary.csv", mime="text/csv")

with tabs[2]:
    pooled_cells, pooled_daily, pooled_alloc, pooled_by_field = res["pooled"]
    st.write("This scenario treats the 12-person crew as one shared resource across both fields.")
    st.metric("Shared crew five-day capacity", f"{cfg.total_capacity_kg:,.0f} kg")
    st.dataframe(pooled_by_field.round(3), use_container_width=True, hide_index=True)
    st.dataframe(pooled_daily.round(3), use_container_width=True, hide_index=True)
    st.caption("Global yield ranking assumes both fields use the same yield unit and compatible yield definition.")
    st.download_button("Download shared-crew daily schedule", pooled_daily.to_csv(index=False).encode("utf-8"),
                       file_name="shared_crew_daily_schedule.csv", mime="text/csv")

with tabs[3]:
    st.markdown("""
    **Yield-first method**

    1. Exclude invalid and -9999 NoData rows.
    2. Classify valid grid cells into four equal-count yield classes within each field.
    3. Identify contiguous subareas within each class using the selected 4- or 8-neighbour rule.
    4. Process the highest-yield class first, then connected zones ranked by mean yield.
    5. Allocate production to the daily crew capacity; a final grid cell can be partially harvested.

    **Conventional baseline**

    The comparison is an illustrative serpentine spatial sweep. The supplied files do not contain
    row bearings or actual harvesting records, so this is not claimed to be the growers' real practice.
    Select the approximate row direction in the sidebar and replace it with observed field operations
    when available.

    **Interpretation**

    Production is calculated as yield × cell area. The engine assumes uniform yield within each grid cell.
    It does not predict future growth, root grade, or physiological maturity. Yield-first ranking is a
    spatial priority simulation, not a harvest-readiness diagnosis. Add repeated test-dig and grade data
    before using the application to recommend when a block is biologically ready to harvest.
    """)

st.caption(f"Unit assumption currently selected: {cfg.yield_unit}. Confirm it from the original data dictionary or field records.")
