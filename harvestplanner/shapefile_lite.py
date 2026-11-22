"""Dependency-free reader for ESRI shapefiles (points and polygons) and dBASE tables.

Used as a fallback when GeoPandas is not installed (e.g. lightweight test
environments) and as an independent cross-check of the GeoPandas loader. It only
reads; it never modifies source files.
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd


def read_dbf(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    with path.open("rb") as f:
        header = f.read(32)
        n_records = struct.unpack("<I", header[4:8])[0]
        header_len, record_len = struct.unpack("<HH", header[8:12])
        fields = []
        while True:
            desc = f.read(32)
            if not desc or desc[0] == 0x0D:
                break
            name = desc[:11].split(b"\x00")[0].decode("latin1")
            fields.append((name, chr(desc[11]), desc[16], desc[17]))
        f.seek(header_len)
        rows = []
        for _ in range(n_records):
            rec = f.read(record_len)
            if len(rec) < record_len:
                break
            deleted = rec[0:1] == b"*"
            pos = 1
            row = {"_deleted": deleted}
            for name, ftype, length, _dec in fields:
                raw = rec[pos:pos + length].decode("latin1").strip()
                pos += length
                if ftype in "NF":
                    try:
                        row[name] = float(raw) if raw and set(raw) != {"*"} else np.nan
                    except ValueError:
                        row[name] = np.nan
                else:
                    row[name] = raw
            rows.append(row)
    df = pd.DataFrame(rows)
    if df.empty:
        df = pd.DataFrame(index=range(n_records))
        df["_deleted"] = False
    return df


def read_shp(path: str | Path) -> Tuple[int, List[Optional[List[np.ndarray]]]]:
    """Return (shape_type, geometries); polygons -> list of rings, points -> [array(1,2)]."""
    data = Path(path).read_bytes()
    shape_type = struct.unpack("<i", data[32:36])[0]
    pos, geoms = 100, []
    while pos + 8 <= len(data):
        _recno, content_len = struct.unpack(">ii", data[pos:pos + 8])
        pos += 8
        rec = data[pos:pos + content_len * 2]
        pos += content_len * 2
        st = struct.unpack("<i", rec[:4])[0]
        if st == 0:
            geoms.append(None)
        elif st in (1, 11, 21):
            x, y = struct.unpack("<dd", rec[4:20])
            geoms.append([np.array([[x, y]])])
        elif st in (5, 15, 25, 3, 13, 23):
            n_parts, n_points = struct.unpack("<ii", rec[36:44])
            parts = list(struct.unpack(f"<{n_parts}i", rec[44:44 + 4 * n_parts])) + [n_points]
            start = 44 + 4 * n_parts
            pts = np.frombuffer(rec[start:start + 16 * n_points], dtype="<f8").reshape(-1, 2)
            geoms.append([pts[parts[i]:parts[i + 1]].copy() for i in range(n_parts)])
        else:
            raise ValueError(f"Unsupported shape type {st} in {path}")
    return shape_type, geoms


def ring_signed_area(ring: np.ndarray) -> float:
    x, y = ring[:, 0], ring[:, 1]
    return 0.5 * float(np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1]))


def polygon_area(rings: List[np.ndarray]) -> float:
    """Area of a polygon given ESRI rings (outer clockwise, holes counter-clockwise)."""
    # ESRI convention: outer rings clockwise (negative signed area), holes CCW.
    return float(-sum(ring_signed_area(r) for r in rings))


def polygon_centroid(rings: List[np.ndarray]) -> Tuple[float, float]:
    a_tot, cx, cy = 0.0, 0.0, 0.0
    for r in rings:
        x, y = r[:, 0], r[:, 1]
        cross = x[:-1] * y[1:] - x[1:] * y[:-1]
        a = 0.5 * cross.sum()
        if a == 0:
            continue
        cx += ((x[:-1] + x[1:]) * cross).sum() / 6.0
        cy += ((y[:-1] + y[1:]) * cross).sum() / 6.0
        a_tot += a
    if a_tot == 0:
        pts = np.vstack(rings)
        return float(pts[:, 0].mean()), float(pts[:, 1].mean())
    return float(cx / a_tot), float(cy / a_tot)


def read_prj_epsg(path: str | Path) -> Optional[int]:
    """Best-effort EPSG code for WGS84 / UTM .prj files without pyproj."""
    p = Path(path)
    if not p.exists():
        return None
    wkt = p.read_text(errors="ignore")
    import re
    m = re.search(r'AUTHORITY\["EPSG",\s*"?(\d+)"?\]\]\s*$', wkt.strip())
    if m:
        return int(m.group(1))
    m = re.search(r"UTM[_ ]zone[_ ](\d{1,2})([NS])", wkt, flags=re.I)
    if m and "WGS" in wkt.upper():
        zone, hemi = int(m.group(1)), m.group(2).upper()
        return (32600 if hemi == "N" else 32700) + zone
    if "GEOGCS" in wkt and "PROJCS" not in wkt and "WGS" in wkt.upper():
        return 4326
    return None
