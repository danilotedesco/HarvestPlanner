"""Grower pages: Today, Inspect, Harvest plan, What if I wait?, Results, Reports."""
from __future__ import annotations

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from harvestplanner import actuals as A
from harvestplanner import decision, decisions_log
from harvestplanner.report import build_decision_report, build_field_report
from harvestplanner.testdig import GRADE_LABELS, GRADES

from . import theme as T
from .components import (badge, block_label, chart, demo_note, esc, evidence, header, keynums, legend, md, note,
                         readiness_rows, section, table, tiles)
from .fieldmap import field_map, layer_picker
from .nav import ctx, link
from .state import LOG_PATH, S

SRC_EV = {decision.SRC_CALIBRATED: "predicted", decision.SRC_OBSERVED: "observed",
          decision.SRC_MAP: "interpolated", decision.SRC_NONE: "assumed"}


# --------------------------------------------------------------------------- shared helpers
def _label(c, r) -> str:
    return block_label(r["field"], r["block"], len(c.fields))


def _pct(x) -> str:
    return "–" if x is None or pd.isna(x) else f"{x:.0%}"


def _share(x, target) -> str:
    """Share as text; one decimal near the target so 64.9 % is never shown as '65 %'."""
    if x is None or pd.isna(x):
        return "–"
    return f"{x:.1%}" if abs(x - target) < 0.01 else f"{x:.0%}"


def why(c, r) -> str:
    """One plain-language sentence explaining the recommendation."""
    tgt = c.rules.target_us1_share
    s = T.GROWER.get(r["final_action"], r["final_action"])
    dug = pd.notna(r.get("last_test_dig"))
    n = int(r.get("samples_last_dig") or 0)
    last = f"{pd.Timestamp(r['last_test_dig']):%b %d}" if dug else ""
    us1 = _share(r.get("us1_share"), tgt)
    if r.get("decided_by") == "grower":
        return f"Your decision{': ' + esc(r['grower_note']) if r.get('grower_note') else ''}."
    if s == "Ready":
        extra = " Some roots are getting large — harvest soon." if "oversizing" in str(r.get("flags")) else ""
        return (f"Test digs on {last} show {us1} U.S. No. 1 against your {tgt:.0%} target ({n} samples, "
                f"{r['confidence']} confidence). Field, crew and capacity allow harvesting.{extra}")
    if s == "Hold":
        return f"The crop meets your target ({us1} U.S. No. 1), but {esc(r['operational_blockers'])}."
    if s == "Dig to check":
        if not dug:
            return ("No test digs yet. The yield map cannot show readiness, so dig a representative 50–100 ft row "
                    "section and grade it before deciding.")
        if r.get("confidence", "").startswith("low"):
            return f"{us1} U.S. No. 1 on {last}, but only {n} sample(s). Dig more samples to confirm."
        return f"{us1} U.S. No. 1 on {last} — close to your {tgt:.0%} target. A new test dig will confirm readiness."
    nr = f" Check again around {pd.Timestamp(r['next_review']):%b %d}." if pd.notna(r.get("next_review")) else ""
    return f"{us1} U.S. No. 1 on {last}, below your {tgt:.0%} target.{nr}" if dug else \
        "Too early for routine test digs." + nr


def crop_and_ops(c, r) -> str:
    """The biological vs operational check, always shown separately."""
    s = T.GROWER.get(r["final_action"], r["final_action"])
    if s in ("Ready", "Hold"):
        crop = "<span class='ok'>Ready</span> — test digs meet your target"
    elif s == "Dig to check":
        crop = "<span class='na'>Not confirmed</span> — needs a test dig"
    else:
        crop = "<span class='no'>Not yet</span> — below your target"
    blockers = r.get("operational_blockers") or ""
    ops = f"<span class='no'>Blocked</span> — {esc(blockers)}" if blockers else "<span class='ok'>Open</span> — field, crew and weather allow work"
    lim = r.get("binding_constraint") or "crew"
    cap = f"{c.U.fmt_mass(r['daily_capacity_kg'])}/day, limited by {esc(lim.split(' (')[0])}" if np.isfinite(r.get("daily_capacity_kg", np.nan)) else "–"
    return (f"<div class='hp-check'><div class='k'>Crop</div><div>{crop}</div>"
            f"<div class='k'>Field &amp; crew</div><div>{ops}</div>"
            f"<div class='k'>Capacity</div><div>{cap}</div></div>")


def money_numbers(c, r) -> str:
    U = c.U
    prog = c.progress[(c.progress["field"] == r["field"]) & (c.progress["block"] == r["block"])]
    done_ha = float(prog["harvested_area_ha"].iat[0]) if len(prog) else 0.0
    area_sub = f"{U.fmt_area(done_ha)} already harvested" if done_ha > 0 else "whole block"
    est = r["est_production_kg"]
    rng = (f"{U.fmt_mass(r['est_production_lo_kg'])}–{U.fmt_mass(r['est_production_hi_kg'])}"
           if np.isfinite(r.get("est_production_lo_kg", np.nan)) else T.EVIDENCE[SRC_EV.get(r["estimate_source"], "assumed")][0])
    if np.isfinite(r.get("crew_days_needed", np.nan)):
        crew_v = f"{r['crew_days_needed']:.1f} days"
        crew_s = (f"with {c.ops.workers} people · or {int(r['workers_to_finish_in_target_days'])} people for "
                  f"{c.ops.target_finish_days} days")
    else:
        crew_v, crew_s = "–", "needs a yield estimate"
    return keynums([
        ("Area to harvest", U.fmt_area(r["area_ha"]) if np.isfinite(r["area_ha"]) else "–", area_sub, ""),
        ("Expected", U.fmt_mass(est) if np.isfinite(est) else "–", rng, SRC_EV.get(r["estimate_source"], "")),
        ("Harvest time", crew_v, crew_s, "simulated"),
    ])


def _pick_next(t: pd.DataFrame):
    for action, mode in (("Harvest candidate", "Harvest next"), ("Test-dig", "Inspect next"),
                         ("Revisit / defer", "On hold"), ("Monitor", "Nothing ready yet")):
        sub = t[t["final_action"] == action]
        if len(sub):
            return sub.iloc[0], mode
    return None, "All harvested"


def _week_chart(c, days: int = 7):
    d = c.decision
    start = c.as_of
    frame = pd.DataFrame({"date": pd.date_range(start, periods=days)})
    cal = d.calendar.copy() if d is not None and not d.calendar.empty else pd.DataFrame(columns=["date", "field", "block", "harvest_kg"])
    if not cal.empty:
        cal["Block"] = [block_label(f, b, len(c.fields)) for f, b in zip(cal["field"], cal["block"])]
        cal = cal[cal["date"] < start + pd.Timedelta(days=days)]
    off = [x for x in frame["date"] if c.ops.harvest_days_per_week < 7 and x.dayofweek >= c.ops.harvest_days_per_week]
    if cal.empty:
        return None, off
    cal["Planned"] = [c.U.mass(v) for v in cal["harvest_kg"]]
    names = list(dict.fromkeys(cal["Block"]))
    rng = [T.PLAN_RAMP[min(i * 2, 4)] for i in range(len(names))]
    base = alt.Chart(frame).mark_rule(opacity=0).encode(x=alt.X("yearmonthdate(date):O", title=None,
                                                                 axis=alt.Axis(format="%a %d", labelAngle=0)))
    bars = alt.Chart(cal).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3, size=26).encode(
        x=alt.X("yearmonthdate(date):O", title=None, axis=alt.Axis(format="%a %d", labelAngle=0)),
        y=alt.Y("Planned:Q", title=f"Planned ({c.U.mass_label}/day)"),
        color=alt.Color("Block:N", scale=alt.Scale(domain=names, range=rng)),
        tooltip=[alt.Tooltip("date:T", format="%a %b %d"), "Block", alt.Tooltip("Planned:Q", format=",.1f"), "limited_by"])
    return alt.layer(base, bars).properties(height=190), off


# --------------------------------------------------------------------------- TODAY
def today():
    c = ctx()
    header(c, "Today", "What should we do next?")
    demo_note(c)
    if c.decision is None or c.decision.table.empty:
        note("<b>Every block is harvested.</b> See Results to compare the season with the plan.")
        link("results", "Open results", ":material/fact_check:")
        return
    t = c.decision.table
    r, mode = _pick_next(t)
    status = T.GROWER.get(r["final_action"], r["final_action"])
    left, right = st.columns([5, 7], gap="large")
    with left:
        md(f"<div class='hp-hero' style='--hstat:{T.STATUS_COLOR.get(status)}'>"
           f"<div class='hp-eyebrow'>{esc(mode)}</div><div class='t'>{esc(_label(c, r))}</div>"
           f"{badge(status)}<div class='why'>{why(c, r)}</div>{crop_and_ops(c, r)}{money_numbers(c, r)}</div>")
        b1, b2 = st.columns(2)
        with b1:
            link("plan", "Harvest plan", ":material/event_note:")
        with b2:
            if status in ("Ready", "Hold"):
                link("wait", "What if I wait?", ":material/schedule:")
            else:
                link("inspect", "See test digs", ":material/search:")
    with right:
        f = S("s_area")
        layer = layer_picker("today_layer", ["readiness", "plan", "progress"], "readiness")
        field_map(c, f, layer, highlight=r["block"] if f == r["field"] else None, height=430, key="today_map")

    # ---- below: week plan, field conditions, progress
    w, fcol, p = st.columns([1.25, 1, 1], gap="large")
    with w:
        section("Crew plan · next 7 days")
        ch, off = _week_chart(c)
        if ch is None:
            note("Nothing scheduled this week — no block is ready with workable conditions.")
        else:
            chart(ch)
        md(f"<div style='font-size:12.5px;color:var(--text3)'>{c.ops.workers} people at "
           f"{c.ops.kg_per_worker_day:,.0f} kg/person/day"
           + (f" · days off: {', '.join(x.strftime('%a') for x in off)}" if off else "") + "</div>")
    with fcol:
        section("Field conditions")
        rows = []
        for fn in c.field_names:
            s_ = c.field_status.get(fn)
            bl = s_.blockers() if s_ else []
            rows.append({"status": "Hold" if bl else "Ready", "title": fn,
                         "meta": esc("; ".join(bl)) if bl else "Open — no field, crew or weather blockers",
                         "right": f"rain 48 h: {s_.rain_next_48h_mm:.0f} mm" if s_ else ""})
        readiness_rows(rows)
        link("s_weather", "Update field conditions", ":material/edit:")
    with p:
        section("Harvest progress")
        pr = c.progress.copy()
        if pr["harvested_area_ha"].sum() <= 0:
            note("No harvest recorded before this date.")
        else:
            out = []
            for _, q in pr[pr["harvested_area_ha"] > 0].iterrows():
                out.append(f"<div style='padding:7px 0;border-top:1px solid var(--border);font-size:13.5px'>"
                           f"<b>{esc(block_label(q['field'], q['block'], len(c.fields)))}</b> "
                           f"<span style='color:var(--text3)'>· {c.U.fmt_area(q['harvested_area_ha'])} of "
                           f"{c.U.fmt_area(q['area_ha'])} · last {pd.Timestamp(q['last_harvest']):%b %d}</span>"
                           f"<div class='hp-bar'><span style='width:{q['harvested_pct']:.0f}%'></span></div></div>")
            md("".join(out))
            tot = pr["harvested_area_ha"].sum() / pr["area_ha"].sum()
            md(f"<div style='font-size:12.5px;color:var(--text3);margin-top:6px'>{tot:.0%} of all mapped area harvested "
               f"· {evidence('synthetic' if c.actual_synthetic else 'observed')}</div>")

    with st.expander(f"All blocks ({len(t)})"):
        view = pd.DataFrame({"Block": [_label(c, r_) for _, r_ in t.iterrows()],
                             "Status": [T.GROWER.get(s, s) for s in t["final_action"]],
                             "U.S. No. 1": t["us1_share"],
                             f"Expected ({c.U.mass_label})": [c.U.mass(v) if np.isfinite(v) else np.nan for v in t["est_production_kg"]],
                             "Why": [why(c, r_) for _, r_ in t.iterrows()]})
        table(view, {"U.S. No. 1": st.column_config.NumberColumn(format="percent"),
                     f"Expected ({c.U.mass_label})": st.column_config.NumberColumn(format="%.1f"),
                     "Why": st.column_config.TextColumn(width="large")})


# --------------------------------------------------------------------------- INSPECT
def inspect():
    c = ctx()
    header(c, "Inspect", "Which areas should I check?")
    demo_note(c, "test digs")
    if c.decision is None:
        note("Nothing to inspect — every block is harvested.")
        return
    t = c.decision.table
    left, right = st.columns([5, 7], gap="large")
    with left:
        section("Dig to check")
        dig = t[t["final_action"] == "Test-dig"]
        readiness_rows([{"status": "Dig to check", "title": _label(c, r), "meta": why(c, r),
                         "right": f"last dig {pd.Timestamp(r['last_test_dig']):%b %d}" if pd.notna(r["last_test_dig"]) else "no digs"}
                        for _, r in dig.iterrows()])
        section("Not yet")
        ny = t[t["final_action"] == "Monitor"]
        readiness_rows([{"status": "Not yet", "title": _label(c, r), "meta": why(c, r), "right": ""}
                        for _, r in ny.iterrows()])
        st.caption("How to dig: a representative 50–100 ft row section per block, at least "
                   f"{c.rules.min_samples} samples, graded into U.S. No. 1, canner, jumbo and cull.")
        link("s_digs", "Enter test digs", ":material/edit:")
    with right:
        first = dig.iloc[0] if len(dig) else t.iloc[0]
        f = S("s_area")
        field_map(c, f, "readiness", highlight=first["block"] if f == first["field"] else None, height=420,
                  key="insp_map", show_points=False)

    if c.events.empty:
        note("No test-dig results loaded yet.")
        return
    section("Test-dig results", "Grade distribution and U.S. No. 1 share over time, per block")
    ev = c.events
    opts = list(dict.fromkeys(zip(c.records["field"], c.records["block"])))
    pick = st.selectbox("Block", opts, format_func=lambda k: block_label(k[0], k[1], len(c.fields)), key="insp_block")
    e = ev[(ev["field"] == pick[0]) & (ev["block"] == pick[1])].sort_values("date")
    g1, g2 = st.columns(2, gap="large")
    gl = e.melt(id_vars=["date"], value_vars=[f"{x}_kg_ha" for x in GRADES], var_name="g", value_name="kg_ha")
    gl["Grade"] = gl["g"].str.replace("_kg_ha", "").map(GRADE_LABELS)
    gl["Yield"] = [c.U.yld(v) for v in gl["kg_ha"]]
    with g1:
        chart(alt.Chart(gl).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3, size=28).encode(
            x=alt.X("yearmonthdate(date):O", title=None, axis=alt.Axis(format="%b %d", labelAngle=0)),
            y=alt.Y("Yield:Q", stack="zero", title=f"Root yield by grade ({c.U.yield_label})"),
            color=alt.Color("Grade:N", scale=alt.Scale(domain=list(T.GRADE_COLORS), range=list(T.GRADE_COLORS.values()))),
            order=alt.Order("g:N"),
            tooltip=[alt.Tooltip("date:T", format="%b %d"), "Grade", alt.Tooltip("Yield:Q", format=",.1f")]).properties(height=240))
    with g2:
        sh = pd.DataFrame({"date": e["date"], "share": e["us1_share"], "lo": e["us1_share_lo"], "hi": e["us1_share_hi"]})
        tgt = pd.DataFrame({"y": [c.rules.target_us1_share]})
        chart(alt.layer(
            alt.Chart(sh).mark_rule(strokeWidth=2, color=T.COLOR["text3"]).encode(x="date:T", y="lo:Q", y2="hi:Q"),
            alt.Chart(sh).mark_line(color=T.COLOR["ready"], strokeWidth=2).encode(x="date:T", y="share:Q"),
            alt.Chart(sh).mark_point(filled=True, size=70, color=T.COLOR["text"]).encode(
                x=alt.X("date:T", title=None, axis=alt.Axis(format="%b %d")),
                y=alt.Y("share:Q", title="U.S. No. 1 share", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, 1])),
                tooltip=[alt.Tooltip("date:T", format="%b %d"), alt.Tooltip("share:Q", format=".0%"),
                         alt.Tooltip("lo:Q", format=".0%", title="low"), alt.Tooltip("hi:Q", format=".0%", title="high")]),
            alt.Chart(tgt).mark_rule(strokeDash=[5, 4], color=T.COLOR["accent"]).encode(y="y:Q"),
        ).properties(height=240))
        st.caption(f"Dots: measured (90% range). Dashed red line: your {c.rules.target_us1_share:.0%} target.")


# --------------------------------------------------------------------------- HARVEST PLAN
def plan():
    c = ctx()
    header(c, "Harvest plan", "Which areas, how much, and how many people?")
    demo_note(c)
    if c.decision is None:
        note("Every block is harvested.")
        return
    d = c.decision
    t = d.table
    ans = d.answers()
    h = t[t["final_action"] == "Harvest candidate"]
    finish = d.calendar["date"].max() if not d.calendar.empty else None
    lo = h["est_production_lo_kg"].sum(min_count=1)
    hi = h["est_production_hi_kg"].sum(min_count=1)
    md("<div class='hp-card' style='margin-bottom:12px'>" + keynums([
        ("Blocks to harvest", f"{len(h)}", ", ".join(_label(c, r) for _, r in h.iterrows()) or "none ready", ""),
        ("Area · expected", f"{c.U.fmt_area(ans['harvest_area_ha'])} · {c.U.fmt_mass(ans['harvest_kg'])}",
         f"range {c.U.fmt_mass(lo)}–{c.U.fmt_mass(hi)}" if pd.notna(lo) and pd.notna(hi) else "", "predicted"),
        ("People and days", f"{ans['worker_days']:,.0f} worker-days",
         f"{c.ops.workers} people · {ans['calendar_days']} harvest days"
         + (f" · done {finish:%a %b %d}" if finish is not None else ""), "simulated"),
    ]) + "</div>")
    if ans["unfinished"]:
        note(f"<b>Not finished within the {c.ops.horizon_days}-day planning horizon:</b> {esc(', '.join(ans['unfinished']))}. "
             "Add people or equipment in Farm setup, or extend the horizon.", "alert")

    left, right = st.columns([7, 5], gap="large")
    with left:
        first = h.iloc[0] if len(h) else t.iloc[0]
        f = S("s_area")
        layer = layer_picker("plan_layer", ["plan", "readiness", "progress"], "plan")
        field_map(c, f, layer, highlight=first["block"] if f == first["field"] else None, height=440, key="plan_map")
    with right:
        section("Order of work", "Change the priority or the action; the calendar follows your decision")
        prev = st.session_state.get("overrides")
        base = t[["field", "block", "final_action", "us1_share", "est_production_kg", "rank"]].copy()
        base = base.sort_values("rank")
        ov = prev if prev is not None and not prev.empty else pd.DataFrame(columns=["field", "block", "grower_priority", "grower_action", "grower_note"])
        base = base.merge(ov, on=["field", "block"], how="left")
        shown = pd.DataFrame({"field": base["field"], "block": base["block"],
                              "Block": [block_label(f_, b, len(c.fields)) for f_, b in zip(base["field"], base["block"])],
                              "Suggested": [T.GROWER.get(s, s) for s in base["final_action"]],
                              "U.S. No. 1": base["us1_share"],
                              "Priority": pd.to_numeric(base["grower_priority"], errors="coerce"),
                              "Your action": base["grower_action"].fillna(decision.GROWER_ACTIONS[0]).astype(str),
                              "Note": base["grower_note"].fillna("").astype(str)})
        ed = st.data_editor(shown, hide_index=True, width="stretch", key="plan_editor",
                            column_order=["Block", "Suggested", "U.S. No. 1", "Priority", "Your action", "Note"],
                            disabled=["Block", "Suggested", "U.S. No. 1"],
                            column_config={"U.S. No. 1": st.column_config.NumberColumn(format="percent", width="small"),
                                           "Priority": st.column_config.NumberColumn(min_value=1, step=1, width="small"),
                                           "Your action": st.column_config.SelectboxColumn(options=decision.GROWER_ACTIONS),
                                           "Note": st.column_config.TextColumn(width="medium")})
        new_ov = pd.DataFrame({"field": ed["field"], "block": ed["block"], "grower_priority": ed["Priority"],
                               "grower_action": ed["Your action"], "grower_note": ed["Note"]})
        if prev is None or not new_ov.reset_index(drop=True).equals(prev.reset_index(drop=True) if prev is not None else None):
            st.session_state["overrides"] = new_ov
            if prev is not None:
                st.rerun()
        section("What limits each day")
        cons = d.constraints
        top = cons["limited_by"].iat[0] if not cons.empty else ""
        o = c.ops
        kg_ha = float(h["est_marketable_kg_ha"].iat[0]) if len(h) else np.nan
        tiles([
            ("Crew", f"{c.U.fmt_mass(o.picking_kg_day)}/day", f"{o.workers} people", top.startswith("picking")),
            ("Digger", f"{c.U.fmt_area(o.dig_ha_day)}/day" if o.dig_ha_day else "not limiting",
             f"≈ {c.U.fmt_mass(o.dig_ha_day * kg_ha)}/day here" if o.dig_ha_day and np.isfinite(kg_ha) else "set in Crew & equipment",
             top.startswith("digging")),
            ("Hauling", f"{c.U.fmt_mass(o.haul_kg_per_day)}/day" if o.haul_kg_per_day else "not limiting", "", top.startswith("hauling")),
            ("Curing & storage", f"{c.U.fmt_mass(o.curing_intake_kg_per_day)}/day" if o.curing_intake_kg_per_day else "not limiting",
             f"space left {c.U.fmt_mass(o.storage_remaining_kg)}" if o.storage_remaining_kg else "", top.startswith("curing") or top.startswith("storage")),
        ])
        st.write("")
        r1, r2 = st.columns(2)
        if r1.button("Record this plan", type="primary", key="rec_plan", width="stretch"):
            snap = decisions_log.snapshot(t, d.block_plan, c.as_of, c.digs_synthetic)
            try:
                decisions_log.append(LOG_PATH, snap)
                st.toast(f"Plan {snap['plan_id'].iat[0]} recorded")
                st.success(f"Recorded plan {snap['plan_id'].iat[0]} ({len(snap)} blocks).")
            except OSError as exc:
                st.warning(f"Could not write the log file ({exc}); kept for this session.")
            st.session_state["session_log"] = pd.concat([st.session_state.get("session_log", pd.DataFrame()), snap],
                                                        ignore_index=True)
        r2.download_button("Download decision log", c.log.to_csv(index=False).encode(), "decision_log.csv",
                           "text/csv", disabled=c.log.empty, width="stretch")

    section("Calendar")
    cal = d.calendar
    if cal.empty:
        note("Nothing scheduled: no block is ready with workable conditions, or no yield estimate is available.")
    else:
        cd = cal.copy()
        cd["Block"] = [block_label(f_, b, len(c.fields)) for f_, b in zip(cd["field"], cd["block"])]
        cd["Planned"] = [c.U.mass(v) for v in cd["harvest_kg"]]
        names = list(dict.fromkeys(cd["Block"]))
        chart(alt.Chart(cd).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            x=alt.X("yearmonthdate(date):O", title=None, axis=alt.Axis(format="%a %b %d", labelAngle=0)),
            y=alt.Y("Planned:Q", stack="zero", title=f"Planned harvest ({c.U.mass_label}/day)"),
            color=alt.Color("Block:N", scale=alt.Scale(domain=names, range=[T.PLAN_RAMP[min(i * 2, 4)] for i in range(len(names))])),
            tooltip=[alt.Tooltip("date:T", format="%a %b %d"), "Block", alt.Tooltip("Planned:Q", format=",.1f"),
                     alt.Tooltip("limited_by", title="limited by")]).properties(height=220))
        bp = d.block_plan
        table(pd.DataFrame({"Block": [block_label(f_, b, len(c.fields)) for f_, b in zip(bp["field"], bp["block"])],
                            "Start": bp["planned_start"], "End": bp["planned_end"],
                            f"Planned ({c.U.mass_label})": [c.U.mass(v) for v in bp["planned_kg"]],
                            f"Area ({c.U.area_label})": [c.U.area(v) for v in bp["planned_area_ha"]],
                            "Note": bp["note"].fillna("")}),
              {"Start": st.column_config.DateColumn(format="ddd MMM D"), "End": st.column_config.DateColumn(format="ddd MMM D"),
               f"Planned ({c.U.mass_label})": st.column_config.NumberColumn(format="%.1f"),
               f"Area ({c.U.area_label})": st.column_config.NumberColumn(format="%.2f")})

    with st.expander("Block details"):
        opts = list(zip(t["field"], t["block"]))
        k = st.selectbox("Block", opts, format_func=lambda x: block_label(x[0], x[1], len(c.fields)), key="plan_detail")
        block_panel(c, *k)


def block_panel(c, f: str, b: str) -> None:
    t = c.decision.table
    r = t[(t["field"] == f) & (t["block"] == b)].iloc[0]
    s = T.GROWER.get(r["final_action"], r["final_action"])
    md(f"<div class='hp-card'>{badge(s)} <span style='color:var(--text3);font-size:13px'>"
       f"{'your decision' if r['decided_by'] == 'grower' else 'recommended'}</span>"
       f"<div class='why' style='margin:8px 0;color:var(--text2)'>{why(c, r)}</div>{crop_and_ops(c, r)}{money_numbers(c, r)}"
       f"<div style='font-size:12.5px;color:var(--text3);margin-top:10px'>Yield estimate: {esc(r['estimate_source'])} · "
       f"{esc(r['growth_model'])}</div></div>")
    from harvestplanner.decision import zone_summary
    z = zone_summary(c.cells_blocks[f], f, b, c.ops.kg_per_worker_day)
    if not z.empty:
        st.caption("Yield zones inside this block (from the estimated yield map — useful for digger passes, not for readiness)")
        table(pd.DataFrame({"Zone": z["subarea_id"].str.replace(f + "_", "", regex=False), "Class": z["yield_class_label"],
                            f"Area ({c.U.area_label})": [c.U.area(v) for v in z["area_ha"]],
                            f"Mapped yield ({c.U.yield_label})": [c.U.yld(v) for v in z["mapped_kg_ha"]]}).head(8),
              {f"Area ({c.U.area_label})": st.column_config.NumberColumn(format="%.2f"),
               f"Mapped yield ({c.U.yield_label})": st.column_config.NumberColumn(format="%.1f")})


# --------------------------------------------------------------------------- WHAT IF I WAIT
def wait():
    c = ctx()
    header(c, "What if I wait?", "What happens if harvesting is postponed?")
    demo_note(c)
    if c.decision is None:
        note("Every block is harvested.")
        return
    t = c.decision.table
    dug = t[t["last_test_dig"].notna()]
    if dug.empty:
        note("This needs at least one test dig in a block: without a measured starting point there is nothing to "
             "project. The yield map is not used here.")
        link("s_digs", "Enter test digs", ":material/edit:")
        return
    order = dug.sort_values("final_priority")
    opts = list(zip(order["field"], order["block"]))
    a, b = st.columns([2, 3])
    k = a.selectbox("Block", opts, format_func=lambda x: f"{block_label(x[0], x[1], len(c.fields))} — "
                    f"{T.GROWER.get(t[(t['field'] == x[0]) & (t['block'] == x[1])]['final_action'].iat[0], '')}",
                    key="wait_block")
    delays = b.pills("Compare starting later by (days)", [2, 3, 5, 7, 10, 14], selection_mode="multi",
                     default=[3, 7, 14], key="wait_delays")
    delays = [0] + sorted(delays or [3, 7])
    try:
        sc = decision.postpone_scenario(c.decision, k[0], k[1], delays)
    except Exception as exc:
        note(f"Could not build the scenario: {esc(exc)}", "alert")
        return
    src = sc.attrs["source"]
    if src == "none":
        note("No growth estimate is possible for this block yet.")
        return
    evk = "predicted" if src == "calibrated" else "literature"
    if src == "literature":
        note("<b>Textbook range, not a prediction.</b> This block's digs cannot support a growth curve yet (fewer than "
             "3 dated digs with a planting date), so extra root mass uses published bulking rates "
             f"({sc.attrs['literature_rates']['low']:.0f}–{sc.attrs['literature_rates']['high']:.0f} kg/ha/day; Lowe & "
             "Wilson 1974; UGA B-1489 plant populations) added to the last measured value. Grade changes are straight-line "
             "trends of the digs.", "alert")
    U = c.U
    now = sc.iloc[0]
    sel = st.select_slider("Compare harvesting now with waiting", options=list(sc["delay_days"])[1:],
                           value=list(sc["delay_days"])[min(2, len(sc) - 1)] if len(sc) > 2 else list(sc["delay_days"])[-1],
                           format_func=lambda v: f"{v} days", key="wait_pick")
    later = sc[sc["delay_days"] == sel].iloc[0]

    def cell(v, fmt):
        return "–" if v is None or (isinstance(v, float) and not np.isfinite(v)) or pd.isna(v) else fmt(v)

    rows = [("Starts", cell(now["start"], lambda x: f"{x:%a %b %d}"), cell(later["start"], lambda x: f"{x:%a %b %d}")),
            ("Expected marketable yield", cell(now["est_kg_ha"], U.fmt_yield), cell(later["est_kg_ha"], U.fmt_yield)),
            ("Range", f"{cell(now['est_kg_ha_lo'], U.fmt_yield)}–{cell(now['est_kg_ha_hi'], U.fmt_yield)}",
             f"{cell(later['est_kg_ha_lo'], U.fmt_yield)}–{cell(later['est_kg_ha_hi'], U.fmt_yield)}"),
            ("Expected from the block", cell(now["block_kg"], U.fmt_mass),
             cell(later["block_kg"], U.fmt_mass) + f" <span style='color:var(--text3)'>(+{U.fmt_mass(later['extra_kg_vs_now'])})</span>"
             if np.isfinite(later["extra_kg_vs_now"]) else "–"),
            ("U.S. No. 1 share (trend)", _pct(now["us1_share"]), _pct(later["us1_share"])),
            ("Jumbo share (trend)", _pct(now["jumbo_share"]),
             _pct(later["jumbo_share"]) + (" <b style='color:var(--accent)'>over your limit</b>" if later["jumbo_over_limit"] else "")),
            ("Worker-days for the block", cell(now["block_worker_days"], lambda x: f"{x:,.0f}"),
             cell(later["block_worker_days"], lambda x: f"{x:,.0f}")),
            ("Block finished", cell(now["block_finish"], lambda x: f"{x:%a %b %d}"), cell(later["block_finish"], lambda x: f"{x:%a %b %d}")),
            ("Whole plan finished", cell(now["all_finish"], lambda x: f"{x:%a %b %d}"),
             cell(later["all_finish"], lambda x: f"{x:%a %b %d}") + (f" <span style='color:var(--text3)'>({later['all_finish_shift_days']:+.0f} d)</span>" if pd.notna(later["all_finish_shift_days"]) else "")),
            ("Rain days in the first week", f"{int(now['rain_days_first_week'])}", f"{int(later['rain_days_first_week'])}")]
    left, right = st.columns([1, 1], gap="large")
    with left:
        md("<div class='hp-card'><div class='hp-cmp'>"
           f"<div class='h'></div><div class='h'>Start now</div><div class='h'>Wait {sel} days</div>"
           + "".join(f"<div>{esc(a_)}</div><div class='v'>{b_}</div><div class='v'>{c_}</div>" for a_, b_, c_ in rows)
           + f"</div><div style='margin-top:10px'>{evidence(evk)} {evidence('simulated')}</div></div>")
        if not now["block_in_plan"]:
            st.caption("This block is not recommended for harvest now; the comparison assumes you decide to harvest it.")
    with right:
        g = sc.copy()
        g["y"] = [U.yld(v) for v in g["est_kg_ha"]]
        g["lo"] = [U.yld(v) for v in g["est_kg_ha_lo"]]
        g["hi"] = [U.yld(v) for v in g["est_kg_ha_hi"]]
        col = T.COLOR["ready"] if src == "calibrated" else T.COLOR["text3"]
        dash = [] if src == "calibrated" else [2, 3]
        chart(alt.layer(
            alt.Chart(g).mark_area(opacity=0.18, color=col).encode(x="delay_days:Q", y="lo:Q", y2="hi:Q"),
            alt.Chart(g).mark_line(color=col, strokeWidth=2.5, strokeDash=dash, point=True).encode(
                x=alt.X("delay_days:Q", title="Days of waiting", axis=alt.Axis(tickMinStep=1)),
                y=alt.Y("y:Q", title=f"Expected marketable yield ({U.yield_label})", scale=alt.Scale(zero=False)),
                tooltip=[alt.Tooltip("delay_days:Q", title="wait (days)"), alt.Tooltip("y:Q", format=",.1f", title="expected"),
                         alt.Tooltip("lo:Q", format=",.1f", title="low"), alt.Tooltip("hi:Q", format=",.1f", title="high")]),
        ).properties(height=210))
        gs = sc.melt(id_vars=["delay_days"], value_vars=["us1_share", "jumbo_share"], var_name="g", value_name="share")
        gs["Grade"] = gs["g"].map({"us1_share": "U.S. No. 1", "jumbo_share": "Jumbo"})
        chart(alt.layer(
            alt.Chart(gs).mark_line(strokeWidth=2, point=True).encode(
                x=alt.X("delay_days:Q", title="Days of waiting", axis=alt.Axis(tickMinStep=1)),
                y=alt.Y("share:Q", title="Share of root weight (trend)", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, 1])),
                color=alt.Color("Grade:N", scale=alt.Scale(domain=["U.S. No. 1", "Jumbo"], range=[T.COLOR["ready"], T.COLOR["hold"]])),
                tooltip=["Grade", alt.Tooltip("share:Q", format=".0%"), "delay_days"]),
            alt.Chart(pd.DataFrame({"y": [c.rules.max_jumbo_share]})).mark_rule(strokeDash=[5, 4], color=T.COLOR["hold"]).encode(y="y:Q"),
        ).properties(height=170))
        st.caption(f"Dashed orange line: your jumbo limit ({c.rules.max_jumbo_share:.0%}). Grade lines extend the trend of the "
                   "test digs in a straight line — check them with a new dig before relying on them.")
    section("Effect on the whole schedule")
    table(pd.DataFrame({"Wait (days)": sc["delay_days"], "Block starts": sc["start"], "Block finished": sc["block_finish"],
                        "Whole plan finished": sc["all_finish"], "Harvest days": sc["harvest_days"],
                        f"Extra from block ({U.mass_label})": [U.mass(v) if np.isfinite(v) else np.nan for v in sc["extra_kg_vs_now"]],
                        "Extra worker-days": sc["extra_worker_days_vs_now"]}),
          {"Block starts": st.column_config.DateColumn(format="ddd MMM D"), "Block finished": st.column_config.DateColumn(format="ddd MMM D"),
           "Whole plan finished": st.column_config.DateColumn(format="ddd MMM D"),
           f"Extra from block ({U.mass_label})": st.column_config.NumberColumn(format="%.1f"),
           "Extra worker-days": st.column_config.NumberColumn(format="%.0f")})
    note("Not modelled: field losses, weather damage, disease, prices, curing and storage quality. Extra root mass is "
         "only valuable if the grades and the market can use it.")


# --------------------------------------------------------------------------- RESULTS
def results():
    c = ctx()
    header(c, "Results", "How did the harvest compare with the plan?")
    if c.actual.empty:
        note("No harvest records yet. Record what was harvested — date, area, weight by grade, crew and hours.")
        link("s_records", "Add harvest records", ":material/edit:")
        return
    demo_note(c, "harvest records")
    d = c.done
    later = len(c.actual) - len(d)
    if later:
        st.caption(f"Showing harvests before {c.as_of:%b %d}. {later} later record(s) are not counted yet — move "
                   "“Situation as of” forward to include them.")
    if d.empty:
        note("No harvest recorded before this date.")
        return
    U = c.U
    prod = A.productivity_summary(d, c.ops.hours_per_day)
    gs = d[[f"{g}_kg" for g in GRADES]].sum()
    evk = "synthetic" if c.actual_synthetic else "observed"
    md("<div class='hp-card' style='margin-bottom:12px'>" + keynums([
        ("Harvested", U.fmt_mass(d["total_kg"].sum()), f"on {U.fmt_area(d['area_ha'].sum())} · {len(d)} records", evk),
        ("Labour", f"{prod['kg_per_worker_hour']:,.0f} kg/worker-hour" if prod else "–",
         f"≈ {prod['kg_per_worker_day_equiv']:,.0f} kg/person/day (plan assumes {c.ops.kg_per_worker_day:,.0f})" if prod else "crew × hours not recorded", evk),
        ("U.S. No. 1", f"{gs['us1_kg'] / gs.sum():.0%}" if gs.sum() else "–",
         f"jumbo {gs['jumbo_kg'] / gs.sum():.0%} · cull {gs['cull_kg'] / gs.sum():.0%}" if gs.sum() else "", evk),
    ]) + "</div>")
    if prod and not c.actual_synthetic:
        if st.button(f"Plan with the measured rate ({prod['kg_per_worker_day_equiv']:,.0f} kg/person/day)", key="use_rate"):
            st.session_state["s_kg_pw"] = float(round(prod["kg_per_worker_day_equiv"], -1))
            st.rerun()
    section("Compared with the recorded plan")
    opts = ["Latest recorded plan"] if not c.log.empty else ["Current recommendation (not recorded)"]
    if not c.log.empty:
        meta = c.log.drop_duplicates("plan_id")[["plan_id", "recorded_at", "as_of"]].sort_values("recorded_at", ascending=False)
        opts += [f"{r.plan_id} · recorded {r.recorded_at} · as of {r.as_of}" for r in meta.itertuples()]
    st.selectbox("Plan", opts, key="s_cmp_plan")
    cmp_ = c.comparison
    if c.log.empty:
        st.caption("No plan has been recorded yet, so the comparison uses today's recommendation. Record the plan on "
                   "the Harvest plan page before harvesting to compare like with like.")
    if cmp_.empty:
        note("No comparison available.")
    else:
        view = pd.DataFrame({
            "Block": [block_label(f_, b, len(c.fields)) for f_, b in zip(cmp_["field"], cmp_["block"])],
            "Plan said": [T.GROWER.get(x, x) if isinstance(x, str) else "not in plan" for x in cmp_.get("final_action", pd.Series([None] * len(cmp_)))],
            "Start vs plan (days)": cmp_.get("start_vs_plan_days"),
            f"Actual ({U.yield_label})": [U.yld(v) if np.isfinite(v) else np.nan for v in cmp_.get("actual_marketable_kg_ha", pd.Series(np.nan, index=cmp_.index))],
            f"Estimated ({U.yield_label})": [U.yld(float(v)) if pd.notna(v) else np.nan for v in pd.to_numeric(cmp_.get("est_marketable_kg_ha", pd.Series(np.nan, index=cmp_.index)), errors="coerce")],
            "Estimate error": cmp_.get("estimate_error_pct"),
            "Labour vs plan": cmp_.get("labour_vs_plan_pct"),
            "kg / worker-hour": cmp_.get("kg_per_worker_hour"),
            "U.S. No. 1 vs last dig (pts)": cmp_.get("us1_share_vs_last_dig_pts")})
        view = view.dropna(axis=1, how="all")
        table(view, {"Start vs plan (days)": st.column_config.NumberColumn(format="%+d"),
                     f"Actual ({U.yield_label})": st.column_config.NumberColumn(format="%.1f"),
                     f"Estimated ({U.yield_label})": st.column_config.NumberColumn(format="%.1f"),
                     "Estimate error": st.column_config.NumberColumn(format="%+.0f%%"),
                     "Labour vs plan": st.column_config.NumberColumn(format="%+.0f%%"),
                     "kg / worker-hour": st.column_config.NumberColumn(format="%.0f"),
                     "U.S. No. 1 vs last dig (pts)": st.column_config.NumberColumn(format="%+.1f")})
        st.caption("Estimate error above zero means the plan expected more than was harvested. Labour is compared for the "
                   "area actually harvested. These are measured differences — not proof that one way of harvesting is better.")
    perf = A.block_performance(d)
    gl = perf.melt(id_vars=["field", "block"], value_vars=[f"{g}_share" for g in GRADES], var_name="g", value_name="share")
    gl["Grade"] = gl["g"].str.replace("_share", "").map(GRADE_LABELS)
    gl["Block"] = [block_label(f_, b, len(c.fields)) for f_, b in zip(gl["field"], gl["block"])]
    l, r = st.columns(2, gap="large")
    with l:
        section("Grades harvested")
        chart(alt.Chart(gl).mark_bar(size=22).encode(
            y=alt.Y("Block:N", title=None), x=alt.X("share:Q", stack="normalize", title=None, axis=alt.Axis(format="%")),
            color=alt.Color("Grade:N", scale=alt.Scale(domain=list(T.GRADE_COLORS), range=list(T.GRADE_COLORS.values()))),
            order=alt.Order("g:N"), tooltip=["Block", "Grade", alt.Tooltip("share:Q", format=".0%")]).properties(height=40 + 34 * len(perf)))
    with r:
        section("Progressive vs conventional")
        tm, verdict = A.method_comparison(d)
        note(esc(verdict))
        if not tm.empty:
            table(tm)
    with st.expander("All harvest records"):
        table(pd.DataFrame({"Date": d["harvest_date"], "Block": [block_label(f_, b, len(c.fields)) for f_, b in zip(d["field"], d["block"])],
                            f"Area ({U.area_label})": [U.area(v) for v in d["area_ha"]],
                            f"Harvested ({U.mass_label})": [U.mass(v) for v in d["total_kg"]],
                            "Crew": d["crew_size"], "Worker-hours": d["worker_hours"], "Equipment": d["equipment"],
                            "Delay (h)": d["delay_hours"], "Reason": d["delay_reason"]}),
              {"Date": st.column_config.DateColumn(format="ddd MMM D"),
               f"Area ({U.area_label})": st.column_config.NumberColumn(format="%.2f"),
               f"Harvested ({U.mass_label})": st.column_config.NumberColumn(format="%.1f")})


# --------------------------------------------------------------------------- REPORTS
def reports():
    c = ctx()
    header(c, "Reports", "Print or send the plan and the results")
    a, b = st.columns(2, gap="large")
    with a:
        md("<div class='hp-card'><div class='hp-eyebrow'>For the grower</div><div style='font-size:18px;font-weight:650;margin:4px 0'>"
           "Harvest decision report</div><div style='color:var(--text2);font-size:14px'>What to harvest next, where to dig, "
           "area and production, people and days, constraints, and how the harvest compared with the plan.</div></div>")
        notes = st.text_area("Notes for the grower (optional)", key="rep_notes", height=90)
        if st.button("Build decision report", type="primary", key="rep_l2", disabled=c.decision is None):
            d = c.decision
            st.session_state["pdf"] = (f"harvest_decisions_{c.as_of:%Y%m%d}.pdf", build_decision_report(
                d.table, d.calendar, d.block_plan, d.constraints, d.answers(), c.ops, c.rules, c.as_of, c.U,
                c.cells_blocks, c.digs_synthetic, c.comparison, c.actual_synthetic, S("s_farm") or "", "", notes))
    with b:
        md("<div class='hp-card'><div class='hp-eyebrow'>For Extension and research</div><div style='font-size:18px;font-weight:650;margin:4px 0'>"
           "Yield-map field report</div><div style='color:var(--text2);font-size:14px'>The retrospective map demonstration "
           "for one field: yield map, priority zones, crew scenario and the textbook bulking range.</div></div>")
        rf = S("s_area")
        st.caption(f"Area: {rf} (change it at the top of the page)")
        if st.button("Build field report", key="rep_l1"):
            st.session_state["pdf"] = (f"{rf}_field_report.pdf", build_field_report(
                c.res, rf, c.U, c.decision.table if c.decision is not None else None, c.digs_synthetic,
                S("s_farm") or "", "", ""))
    if "pdf" in st.session_state:
        name, pdf = st.session_state["pdf"]
        st.download_button(f"Download {name}", pdf, name, "application/pdf", type="primary", key="rep_dl")
