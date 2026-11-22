"""Map layers: interactive (pydeck, in the app) and static (matplotlib, in the PDF).

Colour rules (data-viz method): magnitude -> one-hue sequential ramp light->dark;
ordered classes/days -> ordinal steps of one hue; readiness states -> fixed status
palette and always paired with a text label. Yield uses blue, harvest timing uses
orange, so the two are never confused on the same screen.
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from .geo import to_lonlat

BLUE_RAMP = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5",
             "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]
ORANGE_RAMP = ["#fcd9c8", "#f8b99c", "#f39a72", "#eb6834", "#cf5420", "#a94316", "#82330f"]
CLASS_COLORS = {1: "#86b6ef", 2: "#3987e5", 3: "#1c5cab", 4: "#0d366b"}  # ordinal blue, 2:1 on surface
NEUTRAL = "#e1e0d9"
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK2 = "#52514e"
STRATEGY_COLORS = {"yield_first": "#2a78d6", "conventional_sweep_proxy": "#eb6834"}


def hex_to_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _interp_ramp(ramp: Sequence[str], t: np.ndarray) -> np.ndarray:
    """t in [0,1] -> RGB array, linear interpolation between ramp stops."""
    stops = np.array([hex_to_rgb(c) for c in ramp], dtype=float)
    t = np.clip(np.nan_to_num(t, nan=0.0), 0, 1) * (len(stops) - 1)
    lo = np.floor(t).astype(int)
    hi = np.minimum(lo + 1, len(stops) - 1)
    w = (t - lo)[:, None]
    return (stops[lo] * (1 - w) + stops[hi] * w).round().astype(int)


def sequential_colors(values: np.ndarray, vmin: Optional[float] = None, vmax: Optional[float] = None,
                      ramp: Sequence[str] = BLUE_RAMP) -> np.ndarray:
    v = np.asarray(values, dtype=float)
    lo = np.nanpercentile(v, 2) if vmin is None else vmin
    hi = np.nanpercentile(v, 98) if vmax is None else vmax
    return _interp_ramp(ramp, (v - lo) / (hi - lo if hi > lo else 1.0))


def day_colors(days: np.ndarray, n_days: int) -> np.ndarray:
    d = np.asarray(days, dtype=float)
    t = (d - 1) / max(n_days - 1, 1)
    rgb = _interp_ramp(ORANGE_RAMP[1:], t)
    rgb[~np.isfinite(d)] = hex_to_rgb(NEUTRAL)
    return rgb


def cell_polygons_lonlat(cells: pd.DataFrame, cell_w: float, cell_h: float, epsg: Optional[int]) -> List[list]:
    cx, cy = cells["cx"].to_numpy(), cells["cy"].to_numpy()
    hw, hh = cell_w / 2, cell_h / 2
    xs = np.stack([cx - hw, cx + hw, cx + hw, cx - hw], axis=1)
    ys = np.stack([cy + hh, cy + hh, cy - hh, cy - hh], axis=1)
    lon, lat = to_lonlat(xs.ravel(), ys.ravel(), epsg)
    lon, lat = np.asarray(lon).reshape(-1, 4), np.asarray(lat).reshape(-1, 4)
    return [[[float(lon[i, k]), float(lat[i, k])] for k in range(4)] for i in range(len(cells))]


def view_for(cells: pd.DataFrame, epsg: Optional[int], width_px: int = 760) -> Dict[str, float]:
    lon, lat = to_lonlat(cells["cx"].to_numpy(), cells["cy"].to_numpy(), epsg)
    lon, lat = np.asarray(lon), np.asarray(lat)
    ext = max(np.ptp(lon), np.ptp(lat) * 1.3, 1e-4)
    zoom = math.log2(360 * width_px / (256 * ext)) - 0.35
    return {"longitude": float(lon.mean()), "latitude": float(lat.mean()), "zoom": float(min(zoom, 19))}


# --------------------------------------------------------------------------- pydeck
def pydeck_layers_data(cells: pd.DataFrame, polygons: List[list], colors: np.ndarray,
                       tooltip_cols: Dict[str, Sequence[str]], alpha: int = 235) -> List[dict]:
    rows = []
    for i in range(len(cells)):
        r, g, b = (int(x) for x in colors[i])
        row = {"polygon": polygons[i], "fill": [r, g, b, alpha]}
        for k, vals in tooltip_cols.items():
            row[k] = vals[i]
        rows.append(row)
    return rows


def make_deck(data: List[dict], view: Dict[str, float], tooltip_html: str, points: Optional[List[dict]] = None,
              map_style: Optional[str] = "light"):
    import pydeck as pdk  # bundled with streamlit
    layers = [pdk.Layer("PolygonLayer", data=data, get_polygon="polygon", get_fill_color="fill",
                        stroked=False, filled=True, pickable=True, auto_highlight=True,
                        highlight_color=[255, 255, 255, 90])]
    if points:
        layers.append(pdk.Layer("ScatterplotLayer", data=points, get_position="pos", get_radius=2.2,
                                radius_units="meters", get_fill_color="fill", get_line_color=[255, 255, 255, 255],
                                line_width_min_pixels=1, stroked=True, pickable=True))
    # Offline: a background-only style passed as a data: URL, so nothing is downloaded and the
    # cell layers still render without internet (e.g. in the field).
    if not map_style:
        import json
        from urllib.parse import quote
        bg = {"version": 8, "sources": {}, "layers": [
            {"id": "bg", "type": "background", "paint": {"background-color": "#f1f0ec"}}]}
        map_style = "data:application/json;charset=utf-8," + quote(json.dumps(bg))
    return pdk.Deck(layers=layers, initial_view_state=pdk.ViewState(pitch=0, bearing=0, **view),
                    map_style=map_style, map_provider="carto", tooltip={"html": tooltip_html,
                                                  "style": {"backgroundColor": "#1a1a19", "color": "#f0efec",
                                                            "fontSize": "12px", "padding": "8px"}})


# --------------------------------------------------------------------------- static
def static_map(ax, cells: pd.DataFrame, colors: np.ndarray, cell_w: float, cell_h: float,
               title: str = "", outline_mask: Optional[np.ndarray] = None, scalebar: bool = True):
    """Draw cells as an image-like mosaic (fast, crisp) on a matplotlib axis."""
    from matplotlib.collections import PolyCollection
    cx, cy = cells["cx"].to_numpy(), cells["cy"].to_numpy()
    hw, hh = cell_w / 2, cell_h / 2
    verts = np.stack([np.stack([cx - hw, cy - hh], 1), np.stack([cx + hw, cy - hh], 1),
                      np.stack([cx + hw, cy + hh], 1), np.stack([cx - hw, cy + hh], 1)], axis=1)
    pc = PolyCollection(verts, facecolors=np.asarray(colors) / 255.0, edgecolors="none", linewidths=0)
    ax.add_collection(pc)
    if outline_mask is not None and np.any(outline_mask):
        pc2 = PolyCollection(verts[outline_mask], facecolors="none", edgecolors=INK, linewidths=0.35)
        ax.add_collection(pc2)
    ax.set_xlim(cx.min() - cell_w * 2, cx.max() + cell_w * 2)
    ax.set_ylim(cy.min() - cell_h * 2, cy.max() + cell_h * 2)
    ax.set_aspect("equal")
    ax.set_axis_off()
    if title:
        ax.set_title(title, fontsize=10, color=INK, loc="left")
    if scalebar:
        x0, y0 = cx.min(), cy.min() - cell_h
        ax.plot([x0, x0 + 100], [y0, y0], color=INK2, lw=2, solid_capstyle="butt")
        ax.text(x0 + 50, y0 - cell_h * 0.6, "100 m", ha="center", va="top", fontsize=7, color=INK2)
        xa, ya = cx.max() + cell_w, cy.max() - 60
        ax.annotate("", xy=(xa, ya + 40), xytext=(xa, ya), arrowprops=dict(arrowstyle="-|>", color=INK2, lw=1))
        ax.text(xa, ya - 6, "N", ha="center", va="top", fontsize=8, color=INK2)


# --------------------------------------------------------------------------- v0.4 map helpers
import json as _json
from urllib.parse import quote as _quote

ESRI_IMAGERY = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
ESRI_ATTRIBUTION = "Imagery © Esri, Maxar, Earthstar Geographics and the GIS user community"


def _style_url(style: dict) -> str:
    return "data:application/json;charset=utf-8," + _quote(_json.dumps(style))


def basemap_style(kind: str, background: str = "#ECEEE8") -> str:
    """'plain' (offline, nothing downloaded), 'streets' (Carto light) or 'satellite' (Esri imagery)."""
    if kind == "streets":
        return "light"
    if kind == "satellite":
        return _style_url({"version": 8, "sources": {"sat": {
            "type": "raster", "tiles": [ESRI_IMAGERY], "tileSize": 256, "maxzoom": 19,
            "attribution": ESRI_ATTRIBUTION}},
            "layers": [{"id": "sat", "type": "raster", "source": "sat"}]})
    return _style_url({"version": 8, "sources": {}, "layers": [
        {"id": "bg", "type": "background", "paint": {"background-color": background}}]})


def boundary_segments(cells: pd.DataFrame, cell_w: float, cell_h: float, group: Optional[str] = None):
    """Edges between a cell and a neighbour of another group (or no neighbour): outlines.

    Returns a list of ((x0, y0), (x1, y1)) in the cells' projected coordinates.
    group=None gives the field outline; group="block" gives block outlines too.
    """
    key = {(int(i), int(j)): (cells[group].iat[k] if group else 0)
           for k, (i, j) in enumerate(zip(cells["ix"], cells["iy"]))}
    centre = {(int(i), int(j)): (float(x), float(y))
              for i, j, x, y in zip(cells["ix"], cells["iy"], cells["cx"], cells["cy"])}   # works for any subset
    segs = []
    hw, hh = cell_w / 2, cell_h / 2
    for (i, j), g in key.items():
        cx, cy = centre[(i, j)]
        for (di, dj), seg in (((1, 0), ((cx + hw, cy - hh), (cx + hw, cy + hh))),
                              ((-1, 0), ((cx - hw, cy - hh), (cx - hw, cy + hh))),
                              ((0, 1), ((cx - hw, cy + hh), (cx + hw, cy + hh))),
                              ((0, -1), ((cx - hw, cy - hh), (cx + hw, cy - hh)))):
            nb = key.get((i + di, j + dj))
            if nb is None or (group and nb != g and (di > 0 or dj > 0)):
                segs.append(seg)
    return segs


def segments_lonlat(segs, epsg):
    if not segs:
        return []
    arr = np.array(segs, dtype=float)  # (n, 2, 2)
    lon, lat = to_lonlat(arr[:, :, 0].ravel(), arr[:, :, 1].ravel(), epsg)
    lon, lat = np.asarray(lon).reshape(-1, 2), np.asarray(lat).reshape(-1, 2)
    return [[[float(lon[k, 0]), float(lat[k, 0])], [float(lon[k, 1]), float(lat[k, 1])]] for k in range(len(arr))]


def hatch_segments(cells: pd.DataFrame, mask, cell_w: float, cell_h: float):
    """One diagonal per selected cell; drawn together they read as a hatch pattern."""
    c = cells[np.asarray(mask, dtype=bool)]
    hw, hh = cell_w / 2, cell_h / 2
    return [((x - hw, y - hh), (x + hw, y + hh)) for x, y in zip(c["cx"], c["cy"])]
