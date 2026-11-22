"""Analysis pages (Extension and research): yield maps, growth fits, textbook range, methods.

These pages keep the scientific detail out of the grower's way. The yield-map analysis is the
original retrospective demonstration and is labelled as such everywhere.
"""
from __future__ import annotations

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from harvestplanner import bulking, growth
from harvestplanner.engine import STRATEGY_LABELS, strategy_comparison
from harvestplanner.io import HAS_GEOPANDAS, parse_variogram
from harvestplanner.ui import daily_long_for_chart, daily_table, strategy_table, zones_table

from . import theme as T
from .components import chart, demo_note, esc, evidence, header, keynums, md, note, section, table
from .fieldmap import field_map, layer_picker
from .nav import ctx
from .state import S

RETRO = ("<b>Retrospective map demonstration.</b> The yield maps record the <i>final</i> harvest, so they already "
         "contain all root growth. They show where yield was high or low — not when a block is ready. No bulking is "
         "added to them.")


def _axis(c) -> str:
    a = S("s_axis")
    return a if (a != "gdd" or c.weather) else "dap"


# --------------------------------------------------------------------------- YIELD MAPS
def yield_maps():
    c = ctx()
    header(c, "Yield maps & zones", "Where was yield high or low last harvest?", "Analysis")
    note(RETRO)
    if not c.unit_confirmed:
        note(f"<b>Map yield unit not confirmed.</b> Figures assume the map is in <b>{esc(c.unit)}</b>. Confirm it in "
             "Farm setup → Fields &amp; map before using the numbers.", "alert")
    U, cfg, res = c.U, c.cfg, c.res
    view = st.segmented_control("View", ["Map", "Crew scenario", "Zones", "One crew, several fields"], default="Map",
                                key="ym_view") or "Map"
    f = S("s_area") if view != "One crew, several fields" else None
    if view == "Map":
        g = c.fields[f]
        left, right = st.columns([3, 2], gap="large")
        with left:
            layer = layer_picker("ym_layer", ["yield", "class", "certainty"], "yield")
            field_map(c, f, layer, height=480, key="ym_map", show_points=st.toggle("Show sample points", key="ym_pts"))
        with right:
            md("<div class='hp-card'>" + keynums([
                ("Mapped area", U.fmt_area(g.area_ha), f"{len(g.cells):,} cells of {g.cell_w:.0f} m", "interpolated"),
                ("Mapped final production", U.fmt_mass(g.production_kg), f"mean {U.fmt_yield(g.mean_yield_kg_ha)}",
                 "interpolated"),
            ]) + "</div>")
            st.caption("Yield class: equal-count classes within this field (original method). Map certainty: how far "
                       "each cell sits from a class boundary relative to the kriging uncertainty, where available.")
    elif view == "Crew scenario":
        fr = res.results[f]
        comp = strategy_comparison(fr)
        s = fr.summary.set_index("strategy")
        win = "whole field" if cfg.run_to_completion else f"{cfg.working_days} days"
        dfull = s.loc["yield_first", "estimated_days_to_harvest_entire_field_at_this_crew_capacity"]
        md("<div class='hp-card'>" + keynums([
            (f"Progressive · {win}", U.fmt_mass(comp["yield_first_kg"]), f"on {U.fmt_area(comp['yield_first_area_ha'], 3)}", "simulated"),
            (f"Conventional proxy · {win}", U.fmt_mass(comp["conventional_kg"]), f"on {U.fmt_area(comp['conventional_area_ha'], 3)}", "simulated"),
            ("Days to finish the field", f"{dfull:,.0f}", f"{cfg.workers} people · {cfg.daily_capacity_kg:,.0f} kg/day", "simulated"),
        ]) + "</div>")
        if abs(comp["kg_difference"]) < 1e-6:
            st.caption(f"Same mass in both orders because capacity is fixed in kg/person/day. The progressive order uses "
                       f"{abs(comp['area_reduction_pct']):.1f}% {'less' if comp['area_difference_ha'] > 0 else 'more'} area "
                       "to reach it — a footprint difference, not a demonstrated labour saving.")
        else:
            st.caption(f"With the digging-area limit, the progressive order harvests {U.fmt_mass(abs(comp['kg_difference']))} "
                       f"{'more' if comp['kg_difference'] > 0 else 'less'} in the same days — arithmetic under assumed "
                       "limits, to be checked against real operations.")
        cd = daily_long_for_chart({k: v for k, v in fr.daily.items()}, U)
        if not cd.empty:
            cd["Plan"] = cd["Plan"].map(STRATEGY_LABELS)
            ym, yt = (("Cumulative harvested", f"Cumulative harvested ({U.mass_label})") if cfg.dig_capacity_ha_per_day
                      else ("Cumulative area", f"Cumulative area harvested ({U.area_label})"))
            names = list(STRATEGY_LABELS.values())[:2]
            chart(alt.Chart(cd).mark_line(point=alt.OverlayMarkDef(size=60), strokeWidth=2).encode(
                x=alt.X("Day:Q", axis=alt.Axis(tickMinStep=1)), y=alt.Y(f"{ym}:Q", title=yt),
                color=alt.Color("Plan:N", scale=alt.Scale(domain=names, range=[T.COLOR["accent"], T.COLOR["text3"]]),
                                legend=alt.Legend(orient="top", title=None)),
                tooltip=["Plan", "Day", alt.Tooltip("Cumulative area:Q", format=".3f"),
                         alt.Tooltip("Cumulative harvested:Q", format=",.1f")]).properties(height=240))
        strat = st.segmented_control("Daily schedule", ["yield_first", "conventional_sweep_proxy"], default="yield_first",
                                     format_func=lambda k: STRATEGY_LABELS[k], key="ym_strat") or "yield_first"
        dt = daily_table(fr.daily[strat], U)
        table(dt, {k: st.column_config.NumberColumn(format="%.3f" if "rea" in k else "%.1f")
                   for k in dt.columns if dt[k].dtype.kind == "f"})
        section("All fields")
        tab = strategy_table(res.summary(), U)
        table(tab, {k: st.column_config.NumberColumn(format="%.2f") for k in tab.columns[2:]})
        a, b, c_ = st.columns(3)
        a.download_button("Daily schedule (CSV)", fr.daily[strat].to_csv(index=False).encode(), f"{f}_{strat}_daily.csv", "text/csv")
        b.download_button("Cell plan (CSV)", fr.cells[strat].to_csv(index=False).encode(), f"{f}_{strat}_cells.csv", "text/csv")
        c_.download_button("Scenario settings (JSON)", cfg.to_json().encode(), "scenario_config.json", "application/json")
    elif view == "Zones":
        fr = res.results[f]
        st.caption("Connected cells of the same within-field yield class, ranked by class then mean yield (original method).")
        zt = zones_table(fr.subareas, f, U)
        table(zt, {"Planned in window (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f%%"),
                   **{k: st.column_config.NumberColumn(format="%.2f") for k in zt.columns
                      if zt[k].dtype.kind == "f" and k != "Planned in window (%)"}}, height=420)
    else:
        if len(c.field_names) < 2 or res.shared is None:
            note("Load two or more fields to plan one crew across fields.")
            return
        st.segmented_control("How the shared crew chooses work", ["zones", "sequence", "cells_legacy"], key="s_shared_mode",
                             format_func=lambda m: {"zones": "Best zones across fields", "sequence": "Field by field",
                                                    "cells_legacy": "Best single cells (original)"}[m])
        _cells, daily_s, _alloc, by_field = res.shared
        note("Ranking across fields uses absolute yield, which is only meaningful if both maps share the same unit and "
             "yield definition. 'Best single cells' is the original method: it scatters the crew over isolated cells and "
             "ignores moving between fields.")
        items = [(f"{r['field']} share", U.fmt_mass(r["harvested_kg_in_planning_window"]),
                  f"{U.fmt_area(r['harvested_area_ha_in_planning_window'], 3)} · {r['field_area_harvested_pct']:.1f}% of area",
                  "simulated") for _, r in by_field.iterrows()]
        items.append(("Crew moves between fields", f"{by_field.attrs.get('crew_moves_between_fields', 0)}",
                      "switches in the sequence", "simulated"))
        md("<div class='hp-card'>" + keynums(items[:4]) + "</div>")
        tab = daily_table(daily_s, U)
        if "fields_worked" in daily_s:
            tab["Fields worked"] = daily_s["fields_worked"].to_numpy()
        table(tab)


# --------------------------------------------------------------------------- GROWTH
def growth_models():
    c = ctx()
    header(c, "Growth from test digs", "How fast are the roots bulking in each block?", "Analysis")
    demo_note(c, "test digs")
    ev = c.events
    U = c.U
    if ev.empty:
        note("Load test digs first. A growth line needs 3 dig dates per block and season (validated from 4); a logistic "
             f"curve needs {growth.MIN_DATES_LOGISTIC}. A single final-yield map cannot identify a growth curve.")
        return
    axis = _axis(c)
    gb, gu = float(S("s_gdd_base")), float(S("s_gdd_upper")) or None
    st.caption(f"Crop-age axis: {growth.AXES[axis]} (set in Farm setup → Test digs & targets).")
    et = growth.add_time_axis(ev, c.blocks, axis, c.weather or None, gb, gu)
    with st.expander("Which blocks have enough digs?"):
        table(growth.data_readiness(ev))
    g1, g2, g3 = st.columns([1, 1, 2])
    gopts = sorted(ev["field"].unique())
    gf = S("s_area") if S("s_area") in gopts else gopts[0]
    g1.markdown(f"**Area:** {esc(gf)}")
    src = c.records if not c.records.empty else ev
    bl = list(dict.fromkeys(src[src["field"] == gf]["block"]))
    gbk = g2.selectbox("Block", bl, key="g_block")
    q = g3.segmented_control("Quantity", list(growth.QUANTITIES), default="us1_kg_ha", key="g_q",
                             format_func=lambda k: growth.QUANTITIES[k]) or "us1_kg_ha"
    seasons = sorted(et[(et["field"] == gf) & (et["block"] == gbk)]["season"].astype(str).unique())
    season = (st.selectbox("Season", seasons, index=len(seasons) - 1, key="g_season") if len(seasons) > 1
              else (seasons[0] if seasons else None))
    bg = growth.fit_block(et, gf, gbk, q, season, axis)
    e = et[(et["field"] == gf) & (et["block"] == gbk)]
    if season is not None:
        e = e[e["season"].astype(str) == str(season)]
    e = e[np.isfinite(e["t"].astype(float))] if "t" in e else e.iloc[0:0]
    md(f"<div style='margin:4px 0 8px'><b>{esc(gf)} · {esc(gbk)}</b> — {esc(bg.status)}</div>")
    if e.empty:
        note("No dig has a crop age — check the planting date, or the weather coverage for degree days.", "alert")
        return
    xt = growth.AXES[axis]
    obs = pd.DataFrame({"t": e["t"].astype(float), "y": [U.yld(v) for v in e[q]], "lo": [U.yld(v) for v in e[f"{q}_lo"]],
                        "hi": [U.yld(v) for v in e[f"{q}_hi"]], "date": e["date"].dt.strftime("%Y-%m-%d")})
    green = T.COLOR["ready"]
    layers = [alt.Chart(obs).mark_rule(strokeWidth=2, color=T.COLOR["text3"]).encode(x="t:Q", y="lo:Q", y2="hi:Q"),
              alt.Chart(obs).mark_point(filled=True, size=80, color=T.COLOR["text"]).encode(
                  x=alt.X("t:Q", title=xt), y=alt.Y("y:Q", title=f"{growth.QUANTITIES[q]} ({U.yield_label})"),
                  tooltip=["date", alt.Tooltip("t:Q", title=xt, format=",.0f"), alt.Tooltip("y:Q", format=",.1f")])]
    if bg.best is not None:
        tt = np.linspace(bg.best.t_min, bg.best.t_max, 60)
        layers.append(alt.Chart(pd.DataFrame({"t": tt, "y": [U.yld(v) for v in bg.best.predict(tt)]}))
                      .mark_line(strokeWidth=2, color=green, opacity=0.5).encode(x="t:Q", y="y:Q"))
        horizon = st.slider("Project forward from the latest dig (days)", 0, 30, 10, key="g_h")
        tpd = growth.mean_daily_gdd(c.weather[gf], bg.anchor_date, 14, gb, gu) if axis == "gdd" and gf in c.weather else 1.0
        proj = bg.project(horizon, tpd)
        if proj is not None:
            pj = proj.assign(y=[U.yld(v) for v in proj["projected_kg_ha"]], lo=[U.yld(v) for v in proj["lo_kg_ha"]],
                             hi=[U.yld(v) for v in proj["hi_kg_ha"]], d=proj["date"].dt.strftime("%Y-%m-%d"))
            layers.insert(0, alt.Chart(pj).mark_area(opacity=0.16, color=green).encode(x="t:Q", y="lo:Q", y2="hi:Q"))
            layers.append(alt.Chart(pj).mark_line(strokeWidth=2.5, color=green, strokeDash=[6, 3]).encode(
                x="t:Q", y="y:Q", tooltip=["d", alt.Tooltip("y:Q", format=",.1f", title="projected"),
                                           alt.Tooltip("lo:Q", format=",.1f"), alt.Tooltip("hi:Q", format=",.1f")]))
            end = pj.iloc[-1]
            st.caption(f"After {horizon} days: {end['y']:,.1f} {U.yield_label} (90%: {end['lo']:,.1f}–{end['hi']:,.1f}), "
                       f"starting from the measured {U.fmt_yield(bg.anchor_kg_ha)} on {bg.anchor_date:%b %d}"
                       + (" — beyond the last dig, so extrapolated." if horizon > 0 else "."))
    chart(alt.layer(*layers).properties(height=320))
    md(f"<div class='hp-legend'>{evidence('observed')} dots with 90% range · {evidence('predicted')} solid: fitted over "
       "the digs; dashed + band: projection from the latest dig · the yield map is never used</div>")
    if bg.fits:
        section("Model comparison")
        table(pd.DataFrame([{"Model": k, "Dates": f_.n, "Validated": f_.validated,
                             f"Leave-one-date-out error ({U.yield_label})": U.yld(f_.loo_rmse) if np.isfinite(f_.loo_rmse) else None,
                             "AICc": f"{f_.aicc:.1f}" if np.isfinite(f_.aicc) else "n/a",
                             "Parameters": ", ".join(f"{a}={b:,.3g}" for a, b in f_.params.items()),
                             "Notes": " ".join(f_.notes)} for k, f_ in bg.fits.items()]))


# --------------------------------------------------------------------------- TEXTBOOK RANGE
def textbook():
    c = ctx()
    header(c, "Textbook bulking range", "How much could roots grow, using published rates?", "Analysis · exploratory")
    note("<b>Exploratory sensitivity, not a prediction.</b> Published per-plant bulking rates (Lowe &amp; Wilson 1974) × "
         "Georgia plant populations (UGA B-1489), applied to fields of unknown spacing. Never added to the final-yield "
         "map, never used to rank blocks. What if I wait? uses these rates only when a block's digs cannot support a "
         "growth curve — and labels them.", "alert")
    U, res = c.U, c.res
    b1, b2, b3 = st.columns([1.3, 1.2, 1])
    b1.segmented_control("Mass basis of the published rate", ["as reported", "dry -> fresh"], key="s_bulk_basis",
                         format_func=lambda x: "As reported (original)" if x == "as reported" else "Treat as dry matter → fresh",
                         help="The 26–47 g/plant/week rates may be dry-matter values (not verified).")
    b2.slider("Root dry-matter fraction", 0.15, 0.40, step=0.01, key="s_dmf", disabled=S("s_bulk_basis") != "dry -> fresh")
    bf = S("s_area")
    rows = []
    for strat in ("yield_first", "conventional_sweep_proxy"):
        t = res.bulking[bf][strat].copy()
        t["Plan"] = STRATEGY_LABELS[strat]
        rows.append(t)
    bt = pd.concat(rows)
    bt["pb"] = [U.mass(v) for v in bt["theoretical_bulking_kg"]]
    table(bt[["Plan", "scenario", "g_per_plant_week", "plants_per_acre", "rate_kg_ha_day", "standing_ha_days", "pb"]].rename(
        columns={"scenario": "Scenario", "g_per_plant_week": "g/plant/week", "plants_per_acre": "plants/acre",
                 "rate_kg_ha_day": "kg/ha/day", "standing_ha_days": "Standing ha-days",
                 "pb": f"Potential bulking ({U.mass_label})"}),
          {"kg/ha/day": st.column_config.NumberColumn(format="%.0f"),
           "Standing ha-days": st.column_config.NumberColumn(format="%.2f"),
           f"Potential bulking ({U.mass_label})": st.column_config.NumberColumn(format="%.1f")})
    impl = bulking.implied_mean_rate_check(c.fields[bf].mean_yield_kg_ha, 90)
    st.caption(f"Cross-check: the estimated mean yield ({U.fmt_yield(c.fields[bf].mean_yield_kg_ha)}) over an assumed "
               f"90-day bulking period implies about {impl:,.0f} kg/ha/day fresh on average. Sources: "
               + " · ".join(bulking.SOURCES[:2]))
    md(f"<div class='hp-legend'>{evidence('literature')}{evidence('simulated')}</div>")


# --------------------------------------------------------------------------- METHODS
def methods():
    c = ctx()
    header(c, "Data checks & methods", "What is measured, assumed, simulated or predicted?", "Analysis")
    md("<div class='hp-legend'>" + "".join(
        f"<span>{evidence(k, research=True)} <span style='color:var(--text3)'>shown to growers as “{esc(T.EVIDENCE[k][0])}”</span></span>"
        for k in ("observed", "interpolated", "assumed", "simulated", "predicted", "literature", "synthetic")) + "</div>")
    for f in c.field_names:
        g = c.fields[f]
        with st.expander(f"{f} — data checks ({g.report.source})", expanded=f == c.field_names[0]):
            s = g.report.stats
            md("<div class='hp-card'>" + keynums([
                ("Input records", f"{s.get('input_records', len(g.cells)):,}", "", ""),
                ("Valid cells kept", f"{s.get('valid_cells', len(g.cells)):,}", f"{s.get('nodata_records', 0):,} NoData excluded", ""),
                ("CRS", f"EPSG:{g.epsg}" if g.epsg else "unknown", f"cell {g.cell_w:g} × {g.cell_h:g} m", ""),
                ("Reader", esc(s.get("reader", "table")), "GeoPandas installed" if HAS_GEOPANDAS else "built-in reader", ""),
            ]) + "</div>")
            for lvl, msg in g.report.messages:
                note(esc(msg), "alert" if lvl in ("warning", "error") else "info")
            st.markdown("**Yield-unit screen** — can rule units out, cannot confirm one")
            table(pd.DataFrame([{"Unit": u.unit, "Implied mean (t/ha)": u.mean_t_ha, "Implied max (t/ha)": u.max_t_ha,
                                 "Screen": u.note} for u in s.get("unit_screen", [])]),
                  {"Implied mean (t/ha)": st.column_config.NumberColumn(format="%.1f"),
                   "Implied max (t/ha)": st.column_config.NumberColumn(format="%.1f")})
            if g.variogram_text:
                v = parse_variogram(g.variogram_text)
                st.caption(f"Variogram (kriging notes): {v.get('model', '?')}, range {v.get('range_m', float('nan')):.0f} m, "
                           f"nugget/total sill {v.get('nugget_to_total_sill', float('nan')):.1%}. Spatial interpolation, "
                           "not crop growth.")
    for e in c.errors:
        note(esc(e), "alert")
    section("How recommendations are made")
    st.markdown("""
**Harvest decisions** (test digs, growth, weather, operations)

1. **Test digs** *(measured)* → kg/ha by grade from sample weight ÷ (row length × bed width); block means with 90% ranges.
2. **Crop readiness** → *Not yet / Dig to check / Ready* against the grower's U.S. No. 1, jumbo and cull targets.
   **Field & crew** (access, rain, crew, no-harvest days) are checked separately and can only turn *Ready* into *Hold*.
   A high-yield area is never declared ready without test-dig evidence — it is sent to *Dig to check*.
3. **Growth** *(calibrated estimate)* → fitted per field × block × season on days after planting or degree days; a line
   from 3 dates (validated from 4), a logistic curve only from 6 dates and only if clearly better. Projections start from
   the latest measured dig and add only the modelled increment.
4. **Ranking** → status, oversizing risk, maturity past target, expected target date, confidence. Never the yield map.
5. **Calendar** *(simulated)* → blocks in final priority (grower decisions win); each day limited by the tightest of
   picking, digging, hauling and curing intake; storage space, days off and rain days respected. Harvest records before
   the selected date are removed: fully harvested blocks leave the plan and part-harvested blocks keep their remaining area.
6. **What if I wait?** → the calibrated growth projection, or (when there is none) the textbook range added to the last
   measured dig; grade shares from straight-line trends of the digs; the whole calendar re-run for each delay.
   Losses, weather damage, prices and storage quality are not modelled.
7. **Results** *(measured)* → harvest records vs the recorded plan: timing, yield-estimate error, grades, kg per
   worker-hour, labour vs plan. No benefit is claimed without comparable records.

**Harvested areas on the map** — records give the area harvested per block, not its position. The map lays that area
out row by row from the block's starting edge, in date order, and labels it *position approximate*.

**Retrospective map demonstration** (estimated yield maps from field inspection samples) — equal-count yield classes within each field →
connected zones → progressive vs conventional-proxy order → capacity allocation *(assumed)*. Reproduced exactly from the
original analysis.
""")
    st.download_button("Map scenario settings (JSON)", c.cfg.to_json().encode(), "scenario_config.json",
                       "application/json", key="cfg_dl2")
