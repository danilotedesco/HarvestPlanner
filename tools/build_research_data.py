"""Build the bundled research data (data/research/) from the NDVI reconstruction results.

Usage:
    python tools/build_research_data.py <unzipped SweetPotato_NDVI_Results folder>
        [--workbook original_image_dates_and_GDD.xlsx]   station weather on the image days (GDD sheet)
        [--extra-grids SweetPotato_NDVI_grids/]          full-field NDVI of every image (notebook v3, section C7)
        [--weather SweetPotato_weather/]                 NASA POWER daily weather (notebook v4, section C8)
        [--natural-earth naturalearth_lowres.shp]        kept for the v0.13.0 location inset (not used since v0.14.0)

Reads only saved outputs of SweetPotato_NDVI_Reconstruction_v2.ipynb (tables, app_data, checkpoints and the
yield-map GeoPackage). Nothing is recomputed: no Earth Engine, no model training, no interpolation. The
GeoPackage is read with sqlite3 (cell centres from the stored envelopes) so no GIS library is needed.

Output (all small CSV files, versioned with the app):
    acquisitions.csv       27 Sentinel-2 acquisitions: dates, GDD, conflicts, mean NDVI statistics, map availability
    ndvi_points.csv        NDVI at the 223 sampling points for every acquisition (with cloud flags)
    ndvi_grid.csv          full-field 10 m NDVI for the acquisitions whose grid was extracted
    weather_station_days.csv  station temperature and GDD on the 27 image days (workbook GDD sheet)
    yield_maps.csv         kriging map and NDVI Random Forest map (reference date) per 10 m cell
    gompertz_curves.csv, gompertz_params.csv, critical_points.csv
    rf_selected.csv, rf_errors.csv, rf_all_repeats.csv, automl_original.csv, final_comparison.csv, map_uncertainty.csv,
    yield_statistics.csv, field_qc.csv, issue_log.csv, METHODS_AND_PROVENANCE.txt
    context/brazil_outline.csv   Natural Earth 1:110m Brazil outline (public domain), lon/lat
"""
from __future__ import annotations

import shutil
import sqlite3
import struct
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "research"
FIELD = {"Summer": "AREA_1", "Winter": "AREA_2"}


def _envelope(blob: bytes):
    """GeoPackage geometry header -> (minx, maxx, miny, maxy)."""
    flags = blob[3]
    if (flags >> 1) & 7 == 0:
        raise ValueError("geometry without envelope")
    e = "<" if flags & 1 else ">"
    return struct.unpack(e + "4d", blob[8:40])


def _point(blob: bytes):
    flags = blob[3]
    n = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[(flags >> 1) & 7]
    w = blob[8 + n:]
    e = "<" if w[0] == 1 else ">"
    return struct.unpack(e + "dd", w[5:21])


def read_station_days(xlsx: Path) -> pd.DataFrame:
    """The workbook's GDD sheet: one row per image day and season (no daily series exists in the workbook).

    TEMP_MAX / TEMP_MIN are sums of 24 hourly maxima / minima; MED_MAX / MED_MIN their means (mean of the hourly
    maxima / minima, NOT the day's Tmax / Tmin); T_MED = (MED_MAX + MED_MIN) / 2; GDD = T_MED - 15."""
    g = pd.read_excel(xlsx, sheet_name="GDD", header=0)
    cols = ["date", "temp_max_sum", "temp_min_sum", "hourly_max_mean_c", "hourly_min_mean_c", "t_mean_c", "gdd_day",
            "gdd_accum"]
    out = []
    for season, first in (("Summer", 0), ("Winter", 9)):
        d = g.iloc[:, first:first + 8].copy()
        d.columns = cols
        d = d.dropna(subset=["date"])
        d.insert(0, "season", season)
        d.insert(1, "field", FIELD[season])
        d["date"] = pd.to_datetime(d["date"]).dt.strftime("%Y-%m-%d")
        out.append(d)
    w = pd.concat(out, ignore_index=True)
    assert np.allclose(w["t_mean_c"], (w["hourly_max_mean_c"] + w["hourly_min_mean_c"]) / 2)
    assert np.allclose(w["gdd_day"], w["t_mean_c"] - 15.0)
    return w


def build(res: Path, ne_shp: Path | None = None, workbook: Path | None = None, extra_grids: Path | None = None,
          weather: Path | None = None) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    T, A = res / "tables", res / "app_data"

    # ---- yield maps (GeoPackage) and the research cell_id -> cell centre mapping
    con = sqlite3.connect(res / "maps" / "sweetpotato_yield_maps.gpkg")
    ens = {"Summer": pd.read_csv(A / "map_ensemble_summer.csv"), "Winter": pd.read_csv(A / "map_ensemble_winter.csv")}
    maps, centres = [], {}
    for s in ("Summer", "Winter"):
        d = pd.read_sql(f"select * from {s.lower()}_grid_kriging_vs_rf", con)
        env = np.array([_envelope(b) for b in d["geom"]])
        d["cx"], d["cy"] = (env[:, 0] + env[:, 1]) / 2, (env[:, 2] + env[:, 3]) / 2
        d = d.merge(ens[s], on="cell_id", how="left")
        centres[s] = d[["cell_id", "cx", "cy"]]
        maps.append(pd.DataFrame({
            "season": s, "field": FIELD[s], "cell_id": d["cell_id"], "cx": d["cx"].round(3), "cy": d["cy"].round(3),
            "kriging_t_ha": d["kriging_yield_t_ha"], "kriging_sd_t_ha": d["kriging_sd_t_ha"],
            "rf_t_ha": d["rf_yield_t_ha"], "rf_ensemble_mean_t_ha": d["rf_ensemble_mean"],
            "rf_ensemble_sd_t_ha": d["rf_ensemble_sd"], "ndvi": d["NDVI"],
            "image_number": d["image_number"], "gdd": d["gdd"]}))
    pd.concat(maps).to_csv(OUT / "yield_maps.csv", index=False)

    # ---- full-field NDVI grids that were extracted (checkpoints/grid)
    grids = []
    files = {f.stem: f for f in sorted((res / "checkpoints" / "grid").glob("*_img*.csv"))}
    if extra_grids is not None:                              # notebook v3 section C7 (same processing as B5)
        for f in sorted(Path(extra_grids).rglob("*_img*.csv")):
            files.setdefault(f.stem, f)                          # never replace a grid the notebook saved
    for _, f in sorted(files.items()):
        s, n = f.stem.split("_img")
        g = pd.read_csv(f).merge(centres[s], on="cell_id", how="left")
        if g["cx"].isna().any():
            raise ValueError(f"{f.name}: cell_id without a grid cell")
        grids.append(pd.DataFrame({
            "season": s, "field": FIELD[s], "image_number": int(n), "cell_id": g["cell_id"],
            "cx": g["cx"].round(3), "cy": g["cy"].round(3), "ndvi": g["NDVI"], "pixel_valid": g["pixel_valid"],
            "qa60_opaque_cloud": g["qa60_opaque_cloud"], "qa60_cirrus": g["qa60_cirrus"],
            "cloud_prob_flag": g["cloud_prob_flag"]}))
    grid = pd.concat(grids)
    grid.to_csv(OUT / "ndvi_grid.csv", index=False)

    # ---- NDVI at the sampling points
    p = pd.read_csv(A / "ndvi_point_database_tidy.csv")
    p.insert(1, "field", p["season"].map(FIELD))
    p[["season", "field", "sample_id", "x_utm", "y_utm", "lon", "lat", "yield_t_ha", "image_number", "gdd",
       "NDVI", "pixel_valid", "ndvi_status", "qa60_any", "cloud_prob_flag", "any_cloud_flag"]].rename(
        columns={"NDVI": "ndvi", "x_utm": "x", "y_utm": "y"}).to_csv(OUT / "ndvi_points.csv", index=False)

    # ---- acquisitions: Table 2 (dates, GDD, conflicts) + Table 4 (mean NDVI) + map availability
    acq = pd.read_csv(T / "Table2_sentinel2_acquisitions_and_GDD.csv")
    t4 = pd.read_csv(T / "Table4_mean_ndvi_by_image.csv")
    acq = acq.merge(t4[["season", "image_number", "image_label", "n_valid", "ndvi_mean", "ndvi_sd", "ndvi_min",
                        "ndvi_max", "ndvi_se", "ndvi_cv_pct", "phase"]], on=["season", "image_number"], how="left")
    have = set(zip(grid["season"], grid["image_number"]))
    acq["has_ndvi_grid"] = [(s, int(n)) in have for s, n in zip(acq["season"], acq["image_number"])]
    fs = (grid[grid["pixel_valid"].astype(bool)].groupby(["season", "image_number"])["ndvi"]
          .agg(field_ndvi_mean="mean", field_ndvi_min="min", field_ndvi_max="max", field_n_cells="count").reset_index())
    cl = (grid.assign(q=grid["qa60_opaque_cloud"].astype(bool) | grid["qa60_cirrus"].astype(bool))
          .groupby(["season", "image_number"])
          .agg(field_qa60_cells=("q", "sum"), field_cloudprob_cells=("cloud_prob_flag", "sum")).reset_index())
    acq = acq.merge(fs, on=["season", "image_number"], how="left").merge(cl, on=["season", "image_number"], how="left")
    t3 = pd.read_csv(T / "Table3_ndvi_extraction_completeness.csv")
    t2b = pd.read_csv(T / "Table2b_scene_matching_report.csv")
    acq = acq.merge(t3[["season", "image_number", "n_qa60_cloud_or_cirrus", "n_cloudprob_flag", "median_cloud_prob"]]
                    .rename(columns={"n_qa60_cloud_or_cirrus": "points_qa60", "n_cloudprob_flag": "points_cloudprob",
                                     "median_cloud_prob": "points_median_cloud_prob"}), on=["season", "image_number"],
                    how="left")
    acq = acq.merge(t2b[["season", "image_number", "ee_system_index", "ee_cloudy_pixel_pct"]],
                    on=["season", "image_number"], how="left")
    acq.insert(1, "field", acq["season"].map(FIELD))
    acq.to_csv(OUT / "acquisitions.csv", index=False)

    # ---- tables copied as saved
    copies = {"gompertz_curves.csv": A / "gompertz_curves.csv",
              "gompertz_params.csv": T / "Table5_gompertz_parameters_vs_paper.csv",
              "critical_points.csv": T / "Table6_critical_points.csv",
              "rf_selected.csv": A / "rf_selected_by_image.csv",
              "rf_errors.csv": T / "TableC1_error_distributions_and_baselines.csv",
              "rf_all_repeats.csv": A / "rf_all_repeats.csv",
              "automl_original.csv": T / "Table7_original_NDVI_AutoML_results.csv",
              "final_comparison.csv": T / "Table9_final_comparison.csv",
              "map_uncertainty.csv": T / "TableC5_map_uncertainty.csv",
              "yield_statistics.csv": T / "Table1_yield_statistics_vs_paper.csv",
              "field_qc.csv": T / "Table0a_field_data_qc.csv",
              "issue_log.csv": T / "Table0_issue_log.csv",
              "METHODS_AND_PROVENANCE.txt": res / "METHODS_AND_PROVENANCE.txt"}
    for name, src in copies.items():
        shutil.copyfile(src, OUT / name)

    # ---- station weather on the image days (workbook GDD sheet)
    if workbook is not None:
        w = read_station_days(Path(workbook))
        chk = acq.set_index(["season", "excel_date"])["gdd"]
        for r in w.itertuples():                            # accumulated GDD equals Table 2 on the same day
            assert abs(chk.loc[(r.season, r.date)] - r.gdd_accum) < 1e-6, (r.season, r.date)
        w.to_csv(OUT / "weather_station_days.csv", index=False)
    copies_extra = {"cloud_sensitivity.csv": T / "TableC4_cloud_sensitivity.csv",
                    "value_diagnostic.csv": T / "TableC6_VALUE_attribute_diagnostic.csv"}
    # NASA POWER daily weather (notebook v4, section C8): from the results package or the separate weather ZIP
    wsrc = {"weather_nasa_power_daily.csv": [A, weather], "weather_nasa_power_provenance.txt": [A, weather],
            "weather_nasa_power_summary.csv": [T, weather], "gdd_nasa_vs_published.csv": [T, weather]}
    wname = {"weather_nasa_power_summary.csv": "TableC8_weather_nasa_power_summary.csv",
             "gdd_nasa_vs_published.csv": "TableC8b_gdd_nasa_vs_published.csv"}
    for name, dirs in wsrc.items():
        for d in dirs:
            if d is None:
                continue
            hits = sorted(Path(d).rglob(wname.get(name, name)))
            if hits:
                copies_extra[name] = hits[0]
                break
    if "weather_nasa_power_daily.csv" in copies_extra:
        wx = pd.read_csv(copies_extra["weather_nasa_power_daily.csv"])
        need = {"season", "field_id", "date", "tmin_c", "tmax_c", "tmean_c", "rain_mm"}
        assert need <= set(wx.columns), f"weather file lacks {need - set(wx.columns)}"
        assert set(wx["field_id"]) == {"AREA_1", "AREA_2"}
    if (T / "TableC7_full_field_ndvi_maps.csv").exists():      # notebook v3, section C7
        copies_extra["ndvi_grid_qc.csv"] = T / "TableC7_full_field_ndvi_maps.csv"
    for name, src in copies_extra.items():
        shutil.copyfile(src, OUT / name)

    # ---- Brazil outline for the location inset (Natural Earth 1:110m, public domain)
    if ne_shp is not None:
        sys.path.insert(0, str(ROOT))
        from harvestplanner import shapefile_lite as lite
        dbf = lite.read_dbf(ne_shp.with_suffix(".dbf"))
        _, shapes = lite.read_shp(ne_shp)
        name_col = next(c for c in dbf.columns if c.lower() == "name")
        i = int(np.flatnonzero(dbf[name_col].astype(str).str.strip() == "Brazil")[0])
        rows = []
        for r, ring in enumerate(shapes[i]):
            rows += [{"ring": r, "lon": round(float(x), 4), "lat": round(float(y), 4)} for x, y in ring]
        (OUT / "context").mkdir(exist_ok=True)
        pd.DataFrame(rows).to_csv(OUT / "context" / "brazil_outline.csv", index=False)
    print("written:", sorted(p.name for p in OUT.rglob("*") if p.is_file()))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("results")
    ap.add_argument("--workbook")
    ap.add_argument("--extra-grids")
    ap.add_argument("--weather")
    ap.add_argument("--natural-earth")
    a = ap.parse_args()
    build(Path(a.results), Path(a.natural_earth) if a.natural_earth else None,
          Path(a.workbook) if a.workbook else None, Path(a.extra_grids) if a.extra_grids else None,
          Path(a.weather) if a.weather else None)
