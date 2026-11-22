"""Loading and validating gridded yield maps and observed sample points.

The analytical engine works on a plain ``pandas.DataFrame`` of grid cells with these
columns (one row per valid cell):

    field, cell_id, source_object_id, cx, cy, ix, iy, area_m2, area_ha,
    yield_raw, yield_kg_ha, production_kg, krig_var (optional), krig_se_kg_ha (optional)

Geometry is regular and axis-aligned for the supplied AREA_1/AREA_2 data, so polygons
are rebuilt from (cx, cy, cell_w, cell_h) for maps. GeoPandas is used when available
(and is required for GeoPackages and non-UTM CRSs); otherwise the dependency-free
reader in ``shapefile_lite`` is used.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field as dc_field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import shapefile_lite as lite
from .units import canonical_unit, screen_yield_units, to_kg_ha

try:  # optional
    import geopandas as gpd  # type: ignore
    HAS_GEOPANDAS = True
except Exception:  # pragma: no cover - depends on environment
    gpd = None
    HAS_GEOPANDAS = False


@dataclass
class ValidationReport:
    source: str
    messages: List[Tuple[str, str]] = dc_field(default_factory=list)  # (level, text)
    stats: Dict[str, object] = dc_field(default_factory=dict)

    def add(self, level: str, text: str) -> None:
        self.messages.append((level, text))

    @property
    def errors(self) -> List[str]:
        return [t for lvl, t in self.messages if lvl == "error"]

    @property
    def warnings(self) -> List[str]:
        return [t for lvl, t in self.messages if lvl == "warning"]


@dataclass
class FieldGrid:
    name: str
    cells: pd.DataFrame
    epsg: Optional[int]
    cell_w: float
    cell_h: float
    yield_unit: str
    yield_field: str
    report: ValidationReport
    points: Optional[pd.DataFrame] = None      # observed sample points (x, y, value_raw, yield_kg_ha)
    variogram_text: Optional[str] = None

    @property
    def area_ha(self) -> float:
        return float(self.cells["area_ha"].sum())

    @property
    def production_kg(self) -> float:
        return float(self.cells["production_kg"].sum())

    @property
    def mean_yield_kg_ha(self) -> float:
        return self.production_kg / self.area_ha if self.area_ha else float("nan")


# --------------------------------------------------------------------------- readers
def _read_records(path: Path) -> Tuple[pd.DataFrame, List[np.ndarray], Optional[int], str]:
    """Return attribute table, list of outer rings, EPSG and reader name."""
    if HAS_GEOPANDAS:
        gdf = gpd.read_file(path)
        epsg = gdf.crs.to_epsg() if gdf.crs is not None else None
        if gdf.crs is not None and not gdf.crs.is_projected:
            raise ValueError(f"{path.name} uses a geographic CRS ({gdf.crs}); reproject to a metric CRS first.")
        rings = []
        for geom in gdf.geometry:
            if geom is None or geom.is_empty:
                rings.append(None)
                continue
            poly = geom if geom.geom_type == "Polygon" else max(geom.geoms, key=lambda g: g.area)
            rings.append(np.asarray(poly.exterior.coords))
        attrs = pd.DataFrame(gdf.drop(columns="geometry"))
        attrs["_area_m2"] = gdf.geometry.area.to_numpy()
        c = gdf.geometry.centroid
        attrs["_cx"], attrs["_cy"] = c.x.to_numpy(), c.y.to_numpy()
        return attrs, rings, epsg, "geopandas"
    if path.suffix.lower() != ".shp":
        raise ImportError("GeoPandas is required to read files other than ESRI shapefiles.")
    attrs = lite.read_dbf(path.with_suffix(".dbf"))
    _st, geoms = lite.read_shp(path)
    if len(geoms) != len(attrs):
        raise ValueError(f"{path.name}: {len(geoms)} shapes but {len(attrs)} attribute rows.")
    attrs["_area_m2"] = [lite.polygon_area(g) if g else np.nan for g in geoms]
    cents = [lite.polygon_centroid(g) if g else (np.nan, np.nan) for g in geoms]
    attrs["_cx"] = [c[0] for c in cents]
    attrs["_cy"] = [c[1] for c in cents]
    attrs = attrs.loc[:, [c for c in attrs.columns if c != "_deleted"]]
    epsg = lite.read_prj_epsg(path.with_suffix(".prj"))
    return attrs, [g[0] if g else None for g in geoms], epsg, "shapefile_lite"


def _detect_variance_field(columns: Sequence[str], yield_field: str) -> Optional[str]:
    for c in columns:
        if c != yield_field and re.search(r"var", c, flags=re.I) and not c.startswith("_"):
            return c
    return None


def load_yield_grid(
    path: str | Path,
    field_name: str,
    yield_field: str,
    yield_unit: str = "kg/ha",
    nodata_values: Sequence[float] = (-9999.0,),
    keep_zero_yield: bool = False,
) -> FieldGrid:
    """Load a polygon yield grid, drop NoData, keep one valid record per cell, add production.

    Preserves the legacy loader's behaviour for AREA_1/AREA_2 (identical cell set and
    cell_id order) but reports every dropped record instead of dropping silently.
    """
    path = Path(path)
    unit = canonical_unit(yield_unit)
    rep = ValidationReport(source=str(path.name))
    attrs, rings, epsg, reader = _read_records(path)
    rep.stats["reader"] = reader
    rep.stats["input_records"] = int(len(attrs))
    if yield_field not in attrs.columns:
        raise KeyError(f"Yield field {yield_field!r} not in {path.name}; columns={list(attrs.columns)}")
    if epsg is None:
        rep.add("warning", "No CRS/EPSG could be read from the .prj file; areas assume metres.")
    rep.stats["epsg"] = epsg

    df = attrs.copy()
    df["yield_raw"] = pd.to_numeric(df[yield_field], errors="coerce")
    y = df["yield_raw"].to_numpy()
    is_nodata = np.zeros(len(df), dtype=bool)
    for nd in nodata_values:
        is_nodata |= np.isclose(y, nd)
    non_finite = ~np.isfinite(y)
    non_positive = np.isfinite(y) & ~is_nodata & (y <= 0)
    valid = ~is_nodata & ~non_finite & (~non_positive | keep_zero_yield)
    rep.stats.update(nodata_records=int(is_nodata.sum()), non_finite_records=int(non_finite.sum()),
                     non_positive_records=int(non_positive.sum()))
    if is_nodata.any():
        rep.add("info", f"{int(is_nodata.sum())} NoData records ({', '.join(map(str, nodata_values))}) excluded.")
    if non_positive.any() and not keep_zero_yield:
        rep.add("warning", f"{int(non_positive.sum())} records with yield <= 0 excluded. "
                           "If zero yield is real (crop failure), enable 'keep zero yield'.")
    df["_ring"] = rings
    df = df.loc[valid].copy()
    if df.empty:
        raise ValueError(f"No valid yield rows found in {path.name}.")

    # Same order as the legacy engine: highest yield first, then de-duplicate.
    df = df.sort_values("yield_raw", ascending=False)
    if "ObjectId" in df.columns:
        dup_valid = df.duplicated("ObjectId", keep=False)
        if dup_valid.any():
            n_ids = df.loc[dup_valid, "ObjectId"].nunique()
            conflicting = df.loc[dup_valid].groupby("ObjectId")["yield_raw"].nunique()
            rep.add("warning", f"{n_ids} cells have more than one valid record "
                               f"({int((conflicting > 1).sum())} with different values); the highest "
                               "value is kept, as in the legacy engine. Check the time fields.")
        df = df.drop_duplicates("ObjectId", keep="first")
        df["source_object_id"] = df["ObjectId"].astype(int)
    else:
        key = list(zip(np.round(df["_cx"], 3), np.round(df["_cy"], 3)))
        dup = pd.Series(key, index=df.index).duplicated(keep="first")
        if dup.any():
            rep.add("warning", f"{int(dup.sum())} duplicate geometries removed (first kept).")
        df = df.loc[~dup.to_numpy()].copy()
        df["source_object_id"] = df.index.astype(int)
    df = df.reset_index(drop=True)
    for col in ("Start time", "End time"):
        if col in df.columns:
            rep.stats[f"{col.lower().replace(' ', '_')}_values"] = sorted(map(int, df[col].dropna().unique()))
    if "Start time" in df.columns:
        rep.add("info", "Time fields (e.g. 20010101) look like GIS space-time placeholders, not crop dates; "
                        "they are not used as harvest or sampling dates.")

    # Geometry checks
    areas = df["_area_m2"].to_numpy(dtype=float)
    if (~np.isfinite(areas)).any() or (areas <= 0).any():
        raise ValueError(f"{field_name}: zero, negative or missing cell areas.")
    widths, heights = [], []
    for r in df["_ring"]:
        widths.append(float(r[:, 0].max() - r[:, 0].min()))
        heights.append(float(r[:, 1].max() - r[:, 1].min()))
    cell_w, cell_h = float(np.median(widths)), float(np.median(heights))
    rect_area = np.asarray(widths) * np.asarray(heights)
    axis_aligned = np.allclose(rect_area, areas, rtol=1e-6)
    regular = np.allclose(areas, cell_w * cell_h, rtol=1e-6)
    rep.stats.update(cell_w_m=cell_w, cell_h_m=cell_h, axis_aligned=bool(axis_aligned), regular=bool(regular))
    if not (axis_aligned and regular):
        rep.add("warning", "Cells are not a regular axis-aligned grid; neighbour detection and maps "
                           "use cell centroids snapped to the median cell size.")

    cells = pd.DataFrame({
        "field": field_name,
        "cell_id": [f"{field_name}_C{i + 1:04d}" for i in range(len(df))],
        "source_object_id": df["source_object_id"].to_numpy(),
        "cx": df["_cx"].to_numpy(dtype=float),
        "cy": df["_cy"].to_numpy(dtype=float),
        "area_m2": areas,
    })
    cells["area_ha"] = cells["area_m2"] / 10000.0
    cells["yield_raw"] = df["yield_raw"].to_numpy(dtype=float)
    cells["yield_kg_ha"] = to_kg_ha(cells["yield_raw"], unit)
    cells["production_kg"] = cells["yield_kg_ha"] * cells["area_ha"]
    cells["ix"] = np.rint((cells["cx"] - cells["cx"].min()) / cell_w).astype(int)
    cells["iy"] = np.rint((cells["cy"] - cells["cy"].min()) / cell_h).astype(int)
    if cells.duplicated(["ix", "iy"]).any():
        rep.add("error", "Two cells map to the same grid position; the grid is not regular.")

    var_field = _detect_variance_field(list(df.columns), yield_field)
    if var_field is not None:
        v = pd.to_numeric(df[var_field], errors="coerce").to_numpy(dtype=float)
        v = np.where(v < 0, np.nan, v)
        cells["krig_var_raw"] = v
        se_raw = np.sqrt(v)
        cells["krig_se_kg_ha"] = to_kg_ha(se_raw, unit)
        rep.stats["variance_field"] = var_field
        rep.add("info", f"Kriging variance field '{var_field}' found; standard error map available.")

    rep.stats.update(valid_cells=int(len(cells)), area_ha=float(cells["area_ha"].sum()),
                     yield_raw_min=float(cells["yield_raw"].min()),
                     yield_raw_max=float(cells["yield_raw"].max()),
                     yield_raw_mean=float(cells["yield_raw"].mean()))
    rep.stats["unit_screen"] = screen_yield_units(cells["yield_raw"])
    return FieldGrid(field_name, cells, epsg, cell_w, cell_h, unit, yield_field, rep)


def load_points(path: str | Path, value_field: str, yield_unit: str) -> pd.DataFrame:
    """Load observed yield sample points (OBSERVED evidence)."""
    path = Path(path)
    if HAS_GEOPANDAS:
        gdf = gpd.read_file(path)
        df = pd.DataFrame({"x": gdf.geometry.x, "y": gdf.geometry.y,
                           "value_raw": pd.to_numeric(gdf[value_field], errors="coerce")})
    else:
        attrs = lite.read_dbf(path.with_suffix(".dbf"))
        _st, geoms = lite.read_shp(path)
        xy = np.array([g[0][0] for g in geoms])
        df = pd.DataFrame({"x": xy[:, 0], "y": xy[:, 1],
                           "value_raw": pd.to_numeric(attrs[value_field], errors="coerce").to_numpy()})
    df["point_id"] = np.arange(1, len(df) + 1)
    df["yield_kg_ha"] = to_kg_ha(df["value_raw"], yield_unit)
    return df


def attach_points(grid: FieldGrid, points: pd.DataFrame) -> pd.DataFrame:
    """Attach the containing cell to each sample point and the kriged value there."""
    pts = points.copy()
    ix = np.floor((pts["x"] - (grid.cells["cx"].min() - grid.cell_w / 2)) / grid.cell_w).astype(int)
    iy = np.floor((pts["y"] - (grid.cells["cy"].min() - grid.cell_h / 2)) / grid.cell_h).astype(int)
    lut = {(a, b): i for i, (a, b) in enumerate(zip(grid.cells["ix"], grid.cells["iy"]))}
    idx = [lut.get((a, b)) for a, b in zip(ix, iy)]
    pts["cell_id"] = [grid.cells["cell_id"].iat[i] if i is not None else None for i in idx]
    pts["kriged_kg_ha"] = [grid.cells["yield_kg_ha"].iat[i] if i is not None else np.nan for i in idx]
    pts["inside_grid"] = [i is not None for i in idx]
    return pts


def cells_from_xy_table(
    table: pd.DataFrame, x_col: str, y_col: str, yield_col: str, field_name: str,
    cell_size_m: float, epsg: Optional[int], yield_unit: str,
) -> FieldGrid:
    """Build a FieldGrid from a CSV of regular cell centres (no GIS software needed)."""
    unit = canonical_unit(yield_unit)
    rep = ValidationReport(source="table")
    df = table[[x_col, y_col, yield_col]].copy()
    df.columns = ["cx", "cy", "yield_raw"]
    df["yield_raw"] = pd.to_numeric(df["yield_raw"], errors="coerce")
    bad = ~np.isfinite(df["yield_raw"]) | (df["yield_raw"] <= 0) | np.isclose(df["yield_raw"], -9999)
    if bad.any():
        rep.add("info", f"{int(bad.sum())} rows without a valid positive yield excluded.")
    df = df.loc[~bad].sort_values("yield_raw", ascending=False).reset_index(drop=True)
    cells = pd.DataFrame({"field": field_name,
                          "cell_id": [f"{field_name}_C{i + 1:04d}" for i in range(len(df))],
                          "source_object_id": np.arange(len(df)),
                          "cx": df["cx"].astype(float), "cy": df["cy"].astype(float)})
    cells["area_m2"] = cell_size_m ** 2
    cells["area_ha"] = cells["area_m2"] / 10000
    cells["yield_raw"] = df["yield_raw"].to_numpy(float)
    cells["yield_kg_ha"] = to_kg_ha(cells["yield_raw"], unit)
    cells["production_kg"] = cells["yield_kg_ha"] * cells["area_ha"]
    cells["ix"] = np.rint((cells["cx"] - cells["cx"].min()) / cell_size_m).astype(int)
    cells["iy"] = np.rint((cells["cy"] - cells["cy"].min()) / cell_size_m).astype(int)
    if cells.duplicated(["ix", "iy"]).any():
        rep.add("error", "Duplicate cell positions: check the cell size or remove duplicate rows.")
    rep.stats.update(valid_cells=len(cells), area_ha=float(cells["area_ha"].sum()),
                     unit_screen=screen_yield_units(cells["yield_raw"]))
    return FieldGrid(field_name, cells, epsg, cell_size_m, cell_size_m, unit, yield_col, rep)


def parse_variogram(text: str) -> Dict[str, float]:
    """Extract nugget / sill / range from the GIS variogram text export."""
    out: Dict[str, float] = {}
    for key, pat in {"nugget": r"Nugget\s*=\s*([-\d.eE+]+)", "partial_sill": r"Sill\s*=\s*([-\d.eE+]+)",
                     "range_m": r"Maximum range\s*=\s*([-\d.eE+]+)"}.items():
        m = re.search(pat, text)
        if m:
            out[key] = float(m.group(1))
    m = re.search(r"Model type:\s*(Spherical|Exponential|Gaussian|Linear)", text)
    if m:
        out["model"] = m.group(1)  # type: ignore[assignment]
    if "nugget" in out and "partial_sill" in out:
        total = out["nugget"] + out["partial_sill"]
        out["nugget_to_total_sill"] = out["nugget"] / total if total else float("nan")
    return out


# --------------------------------------------------------------------------- demo data
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

DEMO_SOURCES = {
    "AREA_1": dict(grid=DATA_DIR / "AREA_1" / "yieldkrig_a1.shp", yield_field="yield",
                   points=DATA_DIR / "AREA_1" / "points_1_utm.shp", point_field="Prod",
                   variogram=DATA_DIR / "AREA_1" / "variogram_model_area1.txt"),
    "AREA_2": dict(grid=DATA_DIR / "AREA_2" / "krig2_A2.shp", yield_field="krig_YA2",
                   points=DATA_DIR / "AREA_2" / "points_2_utm.shp", point_field="prod",
                   variogram=DATA_DIR / "AREA_2" / "variogram_model_area2.txt"),
}


def load_demo_fields(yield_unit: str = "kg/ha") -> Dict[str, FieldGrid]:
    fields: Dict[str, FieldGrid] = {}
    for name, src in DEMO_SOURCES.items():
        grid = load_yield_grid(src["grid"], name, src["yield_field"], yield_unit)
        if Path(src["points"]).exists():
            grid.points = attach_points(grid, load_points(src["points"], src["point_field"], yield_unit))
        if Path(src["variogram"]).exists():
            grid.variogram_text = Path(src["variogram"]).read_text(errors="ignore")
        fields[name] = grid
    return fields
