"""Interactive building blocks for the farmer pages (v0.8.0): maps, charts and tables.

* **Maps** - Vega-Lite (v0.8.1, :func:`map_spec`): the 10 m cells drawn in projected metres with
  equal scale, zone boundaries, points, labels and hover tooltips; drag to move, Shift + scroll to
  zoom. No WebGL, no basemap, no internet. (The v0.8.0 pydeck helpers below are kept but unused:
  that widget did not display on every computer.) Static matplotlib maps stay in the PDF.
* **Charts** - Vega-Lite (bundled with Streamlit) built with Altair. :func:`vchart` puts the data
  *inline* in the chart layers, so charts render without pyarrow and look the same everywhere.
  Every chart has hover tooltips with the exact values.
* **Tables** - :func:`table` renders a self-contained HTML table in a small component: click a
  header to sort, drag a header edge to resize, hover the (i) for an explanation. It needs no
  extra package and works offline.

All three read numbers prepared by the pages from ``harvestplanner.sequence``; nothing is
calculated here.
"""
from __future__ import annotations

import html as _html
import json
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
import streamlit as st

from harvestplanner.geo import to_lonlat
from harvestplanner.maps import boundary_segments, cell_polygons_lonlat, segments_lonlat

from . import theme as T

FONT_Q = "'Helvetica Neue, Helvetica, Arial, sans-serif'"   # quoted: pydeck reads bare strings as accessors
TIP_STYLE = {"backgroundColor": T.COLOR["text"], "color": T.COLOR["surface"], "fontSize": "13px", "padding": "9px 11px",
             "borderRadius": "8px", "fontFamily": T.FONT_STACK, "lineHeight": "1.45", "maxWidth": "280px"}
TIP_HTML = ("<div style='font-weight:700;font-size:14px;margin-bottom:2px'>{t}</div><div>{a}</div><div>{b}</div>"
            "<div>{c}</div><div>{d}</div><div style='opacity:.75'>{e}</div>")


# --------------------------------------------------------------------------- maps
@st.cache_data(show_spinner=False, max_entries=24)
def _geometry(key: str, _cells: pd.DataFrame, cw: float, ch: float, epsg):
    """Cell polygons, field outline and zone outlines in lon/lat (cached per area and zone count)."""
    return (cell_polygons_lonlat(_cells, cw, ch, epsg),
            segments_lonlat(boundary_segments(_cells, cw, ch, None), epsg),
            segments_lonlat(boundary_segments(_cells, cw, ch, "block"), epsg))


def _tip(t="", a="", b="", c="", d="", e="") -> dict:
    return {"t": t, "a": a, "b": b, "c": c, "d": d, "e": e}


def label_positions(cells: pd.DataFrame, epsg) -> Dict[str, list]:
    """Zone -> [lon, lat] of the zone cell closest to the zone's centre (always inside the zone)."""
    out = {}
    for b, sub in cells.groupby("block", sort=False):
        d = (sub["cx"] - sub["cx"].mean()) ** 2 + (sub["cy"] - sub["cy"].mean()) ** 2
        x, y = sub.loc[d.idxmin(), ["cx", "cy"]]
        lon, lat = to_lonlat([x], [y], epsg)
        out[b] = [float(np.asarray(lon)[0]), float(np.asarray(lat)[0])]
    return out


def map_layers(key: str, cells: pd.DataFrame, cw: float, ch: float, epsg, colors: Sequence[str], tips: List[dict],
               zones: bool = True, labels: Optional[Dict[str, str]] = None, points: Optional[pd.DataFrame] = None,
               samples: Optional[pd.DataFrame] = None, zone_tint: Optional[Dict[str, str]] = None) -> list:
    """The pydeck layers, bottom to top: cells (yield or zone colour) -> zone tint -> zone outlines ->
    field outline -> source samples -> inspection points -> labels. Returns a list of pydeck Layers."""
    import pydeck as pdk
    polys, outline, zlines = _geometry(key, cells, cw, ch, epsg)
    data = [{"polygon": polys[i], "fill": T.hex_rgb(colors[i], 255), **tips[i]} for i in range(len(cells))]
    layers = [pdk.Layer("PolygonLayer", data=data, id="cells", get_polygon="polygon", get_fill_color="fill",
                        stroked=False, pickable=True, auto_highlight=True, highlight_color=[255, 255, 255, 90])]
    if zone_tint:
        tint = [{"polygon": polys[i], "fill": T.hex_rgb(zone_tint[b], 70)} for i, b in enumerate(cells["block"])]
        layers.append(pdk.Layer("PolygonLayer", data=tint, id="tint", get_polygon="polygon", get_fill_color="fill",
                                stroked=False, pickable=False))
    if zones and zlines:
        layers += [pdk.Layer("PathLayer", data=[{"path": s} for s in zlines], id="zcase", get_path="path",
                             get_color=[255, 255, 255, 255], width_min_pixels=5, width_max_pixels=5, cap_rounded=True),
                   pdk.Layer("PathLayer", data=[{"path": s} for s in zlines], id="zline", get_path="path",
                             get_color=T.hex_rgb(T.COLOR["field_line"], 255), width_min_pixels=1.8, width_max_pixels=1.8)]
    layers.append(pdk.Layer("PathLayer", data=[{"path": s} for s in outline], id="outline", get_path="path",
                            get_color=T.hex_rgb(T.COLOR["field_line"], 255), width_min_pixels=2.5, width_max_pixels=2.5))
    if samples is not None and len(samples):
        layers.append(pdk.Layer("ScatterplotLayer", data=samples.to_dict("records"), id="samples",
                                get_position="pos", get_radius=1, radius_min_pixels=4, radius_max_pixels=4, stroked=True,
                                get_fill_color=[255, 255, 255, 235], get_line_color=T.hex_rgb(T.COLOR["text"], 255),
                                line_width_min_pixels=1.6, line_width_max_pixels=1.6, pickable=True))
    if points is not None and len(points):
        layers.append(pdk.Layer("ScatterplotLayer", data=points.to_dict("records"), id="points",
                                get_position="pos", get_radius=1, radius_min_pixels=8.5, radius_max_pixels=8.5, stroked=True,
                                get_fill_color=T.hex_rgb(T.COLOR["accent"], 255), get_line_color=[255, 255, 255, 255],
                                line_width_min_pixels=2.5, line_width_max_pixels=2.5, pickable=True))
        layers.append(pdk.Layer("TextLayer", data=points.to_dict("records"), id="pid", get_position="pos",
                                get_text="t", get_size=13, get_color=T.hex_rgb(T.COLOR["accent"], 255),
                                get_pixel_offset=[0, -19], background=True, get_background_color=[255, 255, 255, 235],
                                background_padding=[4, 2, 4, 2], font_family=FONT_Q, font_weight=700, character_set="'auto'"))
    if labels:
        pos = label_positions(cells, epsg)
        lab = [{"pos": pos[b], "text": txt} for b, txt in labels.items() if b in pos]
        layers.append(pdk.Layer("TextLayer", data=lab, id="labels", get_position="pos", get_text="text", get_size=14,
                                get_color=T.hex_rgb(T.COLOR["text"], 255), background=True,
                                get_background_color=[255, 255, 255, 240], background_padding=[7, 4, 7, 4],
                                font_family=FONT_Q, font_weight=700, character_set="'auto'",
                                get_alignment_baseline="'center'"))
    return layers


def fit_view(cells: pd.DataFrame, epsg, width_px: int = 620, height_px: int = 560, pad: float = 0.15) -> dict:
    """Centre and zoom so the whole area fits the map box (Web Mercator)."""
    import math
    lon, lat = to_lonlat(cells["cx"].to_numpy(), cells["cy"].to_numpy(), epsg)
    lon, lat = np.asarray(lon), np.asarray(lat)
    dlon = max(float(np.ptp(lon)), 1e-5)
    dlat = max(float(np.ptp(lat)), 1e-5) / math.cos(math.radians(float(lat.mean())))
    zoom = min(math.log2(width_px * 360 / (512 * dlon)), math.log2(height_px * 360 / (512 * dlat))) - pad
    return {"longitude": float((lon.min() + lon.max()) / 2), "latitude": float((lat.min() + lat.max()) / 2),
            "zoom": float(min(zoom, 19.5))}


def auto_height(cells: pd.DataFrame, epsg, width_px: int = 520, lo: int = 340, hi: int = 600) -> int:
    """Map height that suits the area's shape (wide areas get a shorter map)."""
    import math
    lon, lat = to_lonlat(cells["cx"].to_numpy(), cells["cy"].to_numpy(), epsg)
    lon, lat = np.asarray(lon), np.asarray(lat)
    ratio = (float(np.ptp(lat)) / math.cos(math.radians(float(lat.mean())))) / max(float(np.ptp(lon)), 1e-5)
    return int(min(max(width_px * ratio * 1.12 + 30, lo), hi))


def deck(layers: list, cells: pd.DataFrame, epsg, height: int = 560, width_px: int = 470):
    """A pydeck map with no basemap (offline), hover tooltips and no scroll-zoom hijacking."""
    import pydeck as pdk
    return pdk.Deck(layers=layers, initial_view_state=pdk.ViewState(**fit_view(cells, epsg, width_px, height)),
                    views=[pdk.View(type="MapView", controller={"scrollZoom": False, "dragRotate": False,
                                                                "doubleClickZoom": True, "touchRotate": False})],
                    map_provider=None, map_style="__MAP_STYLE__",      # sentinel: Streamlit draws no basemap
                    tooltip={"html": TIP_HTML, "style": TIP_STYLE})


def show_map(d, height: int = 560, key: Optional[str] = None) -> None:
    st.pydeck_chart(d, height=height, key=key)


def points_frame(pts: pd.DataFrame, area_name_fn=lambda b: b) -> pd.DataFrame:
    """Inspection points -> map records with tooltip fields."""
    if pts is None or pts.empty:
        return pd.DataFrame()
    return pd.DataFrame([{"pos": [float(r.lon), float(r.lat)], "t": str(r.point_id),
                          "a": f"New inspection point · {r.block}", "b": f"Latitude {r.lat:.6f}",
                          "c": f"Longitude {r.lon:.6f}", "d": f"UTM x {r.x:,.1f} m · y {r.y:,.1f} m",
                          "e": f"EPSG:{int(r.epsg)} · dig about 3 m of row here"} for r in pts.itertuples()])


def samples_frame(g) -> pd.DataFrame:
    """Source yield-sampling locations (the measurements behind the estimated map)."""
    p = getattr(g, "points", None)
    if p is None or p.empty:
        return pd.DataFrame()
    lon, lat = to_lonlat(p["x"].to_numpy(), p["y"].to_numpy(), g.epsg)
    return pd.DataFrame([{"pos": [float(a), float(b)], "t": f"Source sample {int(i)}",
                          "a": "Yield sample used to build the map", "b": f"Measured {v / 1000:,.1f} t/ha",
                          "c": f"Latitude {b:.6f}", "d": f"Longitude {a:.6f}", "e": "Not a new inspection point"}
                         for a, b, i, v in zip(np.asarray(lon), np.asarray(lat), p["point_id"], p["yield_kg_ha"])])


# --------------------------------------------------------------------------- charts (Vega-Lite, data inline)
def _inline(spec: dict) -> dict:
    """Move named / top-level datasets *into* the chart layers.

    Streamlit converts top-level chart data to Arrow (pyarrow); data that sits inside a layer is
    passed to Vega-Lite unchanged. The result is identical to the normal Altair output.
    """
    ds = spec.pop("datasets", {}) or {}

    def walk(o):
        if isinstance(o, dict):
            if set(o) == {"name"} and o["name"] in ds:
                return {"values": ds[o["name"]]}
            return {k: walk(v) for k, v in o.items()}
        if isinstance(o, list):
            return [walk(v) for v in o]
        return o

    spec = walk(spec)
    top = spec.pop("data", None)
    concat = next((k for k in ("vconcat", "hconcat", "concat") if k in spec), None)
    if top is not None and concat:
        for sub in spec[concat]:
            sub.setdefault("data", top)
    elif top is not None:
        if "layer" not in spec:
            inner = {k: spec.pop(k) for k in ("mark", "encoding", "transform") if k in spec}
            spec["layer"] = [inner]
        for lyr in spec["layer"]:
            lyr.setdefault("data", top)
    if spec.get("width") == "container":
        spec.pop("width")          # Streamlit's width="stretch" sizes it (a layered "container" spec fails)
    return spec


def chart_spec(chart) -> dict:
    return _inline(T.altair_config(chart).to_dict())


def vchart(chart, key: Optional[str] = None) -> dict:
    spec = chart_spec(chart)
    st.vega_lite_chart(spec, theme=None, width="stretch", key=key)
    return spec


# --------------------------------------------------------------------------- tables
_TABLE_CSS = f"""
*{{box-sizing:border-box}} body{{margin:0;font-family:{T.FONT_STACK};color:{T.COLOR['text']};background:transparent}}
.w{{overflow-x:auto;padding-bottom:4px}}
table{{width:100%;min-width:max-content;border-collapse:separate;border-spacing:0;font-size:14.5px;font-variant-numeric:tabular-nums}}
th{{position:relative;font-size:12.5px;font-weight:650;color:{T.COLOR['text2']};text-transform:none;letter-spacing:0;
  padding:8px 10px 7px;border-bottom:1.5px solid {T.COLOR['border_strong']};background:{T.COLOR['subtle']};
  vertical-align:bottom;user-select:none;white-space:normal;line-height:1.25}}
th:first-child{{border-top-left-radius:8px}} th:last-child{{border-top-right-radius:8px}}
th .l{{cursor:pointer}} th .l:hover{{color:{T.COLOR['text']}}}
th .s{{color:{T.COLOR['accent']};font-size:10px;margin-left:3px}}
th .i{{display:inline-block;margin-left:4px;width:15px;height:15px;border-radius:50%;border:1px solid {T.COLOR['text3']};
  color:{T.COLOR['text3']};font-size:10px;line-height:13px;text-align:center;text-transform:none;font-weight:700;cursor:help}}
th .tip{{display:none;position:absolute;z-index:9;top:calc(100% + 4px);left:8px;width:250px;background:{T.COLOR['text']};
  color:#fff;font-size:12.5px;font-weight:400;text-transform:none;letter-spacing:0;line-height:1.45;padding:8px 10px;
  border-radius:7px;box-shadow:0 4px 14px rgba(0,0,0,.18)}}
th.r .tip{{left:auto;right:8px}} th .i:hover + .tip{{display:block}}
th .g{{position:absolute;right:0;top:0;bottom:0;width:7px;cursor:col-resize}}
th .g:hover{{background:{T.COLOR['border']}}}
td{{padding:9px 10px;border-bottom:1px solid {T.COLOR['border']};white-space:nowrap}}
tbody tr:hover td{{background:{T.COLOR["row_hover"]}}}
tfoot td{{font-weight:650;background:{T.COLOR['subtle']};border-top:1.5px solid {T.COLOR['border_strong']};border-bottom:none}}
.r{{text-align:right}} .c{{text-align:center}}
.chip{{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:8px;vertical-align:-1px}}
.mut{{color:{T.COLOR['text3']}}} .sub{{display:block;font-size:12px;color:{T.COLOR['text3']};margin-top:1px}}
.hint{{display:none;font-size:12px;color:{T.COLOR['text3']};margin:2px 0 0}}
"""

_TABLE_JS = """
const t=document.querySelector('table');const ths=[...t.tHead.rows[0].cells];
ths.forEach((th,i)=>{const l=th.querySelector('.l');if(l)l.onclick=()=>{const b=t.tBodies[0];
 const asc=th.dataset.o!=='a';ths.forEach(h=>{delete h.dataset.o;const s=h.querySelector('.s');if(s)s.textContent='';});
 th.dataset.o=asc?'a':'d';th.querySelector('.s').textContent=asc?'▲':'▼';
 const rows=[...b.rows];rows.sort((x,y)=>{const a=x.cells[i].dataset.v,c=y.cells[i].dataset.v;
  const na=parseFloat(a),nc=parseFloat(c);const r=(!isNaN(na)&&!isNaN(nc))?na-nc:String(a).localeCompare(String(c));
  return asc?r:-r;});rows.forEach(r=>b.appendChild(r));};
 const g=th.querySelector('.g');if(g)g.onmousedown=e=>{e.preventDefault();
  if(t.style.tableLayout!=='fixed'){ths.forEach(h=>h.style.width=h.offsetWidth+'px');t.style.tableLayout='fixed';}
  const x0=e.clientX,w0=th.offsetWidth;const mv=ev=>{th.style.width=Math.max(50,w0+ev.clientX-x0)+'px';};
  const up=()=>{document.removeEventListener('mousemove',mv);document.removeEventListener('mouseup',up);};
  document.addEventListener('mousemove',mv);document.addEventListener('mouseup',up);};});
const w=document.querySelector('.w'),hn=document.querySelector('.hint');
const cut=()=>{if(w&&hn)hn.style.display=(w.clientWidth>0&&w.scrollWidth>w.clientWidth+2)?'block':'none';};
cut();addEventListener('resize',cut);
"""


def cell(display, sort=None) -> tuple:
    """A table cell: (html shown, value used for sorting)."""
    return (display, display if sort is None else sort)


def table_html(columns: List[dict], rows: List[list], foot: Optional[List] = None) -> str:
    """columns: [{"label", "help"?, "align"?}]; rows: lists of cells (str/number or ``cell(html, sort)``)."""
    def norm(v):
        return v if isinstance(v, tuple) else (v, v)

    head = []
    for k, c in enumerate(columns):
        al = c.get("align", "l" if k == 0 else "r")
        tip = (f"<span class='i'>i</span><span class='tip'>{_html.escape(c['help'])}</span>" if c.get("help") else "")
        head.append(f"<th class='{al}'><span class='l'>{c['label']}</span><span class='s'></span>{tip}"
                    f"<span class='g'></span></th>")
    body = []
    for r in rows:
        tds = []
        for k, v in enumerate(r):
            d, s = norm(v)
            al = columns[k].get("align", "l" if k == 0 else "r")
            sv = "" if s is None or (isinstance(s, float) and np.isnan(s)) else s
            tds.append(f"<td class='{al}' data-v=\"{_html.escape(str(sv))}\">{d}</td>")
        body.append("<tr>" + "".join(tds) + "</tr>")
    tf = ""
    if foot:
        tf = "<tfoot><tr>" + "".join(
            f"<td class='{columns[k].get('align', 'l' if k == 0 else 'r')}'>{norm(v)[0]}</td>"
            for k, v in enumerate(foot)) + "</tr></tfoot>"
    return (f"<style>{_TABLE_CSS}</style><div class='w'><table><thead><tr>{''.join(head)}</tr></thead>"
            f"<tbody>{''.join(body)}</tbody>{tf}</table></div>"
            "<div class='hint'>Swipe sideways to see every column.</div>"          # shown only when the table is cut
            f"<script>{_TABLE_JS}</script>")


def table(columns: List[dict], rows: List[list], foot: Optional[List] = None, key: Optional[str] = None,
          head_lines: int = 2, row_px: int = 44, tip_room: Optional[int] = None) -> str:
    """Render the sortable table; returns its HTML (also kept in session state for checks).

    ``tip_room``: blank space under short tables so a header explanation is not cut off."""
    n = len(rows) + (1 if foot else 0)
    room = max(0, 120 - row_px * n) if tip_room is None else tip_room
    doc = table_html(columns, rows, foot) + f"<div style='height:{room}px'></div>"
    if key:
        st.session_state.setdefault("_tables", {})[key] = {"columns": [c["label"] for c in columns], "rows": rows,
                                                           "foot": foot}
    height = 18 + head_lines * 16 + 22 + row_px * n + room
    if hasattr(st, "iframe"):                       # Streamlit >= 1.52: sized to its content
        st.iframe(doc, height="content", alt="Table")
    else:                                           # older Streamlit
        import streamlit.components.v1 as components
        components.html(doc, height=height, scrolling=False)
    return doc


def plain(v) -> str:
    """Strip the html of a table cell (for tests and PDFs)."""
    import re
    d = v[0] if isinstance(v, tuple) else v
    d = re.sub(r"<br\s*/?>|<span class='sub'[^>]*>", " ", str(d))
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", "", d))).strip()


def as_json(x) -> str:
    return json.dumps(x, default=str)


# --------------------------------------------------------------------------- maps drawn with Vega-Lite (v0.8.1)
# The deck.gl map widget depends on WebGL and on Streamlit's internal basemap handling, which differ
# between Streamlit versions and browsers (in v0.8.0 the maps did not appear on some computers).
# These maps use the same Vega-Lite engine as the charts: no WebGL, no basemap, no internet.
MAP_TIP = [(k, "\u200b" * (i + 1)) for i, k in enumerate("tabcde")]      # invisible, unique row titles


def _tipenc(keys=MAP_TIP) -> list:
    return [{"field": k, "type": "nominal", "title": title} for k, title in keys]


def map_size(cells: pd.DataFrame, cw: float, ch: float, width_px: int = 560, max_h: int = 600) -> tuple:
    """(width, height, x-domain, y-domain) in metres with equal scale on both axes."""
    pad = 18.0
    x0, x1 = cells["cx"].min() - cw / 2 - pad, cells["cx"].max() + cw / 2 + pad
    y0, y1 = cells["cy"].min() - ch / 2 - pad, cells["cy"].max() + ch / 2 + pad
    w, h = float(width_px), float(width_px) * (y1 - y0) / (x1 - x0)
    if h > max_h:
        w, h = w * max_h / h, float(max_h)
    return int(w), int(h), [float(x0), float(x1)], [float(y0), float(y1)]


def map_spec(cells: pd.DataFrame, cw: float, ch: float, colors: Sequence[str], tips: List[dict],
             zones: bool = True, labels: Optional[Dict[str, str]] = None, points: Optional[pd.DataFrame] = None,
             samples: Optional[pd.DataFrame] = None, width_px: int = 560, max_h: int = 600,
             label_colors: Optional[Dict[str, str]] = None) -> dict:
    """Vega-Lite spec of the field map, bottom to top: cells (colour, hover) -> zone boundaries ->
    field outline -> source samples -> inspection points -> labels. Coordinates in projected metres.

    points: DataFrame with x, y and tooltip fields t..e (``points_xy``); samples likewise.
    label_colors: zone -> colour; a small square in that colour is drawn before each zone label, so the
    zone colours used in cards, tables and the calendar are visible on the map (v0.12.0)."""
    w, h, xd, yd = map_size(cells, cw, ch, width_px, max_h)
    X = {"field": "x", "type": "quantitative", "scale": {"domain": xd, "nice": False, "zero": False}, "axis": None}
    Y = {"field": "y", "type": "quantitative", "scale": {"domain": yd, "nice": False, "zero": False}, "axis": None}
    hw, hh = cw / 2, ch / 2
    cell_rows = [{"x": float(x - hw), "x2": float(x + hw), "y": float(y - hh), "y2": float(y + hh), "fill": col, **tp}
                 for x, y, col, tp in zip(cells["cx"], cells["cy"], colors, tips)]
    layers = [{
        "data": {"values": cell_rows},
        "params": [{"name": "view", "select": {"type": "interval", "zoom": "wheel![event.shiftKey]"},
                    "bind": "scales"}],
        "mark": {"type": "rect", "strokeWidth": 0.6},          # stroke in the cell colour hides seams
        "encoding": {"x": X, "x2": {"field": "x2"}, "y": Y, "y2": {"field": "y2"},
                     "color": {"field": "fill", "type": "nominal", "scale": None, "legend": None},
                     "stroke": {"field": "fill", "type": "nominal", "scale": None, "legend": None},
                     "tooltip": _tipenc()}}]

    def segs(group):
        return [{"x": float(a[0]), "y": float(a[1]), "x2": float(b[0]), "y2": float(b[1])}
                for a, b in boundary_segments(cells, cw, ch, group)]

    def rule(values, color, width):
        return {"data": {"values": values}, "mark": {"type": "rule", "color": color, "strokeWidth": width,
                                                     "strokeCap": "round"},
                "encoding": {"x": X, "y": Y, "x2": {"field": "x2"}, "y2": {"field": "y2"}}}

    if zones:
        z = segs("block")
        outline = {(s["x"], s["y"], s["x2"], s["y2"]) for s in segs(None)}
        inner = [s for s in z if (s["x"], s["y"], s["x2"], s["y2"]) not in outline]
        layers += [rule(inner, T.COLOR["surface"], 5), rule(inner, T.COLOR["field_line"], 1.8)]
    layers.append(rule(segs(None), T.COLOR["field_line"], 2.5))
    if samples is not None and len(samples):
        layers.append({"data": {"values": samples.to_dict("records")},
                       "mark": {"type": "point", "shape": "circle", "filled": True, "size": 45,
                                "fill": T.COLOR["surface"], "stroke": T.COLOR["text"], "strokeWidth": 1.5},
                       "encoding": {"x": X, "y": Y, "tooltip": _tipenc()}})
    if points is not None and len(points):
        pv = points.to_dict("records")
        layers += [{"data": {"values": pv},
                    "mark": {"type": "point", "shape": "circle", "filled": True, "size": 210, "opacity": 1,
                             "fill": T.COLOR["accent"], "stroke": T.COLOR["surface"], "strokeWidth": 2.5},
                    "encoding": {"x": X, "y": Y, "tooltip": _tipenc()}},
                   {"data": {"values": pv},
                    "mark": {"type": "text", "dy": -15, "fontSize": 12.5, "fontWeight": "bold",
                             "stroke": T.COLOR["surface"], "strokeWidth": 4, "strokeJoin": "round"},
                    "encoding": {"x": X, "y": Y, "text": {"field": "t"}}},
                   {"data": {"values": pv},
                    "mark": {"type": "text", "dy": -15, "fontSize": 12.5, "fontWeight": "bold",
                             "color": T.COLOR["accent"]},
                    "encoding": {"x": X, "y": Y, "text": {"field": "t"}, "tooltip": _tipenc()}}]
    if labels:
        mpp = (xd[1] - xd[0]) / max(w, 1)                       # metres per pixel on this map
        pxy = (np.c_[points["x"].to_numpy(), points["y"].to_numpy()] if points is not None and len(points)
               else np.empty((0, 2)))
        lab = []
        for b, sub in cells.groupby("block", sort=False):
            if b in labels:
                lx, ly = label_xy(sub, pxy, mpp, len(str(labels[b])) * 8.5 + (18 if label_colors else 0))
                lab.append({"x": lx, "y": ly, "text": labels[b], "fill": (label_colors or {}).get(b, "")})
        dx = 10 if label_colors else 0
        for halo in (True, False):
            mk = {"type": "text", "fontSize": 14, "fontWeight": "bold", "color": T.COLOR["text"],
                  "align": "left" if label_colors else "center", "dx": dx}
            if halo:
                mk.update({"stroke": T.COLOR["surface"], "strokeWidth": 5, "strokeJoin": "round"})
            layers.append({"data": {"values": lab}, "mark": mk,
                           "encoding": {"x": X, "y": Y, "text": {"field": "text"}}})
        if label_colors:
            layers.insert(len(layers) - 2, {"data": {"values": lab},
                                            "mark": {"type": "point", "shape": "square", "filled": True, "size": 150,
                                                     "stroke": T.COLOR["surface"], "strokeWidth": 2, "opacity": 1},
                                            "encoding": {"x": X, "y": Y,
                                                         "color": {"field": "fill", "type": "nominal", "scale": None,
                                                                   "legend": None}}})
    return {"$schema": "https://vega.github.io/schema/vega-lite/v5.json", "width": w, "height": h,
            "background": None, "layer": layers,
            "config": {"view": {"stroke": None}, "font": T.FONT_STACK}}


def label_xy(sub: pd.DataFrame, pxy: np.ndarray, mpp: float, text_px: float) -> tuple:
    """Where to put a zone label (projected metres): the zone cell nearest the zone's centre whose label box
    does not cover an inspection point or its label. The label box is ``text_px`` wide to the right of the
    anchor and about 18 px tall; a point and its label need about 30 px x 34 px. Falls back to the centre."""
    cx, cy = sub["cx"].to_numpy(), sub["cy"].to_numpy()
    d = (cx - cx.mean()) ** 2 + (cy - cy.mean()) ** 2
    order_ = np.argsort(d)
    if len(pxy) == 0:
        i = order_[0]
        return float(cx[i]), float(cy[i])
    half_w, half_h = text_px / 2 * mpp, 9 * mpp
    mx, my = 16 * mpp, 18 * mpp                                  # room around the point and its label above it
    for i in order_:
        bx, by = cx[i] + half_w - 12 * mpp, cy[i]                # centre of the label box
        dxs = np.abs(pxy[:, 0] - bx)
        dys = np.abs((pxy[:, 1] + 8 * mpp) - by)
        if np.all((dxs > half_w + mx) | (dys > half_h + my)):
            return float(cx[i]), float(cy[i])
    i = order_[0]
    return float(cx[i]), float(cy[i])


def show_vmap(spec: dict, key: Optional[str] = None) -> None:
    st.vega_lite_chart(spec, theme=None, key=key)


def points_xy(pts: pd.DataFrame) -> pd.DataFrame:
    """Inspection points -> map records (projected metres) with hover text."""
    if pts is None or pts.empty:
        return pd.DataFrame()
    return pd.DataFrame([{"x": float(r.x), "y": float(r.y), "t": str(r.point_id),
                          "a": f"New inspection point · {r.block}", "b": f"Latitude {r.lat:.6f}",
                          "c": f"Longitude {r.lon:.6f}", "d": f"UTM x {r.x:,.1f} m · y {r.y:,.1f} m",
                          "e": f"EPSG:{int(r.epsg)} · dig about 3 m of row here"} for r in pts.itertuples()])


def samples_xy(g) -> pd.DataFrame:
    """Source yield-sampling locations (the measurements behind the estimated map)."""
    p = getattr(g, "points", None)
    if p is None or p.empty:
        return pd.DataFrame()
    lon, lat = to_lonlat(p["x"].to_numpy(), p["y"].to_numpy(), g.epsg)
    return pd.DataFrame([{"x": float(x), "y": float(y), "t": f"Source sample {int(i)}",
                          "a": "Yield sample used to build the map", "b": f"Measured {v / 1000:,.1f} t/ha",
                          "c": f"Latitude {b:.6f}", "d": f"Longitude {a:.6f}", "e": "Not a new inspection point"}
                         for x, y, a, b, i, v in zip(p["x"], p["y"], np.asarray(lon), np.asarray(lat),
                                                     p["point_id"], p["yield_kg_ha"])])
