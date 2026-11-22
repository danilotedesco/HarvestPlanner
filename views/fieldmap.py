"""One map component for every spatial screen.

Layers (one data layer at a time): readiness, plan, progress, yield, class, certainty.
Always drawn on top: already-harvested cells (grey + hatch, positions approximate),
block outlines (white), the field outline (charcoal) and an optional highlighted block
(accent outline). Basemap: plain (offline, default), streets or satellite (online).
"""
from __future__ import annotations

from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import streamlit as st

from harvestplanner.geo import to_lonlat
from harvestplanner.harvested import harvested_cells
from harvestplanner.maps import (ESRI_ATTRIBUTION, basemap_style, boundary_segments, cell_polygons_lonlat,
                                 hatch_segments, segments_lonlat, sequential_colors, view_for)
from harvestplanner.ui import classification_confidence

from . import theme as T
from .components import grower, legend, md, ramp_css
from .state import Ctx, S

LAYER_LABELS = {"readiness": "Readiness", "plan": "Harvest plan", "progress": "Harvest progress",
                "yield": "Yield map", "class": "Yield class", "certainty": "Map certainty",
                "sim": "Simulated priority", "conv": "Conventional order"}
BLOCK_LAYERS = ("readiness", "plan", "progress", "sim", "conv")      # drawn with blocks, labels and harvested areas
SIM_STRATEGY = {"sim": "yield_first", "conv": "conventional_sweep_proxy"}


def sim_days(ctx: Ctx, f: str, cells: pd.DataFrame, layer: str) -> np.ndarray:
    """First simulated harvest day per cell (NaN = not reached in the window), from the map simulation."""
    pc = ctx.res.results[f].cells[SIM_STRATEGY[layer]]
    pc = pc[pc["planned_harvest_fraction"] > 0][["cell_id", "first_harvest_day"]]
    return cells[["cell_id"]].merge(pc, on="cell_id", how="left")["first_harvest_day"].to_numpy(dtype=float)


@st.cache_data(show_spinner=False)
def _polys(key: str, _cells, cw, ch, epsg):
    return cell_polygons_lonlat(_cells, cw, ch, epsg)


@st.cache_data(show_spinner=False)
def _outlines(key: str, _cells, cw, ch, epsg):
    return (segments_lonlat(boundary_segments(_cells, cw, ch, None), epsg),
            segments_lonlat(boundary_segments(_cells, cw, ch, "block"), epsg))


def block_status(ctx: Ctx, f: str) -> Dict[str, str]:
    st_ = {}
    if ctx.decision is not None:
        t = ctx.decision.table
        for _, r in t[t["field"] == f].iterrows():
            st_[r["block"]] = grower(r["final_action"])
    for _, r in ctx.progress[ctx.progress["field"] == f].iterrows():
        if r["status"] == "Harvested":
            st_[r["block"]] = "Harvested"
    return st_


def plan_start(ctx: Ctx, f: str) -> Dict[str, pd.Timestamp]:
    if ctx.decision is None or ctx.decision.block_plan.empty:
        return {}
    bp = ctx.decision.block_plan
    bp = bp[(bp["field"] == f) & bp["planned_start"].notna()]
    return {b: pd.Timestamp(s) for b, s in zip(bp["block"], bp["planned_start"])}


def harvested_mask(ctx: Ctx, f: str, cells: pd.DataFrame) -> pd.DataFrame:
    return harvested_cells(cells, ctx.done, float(S("s_block_bearing")), ctx.fields[f].cell_w)


def colors_for(ctx: Ctx, f: str, layer: str, cells: pd.DataFrame, harv: pd.DataFrame):
    """Return (rgba array, legend items, legend note)."""
    n = len(cells)
    blk = cells["block"].to_numpy()
    status = block_status(ctx, f)
    starts = plan_start(ctx, f)
    harvested = harv["harvested"].to_numpy()
    cols = np.zeros((n, 4), dtype=int)
    items, note_text = [], ""
    if layer == "readiness":
        for i, b in enumerate(blk):
            cols[i] = T.hex_rgb(T.STATUS_COLOR.get(status.get(b, ""), T.COLOR["unplanned"]), 225)
        items = [(s, T.STATUS_COLOR[s], s == "Hold") for s in ("Ready", "Dig to check", "Hold", "Not yet")]
        note_text = "From test digs and field conditions — not from the yield map"
    elif layer in ("plan", "progress"):
        order = {d: i for i, d in enumerate(sorted(set(starts.values())))}
        ramp = T.PLAN_RAMP
        for i, b in enumerate(blk):
            if layer == "plan" and b in starts:
                k = order[starts[b]] * (len(ramp) - 1) // max(len(order) - 1, 1)
                cols[i] = T.hex_rgb(ramp[k], 235)
            else:
                cols[i] = T.hex_rgb(T.COLOR["unplanned"], 235)
        if layer == "plan":
            items = [(f"{order_i + 1}. starts {d:%a %b %d}", ramp[order_i * (len(ramp) - 1) // max(len(order) - 1, 1)])
                     for d, order_i in order.items()] or [("Nothing scheduled", T.COLOR["unplanned"])]
            items.append(("Not in this plan", T.COLOR["unplanned"]))
        else:
            items = [("Still to harvest", T.COLOR["unplanned"])]
    elif layer == "yield":
        v = cells["yield_kg_ha"].to_numpy()
        lo, hi = np.nanpercentile(v, [2, 98])
        rgb = sequential_colors(v, lo, hi, T.YIELD_RAMP)
        cols[:, :3], cols[:, 3] = rgb, 235
        items = [(f"{ctx.U.fmt_yield(lo)}|{ctx.U.fmt_yield(hi)}", "ramp:" + ramp_css(T.YIELD_RAMP))]
        note_text = "Estimated yield (interpolated from inspection samples) — not a readiness signal"
    elif layer == "class":
        q = int(cells["yield_class_num"].max())
        for i, k in enumerate(cells["yield_class_num"].to_numpy()):
            cols[i] = T.hex_rgb(T.ramp_pick(T.YIELD_RAMP, int(k) - 1, q), 235)
        thr = cells.groupby("yield_class_num")["yield_kg_ha"].agg(["min", "max"])
        items = [(f"{T.class_name(int(k), q)}: {ctx.U.fmt_yield(thr.loc[k, 'min'])}–{ctx.U.fmt_yield(thr.loc[k, 'max'])}",
                  T.ramp_pick(T.YIELD_RAMP, int(k) - 1, q)) for k in sorted(thr.index, reverse=True)]
        note_text = "Estimated yield, ranked within this area only"
    elif layer in SIM_STRATEGY:
        days = sim_days(ctx, f, cells, layer)
        n = int(np.nanmax(days)) if np.isfinite(days).any() else 0
        for i, d in enumerate(days):
            cols[i] = T.hex_rgb(T.ramp_pick(T.PLAN_RAMP, int(d) - 1, n), 235) if np.isfinite(d) else \
                T.hex_rgb(T.COLOR["unplanned"], 235)
        items = [(f"Day {d}", T.ramp_pick(T.PLAN_RAMP, d - 1, n)) for d in range(1, n + 1)]
        items.append((f"Later than day {n}" if n else "Not reached", T.COLOR["unplanned"]))
        note_text = ("Simulated from the estimated yield map — a harvesting priority, not a readiness check"
                     if layer == "sim" else "Simulated row-by-row (conventional) order")
    elif layer == "certainty":
        if "krig_se_kg_ha" in cells:
            p = classification_confidence(cells)
            rgb = sequential_colors(1 - p, 0, 1, T.CERTAINTY_RAMP)
            cols[:, :3], cols[:, 3] = rgb, 235
            items = [("sure|unsure", "ramp:" + ramp_css(T.CERTAINTY_RAMP))]
            note_text = "Chance that a cell really belongs to its mapped yield class"
        else:
            cols[:] = T.hex_rgb(T.COLOR["unplanned"], 235)
            note_text = "No interpolation-error data for this field"
    if layer in BLOCK_LAYERS:
        cols[harvested] = T.hex_rgb(T.COLOR["harvested"], 245)
        if harvested.any():
            items.append(("Already harvested (position approximate)", T.COLOR["harvested"], True))
    return cols, items, note_text


def field_map(ctx: Ctx, f: str, layer: str = "readiness", highlight: Optional[str] = None,
              height: int = 470, key: str = "map", show_points: bool = False) -> None:
    g = ctx.fields[f]
    cells = ctx.cells_blocks[f]
    harv = harvested_mask(ctx, f, cells)
    cols, items, note_text = colors_for(ctx, f, layer, cells, harv)
    status = block_status(ctx, f)
    starts = plan_start(ctx, f)
    hdates = harv["harvest_date"]
    if layer in SIM_STRATEGY:
        d = sim_days(ctx, f, cells, layer)
        plan_txt = [f"simulated day {int(x)}" if np.isfinite(x) else "–" for x in d]
    else:
        plan_txt = [f"{starts[b]:%a %b %d}" if b in starts else "–" for b in cells["block"]]
    if S("s_static"):
        _static(ctx, f, cells, cols, harv, layer, highlight, status, show_points, height)
    else:
        _deck(ctx, f, cells, cols, harv, layer, highlight, status, plan_txt, hdates, height, show_points)
    legend(items, note_text)


def _deck(ctx, f, cells, cols, harv, layer, highlight, status, plan_txt, hdates, height, show_points):
    import pydeck as pdk
    g = ctx.fields[f]
    key = f"{ctx.fields_key}|{f}|{S('s_nblocks')}|{S('s_block_bearing')}"
    polys = _polys(key, cells, g.cell_w, g.cell_h, g.epsg)
    outline, block_lines = _outlines(key, cells, g.cell_w, g.cell_h, g.epsg)
    U = ctx.U
    blk = cells["block"].tolist()
    data = [{"polygon": polys[i], "fill": [int(x) for x in cols[i]], "blk": blk[i],
             "st": status.get(blk[i], "–"),
             "plan": plan_txt[i],
             "harv": f"harvested {pd.Timestamp(hdates.iat[i]):%b %d} (position approximate)" if harv["harvested"].iat[i] else "",
             "yld": U.fmt_yield(cells["yield_kg_ha"].iat[i])} for i in range(len(cells))]
    layers = [pdk.Layer("PolygonLayer", data=data, id="cells", get_polygon="polygon", get_fill_color="fill",
                        stroked=False, pickable=True, auto_highlight=True, highlight_color=[255, 255, 255, 70])]
    hm = harv["harvested"].to_numpy()
    if layer in BLOCK_LAYERS and hm.any():
        hs = segments_lonlat(hatch_segments(cells, hm, g.cell_w, g.cell_h), g.epsg)
        layers.append(pdk.Layer("PathLayer", data=[{"path": s} for s in hs], get_path="path",
                                get_color=T.hex_rgb(T.COLOR["hatch"], 200), width_min_pixels=1, width_max_pixels=1.5))
    if layer == "readiness":
        hold = np.array([status.get(b) == "Hold" for b in blk]) & ~hm
        if hold.any():
            hs = segments_lonlat(hatch_segments(cells, hold, g.cell_w, g.cell_h), g.epsg)
            layers.append(pdk.Layer("PathLayer", data=[{"path": s} for s in hs], get_path="path",
                                    get_color=[255, 255, 255, 180], width_min_pixels=1, width_max_pixels=1.5))
    if layer in BLOCK_LAYERS:
        layers.append(pdk.Layer("PathLayer", data=[{"path": s} for s in block_lines], get_path="path",
                                get_color=T.hex_rgb(T.COLOR["block_line"], 255), width_min_pixels=2, width_max_pixels=2))
    layers.append(pdk.Layer("PathLayer", data=[{"path": s} for s in outline], get_path="path",
                            get_color=T.hex_rgb(T.COLOR["field_line"], 255), width_min_pixels=2, width_max_pixels=2.5))
    if highlight:
        hb = cells[cells["block"] == highlight]
        if not hb.empty:
            hl = segments_lonlat(boundary_segments(hb, g.cell_w, g.cell_h, None), g.epsg)
            layers.append(pdk.Layer("PathLayer", data=[{"path": s} for s in hl], get_path="path",
                                    get_color=T.hex_rgb(T.COLOR["highlight"], 255), width_min_pixels=4, width_max_pixels=4))
    if layer in BLOCK_LAYERS:
        starts = plan_start(ctx, f)
        lab = []
        for b, sub in cells.groupby("block", sort=False):
            lon, lat = to_lonlat([sub["cx"].mean()], [sub["cy"].mean()], g.epsg)
            text = f"{b}\n{status.get(b, '')}" if layer == "readiness" else (
                f"{b}\n{starts[b]:%b %d}" if layer == "plan" and b in starts else b)
            lab.append({"pos": [float(np.asarray(lon)[0]), float(np.asarray(lat)[0])], "text": text})
        layers.append(pdk.Layer("TextLayer", data=lab, get_position="pos", get_text="text", get_size=13,
                                get_color=T.hex_rgb(T.COLOR["text"], 255), background=True,
                                get_background_color=[255, 255, 255, 235], background_padding=[6, 3, 6, 3],
                                font_family="Inter, sans-serif", font_weight=600, get_alignment_baseline="'center'"))
    if show_points and g.points is not None:
        lon, lat = to_lonlat(g.points["x"].to_numpy(), g.points["y"].to_numpy(), g.epsg)
        layers.append(pdk.Layer("ScatterplotLayer", data=[{"pos": [float(a), float(b)], "blk": f"Sample {int(i)}",
                                                           "st": "measured", "plan": "", "harv": "", "yld": U.fmt_yield(v)}
                                                          for a, b, i, v in zip(lon, lat, g.points["point_id"], g.points["yield_kg_ha"])],
                                get_position="pos", get_radius=2.2, radius_units="meters", get_fill_color=T.hex_rgb(T.COLOR["sample"]),
                                get_line_color=[255, 255, 255, 255], line_width_min_pixels=1, stroked=True, pickable=True))
    kind = {"Plain (offline)": "plain", "Streets (online)": "streets", "Satellite (online)": "satellite"}.get(S("s_basemap"), "plain")
    deck = pdk.Deck(layers=layers, initial_view_state=pdk.ViewState(**view_for(cells, g.epsg)),
                    map_style=basemap_style(kind, T.COLOR["map_bg"]), map_provider="carto",
                    tooltip={"html": "<b>{blk}</b> · {st}<br/>Harvest plan: {plan}<br/>{harv}"
                                     "<span style='opacity:.7'>Estimated yield {yld}</span>",
                             "style": {"backgroundColor": T.COLOR["text"], "color": "#fff", "fontSize": "12px",
                                       "padding": "8px 10px", "borderRadius": "8px"}})
    st.pydeck_chart(deck, height=height)
    if kind == "satellite":
        st.caption(ESRI_ATTRIBUTION + " · needs internet.")


def _static(ctx, f, cells, cols, harv, layer, highlight, status, show_points, height=470):
    import matplotlib.pyplot as plt
    fig = _static_fig(ctx, f, cells, cols, harv, layer, highlight, status, show_points, height)
    st.pyplot(fig, width="stretch")
    plt.close(fig)


def static_figure(ctx: Ctx, f: str, layer: str = "readiness", highlight: Optional[str] = None, height: int = 470):
    """The map as a matplotlib figure (for PDF reports), with its legend items."""
    cells = ctx.cells_blocks[f]
    harv = harvested_mask(ctx, f, cells)
    cols, items, note_text = colors_for(ctx, f, layer, cells, harv)
    fig = _static_fig(ctx, f, cells, cols, harv, layer, highlight, block_status(ctx, f), False, height)
    from matplotlib.patches import Patch
    hs = [Patch(facecolor=it[1], edgecolor="none", hatch="////" if len(it) > 2 and it[2] else None, label=it[0])
          for it in items if not str(it[1]).startswith("ramp:")]
    if hs:
        fig.legend(handles=hs, loc="lower center", ncol=min(len(hs), 4), frameon=False, fontsize=8)
    return fig


def _static_fig(ctx, f, cells, cols, harv, layer, highlight, status, show_points, height=470):
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    g = ctx.fields[f]
    cx, cy = cells["cx"].to_numpy(), cells["cy"].to_numpy()
    hw, hh = g.cell_w / 2, g.cell_h / 2
    verts = np.stack([np.stack([cx - hw, cy - hh], 1), np.stack([cx + hw, cy - hh], 1),
                      np.stack([cx + hw, cy + hh], 1), np.stack([cx - hw, cy + hh], 1)], axis=1)
    fig, ax = plt.subplots(figsize=(9, 5.6 * max(height, 300) / 470))
    fig.patch.set_facecolor(T.COLOR["map_bg"])
    ax.add_collection(PolyCollection(verts, facecolors=cols[:, :3] / 255, edgecolors="none"))
    hm = harv["harvested"].to_numpy()
    if hm.any() and layer in BLOCK_LAYERS:
        ax.add_collection(PolyCollection(verts[hm], facecolors="none", edgecolors=T.COLOR["hatch"], hatch="////", linewidths=0))
    if layer in BLOCK_LAYERS:
        ax.add_collection(LineCollection(boundary_segments(cells, g.cell_w, g.cell_h, "block"), colors="white", linewidths=1.6))
    ax.add_collection(LineCollection(boundary_segments(cells, g.cell_w, g.cell_h, None), colors=T.COLOR["field_line"], linewidths=1.8))
    if highlight:
        hb = cells[cells["block"] == highlight]
        ax.add_collection(LineCollection(boundary_segments(hb, g.cell_w, g.cell_h, None), colors=T.COLOR["highlight"], linewidths=3))
    if layer in BLOCK_LAYERS:
        for b, sub in cells.groupby("block", sort=False):
            ax.text(sub["cx"].mean(), sub["cy"].mean(), f"{b}\n{status.get(b, '')}" if layer == "readiness" else b,
                    ha="center", va="center", fontsize=9, color=T.COLOR["text"], fontweight="bold",
                    bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="none", alpha=0.92))
    if show_points and g.points is not None:
        ax.scatter(g.points["x"], g.points["y"], s=10, c=T.COLOR["sample"], edgecolors="white", linewidths=0.6, zorder=3)
    ax.set_xlim(cx.min() - 20, cx.max() + 20)
    ax.set_ylim(cy.min() - 20, cy.max() + 20)
    ax.set_aspect("equal")
    ax.set_axis_off()
    x0, y0 = cx.min(), cy.min() - 12
    ax.plot([x0, x0 + 100], [y0, y0], color=T.COLOR["text2"], lw=2)
    ax.text(x0 + 50, y0 - 4, "100 m", ha="center", va="top", fontsize=8, color=T.COLOR["text2"])
    return fig


def layer_picker(key: str, options: List[str], default: str) -> str:
    v = st.segmented_control("Map layer", options, default=default, key=key, format_func=lambda k: LAYER_LABELS[k],
                             label_visibility="collapsed")
    return v or default


# --------------------------------------------------------------------------- farmer demonstration maps (v0.6.0)
def farm_figure(ctx: Ctx, f: str, cell_colors, labels: Optional[Dict[str, str]] = None, points=None,
                highlight: Optional[str] = None, height: int = 520, arrow: Optional[tuple] = None,
                dim_blocks: Optional[List[str]] = None, show_blocks: bool = True, width: float = 9.0):
    """Static map: coloured cells, white block lines, field outline, block labels, numbered points.

    cell_colors: one hex colour per cell (in ``ctx.cells_blocks[f]`` order).
    labels: block -> label text drawn at the block centre.
    points: DataFrame with x, y, point_id (inspection points).
    arrow: ((x0, y0), (x1, y1), text) drawn as a direction arrow (e.g. the conventional sweep).
    dim_blocks: blocks drawn faded (e.g. blocks that need no inspection).
    """
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    g = ctx.fields[f]
    cells = ctx.cells_blocks[f]
    cx, cy = cells["cx"].to_numpy(), cells["cy"].to_numpy()
    hw, hh = g.cell_w / 2, g.cell_h / 2
    verts = np.stack([np.stack([cx - hw, cy - hh], 1), np.stack([cx + hw, cy - hh], 1),
                      np.stack([cx + hw, cy + hh], 1), np.stack([cx - hw, cy + hh], 1)], axis=1)
    rgba = np.array([T.hex_rgb(c, 255) for c in cell_colors], dtype=float) / 255
    if dim_blocks:
        dim = cells["block"].isin(dim_blocks).to_numpy()
        rgba[dim, :3] = rgba[dim, :3] * 0.35 + 0.65
    fig, ax = plt.subplots(figsize=(width, 5.6 * max(height, 300) / 470))
    fig.patch.set_facecolor(T.COLOR["map_bg"])
    ax.add_collection(PolyCollection(verts, facecolors=rgba[:, :3], edgecolors="none"))
    if show_blocks:
        ax.add_collection(LineCollection(boundary_segments(cells, g.cell_w, g.cell_h, "block"), colors="white",
                                         linewidths=4.0))
        ax.add_collection(LineCollection(boundary_segments(cells, g.cell_w, g.cell_h, "block"),
                                         colors=T.COLOR["field_line"], linewidths=1.3))
    ax.add_collection(LineCollection(boundary_segments(cells, g.cell_w, g.cell_h, None), colors=T.COLOR["field_line"],
                                     linewidths=2.0))
    if highlight:
        hb = cells[cells["block"] == highlight]
        ax.add_collection(LineCollection(boundary_segments(hb, g.cell_w, g.cell_h, None), colors=T.COLOR["highlight"],
                                         linewidths=3.2))
    if labels:
        for b, sub in cells.groupby("block", sort=False):
            if b in labels:
                # label at the block cell closest to the block's centre (always inside the block)
                d = (sub["cx"] - sub["cx"].mean()) ** 2 + (sub["cy"] - sub["cy"].mean()) ** 2
                lx, ly = sub.loc[d.idxmin(), ["cx", "cy"]]
                ax.text(lx, ly, labels[b], ha="center", va="center", fontsize=12,
                        color=T.COLOR["text"], fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.35", fc="white", ec="none", alpha=0.93), zorder=4)
    if points is not None and len(points):
        ax.scatter(points["x"], points["y"], s=150, c=T.COLOR["accent"], edgecolors="white", linewidths=1.8, zorder=5)
        for r in points.itertuples():
            ax.annotate(r.point_id, (r.x, r.y), xytext=(7, 6), textcoords="offset points", fontsize=10,
                        fontweight="bold", color=T.COLOR["accent"], zorder=6,
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
    if arrow:
        (x0, y0), (x1, y1), txt = arrow
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), zorder=6,
                    arrowprops=dict(arrowstyle="-|>", lw=2.4, color=T.COLOR["text"], mutation_scale=18))
        ax.text(x0, y0, txt, ha="right", va="bottom", fontsize=9.5, color=T.COLOR["text"], fontweight="bold")
    pad = 25
    ax.set_xlim(cx.min() - pad - (40 if arrow else 0), cx.max() + pad)
    ax.set_ylim(cy.min() - pad, cy.max() + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
    x0, y0 = cx.min(), cy.min() - 14
    ax.plot([x0, x0 + 100], [y0, y0], color=T.COLOR["text2"], lw=2)
    ax.text(x0 + 50, y0 - 4, "100 m", ha="center", va="top", fontsize=8.5, color=T.COLOR["text2"])
    fig.tight_layout(pad=0.2)
    return fig


def farm_map(ctx: Ctx, f: str, cell_colors, items: List[tuple], note_text: str = "", **kw) -> None:
    import matplotlib.pyplot as plt
    fig = farm_figure(ctx, f, cell_colors, **kw)
    st.pyplot(fig, width="stretch")
    plt.close(fig)
    legend(items, note_text)


def sweep_arrow(ctx: Ctx, f: str, row_bearing_deg: float, far_side: bool, text: str = "") -> tuple:
    """Arrow along the side of the area showing which way a row-by-row sweep advances."""
    import math
    cells = ctx.cells_blocks[f]
    b = math.radians(row_bearing_deg)
    vx, vy = math.cos(b), -math.sin(b)
    if far_side:
        vx, vy = -vx, -vy
    across = cells["cx"] * vx + cells["cy"] * vy
    lo, hi = cells.loc[across.idxmin()], cells.loc[across.idxmax()]
    x = cells["cx"].min() - 30
    if abs(vy) >= abs(vx):
        return (x, float(lo["cy"])), (x, float(hi["cy"])), text
    y = cells["cy"].max() + 18
    return (float(lo["cx"]), y), (float(hi["cx"]), y), text


def pdf_figure(ctx: Ctx, f: str, cell_colors, labels: Optional[dict] = None, points=None,
               legend_items: Optional[List[tuple]] = None, show_blocks: bool = True, width_in: float = 5.4,
               max_h_in: float = 3.1):
    """Compact north-up map for the PDF (v0.10.0): true proportions (1 m east = 1 m north), sized to the
    field's own shape, with a scale bar, a north arrow and an optional legend underneath. Our own
    field data only (never any background imagery)."""
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection, PolyCollection
    from matplotlib.patches import Patch
    g = ctx.fields[f]
    cells = ctx.cells_blocks[f]
    cx, cy = cells["cx"].to_numpy(), cells["cy"].to_numpy()
    hw, hh = g.cell_w / 2, g.cell_h / 2
    verts = np.stack([np.stack([cx - hw, cy - hh], 1), np.stack([cx + hw, cy - hh], 1),
                      np.stack([cx + hw, cy + hh], 1), np.stack([cx - hw, cy + hh], 1)], axis=1)
    rgba = np.array([T.hex_rgb(c, 255) for c in cell_colors], dtype=float) / 255
    pad = 18.0
    x0, x1 = cx.min() - hw - pad, cx.max() + hw + pad
    y0, y1 = cy.min() - hh - pad - 22, cy.max() + hh + pad
    leg_h = 0.3 if legend_items else 0.0
    width_in = min(width_in, (max_h_in - leg_h) * (x1 - x0) / (y1 - y0))      # drawn at printed size
    map_h = width_in * (y1 - y0) / (x1 - x0)
    fig = plt.figure(figsize=(width_in, map_h + leg_h))
    ax = fig.add_axes([0, leg_h / (map_h + leg_h), 1, map_h / (map_h + leg_h)])
    ax.add_collection(PolyCollection(verts, facecolors=rgba[:, :3], edgecolors=rgba[:, :3], linewidths=0.3))
    if show_blocks:
        segs = boundary_segments(cells, g.cell_w, g.cell_h, "block")
        ax.add_collection(LineCollection(segs, colors="white", linewidths=3.0))
        ax.add_collection(LineCollection(segs, colors=T.COLOR["field_line"], linewidths=1.0))
    ax.add_collection(LineCollection(boundary_segments(cells, g.cell_w, g.cell_h, None), colors=T.COLOR["field_line"],
                                     linewidths=1.5))
    if labels:
        for b, sub in cells.groupby("block", sort=False):
            if b in labels:
                d = (sub["cx"] - sub["cx"].mean()) ** 2 + (sub["cy"] - sub["cy"].mean()) ** 2
                lx, ly = sub.loc[d.idxmin(), ["cx", "cy"]]
                ax.text(lx, ly, labels[b], ha="center", va="center", fontsize=9, color=T.COLOR["text"],
                        fontweight="bold", zorder=4,
                        bbox=dict(boxstyle="round,pad=0.28", fc="white", ec="none", alpha=0.92))
    if points is not None and len(points):
        ax.scatter(points["x"], points["y"], s=46, c=T.COLOR["accent"], edgecolors="white", linewidths=1.2, zorder=5)
        for r in points.itertuples():
            ax.annotate(r.point_id, (r.x, r.y), xytext=(4, 4), textcoords="offset points", fontsize=7.5,
                        fontweight="bold", color=T.COLOR["accent"], zorder=6,
                        bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.85))
    # scale bar (100 m) and north arrow, bottom-left / top-right
    sx, sy = cx.min() - hw, y0 + 10
    ax.plot([sx, sx + 100], [sy, sy], color=T.COLOR["text"], lw=1.6, solid_capstyle="butt")
    for xx in (sx, sx + 100):
        ax.plot([xx, xx], [sy - 3, sy + 3], color=T.COLOR["text"], lw=1.2)
    ax.text(sx + 50, sy + 5, "100 m", ha="center", va="bottom", fontsize=7.5, color=T.COLOR["text"])
    nx, ny = x1 - 10, y1 - 8
    ax.annotate("N", xy=(nx, ny), xytext=(nx, ny - 30), ha="center", va="top", fontsize=8, fontweight="bold",
                color=T.COLOR["text"], arrowprops=dict(arrowstyle="-|>", lw=1.2, color=T.COLOR["text"]))
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_axis_off()
    if legend_items:
        from matplotlib.lines import Line2D
        import matplotlib.patheffects as pe

        def handle(it):
            """Legend symbol drawn like the map symbol: 'line' = white boundary with a dark edge, 'dot' = point."""
            l, c, kind = it[0], it[1], (it[2] if len(it) > 2 else "")
            if kind == "line":
                return Line2D([0], [0], color=T.COLOR["surface"], lw=2.6, label=l,
                              path_effects=[pe.Stroke(linewidth=4.2, foreground=c), pe.Normal()])
            if kind == "dot":
                return Line2D([0], [0], marker="o", ls="none", markersize=6.5, markerfacecolor=c,
                              markeredgecolor=T.COLOR["surface"], markeredgewidth=1.2, label=l)
            return Patch(facecolor=c, edgecolor=T.COLOR["border_strong"], linewidth=0.4, label=l)

        fig.legend(handles=[handle(it) for it in legend_items], loc="lower center", ncol=min(len(legend_items), 6),
                   frameon=False, fontsize=7.5, handlelength=1.1, handleheight=0.9, columnspacing=1.2,
                   borderaxespad=0.1)
    return fig
