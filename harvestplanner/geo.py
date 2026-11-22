"""Coordinate helpers: WGS84 UTM <-> geographic without requiring pyproj.

Uses the standard Transverse Mercator series (Snyder 1987, USGS PP 1395), accurate to
well below 1 m inside a UTM zone - more than enough for placing 10 m cells on a basemap
and test-dig GPS points on a grid. pyproj is used instead when available.
"""
from __future__ import annotations

from typing import Optional, Tuple

import numpy as np

_A = 6378137.0
_F = 1 / 298.257223563
_E2 = _F * (2 - _F)
_EP2 = _E2 / (1 - _E2)
_K0 = 0.9996


def utm_zone_from_epsg(epsg: Optional[int]) -> Optional[Tuple[int, bool]]:
    """Return (zone, south) for WGS84 UTM EPSG codes 32601-32660 / 32701-32760."""
    if epsg is None:
        return None
    if 32601 <= epsg <= 32660:
        return epsg - 32600, False
    if 32701 <= epsg <= 32760:
        return epsg - 32700, True
    return None


def utm_to_lonlat(x, y, zone: int, south: bool):
    x = np.asarray(x, dtype=float) - 500000.0
    y = np.asarray(y, dtype=float)
    if south:
        y = y - 10000000.0
    lon0 = np.radians((zone - 1) * 6 - 180 + 3)
    m = y / _K0
    mu = m / (_A * (1 - _E2 / 4 - 3 * _E2 ** 2 / 64 - 5 * _E2 ** 3 / 256))
    e1 = (1 - np.sqrt(1 - _E2)) / (1 + np.sqrt(1 - _E2))
    phi1 = (mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * np.sin(2 * mu)
            + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * np.sin(4 * mu)
            + (151 * e1 ** 3 / 96) * np.sin(6 * mu)
            + (1097 * e1 ** 4 / 512) * np.sin(8 * mu))
    n1 = _A / np.sqrt(1 - _E2 * np.sin(phi1) ** 2)
    t1 = np.tan(phi1) ** 2
    c1 = _EP2 * np.cos(phi1) ** 2
    r1 = _A * (1 - _E2) / (1 - _E2 * np.sin(phi1) ** 2) ** 1.5
    d = x / (n1 * _K0)
    lat = phi1 - (n1 * np.tan(phi1) / r1) * (
        d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * _EP2) * d ** 4 / 24
        + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * _EP2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = lon0 + (d - (1 + 2 * t1 + c1) * d ** 3 / 6
                  + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * _EP2 + 24 * t1 ** 2) * d ** 5 / 120) / np.cos(phi1)
    return np.degrees(lon), np.degrees(lat)


def lonlat_to_utm(lon, lat, zone: int, south: bool):
    lon = np.radians(np.asarray(lon, dtype=float))
    lat = np.radians(np.asarray(lat, dtype=float))
    lon0 = np.radians((zone - 1) * 6 - 180 + 3)
    n = _A / np.sqrt(1 - _E2 * np.sin(lat) ** 2)
    t = np.tan(lat) ** 2
    c = _EP2 * np.cos(lat) ** 2
    a = np.cos(lat) * (lon - lon0)
    m = _A * ((1 - _E2 / 4 - 3 * _E2 ** 2 / 64 - 5 * _E2 ** 3 / 256) * lat
              - (3 * _E2 / 8 + 3 * _E2 ** 2 / 32 + 45 * _E2 ** 3 / 1024) * np.sin(2 * lat)
              + (15 * _E2 ** 2 / 256 + 45 * _E2 ** 3 / 1024) * np.sin(4 * lat)
              - (35 * _E2 ** 3 / 3072) * np.sin(6 * lat))
    x = _K0 * n * (a + (1 - t + c) * a ** 3 / 6 + (5 - 18 * t + t ** 2 + 72 * c - 58 * _EP2) * a ** 5 / 120) + 500000.0
    y = _K0 * (m + n * np.tan(lat) * (a ** 2 / 2 + (5 - t + 9 * c + 4 * c ** 2) * a ** 4 / 24
                                      + (61 - 58 * t + t ** 2 + 600 * c - 330 * _EP2) * a ** 6 / 720))
    if south:
        y = y + 10000000.0
    return x, y


def to_lonlat(x, y, epsg: Optional[int]):
    """Project arrays of x/y in ``epsg`` to lon/lat; pyproj if present, else UTM series."""
    try:
        from pyproj import Transformer  # type: ignore
        if epsg is not None:
            tr = Transformer.from_crs(epsg, 4326, always_xy=True)
            return tr.transform(np.asarray(x), np.asarray(y))
    except Exception:
        pass
    z = utm_zone_from_epsg(epsg)
    if z is None:
        raise ValueError(f"Cannot convert CRS EPSG:{epsg} to longitude/latitude without pyproj.")
    return utm_to_lonlat(x, y, *z)


def from_lonlat(lon, lat, epsg: Optional[int]):
    try:
        from pyproj import Transformer  # type: ignore
        if epsg is not None:
            tr = Transformer.from_crs(4326, epsg, always_xy=True)
            return tr.transform(np.asarray(lon), np.asarray(lat))
    except Exception:
        pass
    z = utm_zone_from_epsg(epsg)
    if z is None:
        raise ValueError(f"Cannot convert longitude/latitude to EPSG:{epsg} without pyproj.")
    return lonlat_to_utm(lon, lat, *z)
