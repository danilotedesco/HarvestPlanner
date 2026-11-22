"""Harvest-scenario charts (v0.8.0): one data preparation, two renderers.

* ``*_chart``  -> interactive Altair / Vega-Lite chart for the screens (hover shows exact values);
* ``*_figure`` -> matplotlib figure with the same encodings and colours for the PDF reports.

Inputs are scenario results: dicts with ``name``, ``idx`` (0-3) and ``plan`` - the output of
``harvestplanner.sequence.plan`` - so screens, charts and reports show the same numbers.
Colours: zones keep their map colours (timeline); scenarios use ``theme.SCENARIO_COLORS``.
"""
from __future__ import annotations

from datetime import timedelta
from typing import List

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from harvestplanner import sequence as Q  # noqa: E402

from . import theme as T  # noqa: E402

WAIT_GREY = T.WAITING_COLOR


# --------------------------------------------------------------------------- data
def zone_rows(results: List[dict]) -> pd.DataFrame:
    """One row per scenario and zone with everything the charts and tables show."""
    rows = []
    for r in results:
        sb = r["plan"]["blocks"]
        zones = sorted(sb["block"])
        start = pd.Timestamp(r["plan"]["cells"].attrs["dates"][0])
        for _, z in sb.iterrows():
            rows.append({"scenario": r["name"], "idx": r["idx"], "zone": z["block"], "position": int(z["position"]),
                         "condition": z["scenario"], "plan_start": start,
                         "start": pd.Timestamp(z["start_date"]), "finish": pd.Timestamp(z["finish_date"]),
                         "end": pd.Timestamp(z["finish_date"]) + timedelta(days=1),
                         "working_days": float(z["crew_days"]), "days_to_start": float(z["days_to_start"]),
                         "days_in_field": float(z["wait_days"]), "production_t": z["production_kg"] / 1000,
                         "boxes": float(z["boxes"]),
                         "extra_low_t": z["extra_kg_low"] / 1000, "extra_central_t": z["extra_kg_central"] / 1000,
                         "extra_high_t": z["extra_kg_high"] / 1000,
                         "zone_color": T.block_color(z["block"], zones),
                         "scen_color": T.SCENARIO_COLORS[r["idx"] % len(T.SCENARIO_COLORS)]})
    return pd.DataFrame(rows)


def _fmt_dates(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    for c in ("start", "finish", "end", "plan_start"):
        d[c + "_s"] = d[c].dt.strftime("%a %b %d")
    d["start_iso"], d["end_iso"], d["plan_iso"] = (d["start"].dt.strftime("%Y-%m-%d"),
                                                     d["end"].dt.strftime("%Y-%m-%d"),
                                                     d["plan_start"].dt.strftime("%Y-%m-%d"))
    d["label"] = [f"{p}. {z}" for p, z in zip(d["position"], d["zone"])]
    d["extra_s"] = [("none (Ready)" if c == Q.READY else f"+{m:,.1f} t ({lo:,.1f}–{hi:,.1f})")
                    for c, lo, m, hi in zip(d["condition"], d["extra_low_t"], d["extra_central_t"], d["extra_high_t"])]
    return d


# --------------------------------------------------------------------------- interactive (Altair)
def timeline_chart(results: List[dict], width_px: int = 690):
    import altair as alt
    d = _fmt_dates(zone_rows(results))
    x0, x1 = d["plan_start"].min(), d["end"].max() + timedelta(days=9)
    xs = alt.Scale(domain=[x0.strftime("%Y-%m-%d"), x1.strftime("%Y-%m-%d")])
    zones = sorted(d["zone"].unique())
    color = alt.Color("zone:N", scale=alt.Scale(domain=zones, range=[T.block_color(z, zones) for z in zones]),
                      legend=None)
    tip = [alt.Tooltip("scenario:N", title="Scenario"), alt.Tooltip("zone:N", title="Zone"),
           alt.Tooltip("condition:N", title="Crop condition (assumed)"),
           alt.Tooltip("start_s:N", title="Harvest starts"), alt.Tooltip("finish_s:N", title="Harvest finishes"),
           alt.Tooltip("working_days:Q", title="Working days", format=".1f"),
           alt.Tooltip("days_to_start:Q", title="Days until harvesting starts", format=".0f"),
           alt.Tooltip("days_in_field:Q", title="Average days in the field before harvest", format=".0f")]
    panels = []
    for name, g in d.groupby("idx", sort=True):
        g = g.sort_values("position")
        h = 30 * len(g) + 10
        y = alt.Y("label:N", sort=list(g["label"]), title=None,
                  axis=alt.Axis(labelFontSize=13, labelFontWeight=600, labelColor=T.COLOR["text"], ticks=False,
                                domain=False, labelPadding=8))
        base = alt.Chart(g).encode(y=y)
        wait = base.mark_bar(color=WAIT_GREY, height=18, cornerRadius=3).encode(
            x=alt.X("plan_iso:T", scale=xs, title=None), x2="start_iso:T", tooltip=tip)
        work = base.mark_bar(height=18, cornerRadius=3).encode(
            x=alt.X("start_iso:T", scale=xs, title=None,
                    axis=alt.Axis(format="%b %d", labelFontSize=12, grid=True, tickCount=8)),
            x2="end_iso:T", color=color, tooltip=tip)
        txt = base.mark_text(align="left", dx=6, fontSize=12, color=T.COLOR["text2"]).encode(
            x="end_iso:T", text=alt.Text("finish_s:N"))
        props = {"height": h, "width": width_px}
        if g["scenario"].iloc[0]:
            props["title"] = alt.TitleParams(g["scenario"].iloc[0], anchor="start", fontSize=14, fontWeight=600,
                                             color=T.SCENARIO_COLORS[int(name) % 4], offset=6)
        panels.append(alt.layer(wait, work, txt).properties(**props))
    return alt.vconcat(*panels, spacing=14)


def waiting_chart(results: List[dict]):
    import altair as alt
    d = _fmt_dates(zone_rows(results))
    names = list(dict.fromkeys(d.sort_values("idx")["scenario"]))
    cols = [T.SCENARIO_COLORS[i % 4] for i in sorted(d["idx"].unique())]
    tip = [alt.Tooltip("scenario:N", title="Scenario"), alt.Tooltip("zone:N", title="Zone"),
           alt.Tooltip("position:Q", title="Harvest order"),
           alt.Tooltip("days_to_start:Q", title="Days until harvesting starts", format=".0f"),
           alt.Tooltip("days_in_field:Q", title="Average days in the field before harvest", format=".1f"),
           alt.Tooltip("condition:N", title="Crop condition (assumed)")]
    base = alt.Chart(d).encode(x=alt.X("zone:N", title=None, axis=alt.Axis(labelAngle=0, labelFontSize=13,
                                                                            labelFontWeight=600)),
                               xOffset=alt.XOffset("scenario:N", sort=names))
    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, width={"band": 0.95}).encode(
        y=alt.Y("days_in_field:Q", title="Average days in the field before harvest"),
        color=alt.Color("scenario:N", sort=names, scale=alt.Scale(domain=names, range=cols),
                        legend=alt.Legend(orient="top", direction="vertical", title=None, labelFontSize=12.5, labelLimit=0)),
        tooltip=tip)
    lab = base.mark_text(dy=-7, fontSize=11.5, color=T.COLOR["text2"]).encode(
        y="days_in_field:Q", text=alt.Text("days_in_field:Q", format=".0f"))
    return alt.layer(bars, lab).properties(height=300, width="container")


def extra_chart(results: List[dict]):
    import altair as alt
    d = _fmt_dates(zone_rows(results))
    names = list(dict.fromkeys(d.sort_values("idx")["scenario"]))
    cols = [T.SCENARIO_COLORS[i % 4] for i in sorted(d["idx"].unique())]
    tip = [alt.Tooltip("scenario:N", title="Scenario"), alt.Tooltip("zone:N", title="Zone"),
           alt.Tooltip("condition:N", title="Crop condition (assumed)"),
           alt.Tooltip("extra_central_t:Q", title="Central (t)", format=",.1f"),
           alt.Tooltip("extra_low_t:Q", title="Low (t)", format=",.1f"),
           alt.Tooltip("extra_high_t:Q", title="High (t)", format=",.1f"),
           alt.Tooltip("production_t:Q", title="Estimated production at inspection (t)", format=",.1f")]
    base = alt.Chart(d).encode(x=alt.X("zone:N", title=None, axis=alt.Axis(labelAngle=0, labelFontSize=13,
                                                                            labelFontWeight=600)),
                               xOffset=alt.XOffset("scenario:N", sort=names))
    bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, width={"band": 0.95}).encode(
        y=alt.Y("extra_central_t:Q", title="Possible extra roots while waiting (t)"),
        color=alt.Color("scenario:N", sort=names, scale=alt.Scale(domain=names, range=cols),
                        legend=alt.Legend(orient="top", direction="vertical", title=None, labelFontSize=12.5, labelLimit=0)),
        tooltip=tip)
    rng = base.mark_rule(color=T.COLOR["text"], strokeWidth=1.4).encode(y="extra_low_t:Q", y2="extra_high_t:Q",
                                                                        tooltip=tip)
    return alt.layer(bars, rng).properties(height=300, width="container")


# --------------------------------------------------------------------------- static (matplotlib, PDF)
def _style(ax, grid_axis="y"):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(T.COLOR["border_strong"])
    ax.spines["bottom"].set_color(T.COLOR["border_strong"])
    ax.tick_params(colors=T.COLOR["text2"], labelsize=10.5)
    ax.grid(axis=grid_axis, color=T.COLOR["grid"], lw=0.8)
    ax.set_axisbelow(True)


def timeline_figure(results: List[dict]):
    d = zone_rows(results)
    n = len(results)
    per = d.groupby("idx").size().max()
    fig, axes = plt.subplots(n, 1, figsize=(10.5, 0.75 + (0.42 * per + 0.55) * n), sharex=True, squeeze=False)
    x0, x1 = d["plan_start"].min(), d["end"].max() + timedelta(days=4)
    for ax, (i, g) in zip(axes[:, 0], d.groupby("idx", sort=True)):
        g = g.sort_values("position")
        for k, z in enumerate(g.itertuples()):
            y = len(g) - 1 - k
            if z.start > z.plan_start:
                ax.barh(y, (z.start - z.plan_start).days, left=mdates.date2num(z.plan_start), height=0.55,
                        color=WAIT_GREY, edgecolor="none")
            ax.barh(y, (z.end - z.start).days, left=mdates.date2num(z.start), height=0.55, color=z.zone_color,
                    edgecolor="white", linewidth=1)
            ax.text(mdates.date2num(z.end) + 0.4, y, f"{z.finish:%b %d}", va="center", fontsize=9,
                    color=T.COLOR["text2"])
        ax.set_yticks(range(len(g)))
        ax.set_yticklabels([f"{p}. {zz}" for p, zz in zip(g["position"][::-1], g["zone"][::-1])], fontsize=10.5,
                           fontweight="bold", color=T.COLOR["text"])
        if g["scenario"].iloc[0]:
            ax.set_title(g["scenario"].iloc[0], loc="left", fontsize=11.5, fontweight="bold",
                         color=T.SCENARIO_COLORS[int(i) % 4], pad=4)
        _style(ax, "x")
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_ylim(-0.6, len(g) - 0.4)
    ax = axes[-1, 0]
    ax.set_xlim(mdates.date2num(x0) - 0.5, mdates.date2num(x1))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=5, maxticks=10))
    fig.tight_layout(h_pad=0.8)
    return fig


def _grouped(results: List[dict], col: str, ylabel: str, lo: str = None, hi: str = None, labels: bool = False):
    d = zone_rows(results)
    zones = sorted(d["zone"].unique())
    idxs = sorted(d["idx"].unique())
    w = 0.8 / len(idxs)
    fig, ax = plt.subplots(figsize=(7.6, 3.5))
    for j, i in enumerate(idxs):
        g = d[d["idx"] == i].set_index("zone").reindex(zones)
        x = np.arange(len(zones)) - 0.4 + w * (j + 0.5)
        ax.bar(x, g[col], width=w * 0.92, color=T.SCENARIO_COLORS[i % 4], label=g["scenario"].dropna().iloc[0],
               edgecolor="white", linewidth=0.8)
        if lo and hi:
            ax.vlines(x, g[lo], g[hi], color=T.COLOR["text"], lw=1.2)
        if labels:
            for xx, v in zip(x, g[col]):
                ax.text(xx, v, f"{v:.0f}", ha="center", va="bottom", fontsize=8.5, color=T.COLOR["text2"])
    ax.set_xticks(range(len(zones)))
    ax.set_xticklabels(zones, fontsize=11, fontweight="bold", color=T.COLOR["text"])
    ax.set_ylabel(ylabel, fontsize=10, color=T.COLOR["text2"])
    _style(ax)
    ax.legend(frameon=False, fontsize=9.5, ncol=min(len(idxs), 4), loc="lower left", bbox_to_anchor=(0, 1.0))
    fig.tight_layout()
    return fig


def waiting_figure(results: List[dict]):
    return _grouped(results, "days_in_field", "Average days in the field\nbefore harvest", labels=True)


def extra_figure(results: List[dict]):
    return _grouped(results, "extra_central_t", "Possible extra roots\nwhile waiting (t)", "extra_low_t",
                    "extra_high_t")


# --------------------------------------------------------------------------- harvest calendar (v0.10.0)
CAL_WAIT = T.PLANNED_WAIT_COLOR     # planned waiting period between zones (amber; field time is light grey)


def calendar_rows(P: dict, colors: dict) -> dict:
    """Everything the harvest calendar draws, read from the plan result only (no date arithmetic here).

    Returns {"zones": per-zone rows, "days": one row per harvest day, "start": plan start,
    "end": day after the last harvest day}."""
    cal = P["cells"].attrs["calendar"]
    sb = P["blocks"].set_index("block")
    order = list(P["blocks"]["block"])
    start = pd.Timestamp(P["cells"].attrs["dates"][0])
    zones, days = [], []
    prev_finish = None
    for i, z in enumerate(order):
        info, r = cal[z], sb.loc[z]
        label = f"{i + 1}. {z}"
        s, fz = pd.Timestamp(info["start"]), pd.Timestamp(info["finish"])
        wait_from = (prev_finish + timedelta(days=1)) if (prev_finish is not None and info["wait"] > 0) else None
        wait_to = (prev_finish + timedelta(days=1 + int(info["wait"]))) if wait_from is not None else None
        zones.append({"label": label, "zone": z, "pos": i + 1, "color": colors[z], "plan_start": start,
                      "start": s, "finish": fz, "end": fz + timedelta(days=1), "wait": int(info["wait"]),
                      "wait_from": wait_from, "wait_to": wait_to, "harvest_days": len(info["dates"]),
                      "work_days": float(r["crew_days"]), "days_to_start": float(r["days_to_start"]),
                      "days_in_field": float(r["wait_days"])})
        for d in info["dates"]:
            days.append({"label": label, "zone": z, "color": colors[z], "d0": pd.Timestamp(d),
                         "d1": pd.Timestamp(d) + timedelta(days=1)})
        prev_finish = fz
    return {"zones": zones, "days": days, "start": start, "end": max(z["end"] for z in zones)}


def calendar_bar_px(n: int, height: int) -> tuple:
    """(row, harvest bar, wait bar) heights in pixels: rows share the chart height evenly."""
    row = height / max(n, 1)
    bar = max(14.0, min(26.0, 0.40 * row))
    return row, bar, max(7.0, round(bar * 0.45))


def plan_calendar_chart(P: dict, colors: dict, height: int = None):
    """Interactive harvest calendar: one row per zone in harvest order (same order, labels and colours as the
    map). Light grey = time the zone remains in the field before harvest; amber, thinner bar with a "wait"
    label = the planned waiting period; coloured days = harvest days (white gaps = non-harvest days).
    ``height`` (px) lets the page match the calendar to the map next to it; rows are spread evenly."""
    import altair as alt
    R = calendar_rows(P, colors)
    iso = "%Y-%m-%d"
    n = len(R["zones"])
    height = int(height or 58 * n + 20)
    _, bar, wbar = calendar_bar_px(n, height)
    z = pd.DataFrame([{**r, "plan_iso": r["plan_start"].strftime(iso), "start_iso": r["start"].strftime(iso),
                       "end_iso": r["end"].strftime(iso), "start_s": f"{r['start']:%a %b %d}",
                       "finish_s": f"{r['finish']:%a %b %d}",
                       "range_s": f"{r['start']:%b %d} – {r['finish']:%b %d}",
                       "wait_s": (f"{r['wait']} days after the previous zone" if r["wait"] else
                                  ("starts immediately" if r["pos"] == 1 else "none (next harvest day)")),
                       "wf": r["wait_from"].strftime(iso) if r["wait_from"] is not None else None,
                       "wt": r["wait_to"].strftime(iso) if r["wait_to"] is not None else None,
                       "wm": ((r["wait_from"] + (r["wait_to"] - r["wait_from"]) / 2).strftime("%Y-%m-%dT%H:%M")
                              if r["wait_from"] is not None else None),
                       "wlab": f"wait {r['wait']} d" if r["wait"] else ""}
                      for r in R["zones"]])
    labels = list(z["label"])
    x0, x1 = R["start"], R["end"] + timedelta(days=max(12, int((R["end"] - R["start"]).days * 0.36)))
    xs = alt.Scale(domain=[x0.strftime(iso), x1.strftime(iso)])
    y = alt.Y("label:N", sort=labels, title=None, scale=alt.Scale(paddingInner=0, paddingOuter=0),
              axis=alt.Axis(labelFontSize=13.5, labelFontWeight=600, labelColor=T.COLOR["text"], ticks=False,
                            domain=False, labelPadding=10))
    col = alt.Color("zone:N", scale=alt.Scale(domain=list(z["zone"]), range=list(z["color"])), legend=None)
    tip = [alt.Tooltip("label:N", title="Zone"), alt.Tooltip("start_s:N", title="Harvest starts"),
           alt.Tooltip("finish_s:N", title="Harvest finishes"),
           alt.Tooltip("harvest_days:Q", title="Harvest days"),
           alt.Tooltip("work_days:Q", title="Harvest duration (working days)", format=".1f"),
           alt.Tooltip("wait_s:N", title="Planned waiting period"),
           alt.Tooltip("days_to_start:Q", title="Days until harvest starts", format=".0f"),
           alt.Tooltip("days_in_field:Q", title="Average time in the field (days)", format=".0f")]
    zb = alt.Chart(z).encode(y=y)
    field = zb.mark_bar(color=WAIT_GREY, height=bar, cornerRadius=3).encode(
        x=alt.X("plan_iso:T", scale=xs, title=None,
                axis=alt.Axis(format="%b %d", labelFontSize=12, grid=True, gridColor=T.COLOR["grid"], labelOverlap=True,
                              tickCount={"interval": "week", "step": 2 if (x1 - x0).days > 45 else 1})),
        x2="start_iso:T", tooltip=tip)
    zw = z.dropna(subset=["wf"])
    layers = [field]
    if len(zw):
        layers.append(alt.Chart(zw).mark_bar(color=CAL_WAIT, height=wbar, cornerRadius=2).encode(
            y=y, x=alt.X("wf:T", scale=xs), x2="wt:T", tooltip=tip))
        layers.append(alt.Chart(zw).mark_text(fontSize=11.5, fontWeight=600, color=T.COLOR["text2"],
                                              dy=-(bar / 2 + 8)).encode(y=y, x=alt.X("wm:T", scale=xs),
                                                                         text="wlab:N"))
    layers.append(zb.mark_bar(height=bar).encode(x=alt.X("start_iso:T", scale=xs), x2="end_iso:T", color=col,
                                                  tooltip=tip))
    hd = {(r["zone"], r["d0"]) for r in R["days"]}
    gaps = []
    for r in R["zones"]:                                    # non-harvest days inside a zone's harvest period
        dd = r["start"]
        while dd < r["end"]:
            if (r["zone"], dd) not in hd:
                gaps.append({"label": r["label"], "g0": (dd + timedelta(hours=7)).strftime("%Y-%m-%dT%H:%M"),
                             "g1": (dd + timedelta(hours=17)).strftime("%Y-%m-%dT%H:%M"),
                             "gap_s": f"{dd:%a %b %d}: no harvest"})
            dd += timedelta(days=1)
    if gaps:
        layers.append(alt.Chart(pd.DataFrame(gaps)).mark_bar(color=T.COLOR["surface"], height=bar).encode(
            y=y, x=alt.X("g0:T", scale=xs), x2="g1:T", tooltip=[alt.Tooltip("gap_s:N", title="Non-harvest day")]))
    layers.append(zb.mark_text(align="left", dx=7, fontSize=12.5, color=T.COLOR["text2"]).encode(
        x="end_iso:T", text="range_s:N"))
    return alt.layer(*layers).properties(height=height)


def plan_calendar_figure(P: dict, colors: dict, width_in: float = 7.0, height_in: float = None):
    """The same calendar for the PDF (same colours, order and labels as the interactive one)."""
    R = calendar_rows(P, colors)
    n = len(R["zones"])
    fig, ax = plt.subplots(figsize=(width_in, height_in or 0.62 * n + 0.75))
    for k, r in enumerate(R["zones"]):
        y = n - 1 - k
        if r["start"] > r["plan_start"]:
            ax.barh(y, (r["start"] - r["plan_start"]).days, left=mdates.date2num(r["plan_start"]), height=0.5,
                    color=WAIT_GREY, edgecolor="none")
        if r["wait_from"] is not None:                      # planned wait: amber, thinner, labelled
            ax.barh(y, (r["wait_to"] - r["wait_from"]).days, left=mdates.date2num(r["wait_from"]), height=0.24,
                    color=CAL_WAIT, edgecolor="none")
            ax.text(mdates.date2num(r["wait_from"]) + (r["wait_to"] - r["wait_from"]).days / 2, y + 0.33,
                    f"wait {r['wait']} d", ha="center", va="bottom", fontsize=7.5, color=T.COLOR["text2"])
        ax.barh(y, (r["end"] - r["start"]).days, left=mdates.date2num(r["start"]), height=0.5, color=r["color"],
                edgecolor="none")
        hd = {dd["d0"] for dd in R["days"] if dd["zone"] == r["zone"]}
        d = r["start"]
        while d < r["end"]:                                    # non-harvest days: thin white gaps
            if d not in hd:
                ax.barh(y, 0.55, left=mdates.date2num(d) + 0.225, height=0.5, color="white", edgecolor="none")
            d += timedelta(days=1)
        ax.text(mdates.date2num(r["end"]) + 1, y, f"{r['start']:%b %d} – {r['finish']:%b %d}", va="center",
                fontsize=8.5, color=T.COLOR["text2"])
    ax.set_yticks(range(n))
    ax.set_yticklabels([r["label"] for r in R["zones"]][::-1], fontsize=9.5, fontweight="bold",
                       color=T.COLOR["text"])
    span = (R["end"] - R["start"]).days
    ax.set_xlim(mdates.date2num(R["start"]) - 1, mdates.date2num(R["end"]) + max(14, span * 0.36))
    ax.set_ylim(-0.6, n - 0.25)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.xaxis.set_major_locator(mdates.MonthLocator() if span > 50 else mdates.WeekdayLocator(byweekday=0))
    _style(ax, "x")
    ax.tick_params(axis="x", labelsize=8)
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    fig.tight_layout(pad=0.3)
    return fig
