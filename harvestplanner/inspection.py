"""Random field-inspection points and their export (KML, ESRI Shapefile).

Points are sampling *locations* for new test digs, not observations. For each block that needs
inspection, ``n`` points are drawn at random inside the block such that (all in projected metres):

* every point is at least ``margin`` (20 m) from the block's own boundary - which also covers the
  external field boundary wherever the block touches it, and every internal boundary with the
  neighbouring blocks;
* every point is at least ``min_sep`` (20 m) from the other points of that block;
* the block polygon is the union of its square grid cells, so distances are exact.

Sampling is uniform over the block area (random cell, then a uniform position in it) with
rejection of points that break a rule. A seed makes the draw reproducible. If a block is too
small or narrow to fit ``n`` valid points, the points that could be placed are returned and the
block is listed in ``points.attrs["problems"]`` - no invalid point is ever produced.

Exports are in WGS 84 longitude/latitude (EPSG:4326) - what phones and GPS units expect. The
projected coordinates (UTM, metres) and their EPSG code are kept as attributes.
"""
from __future__ import annotations

import io
import struct
import zipfile
from datetime import date
from typing import Iterable, List
from xml.sax.saxutils import escape

import numpy as np
import pandas as pd

from .geo import to_lonlat

WGS84_PRJ = ('GEOGCS["GCS_WGS_1984",DATUM["D_WGS_1984",SPHEROID["WGS_1984",6378137.0,298.257223563]],'
             'PRIMEM["Greenwich",0.0],UNIT["Degree",0.0174532925199433]]')
POINT_COLUMNS = ["point_id", "block", "n", "x", "y", "epsg", "lon", "lat"]


MARGIN_M = 20.0
MIN_SEPARATION_M = 20.0


def point_label(block: str, n: int) -> str:
    """'Block A' or 'Zone A', 2 -> 'A2'; 'Middle', 2 -> 'M2'; 'Block 3', 1 -> 'B3-1'."""
    words = block.replace("-", " ").split()
    if len(words) == 2 and words[0].lower() in ("block", "zone") and len(words[1]) == 1 and words[1].isalpha():
        return f"{words[1].upper()}{n}"
    if len(words) > 1 and words[-1].isdigit():
        return f"{''.join(w[0].upper() for w in words[:-1])}{words[-1]}-{n}"
    return f"{''.join(w[0].upper() for w in words)}{n}"


def distance_to_segments(pts: np.ndarray, segs: np.ndarray) -> np.ndarray:
    """Shortest distance from each point (k, 2) to a set of line segments (m, 2, 2), in map units."""
    a, b = segs[:, 0, :], segs[:, 1, :]
    ab = b - a
    L2 = (ab ** 2).sum(1)
    L2[L2 == 0] = 1e-12
    d = np.empty(len(pts))
    for i, p in enumerate(pts):
        t = np.clip(((p - a) * ab).sum(1) / L2, 0, 1)
        proj = a + t[:, None] * ab
        d[i] = np.sqrt(((p - proj) ** 2).sum(1)).min()
    return d


def _segments(sub: pd.DataFrame, cell_w: float, cell_h: float) -> np.ndarray:
    from .maps import boundary_segments
    return np.asarray(boundary_segments(sub, cell_w, cell_h, None), dtype=float)


def random_points(cells: pd.DataFrame, blocks: Iterable[str], cell_w: float, cell_h: float, epsg: int,
                  n: int = 3, seed: int = 0, margin: float = MARGIN_M, min_sep: float = MIN_SEPARATION_M,
                  max_tries: int = 6000) -> pd.DataFrame:
    """``n`` valid random points inside each listed block (none for blocks not listed)."""
    rng = np.random.default_rng(seed)
    rows, problems = [], {}
    half_diag = 0.5 * float(np.hypot(cell_w, cell_h))
    for b in blocks:
        sub = cells[cells["block"] == b]
        if sub.empty:
            continue
        segs = _segments(sub, cell_w, cell_h)
        centres = sub[["cx", "cy"]].to_numpy(float)
        # cells that can contain a valid point (cheap pre-filter; the exact test is below)
        cand = centres[distance_to_segments(centres, segs) >= margin - half_diag]
        got: List[np.ndarray] = []
        tries = 0
        while len(got) < n and tries < max_tries and len(cand):
            tries += 1
            c = cand[rng.integers(len(cand))]
            p = c + rng.uniform(-0.5, 0.5, size=2) * (cell_w, cell_h)
            if distance_to_segments(p[None, :], segs)[0] < margin:
                continue
            if any(np.hypot(*(p - q)) < min_sep for q in got):
                continue
            got.append(p)
        if len(got) < n:
            problems[b] = len(got)
        for i, p in enumerate(got, start=1):
            rows.append({"point_id": point_label(b, i), "block": b, "n": i, "x": float(p[0]), "y": float(p[1])})
    out = pd.DataFrame(rows, columns=["point_id", "block", "n", "x", "y"])
    if out.empty:
        res = pd.DataFrame(columns=POINT_COLUMNS)
    else:
        lon, lat = to_lonlat(out["x"].to_numpy(), out["y"].to_numpy(), epsg)
        out["epsg"] = int(epsg)
        out["lon"], out["lat"] = np.asarray(lon, dtype=float), np.asarray(lat, dtype=float)
        res = out[POINT_COLUMNS].copy()
    res.attrs["problems"] = problems
    res.attrs["rules"] = {"margin_m": margin, "min_separation_m": min_sep, "points_per_block": n}
    return res


# --------------------------------------------------------------------------- KML
def to_kml(points: pd.DataFrame, name: str) -> str:
    pm = []
    for r in points.itertuples():
        pm.append(
            f"<Placemark><name>{escape(r.point_id)}</name>"
            f"<description>{escape(f'Inspection point {r.n} in the {r.block} block')}</description>"
            "<ExtendedData>"
            f"<Data name=\"block\"><value>{escape(str(r.block))}</value></Data>"
            f"<Data name=\"utm_x\"><value>{r.x:.2f}</value></Data>"
            f"<Data name=\"utm_y\"><value>{r.y:.2f}</value></Data>"
            f"<Data name=\"epsg\"><value>{r.epsg}</value></Data>"
            "</ExtendedData>"
            f"<Point><coordinates>{r.lon:.7f},{r.lat:.7f},0</coordinates></Point></Placemark>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
            f"<name>{escape(name)}</name><description>Random inspection points (sampling locations, not results). "
            "Coordinates WGS 84 (EPSG:4326).</description>" + "".join(pm) + "</Document></kml>\n")


# --------------------------------------------------------------------------- ESRI Shapefile (points)
def _dbf(points: pd.DataFrame) -> bytes:
    fields = [("POINT_ID", "C", 12, 0), ("BLOCK", "C", 24, 0), ("NUM", "N", 3, 0), ("LON", "N", 14, 7),
              ("LAT", "N", 14, 7), ("UTM_X", "N", 13, 2), ("UTM_Y", "N", 13, 2), ("EPSG", "N", 6, 0)]
    rec_len = 1 + sum(f[2] for f in fields)
    hdr_len = 32 + 32 * len(fields) + 1
    t = date.today()
    out = bytearray(struct.pack("<BBBBIHH20x", 3, t.year - 1900, t.month, t.day, len(points), hdr_len, rec_len))
    for nm, typ, ln, dec in fields:
        out += struct.pack("<11sc4xBB14x", nm.encode("ascii"), typ.encode("ascii"), ln, dec)
    out += b"\r"
    for r in points.itertuples():
        vals = [r.point_id, r.block, r.n, r.lon, r.lat, r.x, r.y, r.epsg]
        out += b" "
        for (nm, typ, ln, dec), v in zip(fields, vals):
            if typ == "C":
                out += str(v).encode("utf-8")[:ln].ljust(ln, b" ")
            else:
                out += (f"{float(v):.{dec}f}" if dec else f"{int(v)}").encode("ascii").rjust(ln, b" ")[:ln]
    out += b"\x1a"
    return bytes(out)


def _shp_shx(points: pd.DataFrame):
    xs, ys = points["lon"].to_numpy(float), points["lat"].to_numpy(float)
    n = len(points)
    bbox = (xs.min(), ys.min(), xs.max(), ys.max()) if n else (0.0, 0.0, 0.0, 0.0)

    def header(length_words: int) -> bytes:
        return (struct.pack(">i5ii", 9994, 0, 0, 0, 0, 0, length_words) + struct.pack("<ii", 1000, 1)
                + struct.pack("<4d", *bbox) + struct.pack("<4d", 0.0, 0.0, 0.0, 0.0))

    shp_body, shx_body, offset = bytearray(), bytearray(), 50
    for i, (x, y) in enumerate(zip(xs, ys), start=1):
        content = struct.pack("<i2d", 1, x, y)              # 20 bytes = 10 words
        shp_body += struct.pack(">2i", i, 10) + content
        shx_body += struct.pack(">2i", offset, 10)
        offset += 4 + 10
    shp = header(50 + len(shp_body) // 2) + bytes(shp_body)
    shx = header(50 + 4 * n) + bytes(shx_body)
    return shp, shx


def to_shapefile_zip(points: pd.DataFrame, name: str) -> bytes:
    """Point shapefile (.shp .shx .dbf .prj .cpg) in WGS 84, zipped."""
    shp, shx = _shp_shx(points)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{name}.shp", shp)
        z.writestr(f"{name}.shx", shx)
        z.writestr(f"{name}.dbf", _dbf(points))
        z.writestr(f"{name}.prj", WGS84_PRJ)
        z.writestr(f"{name}.cpg", "UTF-8")
    return buf.getvalue()
