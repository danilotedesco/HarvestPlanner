"""Farm setup pages: fields, test digs and targets, crew and equipment, weather and access, records.

Settings are widgets bound to ``s_*`` session keys (read by ``state.build``). Tables edited by
hand are stored in non-widget session keys so they survive page changes.
"""
from __future__ import annotations

import tempfile
import zipfile
from datetime import date
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from harvestplanner import actuals as A
from harvestplanner import decisions_log, testdig, weather
from harvestplanner.engine import start_edge_name
from harvestplanner.geo import to_lonlat
from harvestplanner.io import cells_from_xy_table, load_yield_grid
from harvestplanner.units import ACRE_PER_HA, YIELD_UNITS_TO_KG_HA

from . import theme as T
from .components import chart, esc, evidence, header, keynums, md, note, section, table
from .fieldmap import field_map
from .nav import ctx
from .state import S

SRC4 = ["Synthetic demo", "Upload CSV", "Enter by hand", "None"]


def _frame_changed(key: str, new: pd.DataFrame) -> bool:
    old = st.session_state.get(key)
    if old is None or not isinstance(old, pd.DataFrame) or list(old.columns) != list(new.columns) or len(old) != len(new):
        return True
    try:
        return not old.reset_index(drop=True).astype(str).equals(new.reset_index(drop=True).astype(str))
    except Exception:
        return True


def _store(key: str, new: pd.DataFrame) -> None:
    """Keep an edited table across pages; rerun once so every page sees the new numbers."""
    if _frame_changed(key, new):
        first = key not in st.session_state
        st.session_state[key] = new.copy()
        if not first:
            st.rerun()


# --------------------------------------------------------------------------- FIELDS & MAP
def fields_page():
    c = ctx()
    header(c, "Fields & map", "Which fields, which units, and how the map looks", "Farm setup")
    left, right = st.columns([5, 6], gap="large")
    with left:
        section("Field data")
        st.segmented_control("Source", ["Demo fields", "Upload"], key="s_source",
                             help="Demo: AREA_1 and AREA_2 kriged estimated-yield grids from field inspection samples (Brazil, UTM 22S).")
        if S("s_source") == "Upload":
            _upload_grid()
        st.selectbox("Yield unit of the map", list(YIELD_UNITS_TO_KG_HA), key="s_unit",
                     help="The demo shapefiles do not state their unit. Magnitude rules out t/ha, g/m² and bu/acre; "
                          "kg/ha and lb/acre both remain physically plausible.")
        st.checkbox("I have confirmed this unit from the field records", key="s_unit_ok")
        if not S("s_unit_ok"):
            note(f"Map figures assume <b>{esc(S('s_unit'))}</b> until you confirm the unit. Harvest decisions use test "
                 "digs, so they do not depend on it.", "alert")
        st.segmented_control("Show results in", ["Metric", "US (acres, bushels)"], key="s_display")
        st.text_input("Farm name (shown on pages and reports)", key="s_farm")

        section("Harvest blocks")
        b1, b2 = st.columns(2)
        b1.number_input("Blocks per field", 1, 6, key="s_nblocks")
        b2.slider("Row direction (° from north)", 0, 179, key="s_block_bearing")
        st.caption("Blocks are equal-area bands across the rows, named by compass position. Test-dig and harvest records "
                   "must use these block names to appear on the map.")

        section("Map display")
        st.segmented_control("Background", ["Plain (offline)", "Streets (online)", "Satellite (online)"], key="s_basemap",
                             help="Plain works without internet. Streets and satellite need a connection; field data is "
                                  "always drawn on top.")
        st.toggle("Static map (for printing, projectors or very slow computers)", key="s_static")
        st.toggle("Larger text (projector)", key="s_large")
    with right:
        f = S("s_area")
        field_map(c, f, "readiness", height=460, key="fs_map")
        g = c.fields[f]
        lon, lat = to_lonlat([g.cells["cx"].mean()], [g.cells["cy"].mean()], g.epsg)
        st.caption(f"{f}: {c.U.fmt_area(g.area_ha)} · {len(g.cells):,} cells of {g.cell_w:g} m · EPSG:{g.epsg} · "
                   f"centre {float(np.asarray(lat)[0]):.4f}, {float(np.asarray(lon)[0]):.4f}")


def _upload_grid() -> None:
    up = st.file_uploader("Yield grid: zipped shapefile, GeoPackage or CSV of cell centres", type=["zip", "gpkg", "csv"],
                          key="grid_up")
    if up is None:
        if not st.session_state.get("upload_grid"):
            note("No file yet — the demo fields stay loaded until a grid is read.")
        return
    name = st.text_input("Field name", Path(up.name).stem.upper()[:20], key="grid_name")
    unit = S("s_unit")
    tmp = Path(tempfile.mkdtemp())
    try:
        if up.name.lower().endswith(".csv"):
            tab = pd.read_csv(up)
            num = [k for k in tab.columns if pd.api.types.is_numeric_dtype(tab[k])]
            a, b, c_ = st.columns(3)
            xc = a.selectbox("X (easting)", num, index=0, key="grid_x")
            yc = b.selectbox("Y (northing)", num, index=min(1, len(num) - 1), key="grid_y")
            vc = c_.selectbox("Yield", num, index=min(2, len(num) - 1), key="grid_v")
            d, e = st.columns(2)
            epsg = d.number_input("EPSG code (projected, metres)", 2000, 99999, 32617, key="grid_epsg")
            cs = e.number_input("Cell size (m)", 0.5, 100.0, 10.0, key="grid_cs")
            g = cells_from_xy_table(tab, xc, yc, vc, name, cs, int(epsg), unit)
        else:
            p = tmp / up.name
            p.write_bytes(up.getvalue())
            if p.suffix.lower() == ".zip":
                with zipfile.ZipFile(p) as z:
                    z.extractall(tmp)
                shps = [s for s in tmp.rglob("*.shp") if "__MACOSX" not in str(s)]
                if not shps:
                    raise ValueError("No .shp file inside the zip.")
                p = st.selectbox("Layer", shps, format_func=lambda s: s.name, key="grid_layer")
            from harvestplanner.io import _read_records
            attrs, *_ = _read_records(Path(p))
            num = [k for k in attrs.columns if pd.api.types.is_numeric_dtype(attrs[k]) and not k.startswith("_")]
            vc = st.selectbox("Yield attribute", num, index=len(num) - 1 if num else 0, key="grid_attr")
            g = load_yield_grid(p, name, vc, unit)
        key = f"upload-{up.name}-{up.size}-{name}-{g.yield_field}-{unit}"
        cur = st.session_state.get("upload_grid")
        if not cur or cur[1] != key:
            st.session_state["upload_grid"] = ({name: g}, key)
            st.rerun()
        st.success(f"Loaded {name}: {len(g.cells):,} cells.")
    except Exception as exc:
        note(f"Could not read the file: {esc(exc)}", "alert")


# --------------------------------------------------------------------------- TEST DIGS & TARGETS
def digs_page():
    c = ctx()
    U = c.U
    header(c, "Test digs & targets", "What did the test digs show, and what are you aiming for?", "Farm setup")
    note("Test digs are the evidence for readiness. The yield map is never used to decide that a block is ready: a "
         "high-yield area without digs is sent to <b>Dig to check</b>.")
    section("Test-dig records")
    a, b, c_ = st.columns([3, 1, 1], vertical_alignment="bottom")
    a.segmented_control("Source", SRC4, key="s_td_src")
    b.download_button("Blank template", testdig.template_frame().to_csv(index=False).encode(), "test_dig_template.csv",
                      "text/csv", width="stretch")
    if c.digs_synthetic:
        c_.markdown(evidence("synthetic"), unsafe_allow_html=True)
    src = S("s_td_src")
    if src == "Synthetic demo" and not S("s_demo"):
        note("Synthetic demonstration test digs are switched off. Turn on <b>Demonstration data</b> in the sidebar "
             "to load them.", "demo")
    if src == "Upload CSV":
        upf = st.file_uploader("Test-dig CSV (see the template)", type=["csv"], key="td_up")
        if upf is not None:
            _store("td_upload_df", pd.read_csv(upf))
    elif src == "Enter by hand":
        start = st.session_state.get("td_manual_df")
        if start is None:
            start = pd.DataFrame([{"field": c.field_names[0], "block": c.block_order(c.field_names[0])[0] if c.block_order(c.field_names[0]) else "North",
                                   "season": str(date.today().year), "date": c.as_of.date().isoformat(), "row_length_ft": 50.0,
                                   "row_spacing_in": 40.0, "us1_lb": 0.0, "canner_lb": 0.0, "jumbo_lb": 0.0, "cull_lb": 0.0,
                                   "notes": ""}])
        ed = st.data_editor(start, num_rows="dynamic", width="stretch", key="td_editor")
        _store("td_manual_df", ed)
    if not c.events.empty:
        ev = c.events
        md("<div class='hp-card'>" + keynums([
            ("Dig records", f"{len(c.records):,}", f"{ev['date'].nunique()} dates", "synthetic" if c.digs_synthetic else "observed"),
            ("Blocks dug", f"{ev[['field', 'block']].drop_duplicates().shape[0]}", "", ""),
            ("Latest dig", f"{ev['date'].max():%b %d}", "", ""),
        ]) + "</div>")
        with st.expander("Dig summary per block and date"):
            show = ev[["field", "block", "date", "n_samples", "us1_share", "jumbo_share", "cull_share"]].copy()
            show["Marketable"] = [U.yld(v) for v in ev["marketable_kg_ha"]]
            table(show, {"us1_share": st.column_config.NumberColumn("U.S. No. 1", format="percent"),
                         "jumbo_share": st.column_config.NumberColumn("Jumbo", format="percent"),
                         "cull_share": st.column_config.NumberColumn("Cull", format="percent"),
                         "Marketable": st.column_config.NumberColumn(f"Marketable ({U.yield_label})", format="%.1f"),
                         "date": st.column_config.DateColumn("Date")})
    for e in c.errors:
        note(esc(e), "alert")

    section("Your targets", "What makes a block ready to harvest for your market")
    r1, r2, r3, r4 = st.columns(4)
    r1.slider("Target U.S. No. 1 share", 0.30, 0.95, step=0.01, key="s_tgt",
              help="UGA notes growers often start near 65–75% U.S. No. 1; treat it as a benchmark to test.")
    r2.slider("Most jumbo allowed", 0.05, 0.60, step=0.01, key="s_jmax")
    r3.slider("Most cull allowed (buyer)", 0.0, 0.5, step=0.01, key="s_cmax")
    r4.number_input(f"Least U.S. No. 1 yield ({'t/ha' if U.system == 'metric' else U.yield_label}, 0 = none)", 0.0, 2000.0,
                    key="s_us1kg")
    with st.expander("Evidence rules"):
        r5, r6, r7, r8 = st.columns(4)
        r5.number_input("Samples for good confidence", 1, 20, key="s_nmin")
        r6.number_input("Routine digs from (days after planting)", 30, 200, key="s_dap0")
        r7.number_input("Dig again if the latest dig is older than (days)", 1, 60, key="s_stale")
        r8.toggle("Require the low end of the range to meet the target", key="s_lb")
        st.segmented_control("Crop age for growth curves", ["dap", "gdd"], key="s_axis",
                             format_func=lambda k: {"dap": "Days after planting", "gdd": "Degree days (needs weather)"}[k])

    section("Blocks", "Season, planting date and area for each block")
    bup = st.file_uploader("Optional: blocks CSV (field, block, season, planting_date, area_ha, cultivar)", type=["csv"],
                           key="blocks_up")
    base = st.session_state["blocks_df"]
    if bup is not None:
        info = pd.read_csv(bup).astype({"field": str, "block": str})
        cols = [k for k in ("field", "block", "season", "planting_date", "cultivar", "area_ha") if k in info]
        merged = base.drop(columns=[k for k in cols if k not in ("field", "block")]).merge(
            info[cols], on=["field", "block"], how="left")
        if "area_ha" in merged:
            merged["area_ha"] = pd.to_numeric(merged["area_ha"], errors="coerce").fillna(base["area_ha"])
        for k in ("season", "planting_date", "cultivar"):
            merged[k] = merged[k].fillna("").astype(str) if k in merged else ""
        base = merged[base.columns]
    ed = st.data_editor(base, hide_index=True, width="stretch", key="blocks_editor", num_rows="dynamic",
                        disabled=["mapped_final_kg_ha"],
                        column_config={"planting_date": st.column_config.TextColumn("Planting date (YYYY-MM-DD)"),
                                       "season": st.column_config.TextColumn("Season"),
                                       "area_ha": st.column_config.NumberColumn("Area (ha)", format="%.2f"),
                                       "mapped_final_kg_ha": st.column_config.NumberColumn(
                                           "Estimated yield (kg/ha, map demo only)", format="%.0f")})
    _store("blocks_df", ed)
    miss = ed[ed["planting_date"].astype(str).str.strip() == ""]
    if len(miss):
        st.caption(f"{len(miss)} block(s) without a planting date: readiness timing and growth curves are not computed for them.")


# --------------------------------------------------------------------------- CREW & EQUIPMENT
def crew_page():
    c = ctx()
    header(c, "Crew & equipment", "How much can you harvest in a day?", "Farm setup")
    left, right = st.columns([6, 5], gap="large")
    with left:
        section("Crew")
        a, b = st.columns(2)
        a.number_input("People picking", 1, 500, step=1, key="s_workers")
        b.number_input("kg per person per day", 10.0, 20000.0, step=25.0, key="s_kg_pw",
                       help="Picking and handling rate. 400 kg is an assumption — replace it with the rate measured in "
                            "Results.")
        st.number_input("Working days in the plan", 1, 120, key="s_l1_days",
                        help="Presentation window shared by the harvest simulator, Today and Harvest plan.")
        a2, b2 = st.columns(2)
        a2.number_input("Hours per day", 1.0, 16.0, step=0.5, key="s_hours")
        b2.number_input("Harvest days per week", 1, 7, key="s_dpw")
        section("Equipment and logistics", "0 means not limiting")
        e1, e2 = st.columns(2)
        e1.number_input("Diggers", 0, 20, key="s_diggers")
        e2.number_input("ha per digger per day", 0.05, 50.0, step=0.05, key="s_dig_rate", disabled=S("s_diggers") == 0,
                        help=f"{S('s_dig_rate') * ACRE_PER_HA:.1f} acres per digger per day")
        e3, e4, e5 = st.columns(3)
        e3.number_input("Hauling (kg/day)", 0.0, 5e6, step=1000.0, key="s_haul", help="Trucks × loads per day × kg per load.")
        e4.number_input("Curing intake (kg/day)", 0.0, 5e6, step=1000.0, key="s_cure")
        e5.number_input("Storage space left (kg)", 0.0, 1e8, step=10000.0, key="s_store")
        section("Planning")
        p1, p2 = st.columns(2)
        p1.number_input("Planning horizon (days)", 1, 120, key="s_horizon")
        p2.number_input("Finish a block in (days)", 1, 30, key="s_finish",
                        help="Used for 'people needed to finish a block in N days'.")
    with right:
        o = c.ops
        section("Daily capacity")
        items = [("Picking", c.U.fmt_mass(o.picking_kg_day), f"{o.workers} × {o.kg_per_worker_day:,.0f} kg", "assumed")]
        if o.dig_ha_day:
            items.append(("Digging", f"{c.U.fmt_area(o.dig_ha_day)}/day", f"{o.diggers} digger(s)", "assumed"))
        md("<div class='hp-card'>" + keynums(items) + "</div>")
        st.caption("The tightest limit each day sets the harvest. Measured rates from Results replace these assumptions.")
        with st.expander("Map demonstration settings (retrospective yield-map scenario)"):
            st.segmented_control("Plan horizon", ["Fixed window", "Whole field"], key="s_l1_horizon")
            st.toggle("Apply the digger limit", key="s_l1_dig")
            st.select_slider("Yield classes per field", [2, 3, 4, 5, 6], key="s_quant")
            st.segmented_control("Connect cells", [8, 4], key="s_conn",
                                 format_func=lambda k: "8 neighbours (diagonals)" if k == 8 else "4 neighbours")
            st.segmented_control("Inside a zone, dig", ["yield", "rows"], key="s_inzone",
                                 format_func=lambda k: "Highest yield first" if k == "yield" else "Row by row")
            st.slider("Row direction (° from north)", 0, 179, key="s_bearing")
            st.toggle(f"Start from the opposite edge ({start_edge_name(float(S('s_bearing')), not S('s_far'))})", key="s_far")
            st.number_input("Pass width (m)", 1.0, 50.0, step=1.0, key="s_passw")


# --------------------------------------------------------------------------- WEATHER & ACCESS
def _centre(c, f):
    g = c.fields[f]
    lon, lat = to_lonlat([g.cells["cx"].mean()], [g.cells["cy"].mean()], g.epsg)
    return float(np.asarray(lon)[0]), float(np.asarray(lat)[0])


def _planting(c, f):
    p = pd.to_datetime(c.blocks.loc[c.blocks["field"] == f, "planting_date"], errors="coerce").dropna()
    return p.min() if len(p) else None


def weather_page():
    c = ctx()
    header(c, "Weather & field access", "Can the fields be worked?", "Farm setup")
    section("Field access", "Edit any value. Conditions here can turn a Ready block into Hold — never the other way.")
    lim = st.number_input("Rain limit for harvesting (mm per day / next 48 h)", 1.0, 100.0, step=0.5, key="s_rain_lim",
                          help="12.7 mm = 0.5 in. Forecast days above this become no-harvest days.")
    acc = st.session_state["access_df"]
    ed = st.data_editor(acc, hide_index=True, width="stretch", key="access_editor", disabled=["field"],
                        column_config={"field": st.column_config.TextColumn("Field"),
                                       "trafficable": st.column_config.CheckboxColumn("Field passable"),
                                       "crew_available": st.column_config.CheckboxColumn("Crew available"),
                                       "rain_next_48h_mm": st.column_config.NumberColumn("Rain next 48 h (mm)", format="%.1f"),
                                       "rain_last_48h_mm": st.column_config.NumberColumn("Rain last 48 h (mm)", format="%.1f"),
                                       "no_harvest_dates": st.column_config.TextColumn("No-harvest dates (YYYY-MM-DD, comma)"),
                                       "note": st.column_config.TextColumn("Note")})
    _store("access_df", ed)
    if st.button("Refill from loaded weather", key="acc_reset"):
        st.session_state.pop("access_df", None)
        st.rerun()

    section("Weather data", "Context for the test digs, degree days for growth curves, and rain for field access")
    wx = st.session_state.setdefault("wx", {})
    fc = st.session_state.setdefault("fc", {})
    wf = S("s_area")
    lon, lat = _centre(c, wf)
    plant = _planting(c, wf)
    st.caption(f"Field centre ≈ {lat:.4f}, {lon:.4f}"
               + (f" · planting {plant:%Y-%m-%d}" if plant is not None else " · no planting date in the blocks table"))
    wsrc = st.segmented_control("Source", ["Upload CSV", "Open-Meteo (internet)"], default="Upload CSV", key="w_src")
    if wsrc == "Open-Meteo (internet)":
        a, b = st.columns(2)
        if a.button("Fetch season weather", key="w_fetch"):
            start = plant if plant is not None else c.as_of - pd.Timedelta(days=150)
            try:
                wx[wf] = weather.fetch_open_meteo(lat, lon, start, min(c.as_of, pd.Timestamp(date.today())))
                st.rerun()
            except Exception as exc:
                note(f"Weather download failed ({esc(exc)}). Upload a CSV instead.", "alert")
        if b.button("Fetch 7-day forecast", key="w_fc"):
            try:
                fc[wf] = weather.fetch_open_meteo(lat, lon, None, None, forecast=True)
                st.session_state.pop("access_df", None)
                st.rerun()
            except Exception as exc:
                note(f"Forecast download failed ({esc(exc)}).", "alert")
    else:
        st.download_button("Weather template (CSV)", pd.DataFrame(columns=["date", "tmax_c", "tmin_c", "precip_mm"])
                           .to_csv(index=False).encode(), "weather_template.csv", "text/csv")
        wu = st.file_uploader("Daily weather CSV: date, tmax_c, tmin_c, precip_mm (°F / inches accepted)", type=["csv"],
                              key=f"w_up_{wf}")
        if wu is not None and st.session_state.get(f"w_up_sig_{wf}") != (wu.name, wu.size):
            try:
                wx[wf] = weather.normalise_weather(pd.read_csv(wu))
                st.session_state[f"w_up_sig_{wf}"] = (wu.name, wu.size)
                st.session_state.pop("access_df", None)
                st.rerun()
            except Exception as exc:
                note(esc(exc), "alert")
    g1, g2 = st.columns(2)
    g1.number_input("Degree-day base (°C)", 0.0, 25.0, step=0.5, key="s_gdd_base")
    g2.number_input("Degree-day upper cutoff (°C, 0 = none)", 0.0, 45.0, step=0.5, key="s_gdd_upper")
    w = wx.get(wf)
    if w is None or w.empty:
        st.caption("No weather loaded for this field.")
        return
    p0 = plant if plant is not None else w["date"].min()
    ss = weather.season_summary(w, p0, float(S("s_gdd_base")), float(S("s_gdd_upper")) or None)
    if ss.empty:
        return
    md("<div class='hp-card'>" + keynums([
        ("Days after planting", f"{int(ss['dap'].max())}", f"to {ss['date'].max():%b %d}", "observed"),
        ("Degree days", f"{ss['cum_gdd'].iat[-1]:,.0f}", f"base {float(S('s_gdd_base')):.1f} °C", "observed"),
        ("Rain since planting", f"{ss['cum_precip_mm'].iat[-1]:,.0f} mm", "", "observed"),
    ]) + "</div>")
    a, b = st.columns(2)
    with a:
        chart(alt.Chart(ss).mark_line(strokeWidth=2, color=T.COLOR["hold"]).encode(
            x=alt.X("date:T", title=None), y=alt.Y("cum_gdd:Q", title="Degree days (°C·d)"),
            tooltip=["date:T", alt.Tooltip("cum_gdd:Q", format=",.0f")]).properties(height=200))
    with b:
        chart(alt.Chart(ss).mark_bar(color=T.COLOR["text2"], cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
            x=alt.X("date:T", title=None), y=alt.Y("precip_mm:Q", title="Daily rain (mm)"),
            tooltip=["date:T", "precip_mm:Q"]).properties(height=200))


# --------------------------------------------------------------------------- HARVEST RECORDS
def records_page():
    c = ctx()
    header(c, "Harvest records", "What was actually harvested?", "Farm setup")
    note("Record each harvest day per block: date, area, weight by grade, crew size and hours, equipment and delays. "
         "Records before the selected date mark that area as <b>harvested</b> on every map and remove it from the plan.")
    a, b = st.columns([3, 1], vertical_alignment="bottom")
    a.segmented_control("Source", SRC4, key="s_act_src")
    b.download_button("Blank template", A.template_frame().to_csv(index=False).encode(), "actual_harvest_template.csv",
                      "text/csv", width="stretch")
    src = S("s_act_src")
    if src == "Synthetic demo" and not S("s_demo"):
        note("Synthetic demonstration harvest records are switched off. Turn on <b>Demonstration data</b> in the "
             "sidebar to load them.", "demo")
    if src == "Upload CSV":
        up = st.file_uploader("Harvest records CSV (see the template)", type=["csv"], key="act_up")
        if up is not None:
            _store("act_upload_df", pd.read_csv(up))
    elif src == "Enter by hand":
        start = st.session_state.get("act_manual_df")
        if start is None:
            start = A.template_frame()
            if start.empty:
                start = pd.DataFrame([{k: None for k in start.columns}])
        ed = st.data_editor(start, num_rows="dynamic", width="stretch", key="act_editor")
        _store("act_manual_df", ed)
    if c.actual_synthetic:
        note("<b>Demo data.</b> These harvest records are synthetic examples for the workflow.", "demo")
    if not c.actual.empty:
        pr = c.progress
        md("<div class='hp-card'>" + keynums([
            ("Records", f"{len(c.actual)}", f"{len(c.done)} before {c.as_of:%b %d}", "synthetic" if c.actual_synthetic else "observed"),
            ("Area harvested", c.U.fmt_area(pr["harvested_area_ha"].sum()), f"of {c.U.fmt_area(pr['area_ha'].sum())} mapped", ""),
            ("Blocks finished", f"{(pr['status'] == 'Harvested').sum()}", f"{(pr['status'] == 'Partly harvested').sum()} partly", ""),
        ]) + "</div>")
        with st.expander("Records loaded"):
            table(c.actual)
    section("Recorded plans")
    up_log = st.file_uploader("Load a decision log (CSV) to compare against", type=["csv"], key="log_up")
    if up_log is not None:
        try:
            lg = pd.read_csv(up_log)
            missing = [k for k in decisions_log.LOG_COLUMNS if k not in lg]
            if missing:
                raise ValueError(f"missing columns: {', '.join(missing)}")
            st.session_state["log_upload"] = lg
        except Exception as exc:
            note(f"Could not read the log: {esc(exc)}", "alert")
    if c.log.empty:
        st.caption("No plans recorded yet. Use “Record this plan” on the Harvest plan page.")
    else:
        cols = [k for k in ("plan_id", "recorded_at", "as_of", "data_source") if k in c.log]
        table(c.log.drop_duplicates("plan_id")[cols])
