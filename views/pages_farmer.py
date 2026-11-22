"""Farmer pages (v0.12.0): Field overview, Define harvest zones, Inspect, Harvest plan, Harvest outlook, Reports.

v0.9.0: one harvest plan. Zones are harvested from the highest estimated average yield down; the
farmer sets how many full calendar days to wait after each zone is finished before the next one
starts (``harvestplanner.sequence.plan(..., wait_after_previous=...)``).

A data-guided harvest-planning tool. The question every page helps answer:
"Given the information available about my field, how should I organize my harvest?"

Thin views over the shared pipeline (``views.state.build``) and transparent calculation modules:
``harvestplanner.zones`` (yield-based harvest zones), ``harvestplanner.inspection`` (constrained
random points, KML / Shapefile) and ``harvestplanner.sequence`` (boxes, crew, days, zones that
wait). Internal data keeps the column name ``block``; the farmer sees "harvest zones".

Data basis kept explicit on every screen:
* the yield surface is a *historical* map interpolated from root samples dug at harvest in 2018 (source unit kg/ha,
  shown in t/ha), used to demonstrate a hypothetical harvest plan - not a pre-harvest inspection or a forecast;
* crop readiness comes only from real test digs (none are loaded, so every zone needs checking);
* "Ready / Still growing" is a labelled planning assumption; possible extra growth uses the
  published bulking range and is never added to boxes, person-days or harvest time;
* no prices, packout, labour costs or losses are known, so nothing is called more profitable.
"""
from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd
import streamlit as st

from harvestplanner import inspection as I
from harvestplanner import sequence as Q
from harvestplanner.bulking import (G_PER_PLANT_WEEK_CENTRAL, G_PER_PLANT_WEEK_HIGH, G_PER_PLANT_WEEK_LOW,
                                    PLANTS_PER_ACRE_HIGH, PLANTS_PER_ACRE_LOW)

from . import charts as CH
from . import interactive as IX
from . import theme as T
from .components import area_name, caption, esc, evidence, header, keynums, legend, md, note, section, split
from .fieldmap import farm_figure, pdf_figure
from .interactive import cell
from .nav import PAGES, ctx
from .state import S, yield_source

# v0.17.0: the 2018 samples were dug at harvest (Tedesco et al. 2021); the planning pages use the historical maps to
# demonstrate a hypothetical harvest plan - they are not pre-harvest inspection results.
HYPOTHETICAL = ("The application uses this historical map to demonstrate a hypothetical harvest-planning workflow; in an "
                "actual season, yield estimates and pre-harvest inspections would be needed before making operational "
                "decisions.")
DATA_BASIS = "Historical yield map from root samples dug at harvest in 2018, used here for a hypothetical harvest plan."
DATA_BASIS_FULL = ("Historical yield map interpolated (kriging) from root samples collected at harvest in 2018. "
                   + HYPOTHETICAL + " Source unit kg/ha as stated by the project team (not recorded in the GIS files), "
                   "shown in t/ha.")
DATA_BASIS_NDVI = "NDVI-based yield estimate (research reconstruction), used here for a hypothetical harvest plan."
DATA_BASIS_NDVI_FULL = ("Estimated root yield from a reconstructed Random Forest model that uses Sentinel-2 NDVI only "
                        "(Area 1: 9 Mar 2018, 356 GDD; Area 2: 5 Sep 2018, 544 GDD), trained on the root samples "
                        "collected at harvest in 2018 in the same field (Tedesco et al. 2021 method; new model, not the "
                        "published AutoML model). Not validated for other fields or seasons. Chosen on the Yield maps "
                        "page. " + HYPOTHETICAL)


def data_basis(full: bool = False) -> str:
    """What the planning yield map is: v0.12.0 text for the kriging map (default), or the NDVI estimate (v0.13.0)."""
    if S("s_ysrc") == "ndvi_rf":
        return DATA_BASIS_NDVI_FULL if full else DATA_BASIS_NDVI
    return DATA_BASIS_FULL if full else DATA_BASIS


def basis_tag() -> tuple:
    """(sub-text, evidence key) for estimated yield and production: interpolated (default) or predicted (NDVI)."""
    if S("s_ysrc") == "ndvi_rf":
        return "NDVI-based estimate (research)", "ndvi"
    return "from the 2018 harvest samples", "interpolated"


HELP = {
    "boxes": "Estimated production ÷ 25 kg per box.",
    "person_days": "One person working one full day. Person-days = boxes ÷ boxes per person per day.",
    "working_days": "Person-days ÷ number of workers: harvest days the whole crew needs for this zone.",
    "days_to_start": "Days from the start of the plan until work begins in this zone.",
    "days_in_field": "Average time in the field: area-weighted number of days the mapped parts of this zone stay unharvested, counted "
                     "from the start of the plan until each part is dug.",
    "condition": "Your planning assumption (Ready / Still growing), not a measurement.",
}


# --------------------------------------------------------------------------- shared helpers
def go(label: str, page: str, key: str, primary: bool = True, icon: str = None) -> None:
    """A button that opens the next screen."""
    if page in PAGES and st.button(label, type="primary" if primary else "secondary", key=key, icon=icon):
        st.session_state["_goto"] = page
        st.rerun()


def area(c) -> str:
    return S("s_area") if S("s_area") in c.fields else c.field_names[0]


def akey(f: str) -> tuple:
    return f, int(S("s_nblocks"))


def t_(kg: float) -> str:
    return f"{kg / 1000:,.1f} t"


def tha(kg_ha: float) -> str:
    return f"{kg_ha / 1000:,.1f} t/ha"


def ha(x: float) -> str:
    return f"{x:,.2f} ha"


def date_s(d) -> str:
    return f"{pd.Timestamp(d):%a %b %d}"


def stats(c, f: str) -> pd.DataFrame:
    return Q.block_stats(c.cells_blocks[f])


def blocks_of(c, f: str) -> list:
    return sorted(c.cells_blocks[f]["block"].unique())


def zone_color(c, f: str, b: str) -> str:
    return T.block_color(b, blocks_of(c, f))


def chip(color: str) -> str:
    return (f"<span class='chip' style='display:inline-block;width:12px;height:12px;border-radius:3px;"
            f"background:{color};margin-right:8px;vertical-align:-1px'></span>")


def zchip(c, f: str, b: str, bold: bool = True) -> str:
    return chip(zone_color(c, f, b)) + (f"<b>{esc(b)}</b>" if bold else esc(b))


def crop_status(c, f: str) -> dict:
    """Crop status from real test digs (grower words). No digs -> Dig to check."""
    out = {b: "Dig to check" for b in blocks_of(c, f)}
    if c.decision is not None and not c.events.empty:
        t = c.decision.table
        for _, r in t[t["field"] == f].iterrows():
            out[r["block"]] = T.GROWER.get(r["final_action"], "Dig to check")
    return out


def has_real_digs(c, f: str) -> bool:
    return not c.events.empty and (c.events["field"] == f).any() and not c.digs_synthetic


def class_q(c, f: str) -> int:
    return int(c.cells_blocks[f]["yield_class_num"].max())


def class_colors(c, f: str) -> list:
    q = class_q(c, f)
    return [T.ramp_pick(T.YIELD_RAMP, int(k) - 1, q) for k in c.cells_blocks[f]["yield_class_num"]]


def class_items(c, f: str) -> list:
    q = class_q(c, f)
    return [(T.class_name(k, q), T.ramp_pick(T.YIELD_RAMP, k - 1, q)) for k in range(q, 0, -1)]


def class_table(c, f: str) -> pd.DataFrame:
    cells = c.cells_blocks[f]
    q = class_q(c, f)
    d = cells.groupby("yield_class_num").agg(lo=("yield_kg_ha", "min"), hi=("yield_kg_ha", "max"),
                                              ha=("area_ha", "sum"), kg=("production_kg", "sum"))
    d = d.sort_index(ascending=False)
    d["name"] = [T.class_name(int(k), q) for k in d.index]
    d["share"] = d["kg"] / d["kg"].sum()
    d["color"] = [T.ramp_pick(T.YIELD_RAMP, int(k) - 1, q) for k in d.index]
    return d


def zone_mix(c, f: str, b: str) -> pd.Series:
    """Share of a zone's area in each yield class (highest class first)."""
    cells = c.cells_blocks[f]
    sub = cells[cells["block"] == b]
    return (sub.groupby("yield_class_num")["area_ha"].sum() / sub["area_ha"].sum()).sort_index(ascending=False)


def light(hex_color: str, amount: float = 0.55) -> str:
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    r, g, b = (int(v + (255 - v) * amount) for v in (r, g, b))
    return f"#{r:02X}{g:02X}{b:02X}"


def block_cell_colors(c, f: str, amount: float = 0.0) -> list:
    return [light(zone_color(c, f, b), amount) if amount else zone_color(c, f, b) for b in c.cells_blocks[f]["block"]]


# --------------------------------------------------------------------------- maps
def cell_tips(c, f: str, zones: bool = True, extra: Dict[str, str] = None) -> List[dict]:
    """Hover text for every map cell: zone, yield class, estimated yield and production, cell area."""
    cells = c.cells_blocks[f]
    q = class_q(c, f)
    out = []
    for b, k, y, kg, a in zip(cells["block"], cells["yield_class_num"], cells["yield_kg_ha"], cells["production_kg"],
                              cells["area_ha"]):
        cls = f"{T.class_name(int(k), q)} estimated yield"
        out.append(IX._tip(t=b if zones else cls, a=cls if zones else (extra or {}).get(b, ""),
                           b=f"Estimated yield {y / 1000:,.1f} t/ha",
                           c=f"Estimated production in this cell {kg:,.0f} kg (≈ {kg / Q.BOX_KG:,.0f} boxes)",
                           d=f"Cell area {a:.2f} ha ({a * 10000:,.0f} m²)",
                           e=(extra or {}).get(b, f"Estimate {basis_tag()[0]}") if zones else
                           f"Estimate {basis_tag()[0]}"))
    return out


def area_map(c, f: str, mode: str = "zones", labels: Dict[str, str] = None, points: pd.DataFrame = None,
             samples: bool = False, height: int = T.MAP_H, tips_extra: Dict[str, str] = None, key: str = None,
             cell_colors: list = None, label_chips: bool = True) -> None:
    """Field map drawn offline (Vega-Lite): yield or zone colours, zone boundaries and labels, inspection points,
    source samples and hover text. True proportions from the projected (UTM) grid; no basemap or map service."""
    g = c.fields[f]
    cells = c.cells_blocks[f]
    zones = mode != "classes"
    colors = cell_colors or class_colors(c, f)
    tips = cell_tips(c, f, zones, tips_extra)
    pts = IX.points_xy(points) if points is not None else None
    smp = IX.samples_xy(g) if samples else None
    lab = labels if zones else None
    chips = {b: zone_color(c, f, b) for b in blocks_of(c, f)} if (lab and label_chips) else None
    spec = IX.map_spec(cells, g.cell_w, g.cell_h, colors, tips, zones=zones, labels=lab, points=pts, samples=smp,
                       max_h=height, label_colors=chips)
    IX.show_vmap(spec, key=key)


def map_hint() -> str:
    # v0.17.0: touch screens get their own hint (theme.css shows one or the other; desktop text unchanged)
    return ("<div class='hp-cap'><span class='hp-hint-mouse'>Hover over the map for details. Drag to move and scroll "
            "to zoom; double-click to reset.</span><span class='hp-hint-touch'>Tap the map for details.</span></div>")


ZONE_LINE = ("Zone boundary", T.COLOR["field_line"], "line")       # white line with a dark edge, as drawn


# --------------------------------------------------------------------------- 1. FIELD OVERVIEW
def today():
    c = ctx()
    f = area(c)
    g = c.fields[f]
    header(c, "Field overview", f"What does {area_name(f)} look like, and how much production is estimated "
                                "across it?")
    md("<div class='hp-card'>" + keynums([
        ("Total area", ha(g.area_ha), "mapped area", ""),
        ("Estimated average yield", tha(g.production_kg / g.area_ha), basis_tag()[0], basis_tag()[1]),
        ("Estimated total production", t_(g.production_kg), f"≈ {g.production_kg / Q.BOX_KG:,.0f} boxes of 25 kg",
         basis_tag()[1]),
    ]) + "</div>")
    caption(f"{data_basis()} <span title='{esc(data_basis(True))}' style='cursor:help;border-bottom:1px dotted "
            "var(--text3)'>About this estimate</span>")
    left, right = split("today")
    with left:
        section("Estimated yield map", "Four classes, each a quarter of this area's map cells")
        area_map(c, f, "classes", key=f"map_today_{f}")
        legend(class_items(c, f))
        md(map_hint())
    with right:
        section("Estimated yield classes", "Production in each class adds up to the area total")
        d = class_table(c, f)
        mx = float(d["share"].max())
        rows = [[cell(f"{chip(x['color'])}<b>{esc(x['name'])}</b><span class='sub' style='margin-left:20px'>"
                      f"{x['ha']:,.2f} ha</span>", int(k)),
                 cell(f"{x['lo'] / 1000:,.1f} – {x['hi'] / 1000:,.1f}", x["lo"]),
                 cell(f"<b>{x['kg'] / 1000:,.1f}</b>", x["kg"]),
                 cell(f"<span style='display:inline-flex;align-items:center;gap:8px'><span style='display:inline-block;"
                      f"width:{28 * x['share'] / mx:.0f}px;height:10px;border-radius:3px;background:{x['color']}'>"
                      f"</span>{x['share']:.0%}</span>", x["share"])] for k, x in d.iterrows()]
        IX.table([{"label": "Class · area", "help": "Equal-count classes of the estimated yield map: each holds about a "
                                                    "quarter of the map cells. Below the name: its area."},
                  {"label": "Yield range<br>(t/ha)", "help": "Lowest – highest estimated yield of the cells in the class."},
                  {"label": "Production<br>(t)", "help": "Sum of the estimated production of the cells in the class."},
                  {"label": "Share", "help": "Share of the area's estimated production."}], rows,
                 foot=[f"Total<span class='sub' style='margin-left:0'>{d['ha'].sum():,.2f} ha</span>", "",
                       f"{d['kg'].sum() / 1000:,.1f}", "100%"], key="today_classes", row_px=58)
        st.session_state["today_classes"] = d[["name", "kg", "ha", "share"]].copy()
        lo, hi = d["lo"].min() / 1000, d["hi"].max() / 1000
        top = d.iloc[0]
        caption(f"Estimated yield ranges from {lo:,.1f} to {hi:,.1f} t/ha. The {top['name'].lower()} class covers "
                f"{top['ha'] / d['ha'].sum():.0%} of the area and gives {top['share']:.0%} of the estimated production.")
    st.write("")
    go("Next: define harvest zones", "zones", "go_today", icon=":material/arrow_forward:")


# --------------------------------------------------------------------------- 2. HARVEST ZONES
def suggested_order(c, f: str) -> list:
    """Planning suggestion: highest estimated average yield first (not a readiness assessment)."""
    return list(stats(c, f).sort_values("mean_kg_ha", ascending=False)["block"])


def zones_page():
    c = ctx()
    f = area(c)
    header(c, "Define harvest zones", f"Choose how many zones to harvest separately in {area_name(f)}. The app "
                                      "groups neighbouring parts of the field with similar estimated yield.")
    a, _ = st.columns([1, 1], vertical_alignment="bottom")
    a.segmented_control("Number of harvest zones", [2, 3, 4], key="s_nblocks", format_func=lambda n: f"{n} zones",
                        help="Zones group neighbouring parts with similar estimated yield. Each zone is one connected "
                             "piece, and zone areas stay within ±25% of an equal share.")
    stt = stats(c, f).sort_values("block")
    cells = c.cells_blocks[f]
    q = class_q(c, f)
    left, right = split("zones")
    with left:
        area_map(c, f, "zones", labels={x: x for x in stt["block"]}, key=f"map_zones_{f}")
        legend(class_items(c, f) + [ZONE_LINE], "Coloured square = zone colour")
        md(map_hint())
    with right:
        section("Zones", "Zone A has the highest estimated yield")
        cards = []
        for _, r in stt.iterrows():
            mix = zone_mix(c, f, r["block"])
            bar = "".join(f"<span title='{T.class_name(int(k), q)} {v:.0%}' style='display:inline-block;height:12px;"
                          f"width:{v * 100:.1f}%;background:{T.ramp_pick(T.YIELD_RAMP, int(k) - 1, q)}'></span>"
                          for k, v in mix.items())
            words = " · ".join(f"{T.class_name(int(k), q)} {v:.0%}" for k, v in mix.items() if v >= 0.005)
            cards.append(f"<div style='padding:11px 0;border-top:1px solid var(--border)'>"
                         f"<div style='display:flex;justify-content:space-between;align-items:baseline'>"
                         f"<span style='font-size:18px'>{zchip(c, f, r['block'])}</span>"
                         f"<span style='font-size:17px;font-weight:650'>{tha(r['mean_kg_ha'])}</span></div>"
                         f"<div class='hp-cap' style='margin:2px 0 7px'>estimated average yield · yield classes in "
                         f"the zone:</div>"
                         f"<div style='display:flex;border-radius:4px;overflow:hidden'>{bar}</div>"
                         f"<div class='hp-cap' style='margin-top:4px'>{words}</div></div>")
        md("".join(cards))
        section("Harvest sequence")
        o = suggested_order(c, f)
        md("<div style='font-size:18px;font-weight:650;margin:2px 0 4px;line-height:1.7'>"
           + " <span style='color:var(--text3)'>→</span> ".join(f"<span style='white-space:nowrap'>{zchip(c, f, b)}"
                                                               f"</span>" for b in o) + "</div>")
        st.caption("Highest estimated yield first. Not a readiness check.",
                   help="The sequence follows estimated yield only. Crop readiness can only be judged from test digs.")

    section("Zone summary", "Area, estimated yield, production and boxes for each zone.")
    rows = []
    for _, r in stt.iterrows():
        mix = zone_mix(c, f, r["block"])
        main = ", ".join(T.class_name(int(k), q) for k, v in mix.items() if v >= 0.25) or \
            T.class_name(int(mix.idxmax()), q)
        rows.append([cell(zchip(c, f, r["block"]), r["block"]), cell(f"{r['area_ha']:,.2f}", r["area_ha"]),
                     cell(f"{r['area_ha'] / stt['area_ha'].sum():.0%}", r["area_ha"]),
                     cell(f"<b>{r['mean_kg_ha'] / 1000:,.1f}</b>", r["mean_kg_ha"]),
                     cell(f"{r['production_kg'] / 1000:,.1f}", r["production_kg"]),
                     cell(f"{r['boxes']:,.0f}", r["boxes"]), cell(esc(main), main)])
    tot = stt[["area_ha", "production_kg", "boxes"]].sum()
    IX.table([{"label": "Zone"}, {"label": "Area<br>(ha)"}, {"label": "Share of<br>area"},
              {"label": "Estimated average<br>yield (t/ha)", "help": "Area-weighted mean of the estimated yield map "
                                                                      "inside the zone."},
              {"label": "Estimated<br>production (t)", "help": "Sum of the estimated cell production in the "
                                                                "zone."},
              {"label": "Boxes<br>(25 kg)", "help": HELP["boxes"]},
              {"label": "Main yield<br>classes", "align": "l", "help": "Yield classes covering at least a quarter of "
                                                                         "the zone's area."}], rows,
             foot=["Total", f"{tot['area_ha']:,.2f}", "100%",
                   f"{tot['production_kg'] / tot['area_ha'] / 1000:,.1f}", f"{tot['production_kg'] / 1000:,.1f}",
                   f"{tot['boxes']:,.0f}", ""], key="zones_table")
    y = cells["yield_kg_ha"]
    between = sum(len(s) * (s.mean() - y.mean()) ** 2 for _, s in y.groupby(cells["block"]))
    if between / max(((y - y.mean()) ** 2).sum(), 1e-9) < 0.25:
        note("Estimated yield varies little across this area, so the zones are mainly practical parts of the field.")
    st.session_state["last_zones"] = {"area": f, "n": int(S("s_nblocks")), "stats": stt.copy()}
    st.write("")
    go("Next: where to inspect", "inspect", "go_zones", icon=":material/arrow_forward:")


# --------------------------------------------------------------------------- 3. INSPECT - random points
def inspection_points(c, f: str) -> tuple:
    """(points, zones needing inspection). Kept in the session until regenerated."""
    import zlib
    status = crop_status(c, f)
    need = [b for b in blocks_of(c, f) if status.get(b) == "Dig to check"]
    seed = st.session_state.setdefault("pt_seeds", {}).setdefault(akey(f), 1)
    store = st.session_state.setdefault("inspection_points", {})
    sig = (seed, tuple(need), tuple(c.cells_blocks[f]["block"]))
    if akey(f) not in store or store[akey(f)][0] != sig:
        g = c.fields[f]
        base = zlib.crc32(f"{f}|{int(S('s_nblocks'))}".encode())          # deterministic across restarts
        pts = I.random_points(c.cells_blocks[f], need, g.cell_w, g.cell_h, g.epsg, 3,
                              seed=(base + 7919 * seed) % (2 ** 32))
        store[akey(f)] = (sig, pts)
    return store[akey(f)][1], need


def inspect():
    c = ctx()
    f = area(c)
    g = c.fields[f]
    header(c, "Inspect", f"Where should I check the crop in {area_name(f)} before deciding how to harvest?")
    pts, need = inspection_points(c, f)
    if not has_real_digs(c, f):
        note("<b>Dig at these points to check root size and readiness before harvest.</b> They are proposed scouting "
             "locations, not the 2018 yield-sampling points. Three points per zone are listed in the table.")
    has_samples = g.points is not None and not g.points.empty
    left, right = split("inspect")
    with left:
        section("Yield map, zones and inspection points")
        show_s = bool(st.session_state.get("show_samples")) and has_samples
        area_map(c, f, "zones", labels={x: x for x in blocks_of(c, f)}, points=pts, samples=show_s,
                 key=f"map_inspect_{f}")
        items = class_items(c, f) + [ZONE_LINE, ("New inspection point", T.COLOR["accent"], "dot")]
        if show_s:
            items.append(("2018 yield-sampling point", T.COLOR["surface"], "ring"))
        legend(items)
        st.toggle("Show the 2018 yield-sampling points", value=False, key="show_samples", disabled=not has_samples,
                  help="Where roots were dug at harvest in 2018 to build the yield map. They are not the proposed "
                       "inspection points.")
        md(map_hint())
    with right:
        section("Go to these points", "Dig at each point to assess root size and market readiness.")
        for b, k in pts.attrs.get("problems", {}).items():
            note(f"<b>{esc(b)}:</b> only {k} of 3 points fit at least 20 m inside the zone and 20 m apart. The zone is "
                 "too small or narrow for three points under these rules.", "alert")
        q = class_q(c, f)
        cells = c.cells_blocks[f]
        rows = []
        for r in pts.itertuples():
            hit = cells[((cells["cx"] - r.x).abs() <= g.cell_w / 2) & ((cells["cy"] - r.y).abs() <= g.cell_h / 2)]
            cls = T.class_name(int(hit["yield_class_num"].iloc[0]), q) if len(hit) else ""
            rows.append([cell(f"{chip(zone_color(c, f, r.block))}<b style='color:{T.COLOR['accent']}'>"
                              f"{esc(r.point_id)}</b>", r.point_id), cell(esc(cls), cls),
                         cell(f"{r.lat:.6f}", r.lat), cell(f"{r.lon:.6f}", r.lon)])
        IX.table([{"label": "Point", "help": "Letter = harvest zone (A1 is the first point in Zone A)."},
                  {"label": "Yield class", "align": "l", "help": "Estimated yield class of the map cell under the point."},
                  {"label": "Latitude"}, {"label": "Longitude"}], rows, key="inspect_points", row_px=41)
        caption("Latitude and longitude in WGS 84 decimal degrees, as used by phones and GPS units.")
        name = f"inspection_points_{f}_{int(S('s_nblocks'))}zones"
        a, b = st.container(), st.container()
        a.download_button("Download for phone or map apps (KML)", I.to_kml(pts, f"{area_name(f)} inspection points"),
                          f"{name}.kml", "application/vnd.google-earth.kml+xml", type="secondary",
                          icon=":material/download:", key="dl_kml", disabled=pts.empty, width="stretch")
        b.download_button("Download for GIS (Shapefile, ZIP)", I.to_shapefile_zip(pts, name), f"{name}.zip", "application/zip",
                          icon=":material/download:", key="dl_shp", disabled=pts.empty, width="stretch")
        if st.button("New random points", icon=":material/refresh:", key="regen_pts", width="stretch"):
            st.session_state["pt_seeds"][akey(f)] += 1
            st.rerun()
        st.caption("Points are at least 20 m inside each zone and 20 m apart.",
                   help="Distances are measured in metres on the projected map grid (UTM, EPSG:"
                        f"{g.epsg}), so every point is also 20 m from the field edge and from neighbouring zones. "
                        "Files carry WGS 84 latitude / longitude and the UTM coordinates. At each point, dig about "
                        "3 m (10 ft) of row, grade the roots (U.S. No. 1, canner, jumbo, cull) and weigh each grade.")
    st.write("")
    go("Next: plan the harvest", "plan", "go_inspect", icon=":material/arrow_forward:")


# --------------------------------------------------------------------------- 4. HARVEST PLAN
CONDITIONS = [Q.NOT_CHECKED, Q.READY, Q.GROWING]
WAIT_HELP = ("Full calendar days to wait after the previous zone is finished. The zone then starts on the next "
             "harvest day. 0 = start on the next harvest day after the previous zone is finished. The same crew moves "
             "from zone to zone, so two zones are never harvested at the same time; what the crew does while waiting "
             "is not modelled.")
GROWTH_SHORT = ("Possible additional root growth while the zone waits. This is an illustrative estimate based on "
                "published research, not a measurement or validated prediction for this field.")


def order(c, f: str) -> list:
    """The harvest sequence: highest estimated average yield first. Crop condition never reorders it."""
    return suggested_order(c, f)


def plan_waits(c, f: str) -> dict:
    """Farmer-defined waits (full calendar days after the previous zone is finished); first zone always 0."""
    o = order(c, f)
    w = st.session_state.setdefault("waits", {}).setdefault(akey(f), {})
    for b in o:
        w.setdefault(b, 0)
    w[o[0]] = 0
    return w


def plan_status(f: str, blocks) -> dict:
    """Crop condition per zone, set by the farmer after inspecting (default: Not checked)."""
    sc = st.session_state.setdefault("conditions", {}).setdefault(akey(f), {})
    for b in blocks:
        sc.setdefault(b, Q.NOT_CHECKED)
    return sc


def crew(c) -> Q.Crew:
    return Q.Crew(workers=int(S("s_workers")), boxes_per_person_day=float(S("s_boxes_pp")),
                  days_per_week=int(S("s_dpw")), start=pd.Timestamp(S("s_asof") or c.as_of).date())


def run_plan(c, f: str) -> dict:
    """The one harvest plan: yield order, farmer waits, farmer crop condition (same call for screen and PDF)."""
    o = order(c, f)
    return Q.plan(c.cells_blocks[f], crew(c), o, dict(plan_status(f, o)), Q.GROWTH_HORIZON_DAYS,
                  float(S("s_block_bearing")), c.fields[f].cell_w, wait_after_previous=dict(plan_waits(c, f)))


def _assumptions(c) -> None:
    box = st.container(border=True, key="plan_settings")
    a, b, d, e = box.columns(4)
    a.number_input("Workers", 1, 500, step=1, key="s_workers", help="People harvesting at the same time.")
    b.number_input("Boxes per person per day", 1.0, 400.0, step=1.0, key="s_boxes_pp", format="%g",
                   help="Assumption: how many 25-kg boxes one person fills in a day. 120 boxes = 3,000 kg (a planning "
                        "assumption for this demonstration, not a measured rate). Change it to match your crew.")
    d.number_input("Harvest days per week", 1, 7, step=1, key="s_dpw", help="Counted from Monday (6 = Monday–Saturday).")
    e.date_input("Harvest start date", key="s_asof", format="YYYY-MM-DD",
                 help="Zone A starts on this day, or on the next harvest day if this is not one.")
    box.caption(f"1 box = 25 kg, so {float(S('s_boxes_pp')):g} boxes = {float(S('s_boxes_pp')) * Q.BOX_KG:,.0f} kg per "
                f"person per day. This is a planning assumption, not a measured rate — change it to match your crew. "
                f"Harvest starts {pd.Timestamp(S('s_asof') or c.as_of):%a %b %d, %Y}.")


def _set_wait(f, b, key):
    st.session_state.setdefault("waits", {}).setdefault(akey(f), {})[b] = int(st.session_state.get(key) or 0)


def _set_cond(f, b, key):
    v = st.session_state.get(key)
    if v:
        st.session_state.setdefault("conditions", {}).setdefault(akey(f), {})[b] = v


GRID = [1.35, 0.75, 0.85, 0.95, 0.8, 0.95, 1.65, 1.05, 1.05]
GRID_HEAD = ["Zone", "Area<br>(ha)", "Est. yield<br>(t/ha)", "Production<br>(t)", "Boxes<br>(25 kg)", "Harvest<br>duration",
             "Planned waiting<br>period (days)", "Start", "Finish"]
WAIT_COL = 6


def _row(cols, vals, align, cls="hp-g"):
    for col, v, al in zip(cols, vals, align):
        col.markdown(f"<div class='{cls} {al[0]}'>{v}</div>", unsafe_allow_html=True)


def grid_css() -> None:
    """Rows of the editable grids: every cell is as tall as an input (40 px), so text and inputs line up."""
    md("<style>[class*='st-key-wide_'] [data-testid='stMarkdownContainer']{margin-bottom:0 !important}"
       ".hp-g{font-size:15px;min-height:43px;display:flex;align-items:center;padding:0 8px;"
       "font-variant-numeric:tabular-nums;white-space:nowrap}.hp-g.r{justify-content:flex-end}"
       ".hp-gh{font-size:12.5px;font-weight:650;color:var(--text2);line-height:1.25;padding:2px 8px 6px;"
       "overflow-wrap:normal;word-break:keep-all;display:flex;align-items:flex-end;height:100%}.hp-gh.r{justify-content:flex-end;"
       "text-align:right}.hp-gt{font-size:15px;font-weight:700;min-height:43px;display:flex;align-items:center;padding:0 8px;"
       "white-space:nowrap}.hp-gt.r{justify-content:flex-end}"
       "[class*='st-key-tot_'] [data-testid='stHorizontalBlock']{border-top:1.5px solid var(--border2);"
       "background:var(--subtle);border-radius:0 0 8px 8px}"
       ".hp-grow{border-bottom:1px solid var(--border)}"
       "[class*='st-key-wide_'] [data-testid='stNumberInput'] input{text-align:right;font-variant-numeric:tabular-nums}"
       "</style>")


def schedule_grid(c, f: str, P: dict) -> None:
    """The harvest schedule. Every zone after the first has a waiting-period stepper (− / + one day, or type);
    the first zone shows "Starts first". Wider than a small window allows -> scrolls sideways, never squeezed."""
    sb, tot = P["blocks"], P["totals"]
    waits = plan_waits(c, f)
    al = ["left", "right", "right", "right", "right", "right", "right", "left", "left"]
    grid_css()
    with st.container(border=True):
        with st.container(key="wide_sched"):
            _row(st.columns(GRID, vertical_alignment="bottom", gap=None), GRID_HEAD, al, "hp-gh")
            for i, r in sb.iterrows():
                cols = st.columns(GRID, vertical_alignment="center", gap=None)
                b = r["block"]
                vals = [f"<b style='margin-right:8px;color:var(--text2)'>{int(r['position'])}</b>{zchip(c, f, b)}",
                        f"{r['area_ha']:,.2f}", f"{r['production_kg'] / r['area_ha'] / 1000:,.1f}",
                        f"{r['production_kg'] / 1000:,.1f}", f"{r['boxes']:,.0f}", f"{r['crew_days']:,.1f} days"]
                _row(cols[:WAIT_COL], vals, al[:WAIT_COL])
                k = f"w_{f}_{int(S('s_nblocks'))}_{b}"
                if int(r["position"]) == 1:
                    cols[WAIT_COL].markdown("<div class='hp-g r' style='color:var(--text3)'>Starts first</div>",
                                            unsafe_allow_html=True)
                else:
                    cols[WAIT_COL].number_input("Wait (days)", min_value=0, max_value=365, value=int(waits.get(b, 0)),
                                                step=1, key=k, label_visibility="collapsed", on_change=_set_wait,
                                                args=(f, b, k))
                _row(cols[WAIT_COL + 1:], [date_s(r["start_date"]), date_s(r["finish_date"])], al[WAIT_COL + 1:])
            _row(st.container(key="tot_sched").columns(GRID, gap=None), ["Total", f"{tot['area_ha']:,.2f}",
                                              f"{tot['production_kg'] / tot['area_ha'] / 1000:,.1f}",
                                              f"{tot['production_kg'] / 1000:,.1f}", f"{tot['boxes']:,.0f}",
                                              f"{tot['working_days']:,.1f} days", f"{tot['wait_total']:.0f} days",
                                              date_s(tot["first_start"]), date_s(tot["finish_date"])], al, "hp-gt")
    md("<div class='hp-cap hp-narrow'>On a narrow window, scroll sideways in the table to see every column.</div>")
    caption("Planned waiting period: use − and + (one day at a time) or type a number of days. " + WAIT_HELP)


def key_numbers_html(tot: dict) -> str:
    """Plan results: four tiles, the expected completion first and emphasised."""
    tiles_ = [("Expected completion", date_s(tot["finish_date"]), f"harvest starts {date_s(tot['first_start'])}", True),
              ("Total calendar duration", f"{tot['plan_days']} calendar days", "first start to last finish, including "
                                                                              "planned waiting periods", False),
              ("Active harvesting time", f"{tot['working_days']:,.1f} working days", "time the crew spends harvesting",
               False),
              ("Total boxes", f"{tot['boxes']:,.0f}", "25-kg boxes, from the estimated production", False)]
    return ("<div class='hp-card'><div class='hp-nums hp-nums4'>" + "".join(
        f"<div class='hp-num{' hl' if hl else ''}'><div class='k'>{esc(k)}</div><div class='v'>{v}</div>"
        f"<div class='s'>{sub}</div></div>" for k, v, sub, hl in tiles_) + "</div></div>")


def how_time_md(tot: dict) -> str:
    return (f"- **Boxes** = estimated production ÷ 25 kg = **{tot['boxes']:,.0f}**.\n"
            f"- **Person-days** (one person working one full day) = boxes ÷ boxes per person per day = "
            f"{tot['boxes']:,.0f} ÷ {tot['boxes_per_person_day']:g} = **{tot['worker_days']:,.0f}**.\n"
            f"- **Active harvesting time** = person-days ÷ workers = {tot['worker_days']:,.0f} ÷ {tot['workers']} = "
            f"**{tot['working_days']:,.1f} working days**. Each zone starts on a new day, so the crew is in the "
            f"field on {tot['harvest_days']} harvest days.\n"
            f"- **Total calendar duration** = calendar days from the first zone's start "
            f"({date_s(tot['first_start'])}) to the last zone's finish ({date_s(tot['finish_date'])}) = "
            f"**{tot['plan_days']} days**, including {tot['wait_total']:.0f} planned waiting days and non-harvest "
            "days. The crew is not assumed to work during the waits.\n"
            "- Possible additional root growth is never added to production, boxes or time.")


def growth_sources_md() -> str:
    """Plain explanation of the growth estimate; every number comes from the code that calculates it."""
    from harvestplanner.units import ACRE_PER_HA
    ce = Q.TEXTBOOK_KG_HA_DAY["central"]
    h = int(Q.GROWTH_HORIZON_DAYS)
    plants_ha = PLANTS_PER_ACRE_LOW * ACRE_PER_HA
    return (
        f"1. **Published rate:** {G_PER_PLANT_WEEK_CENTRAL:g} g of storage root per plant per week (central value "
        "reported by Lowe & Wilson 1974, as summarised by Wilson 1982).\n"
        f"2. **Assumed plant population:** {PLANTS_PER_ACRE_LOW:,} plants per acre = {plants_ha:,.0f} plants per "
        "hectare (lower plant-population example in UGA Extension Bulletin 1489). The real population of these fields "
        "is not known.\n"
        f"3. **Conversion:** {G_PER_PLANT_WEEK_CENTRAL:g} g × {plants_ha:,.0f} plants/ha ÷ 7 days ÷ 1,000 = "
        f"**{ce:.0f} kg per hectare per day**.\n"
        f"4. **Calculation:** for every 10 m map cell of a zone marked *Still growing*: {ce:.0f} kg/ha/day × cell "
        f"area × days that cell stays in the field before it is dug — **counting at most the first {h} days**. The "
        "zone value is the sum of its cells. *Ready* zones: no estimate. *Not checked* zones: no estimate is shown.\n"
        f"5. **Why at most {h} days:** a single average rate from the literature can only describe a short period; "
        f"real bulking speeds up, slows down and differs by cultivar and season. {h} days is a **short calculation "
        "horizon chosen for this project, not a biological limit** — roots do not stop growing then, and no "
        f"published source sets this number. Waiting longer than {h} days is not estimated; the table marks zones "
        "where part of the area waits longer.\n"
        "6. **Uncertainty:** it is not certain whether the published rate is dry or fresh root mass (if dry, the "
        "fresh-weight equivalent would be several times larger). Cultivar, planting density, crop age and growth "
        "observations for these fields are not available.\n\n"
        "The result is **illustrative**: not a measurement, not a validated prediction and not guaranteed "
        "production. It is never added to the estimated production, boxes or harvesting time. Waiting also carries "
        "risks that are not calculated (oversized roots, weather, pests, losses).")


def waiting_grid(c, f: str, P: dict) -> None:
    sb, tot = P["blocks"], P["totals"]
    cond = plan_status(f, sb["block"])
    G = [1.0, 3.6, 1.1, 1.2, 1.6]
    al = ["left", "left", "right", "right", "right"]
    grid_css()
    with st.container(border=True), st.container(key="wide_cond"):
        _row(st.columns(G, vertical_alignment="bottom", gap="small"),
             ["Zone", "Crop condition (your assessment)", "Days until harvest starts", "Average time in the field (days)",
              "Possible additional root growth (t)"], al, "hp-gh")
        for _, r in sb.iterrows():
            b = r["block"]
            cols = st.columns(G, vertical_alignment="center", gap="small")
            cols[0].markdown(f"<div class='hp-g'>{zchip(c, f, b)}</div>", unsafe_allow_html=True)
            k = f"cond_{f}_{int(S('s_nblocks'))}_{b}"
            cols[1].segmented_control("Crop condition", CONDITIONS, default=cond.get(b, Q.NOT_CHECKED), key=k,
                                      label_visibility="collapsed", on_change=_set_cond, args=(f, b, k),
                                      help="Your assessment after inspecting the zone. It does not change the "
                                           "harvest order.")
            c_ = cond.get(b, Q.NOT_CHECKED)
            beyond = (f"<span style='display:block;font-size:12px;line-height:1.2;color:var(--text3)' title='Part of "
                      f"the zone waits longer than {int(Q.GROWTH_HORIZON_DAYS)} days; only the first "
                      f"{int(Q.GROWTH_HORIZON_DAYS)} days of waiting are counted.'>first {int(Q.GROWTH_HORIZON_DAYS)} "
                      f"days of waiting only</span>" if r["share_beyond_horizon"] > 0.005 else "")
            extra = (f"<span style='text-align:right'><b>+{r['extra_kg_central'] / 1000:,.1f}</b>{beyond}</span>"
                     if c_ == Q.GROWING else
                     "<span style='color:var(--text3)'>none</span>" if c_ == Q.READY else
                     "<span style='color:var(--text3)' title='Mark the crop condition after inspecting'>–</span>")
            _row(cols[2:], [f"{r['days_to_start']:.0f}", f"{r['wait_days']:.0f}", extra], al[2:])
        growing = any(cond.get(b, Q.NOT_CHECKED) == Q.GROWING for b in sb["block"])
        _row(st.container(key="tot_cond").columns(G, gap="small"), ["Total", "", "", f"{tot['mean_days_in_field']:.0f}",
                             f"+{tot['extra_kg_central'] / 1000:,.1f}" if growing else
                             "<span style='color:var(--text3)'>–</span>"], al, "hp-gt")


def store_plan(c, f: str) -> dict:
    """Run the one harvest plan and keep it for the next pages and the tests."""
    P = run_plan(c, f)
    st.session_state["last_plan"] = {"area": f, "order": order(c, f), "blocks": P["blocks"], "totals": P["totals"],
                                     "waits": dict(plan_waits(c, f)),
                                     "status": dict(plan_status(f, P["blocks"]["block"])),
                                     "calendar": P["cells"].attrs["calendar"]}
    return P


def plan():
    c = ctx()
    f = area(c)
    header(c, "Harvest plan", f"How should the harvest of {area_name(f)} be organized?")
    section("Plan settings")
    _assumptions(c)
    P = store_plan(c, f)
    tot = P["totals"]
    section(f"Harvest schedule — {area_name(f)}", "Zones are harvested from the highest estimated yield down. Set how "
                                                 "many days to wait after each zone is finished before the next one "
                                                 "starts; the dates update immediately.")
    schedule_grid(c, f, P)
    section("Plan results", f"{tot['workers']} workers × {tot['boxes_per_person_day']:g} boxes per person per day "
                            f"({tot['workers'] * tot['boxes_per_person_day']:,.0f} boxes per harvest day) · "
                            f"{int(S('s_dpw'))} harvest days per week")
    md(key_numbers_html(tot))
    with st.expander("How the time is calculated"):
        st.markdown(how_time_md(tot))
    st.write("")
    go("Next: view harvest outlook", "outlook", "go_plan", icon=":material/arrow_forward:")


# --------------------------------------------------------------------------- 5. HARVEST OUTLOOK
def zone_colors(c, f: str) -> dict:
    return {b: zone_color(c, f, b) for b in blocks_of(c, f)}


OUTLOOK_H = 400                     # px: height shared by the outlook map and calendar


def outlook():
    c = ctx()
    f = area(c)
    header(c, "Harvest outlook", "See when each zone will be harvested and what may happen while the other zones "
                                 "remain in the field.")
    P = store_plan(c, f)
    sb, tot = P["blocks"], P["totals"]
    o = list(sb["block"])
    cal = P["cells"].attrs["calendar"]
    section(f"Harvest sequence and calendar — {area_name(f)}",
            f"Harvest starts {date_s(tot['first_start'])} and finishes {date_s(tot['finish_date'])}: "
            f"{tot['plan_days']} calendar days in total, including planned waiting periods, of which "
            f"{tot['working_days']:,.1f} working days are active harvesting.")
    zc = zone_colors(c, f)
    g = c.fields[f]
    h = OUTLOOK_H                                             # map and calendar share one height
    left, right = split("outlook", [5, 6])                 # side by side; stacked on small screens
    with left:
        area_map(c, f, "zones", labels={z: f"{i + 1}. {z}" for i, z in enumerate(o)}, height=h,
                 key=f"map_outlook_{f}", cell_colors=[zc[z] for z in c.cells_blocks[f]["block"]], label_chips=False,
                 tips_extra={z: f"Harvest order {i + 1} · {date_s(cal[z]['start'])} → {date_s(cal[z]['finish'])}"
                             for i, z in enumerate(o)})
        md(map_hint())
    with right:
        mh = IX.map_size(c.cells_blocks[f], g.cell_w, g.cell_h, max_h=h)[1]
        IX.vchart(CH.plan_calendar_chart(P, zc, height=max(mh - 26, 46 * len(o))), key=f"outlook_cal_{f}")
        any_wait = bool((sb["wait_before"] > 0).any())
        legend([(f"{i + 1}. {z} — harvest days", zc[z]) for i, z in enumerate(o)] +
               ([("Planned waiting period", CH.CAL_WAIT, "thin")] if any_wait else []) +
               [("Remaining in the field before harvest", CH.WAIT_GREY)],
               "White gaps in a coloured bar are non-harvest days." +
               ("" if any_wait else " No planned waiting periods in this plan."))
    st.write("")
    section("Zones that remain in the field", "Possible additional root growth while the zone waits. This is an "
                                                  "illustrative estimate based on published research, not a "
                                                  "measurement or validated prediction for this field.")
    note("<b>Crop condition affects only the growth estimate in this table.</b> It does not change the harvest "
         "order or the dates; those come from the Harvest plan page.")
    waiting_grid(c, f, P)
    md("<div class='hp-cap hp-narrow'>On a narrow window, scroll sideways in the table to see every column.</div>")
    with st.expander("How this estimate is calculated"):
        st.markdown(growth_sources_md())
    st.write("")
    go("Next: create the report", "reports", "go_outlook", icon=":material/arrow_forward:")


# --------------------------------------------------------------------------- 5. REPORTS
def report_content(c, f: str) -> dict:
    """Everything the PDF shows, computed with the same functions as the screens (also used by tests)."""
    g = c.fields[f]
    stt = stats(c, f)
    cr = crew(c)
    pts, need = inspection_points(c, f)
    P = run_plan(c, f)
    return {"area": f, "area_ha": g.area_ha, "production_kg": g.production_kg, "classes": class_table(c, f),
            "blocks": stt, "order": order(c, f), "crew": cr, "points": pts, "need": need, "plan": P,
            "waits": dict(plan_waits(c, f)), "status": dict(plan_status(f, stt["block"]))}


MAP_W, MAP_MAX_H = 5.2, 3.0        # PDF map size (inches): compact, north-up, never stretched


def _pdf_summary(R: dict) -> list:
    """Executive-summary tiles: the same numbers as the Harvest plan page."""
    cr, tot = R["crew"], R["plan"]["totals"]
    return [("Total area", ha(R["area_ha"]), "mapped area"),
            ("Estimated average yield", tha(R["production_kg"] / R["area_ha"]), basis_tag()[0]),
            ("Estimated total production", t_(R["production_kg"]), "from the estimated yield map"),
            ("Total boxes (25 kg)", f"{tot['boxes']:,.0f}", "estimated production ÷ 25 kg"),
            ("Workers", f"{cr.workers}", "people harvesting at the same time"),
            ("Boxes per person per day", f"{cr.boxes_per_person_day:g}",
             f"= {cr.boxes_per_person_day * Q.BOX_KG:,.0f} kg · planning assumption"),
            ("Active harvesting time", f"{tot['working_days']:,.1f} working days", "time the crew spends harvesting"),
            ("Total calendar duration", f"{tot['plan_days']} calendar days", "first start to last finish, incl. waits"),
            ("Expected completion", date_s(tot["finish_date"]), f"harvest starts {date_s(tot['first_start'])}")]


def plan_pdf(c, f: str) -> bytes:
    """The harvest plan report: same plan result (schedule, calendar, growth) as the screens."""
    from harvestplanner import __version__
    from harvestplanner.report import build_plan_report
    R = report_content(c, f)
    cr, pts, P = R["crew"], R["points"], R["plan"]
    sb, tot = P["blocks"], P["totals"]
    g = c.fields[f]
    d = R["classes"]
    stt = R["blocks"].sort_values("block")
    q = class_q(c, f)
    zc = zone_colors(c, f)
    classes = class_items(c, f)
    h = int(Q.GROWTH_HORIZON_DAYS)
    n_samples = 0 if g.points is None else len(g.points)
    main = {}
    for b in stt["block"]:
        mix = zone_mix(c, f, b)
        main[b] = ", ".join(T.class_name(int(k), q) for k, v in mix.items() if v >= 0.25) or \
            T.class_name(int(mix.idxmax()), q)
    growth, gcol = [], []
    for _, r in sb.iterrows():
        cnd = R["status"].get(r["block"], Q.NOT_CHECKED)
        star = " *" if (cnd == Q.GROWING and r["share_beyond_horizon"] > 0.005) else ""
        growth.append([f"{int(r['position'])}. {r['block']}", cnd, f"{r['days_to_start']:.0f}", f"{r['wait_days']:.0f}",
                       f"+{r['extra_kg_central'] / 1000:,.1f}{star}" if cnd == Q.GROWING else
                       ("none" if cnd == Q.READY else "not estimated")])
        gcol.append(zc[r["block"]])
    any_growing = any(R["status"].get(b, Q.NOT_CHECKED) == Q.GROWING for b in sb["block"])

    # outlook figures: map and calendar at the same printed height
    omap = pdf_figure(c, f, [zc[z] for z in c.cells_blocks[f]["block"]],
                      labels={b: f"{i + 1}. {b}" for i, b in enumerate(R["order"])}, width_in=2.7, max_h_in=2.6)
    ow, oh = omap.get_size_inches()
    cal_w = 7.0 - min(ow, 2.7) - 0.25
    ocal = CH.plan_calendar_figure(P, zc, width_in=cal_w, height_in=max(oh, 0.55 * len(sb) + 0.8))

    items = [
        ("sec", "Field overview"),
        ("tablefig", dict(head=None, align=["l", "l"], widths_in=[1.4, 1.9], rows=[
            ["Mapped area", f"{ha(R['area_ha'])}<br/>{len(c.cells_blocks[f]):,} map cells of "
                            f"{g.cell_w:.0f} m × {g.cell_h:.0f} m"],
            ["Estimated average yield", tha(R["production_kg"] / R["area_ha"])],
            ["Estimated total production", f"{t_(R['production_kg'])}<br/>≈ {R['production_kg'] / Q.BOX_KG:,.0f} "
                                           "boxes of 25 kg"],
            ["Source yield samples", (f"{n_samples:,} root samples dug at harvest in 2018" if yield_source() == "kriging"
                                      else f"{n_samples:,} root samples dug at harvest in 2018 (model training)")
             if n_samples else "not available"],
            ["Coordinate system", f"WGS 84 / UTM zone 22S (EPSG:{g.epsg})<br/>distances in metres"],
            ["Harvest zones in this plan", f"{len(sb)}"]]),
         pdf_figure(c, f, class_colors(c, f), show_blocks=False, legend_items=classes, width_in=3.4, max_h_in=2.6),
         3.4, 2.6,
         f"Figure 1 (right). Estimated yield map of {esc(area_name(f))} in four classes, each holding about a "
         "quarter of the map cells. North is up; the scale bar is 100 m."),
        ("p", data_basis(True)),
        ("sec", "Estimated yield distribution"),
        ("table", dict(head=["Yield class", "Yield range (t/ha)", "Area (ha)", "Share of area",
                             "Estimated production (t)", "Share of production"],
                       align=["l", "r", "r", "r", "r", "r"], widths_in=[1.35, 1.25, 0.95, 1.05, 1.3, 1.1],
                       rows=[[x["name"], f"{x['lo'] / 1000:.1f} – {x['hi'] / 1000:.1f}", f"{x['ha']:.2f}",
                              f"{x['ha'] / d['ha'].sum():.0%}", f"{x['kg'] / 1000:,.1f}", f"{x['share']:.0%}"]
                             for _, x in d.iterrows()],
                       zone_colors=list(d["color"]),
                       total=["Total", "", f"{d['ha'].sum():.2f}", "100%", f"{d['kg'].sum() / 1000:,.1f}", "100%"]),
         "Classes are relative to this area (quartiles of its map cells); a class name in one area is not "
         "comparable with the same name in another."),
        ("sec", "Harvest-zone characteristics"),
        ("fig", pdf_figure(c, f, class_colors(c, f), labels={b: b for b in stt["block"]},
                           legend_items=classes + [ZONE_LINE]), MAP_W, MAP_MAX_H,
         "Figure 2. Harvest zones drawn over the estimated yield classes. Zone A has the highest estimated average "
         "yield."),
        ("table", dict(head=["Zone", "Area (ha)", "Share of area", "Estimated yield (t/ha)", "Estimated production (t)",
                             "Boxes (25 kg)", "Main yield classes"],
                       align=["l", "r", "r", "r", "r", "r", "l"], widths_in=[0.92, 0.7, 0.7, 1.0, 1.1, 0.85, 1.73],
                       rows=[[r["block"], f"{r['area_ha']:.2f}", f"{r['area_ha'] / stt['area_ha'].sum():.0%}",
                              f"{r['mean_kg_ha'] / 1000:.1f}", f"{r['production_kg'] / 1000:,.1f}",
                              f"{r['boxes']:,.0f}", main[r["block"]]] for _, r in stt.iterrows()],
                       zone_colors=[zc[b] for b in stt["block"]],
                       total=["Total", f"{stt['area_ha'].sum():.2f}", "100%",
                              f"{stt['production_kg'].sum() / stt['area_ha'].sum() / 1000:.1f}",
                              f"{stt['production_kg'].sum() / 1000:,.1f}", f"{stt['boxes'].sum():,.0f}", ""]),
         "Zones group neighbouring parts of the field with similar estimated yield; each is one connected piece. "
         "Main yield classes cover at least a quarter of the zone's area."),
        ("sec", "Inspection points and locations"),
        ("fig", pdf_figure(c, f, class_colors(c, f), labels={b: b for b in stt["block"]}, points=pts,
                           legend_items=classes + [ZONE_LINE, ("Inspection point", T.COLOR["accent"], "dot")]),
         MAP_W, MAP_MAX_H,
         "Figure 3. Proposed inspection points (three per zone; not the 2018 sampling points). Dig at each point to "
         "check root size and market readiness."),
        ("table", dict(head=["Point", "Zone", "Yield class", "Latitude", "Longitude", "UTM x (m)", "UTM y (m)"],
                       align=["l", "l", "l", "r", "r", "r", "r"], widths_in=[0.6, 0.75, 1.0, 1.1, 1.15, 1.2, 1.2],
                       rows=[[r.point_id, r.block, _point_class(c, f, r, q), f"{r.lat:.6f}", f"{r.lon:.6f}",
                              f"{r.x:,.1f}", f"{r.y:,.1f}"] for r in pts.itertuples()],
                       zone_colors=[zc[r.block] for r in pts.itertuples()]),
         f"Points are at least 20 m inside each zone and 20 m apart. Latitude and longitude in WGS 84 decimal "
         f"degrees; UTM coordinates in EPSG:{g.epsg}. At each point, dig about 3 m (10 ft) of row, grade the roots "
         "and weigh each grade."),
        ("sec", "Harvest plan and operational assumptions"),
        ("table", dict(head=["Assumption", "Value", "Basis"], align=["l", "r", "l"], widths_in=[2.2, 1.6, 3.2], rows=[
            ["Harvest start date", date_s(cr.start), "set on the Harvest plan page"],
            ["Workers", f"{cr.workers}", "people harvesting at the same time"],
            ["Boxes per person per day", f"{cr.boxes_per_person_day:g}", "operational planning assumption"],
            ["Kilograms per person per day", f"{cr.boxes_per_person_day * Q.BOX_KG:,.0f} kg", "boxes × 25 kg"],
            ["Crew capacity per harvest day", f"{cr.workers * cr.boxes_per_person_day:,.0f} boxes",
             "workers × boxes per person per day"],
            ["Harvest days per week", f"{cr.days_per_week}", "counted from Monday"],
            ["Box size", "25 kg", ""]]),
         "Boxes per person per day is an assumption for this demonstration, not a measured or validated rate. "
         "Replace it with your crew's own rate."),
        ("sub", "Harvest schedule"),
        ("table", dict(head=["Order", "Zone", "Boxes (25 kg)", "Harvest duration (working days)",
                             "Planned waiting period (days)", "Start", "Finish"],
                       align=["r", "l", "r", "r", "r", "l", "l"], widths_in=[0.55, 0.8, 0.95, 1.25, 1.25, 1.1, 1.1],
                       rows=[[int(r["position"]), r["block"], f"{r['boxes']:,.0f}", f"{r['crew_days']:.1f}",
                              "starts first" if int(r["position"]) == 1 else f"{r['wait_before']:.0f}",
                              date_s(r["start_date"]), date_s(r["finish_date"])] for _, r in sb.iterrows()],
                       zone_colors=[zc[b] for b in sb["block"]],
                       total=["", "Total", f"{tot['boxes']:,.0f}", f"{tot['working_days']:.1f}",
                              f"{tot['wait_total']:.0f}", date_s(tot["first_start"]), date_s(tot["finish_date"])]),
         "Zones are harvested from the highest estimated yield down. Planned waiting period = full calendar days "
         "after the previous zone is finished; the zone then starts on the next harvest day. One crew moves from "
         "zone to zone, so zones never overlap."),
        ("sub", "How the time is calculated"),
        ("bullets", [f"<b>Person-days</b> = boxes ÷ boxes per person per day = {tot['boxes']:,.0f} ÷ "
                     f"{cr.boxes_per_person_day:g} = {tot['worker_days']:,.0f}.",
                     f"<b>Active harvesting time</b> = person-days ÷ workers = {tot['worker_days']:,.0f} ÷ {cr.workers} "
                     f"= {tot['working_days']:,.1f} working days. Each zone starts on a new day, so the crew is in the "
                     f"field on {tot['harvest_days']} harvest days.",
                     f"<b>Total calendar duration</b> = {date_s(tot['first_start'])} to {date_s(tot['finish_date'])} = "
                     f"{tot['plan_days']} calendar days, including {tot['wait_total']:.0f} planned waiting days and "
                     "non-harvest days.",
                     "Possible additional root growth is never added to production, boxes or time."]),
        ("sec", "Harvest outlook and waiting periods"),
        ("figrow", [(omap, 2.7, 2.6), (ocal, cal_w, max(oh, 0.55 * len(sb) + 0.8))],
         "Figure 4. Harvest order on the map and in the calendar (same zone colours). Coloured bars: harvest days "
         "(white gaps are non-harvest days). Amber thin bar: planned waiting period. Light grey: the zone remains in "
         "the field before its harvest starts."),
        ("table", dict(head=["Zone", "Crop condition", "Days until harvest starts", "Average time in the field (days)",
                             "Possible additional root growth (t)"],
                       align=["l", "l", "r", "r", "r"], widths_in=[1.0, 1.35, 1.35, 1.6, 1.7], rows=growth,
                       zone_colors=gcol,
                       total=["Total", "", "", f"{tot['mean_days_in_field']:.0f}",
                              f"+{tot['extra_kg_central'] / 1000:,.1f}" if any_growing else "–"]),
         "Days until harvest starts: from the plan start to the zone's first harvest day. Average time in the field: "
         "area-weighted days the parts of the zone stay unharvested. " + GROWTH_SHORT + " Estimated only for zones "
         f"marked Still growing, for at most the first {h} days of waiting (* = part of the zone waits longer)."),
        ("sec", "Assumptions and limitations"),
        ("bullets", [
            "<b>Estimated yield.</b> " + data_basis(True),
            "<b>Harvest order</b> follows estimated yield only. Crop readiness is never inferred from the map; it "
            "comes from test digs and your own assessment.",
            f"<b>Boxes and time</b> use the estimated production, 25-kg boxes and the crew settings above "
            f"({cr.workers} workers × {cr.boxes_per_person_day:g} boxes per person per day). The productivity is a "
            "planning assumption for this demonstration, not a validated rate.",
            "<b>Crop condition</b> (Ready / Still growing / Not checked) is your planning assumption, not a "
            "measurement.",
            f"<b>Possible additional root growth:</b> {G_PER_PLANT_WEEK_CENTRAL:g} g per plant per week (Lowe &amp; "
            f"Wilson 1974, via Wilson 1982) × {PLANTS_PER_ACRE_LOW:,} plants per acre (UGA Extension Bulletin 1489) = "
            f"{Q.TEXTBOOK_KG_HA_DAY['central']:.0f} kg/ha a day, counted for at most {h} days of waiting — a "
            "calculation horizon chosen for this project, not a biological limit. Whether the published rate is dry "
            "or fresh mass is uncertain; cultivar, planting density, crop age and field conditions are not known. "
            "Illustrative only; never added to production, boxes or time.",
            "<b>Not modelled:</b> prices, costs, packout, losses, weather and what the crew does during waiting "
            "periods.",
            "<b>Maps</b> are drawn from the project's own field data only, with no background imagery."]),
    ]
    meta = {"title": "Sweet Potato Harvest Plan", "area": area_name(f), "generated": pd.Timestamp.today(),
            "version": __version__, "start": f"Harvest start {pd.Timestamp(cr.start):%B %d, %Y} · {len(sb)} harvest zones",
            "summary_note": "Estimated values come from the estimated yield map; workers, boxes per person per day and "
                            "waiting periods are planning assumptions."}
    return build_plan_report(meta, _pdf_summary(R), items)


def _point_class(c, f: str, r, q: int) -> str:
    g = c.fields[f]
    cells = c.cells_blocks[f]
    hit = cells[((cells["cx"] - r.x).abs() <= g.cell_w / 2) & ((cells["cy"] - r.y).abs() <= g.cell_h / 2)]
    return T.class_name(int(hit["yield_class_num"].iloc[0]), q) if len(hit) else ""


REPORT_SECTIONS = ["Field overview", "Estimated yield distribution", "Harvest-zone characteristics",
                   "Inspection points and locations", "Harvest plan and operational assumptions",
                   "Harvest outlook and waiting periods", "Assumptions and limitations"]


def report_signature(c, f: str) -> tuple:
    """Everything that changes the report; a stored PDF made with other settings is out of date.
    v0.17.0: also the yield source and a fingerprint of the map the report is drawn from (zones and yields of every
    cell) and of the inspection points, so any change to the report's content marks it out of date."""
    import hashlib
    cells = c.cells_blocks[f]
    h = hashlib.md5()
    h.update(pd.util.hash_pandas_object(cells[["block", "yield_kg_ha"]], index=False).to_numpy().tobytes())
    pts, _ = inspection_points(c, f)
    h.update(pd.util.hash_pandas_object(pts[["point_id", "x", "y"]], index=False).to_numpy().tobytes())
    return (f, yield_source(), int(S("s_nblocks")), int(S("s_workers")), float(S("s_boxes_pp")), int(S("s_dpw")),
            str(S("s_asof")), tuple(sorted(plan_waits(c, f).items())),
            tuple(sorted(plan_status(f, blocks_of(c, f)).items())),
            st.session_state.get("pt_seeds", {}).get(akey(f), 1), h.hexdigest())


def report_name(f: str) -> str:
    src = "_NDVI" if yield_source() == "ndvi_rf" else ""                     # v0.17.0: tell the two sources apart
    return (f"Sweet-Potato-Harvest-Plan_{area_name(f).replace(' ', '-')}_{int(S('s_nblocks'))}-zones_"
            f"{pd.Timestamp(S('s_asof')):%Y-%m-%d}{src}.pdf")


def pdf_preview(pdf: bytes, width_px: int = 520):
    """PNG of page 1 and the page count (pypdfium2 if installed; otherwise no picture)."""
    try:
        import io

        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(pdf)
        n = len(doc)
        page = doc[0]
        img = page.render(scale=width_px / page.get_width()).to_pil()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue(), n
    except Exception:
        try:
            from pypdf import PdfReader
            import io
            return None, len(PdfReader(io.BytesIO(pdf)).pages)
        except Exception:
            return None, None


def season_report_block(c, f: str) -> None:
    """v0.17.0 - Report 1: the Sweet Potato Growing Season PDF (the five Growing season pages). It depends only on
    the area and is stored separately from the harvest plan, so creating one report never replaces the other."""
    from .season_report import SECTIONS, season_pdf, season_report_name
    from harvestplanner import research as RS
    info = RS.FIELD_INFO[f]
    have = "season_pdf" in st.session_state
    current = have and st.session_state.get("season_sig") == f
    left, right = split("season_reports", [7, 5])
    with left:
        facts = [area_name(f), f"{info['season_word']} {info['year']}", "US Letter"]
        if current and st.session_state.get("season_pages"):
            facts.append(f"{st.session_state['season_pages']} pages")
        md("<div class='hp-card'><div class='hp-eyebrow'>Report 1 · Growing season</div><div style='font-size:20px;"
           f"font-weight:650;margin:4px 0 2px'>Sweet Potato Growing Season — {esc(area_name(f))}</div>"
           f"<div class='hp-cap'>{' · '.join(esc(x) for x in facts)}</div>"
           "<div style='font-size:14.5px;color:var(--text2);margin:10px 0 4px'><b>Summary</b>: field area, dates, "
           "cultivar, temperature, rainfall, accumulated GDD and mean measured yield of the 2018 season. Then six "
           "sections:</div><ol style='margin:4px 0 0 0;padding-left:22px;font-size:14.5px;color:var(--text2);"
           "columns:2;column-gap:28px'>"
           + "".join(f"<li style='margin:2px 0'>{esc(x)}</li>" for x in SECTIONS) + "</ol></div>")
        st.write("")
        if have and not current:
            note(f"This report was made for {esc(area_name(st.session_state.get('season_sig')))}. Create it again "
                 f"for {esc(area_name(f))}.", "alert")
        if current:
            name, pdf = st.session_state["season_pdf"]
            st.download_button("Download PDF", pdf, name, "application/pdf", key="season_dl", type="primary",
                               icon=":material/download:")
            caption(f"File: {esc(name)}")
            clicked = st.button("Create again", key="season_rep", icon=":material/refresh:", type="secondary")
        else:
            clicked = st.button("Create the growing season PDF", type="secondary", key="season_rep",
                                icon=":material/description:")
        if clicked:
            with st.spinner("Creating the report…"):
                pdf = season_pdf(c, f)
            img, n = pdf_preview(pdf)
            st.session_state["season_pdf"] = (season_report_name(f), pdf)
            st.session_state.update(season_sig=f, season_img=img, season_pages=n)
            st.rerun()
        caption("Historical 2018 data from the five Growing season pages. Maps are drawn from the project's own field "
                "data only.")
    with right:
        section("Preview — page 1")
        if current and st.session_state.get("season_img"):
            st.image(st.session_state["season_img"], width="stretch")
        else:
            md("<div style='border:1px dashed var(--border2);border-radius:var(--r-md);padding:48px 20px;"
               "text-align:center;color:var(--text3);font-size:14px;background:var(--surface)'>The first page of the "
               "report appears here after you create it.</div>")


def reports():
    c = ctx()
    f = area(c)
    header(c, "Reports", "Create the growing season report and the harvest plan as PDFs to print or share.")
    season_report_block(c, f)
    st.divider()
    sig = report_signature(c, f)
    have = "rep_pdf" in st.session_state
    current = have and st.session_state.get("rep_sig") == sig
    left, right = split("reports", [7, 5])
    with left:
        facts = [area_name(f), f"{int(S('s_nblocks'))} harvest zones",
                 f"harvest start {pd.Timestamp(S('s_asof')):%a %b %d, %Y}", "US Letter"]
        if current and st.session_state.get("rep_pages"):
            facts.append(f"{st.session_state['rep_pages']} pages")
        md("<div class='hp-card'><div class='hp-eyebrow'>Report 2 · Harvest planning</div><div style='font-size:20px;"
           "font-weight:650;"
           f"margin:4px 0 2px'>Sweet Potato Harvest Plan — {esc(area_name(f))}</div>"
           f"<div class='hp-cap'>{' · '.join(esc(x) for x in facts)}</div>"
           "<div style='font-size:14.5px;color:var(--text2);margin:10px 0 4px'><b>Executive summary</b>: area, "
           "estimated yield and production, boxes, crew, active harvesting time, total calendar duration and "
           "expected completion. Then seven sections:</div><ol style='margin:4px 0 0 0;padding-left:22px;"
           "font-size:14.5px;color:var(--text2);columns:2;column-gap:28px'>"
           + "".join(f"<li style='margin:2px 0'>{esc(x)}</li>" for x in REPORT_SECTIONS) + "</ol></div>")
        st.write("")
        if have and not current:
            made_for = (st.session_state.get("rep_sig") or (f,))[0]
            note(f"This report was made for {esc(area_name(made_for))}. Create it again for {esc(area_name(f))}."
                 if made_for != f else
                 "The settings have changed since this report was created. Create it again to include the changes.",
                 "alert")
        if current:
            name, pdf = st.session_state["rep_pdf"]
            st.download_button("Download PDF", pdf, name, "application/pdf", key="rep_dl", type="primary",
                               icon=":material/download:")
            caption(f"File: {esc(name)}")
            clicked = st.button("Create again", key="rep_plan", icon=":material/refresh:", type="secondary")
        else:
            clicked = st.button("Create the harvest plan report (PDF)", type="primary", key="rep_plan",
                                icon=":material/description:")
        if clicked:
            with st.spinner("Creating the report…"):
                pdf = plan_pdf(c, f)
            img, n = pdf_preview(pdf)
            st.session_state["rep_pdf"] = (report_name(f), pdf)
            st.session_state.update(rep_sig=sig, rep_img=img, rep_pages=n)
            st.rerun()
        caption("Same plan, schedule and numbers as the Harvest plan and Harvest outlook pages. Maps are drawn from "
                "the project's own field data only.")
    with right:
        section("Preview — page 1")
        if current and st.session_state.get("rep_img"):
            st.image(st.session_state["rep_img"], width="stretch")
        else:
            md("<div style='border:1px dashed var(--border2);border-radius:var(--r-md);padding:48px 20px;"
               "text-align:center;color:var(--text3);font-size:14px;background:var(--surface)'>The first page of the "
               "report appears here after you create it.</div>")
