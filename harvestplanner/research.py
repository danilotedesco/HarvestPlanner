"""Research results of Tedesco et al. (2021), as reconstructed in SweetPotato_NDVI_Reconstruction_v2.ipynb.

Read-only access to the bundled files in ``data/research/`` (built by ``tools/build_research_data.py``). Nothing is
re-extracted, re-fitted or re-trained here: the app shows the saved outputs.

Vocabulary kept apart throughout (and in the app):

* measured yield       - the 223 hand-harvested sampling points (``Prod``/``prod`` in kg/ha, shown in t/ha);
* interpolated yield   - the original kriging surface from those points (the v0.12.0 planning map);
* NDVI                 - Sentinel-2 L1C canopy index (unitless), reconstructed in Earth Engine;
* NDVI-estimated yield - reconstructed Random Forest model (NDVI only) applied to the 10 m grid at one date;
* published AutoML     - the article's original H2O AutoML results (historical reference values only).

Area 1 = summer 2018 field (``Summer``); Area 2 = winter 2018 field (``Winter``).
"""
from __future__ import annotations

import dataclasses
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[1] / "data" / "research"
SEASON = {"AREA_1": "Summer", "AREA_2": "Winter"}
REFERENCE_IMAGE = {"Summer": 4, "Winter": 11}          # map reference dates of the reconstruction (manifest.json)
BASE_TEMP_C = 15.0                                     # base temperature of the GDD (article, Eq. 1)
PHASES = [(0, 200, "Initial"), (200, 500, "Growth"), (500, None, "Stabilization")]   # article, empirical
CITATION = ("Tedesco, D., de Oliveira, M.F., dos Santos, A.F., Costa Silva, E.H., de Souza Rolim, G., Pereira da "
            "Silva, R. (2021). Use of remote sensing to characterize the phenological development and to predict "
            "sweet potato yield in two growing seasons. European Journal of Agronomy 129, 126337.")
DOI = "https://doi.org/10.1016/j.eja.2021.126337"

# Facts stated in the article (section 2.1-2.2); areas and point counts are also checked against the data.
FIELD_INFO = {
    "AREA_1": dict(season="Summer", season_word="summer", year=2018, planting="2018-02-02", harvest="2018-05-31",
                   paper_area_ha=16.08, n_points=123, spacing_m=35, paper_yield_mean=22.38, images=14),
    "AREA_2": dict(season="Winter", season_word="winter", year=2018, planting="2018-06-15", harvest="2018-11-02",
                   paper_area_ha=16.23, n_points=100, spacing_m=40, paper_yield_mean=36.35, images=13),
}
# Planting dates as published in the article (Section 2.2.2). Area 2: the article says 15 July 2018, but four
# satellite images (27 Jun - 12 Jul) already carry accumulated GDD, which back-extrapolates to a start in mid-June
# (the same check reproduces the summer date, 2 Feb). The author confirmed 15 June 2018 (month typo in the article).
# Published GDD values are not changed by this correction.
PAPER_PLANTING = {"AREA_1": "2018-02-02", "AREA_2": "2018-07-15"}
PLANTING_SOURCE = {"AREA_1": "article",
                   "AREA_2": "corrected by the author (the article gives 15 July 2018; month typo); consistent with "
                             "the GDD records"}
SITE_DETAILS = dict(climate="Tropical, dry winter (Köppen Aw)",
                    planting_method="By hand, 0.25 m cuttings, 0.30 m apart on beds 1.20 m apart",
                    irrigation="Centre pivot", soil_prep="Ploughed and harrowed with 4.0 t/ha poultry manure; "
                                                         "beds 0.30 m high",
                    fertilization="At planting 40 N, 300 P, 100 K kg/ha; top dressing 100 N and 100 P kg/ha",
                    irrigation_schedule="Twice a week until 20 days after planting, weekly to 40 days, then every "
                                        "other week until harvest",
                    planting_material="Vine cuttings, 0.25 m long, planted by hand",
                    spacing="0.30 m between plants, beds 1.20 m apart")


def gdd_start_estimate(field: str) -> pd.Timestamp:
    """Day on which the published accumulated GDD would reach zero, back-extrapolated from the first image with the
    station's warmth of that day (an evidence check, not used as a date in the app)."""
    w = station_weather(field).iloc[0]
    return (w["date"] - pd.Timedelta(days=float(w["gdd_accum"] / w["gdd_day"]))).normalize()
SITE = dict(place="Herculândia (Tupã region)", state="São Paulo", country="Brazil", cultivar="Canadense",
            irrigation="centre pivot", climate="Aw (Köppen), tropical with a dry winter")
YIELD_SOURCES = {"kriging": "Interpolated from measured samples", "ndvi_rf": "NDVI-based estimate"}


def _csv(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / name)


def season(field: str) -> str:
    return SEASON[field]


def available() -> bool:
    return (DATA / "acquisitions.csv").exists()


# --------------------------------------------------------------------------- acquisitions, GDD and NDVI
@lru_cache(maxsize=None)
def _acq() -> pd.DataFrame:
    d = _csv("acquisitions.csv")
    for c in ("excel_date", "granule_date"):
        d[c] = pd.to_datetime(d[c])
    return d


def acquisitions(field: str) -> pd.DataFrame:
    """The Sentinel-2 acquisitions of a field, in image order, with the published accumulated GDD."""
    return _acq()[_acq()["field"] == field].sort_values("image_number").reset_index(drop=True)


def acquisition(field: str, image: int) -> pd.Series:
    a = acquisitions(field)
    return a[a["image_number"] == int(image)].iloc[0]


@lru_cache(maxsize=None)
def _points() -> pd.DataFrame:
    return _csv("ndvi_points.csv")


def ndvi_points(field: str, image: int) -> pd.DataFrame:
    """NDVI at the sampling points (measured-yield locations) for one acquisition."""
    p = _points()
    return p[(p["field"] == field) & (p["image_number"] == int(image))].reset_index(drop=True)


def sampling_points(field: str) -> pd.DataFrame:
    """The measured-yield sampling points (one row per point)."""
    p = _points()
    p = p[p["field"] == field]
    return p[p["image_number"] == p["image_number"].min()][
        ["sample_id", "x", "y", "lon", "lat", "yield_t_ha"]].reset_index(drop=True)


@lru_cache(maxsize=None)
def _grid() -> pd.DataFrame:
    return _csv("ndvi_grid.csv")


def ndvi_grid(field: str, image: int) -> Optional[pd.DataFrame]:
    """Full-field 10 m NDVI for one acquisition, or None if that grid was not extracted in the reconstruction."""
    g = _grid()
    g = g[(g["field"] == field) & (g["image_number"] == int(image))]
    return g.reset_index(drop=True) if len(g) else None


NDVI_SCALE = (0.10, 0.85)      # fixed: the 2nd-98th percentile of the v0.13.0 values, rounded to 0.05


def ndvi_scale() -> tuple:
    """One NDVI colour domain for every date and both fields. Fixed, so adding maps never repaints the others."""
    return NDVI_SCALE


# --------------------------------------------------------------------------- weather
def station_weather(field: str) -> pd.DataFrame:
    """Station records of the article's workbook (GDD sheet) on the satellite-image days only.

    t_mean_c is the day's mean air temperature (mean of the hourly maxima and minima); hourly_max_mean_c and
    hourly_min_mean_c are means of hourly values, NOT the day's highest and lowest temperature. No daily series
    between these days was supplied."""
    w = _csv("weather_station_days.csv")
    w = w[w["field"] == field].copy()
    w["date"] = pd.to_datetime(w["date"])
    return w.sort_values("date").reset_index(drop=True)


NASA_POWER_FILE = DATA / "weather_nasa_power_daily.csv"


def external_daily_weather(field: str) -> Optional[pd.DataFrame]:
    """Daily weather from NASA POWER (reconstruction notebook v4, section C8): a gridded estimate at the field centre,
    NOT the article's weather station. Planting to harvest only. None until the file is bundled."""
    if not NASA_POWER_FILE.exists():
        return None
    d = pd.read_csv(NASA_POWER_FILE, parse_dates=["date"])
    if "field_id" in d:
        d = d[d["field_id"] == field]
    i = FIELD_INFO[field]
    d = d[(d["date"] >= pd.Timestamp(i["planting"])) & (d["date"] <= pd.Timestamp(i["harvest"]))]
    d = d.dropna(subset=["tmax_c", "tmin_c", "tmean_c"])
    return d.reset_index(drop=True) if len(d) else None


def nasa_vs_station(field: str) -> Optional[dict]:
    """NASA POWER daily mean vs the station's daily mean on the recorded days, and NASA GDD vs published GDD."""
    if not NASA_POWER_FILE.exists():
        return None
    n = pd.read_csv(NASA_POWER_FILE, parse_dates=["date"])
    n = n[n["field_id"] == field] if "field_id" in n else n
    w = station_weather(field).merge(n, on="date")
    if w.empty:
        return None
    out = dict(n_days=len(w), mean_diff=float((w["tmean_c"] - w["t_mean_c"]).mean()),
               r=float(np.corrcoef(w["tmean_c"], w["t_mean_c"])[0, 1]))
    g = DATA / "gdd_nasa_vs_published.csv"
    if g.exists():
        g = pd.read_csv(g)
        g = g[g["season"] == SEASON[field]].sort_values("image_number")
        out.update(first_date=str(g["excel_date"].iloc[0]), first_published=float(g["gdd_published"].iloc[0]),
                   first_nasa=float(g["gdd_nasa_accum"].iloc[0]), last_published=float(g["gdd_published"].iloc[-1]),
                   last_nasa=float(g["gdd_nasa_accum"].iloc[-1]))
    return out


# --------------------------------------------------------------------------- growth (Gompertz)
def gompertz(g, W0: float, Wf: float, k: float, M: float):
    """W(g) = W0 + Wf * exp(-exp(-k (g - M)))  (article, Eq. 2)."""
    return W0 + Wf * np.exp(-np.exp(-k * (np.asarray(g, float) - M)))


@lru_cache(maxsize=None)
def _curves() -> pd.DataFrame:
    return _csv("gompertz_curves.csv")


def growth_curve(field: str, fit: str = "main", source: str = "reconstructed") -> pd.DataFrame:
    c = _curves()
    return c[(c["season"] == SEASON[field]) & (c["fit"] == fit) & (c["source"] == source)].reset_index(drop=True)


def gompertz_params(field: str, fit: str = "main") -> Dict[str, dict]:
    """{parameter: {reconstructed, reconstructed_se, paper, paper_se}} for W0, Wf, k, M, R2, RMSE ..."""
    p = _csv("gompertz_params.csv")
    p = p[(p["season"] == SEASON[field]) & (p["fit"] == fit)]
    return {r["parameter"]: r.drop(["season", "fit", "parameter"]).to_dict() for _, r in p.iterrows()}


def critical_points(field: str, fit: str = "main") -> pd.DataFrame:
    c = _csv("critical_points.csv")
    return c[(c["season"] == SEASON[field]) & (c["fit"] == fit)].reset_index(drop=True)


MAX_BRACKET_DAYS = 20          # longest gap between two images that is used to estimate a date


def critical_dates(field: str, fit: str = "main") -> pd.DataFrame:
    """Calendar dates of Dx, M and Dy, ESTIMATED by linear interpolation of the published (date, accumulated GDD)
    pairs of the two images either side of the critical GDD value.

    A date is reported as not reliably determined (``date`` = NaT, ``reason`` set) when the bracketing images are
    more than ``MAX_BRACKET_DAYS`` apart, when a bracketing image has a date conflict (winter image 12), or when the
    estimated date falls before the planting date (``FIELD_INFO``; Area 2 corrected to 15 June 2018). Days after
    planting are counted from that planting date to the estimated date."""
    a = acquisitions(field)[["image_number", "excel_date", "gdd", "date_conflict"]].sort_values("gdd")
    plant = pd.Timestamp(FIELD_INFO[field]["planting"])
    rows = []
    for r in critical_points(field, fit).itertuples():
        g = float(r.gdd_reconstructed)
        lo, hi = a[a["gdd"] <= g].tail(1), a[a["gdd"] >= g].head(1)
        rec = dict(critical_point=r.critical_point, gdd=g, gdd_se=float(r.gdd_se_delta_method),
                   ndvi=float(r.ndvi_reconstructed), date=pd.NaT, image_before=None, image_after=None,
                   date_before=pd.NaT, date_after=pd.NaT, gap_days=np.nan, reason="", days_after_planting=np.nan)
        if lo.empty or hi.empty:
            rec["reason"] = "outside the observed GDD range"
        else:
            lo, hi = lo.iloc[0], hi.iloc[0]
            gap = (hi["excel_date"] - lo["excel_date"]).days
            rec.update(image_before=int(lo["image_number"]), image_after=int(hi["image_number"]),
                       date_before=lo["excel_date"], date_after=hi["excel_date"], gap_days=gap)
            w = 0.0 if hi["gdd"] == lo["gdd"] else (g - lo["gdd"]) / (hi["gdd"] - lo["gdd"])
            est = (lo["excel_date"] + pd.Timedelta(days=w * gap)).round("D")
            if bool(lo["date_conflict"]) or bool(hi["date_conflict"]):
                rec["reason"] = "a neighbouring image has a date conflict"
            elif gap > MAX_BRACKET_DAYS:
                rec["reason"] = f"neighbouring images are {gap} days apart"
            elif est < plant:
                rec["reason"] = f"estimate ({est:%b %d}) is before the reported planting ({plant:%b %d})"
            else:
                rec["date"] = est
                rec["days_after_planting"] = int((est - plant).days)
        rows.append(rec)
    return pd.DataFrame(rows)


def quality_flag(field: str, image: int) -> Optional[dict]:
    """Cloud evidence for one image, or None when nothing is flagged. Nothing is removed: the article used the scenes."""
    r = acquisition(field, image)
    qa_field = r.get("field_qa60_cells")
    n_field = r.get("field_n_cells")
    if not (int(r["points_qa60"]) > 0 or (pd.notna(qa_field) and qa_field > 0)):
        return None
    return dict(points_qa60=int(r["points_qa60"]), points_total=int(r["n_valid"]),
                field_qa60=None if pd.isna(qa_field) else int(qa_field),
                field_total=None if pd.isna(n_field) else int(n_field),
                points_cloudprob=int(r["points_cloudprob"]), median_cloud_prob=float(r["points_median_cloud_prob"]),
                scene_cloud_pct=float(r["ee_cloudy_pixel_pct"]))


def cloud_sensitivity(field: str) -> Dict[str, float]:
    c = _csv("cloud_sensitivity.csv")
    c = c[c["season"] == SEASON[field]].set_index("parameter")
    return {k: float(c.loc[k, "change"]) for k in ("M", "W0", "Wf", "k", "R2") if k in c.index}


def value_diagnostic() -> pd.DataFrame:
    return _csv("value_diagnostic.csv")


def phase_of(gdd: float) -> str:
    for lo, hi, name in PHASES:
        if gdd >= lo and (hi is None or gdd < hi):
            return name
    return PHASES[-1][2]


# --------------------------------------------------------------------------- yield maps and models
@lru_cache(maxsize=None)
def _maps() -> pd.DataFrame:
    return _csv("yield_maps.csv")


def yield_map(field: str) -> pd.DataFrame:
    """Per 10 m cell: kriging_t_ha (interpolated from measured samples), rf_t_ha (NDVI Random Forest estimate at the
    reference date, selected model), rf_ensemble_mean/sd_t_ha (spread of the 20 RF models), ndvi of that date."""
    m = _maps()
    return m[m["field"] == field].reset_index(drop=True)


def reference_image(field: str) -> int:
    return REFERENCE_IMAGE[SEASON[field]]


def model_summary(field: str) -> dict:
    """Saved accuracy of the NDVI Random Forest at the reference date, next to the published AutoML values.

    * selected: the repeat chosen by the article's rule (lowest training CV MAE) -> the map model;
    * median / q25 / q75: test MAE over all random train/test splits (how good the method typically is);
    * null: test MAE when every held-out point is given the training mean (no NDVI);
    * automl: published H2O AutoML values for the same date (historical reference, not this model)."""
    s, n = SEASON[field], reference_image(field)
    sel = _csv("rf_selected.csv")
    sel = sel[(sel["season"] == s) & (sel["image_number"] == n)].iloc[0]
    err = _csv("rf_errors.csv")
    err = err[(err["season"] == s) & (err["image_number"] == n)].iloc[0]
    aml = _csv("automl_original.csv")
    aml = aml[(aml["season"] == s) & (aml["image_number"] == n)].iloc[0]
    unc = _csv("map_uncertainty.csv")
    unc = unc[(unc["season"] == s) & (unc["image_number"] == n)].iloc[0]
    rep = _csv("rf_all_repeats.csv")
    rep = rep[(rep["season"] == s) & (rep["image_number"] == n) & (rep["repeat"] == int(sel["selected_repeat"]))].iloc[0]
    return dict(image=n, gdd=float(sel["gdd"]), n_train=int(sel["n_train"]), n_test=int(sel["n_test"]),
                selected_repeat=int(sel["selected_repeat"]), selected_null_test_mae=float(rep["null_test_mae"]),
                selected_test_rmse=float(sel["rf_test_rmse"]), selected_test_bias=float(sel["rf_test_bias"]),
                selected_train_cv_mae=float(sel["rf_train_cv_mae"]), selected_test_mae=float(sel["rf_test_mae"]),
                selected_test_r2=float(sel["rf_test_r2"]), n_repeats=int(unc["n_models"]),
                median_test_mae=float(err["rf_test_mae_median"]), q25_test_mae=float(err["rf_test_mae_q25"]),
                q75_test_mae=float(err["rf_test_mae_q75"]), null_test_mae=float(err["null_test_mae_median"]),
                median_test_r2=float(err["rf_test_r2_median"]), skill_vs_null=float(err["rf_skill_vs_null"]),
                automl_algorithm=str(aml["automl_algorithm"]), automl_train_mae=float(aml["automl_train_mae"]),
                automl_test_mae=float(aml["automl_test_mae"]), map_cell_sd_median=float(unc["median_cell_sd"]),
                map_cell_sd_p90=float(unc["p90_cell_sd"]))


def map_model_beats_baseline(field: str) -> bool:
    """True when the map model's held-out error is lower than the field-average baseline on the same test split."""
    ms = model_summary(field)
    return ms["selected_test_mae"] < ms["selected_null_test_mae"]


def errors_by_date(field: str) -> pd.DataFrame:
    e = _csv("rf_errors.csv")
    return e[e["season"] == SEASON[field]].reset_index(drop=True)


def issue_log() -> pd.DataFrame:
    return _csv("issue_log.csv")


def field_qc(field: str) -> pd.Series:
    q = _csv("field_qc.csv")
    return q[q["field_id"] == field].iloc[0]


# --------------------------------------------------------------------------- connection to harvest planning
def _cell_key(x, y):
    return list(zip(np.round(np.asarray(x, float), 1), np.round(np.asarray(y, float), 1)))


def rf_yield_kg_ha(field: str, cells: pd.DataFrame) -> np.ndarray:
    """The NDVI-estimated yield (kg/ha) for the planner's cells, matched by 10 m cell centre.

    Raises if any planner cell has no estimate: the two sources are never mixed."""
    m = yield_map(field)
    look = dict(zip(_cell_key(m["cx"], m["cy"]), m["rf_t_ha"] * 1000.0))
    vals = np.array([look.get(k, np.nan) for k in _cell_key(cells["cx"], cells["cy"])], float)
    if np.isnan(vals).any():
        raise ValueError(f"{field}: {int(np.isnan(vals).sum())} planner cells have no NDVI-based estimate")
    return vals


def with_yield_source(fields: dict, source: str) -> dict:
    """Planner fields using the chosen yield surface. 'kriging' returns the fields unchanged (v0.12.0 behaviour);
    'ndvi_rf' returns copies whose cell yield and production come from the NDVI Random Forest map. The measured
    sample points are kept as they are (they are measurements, not a surface)."""
    if source == "kriging":
        return fields
    if source != "ndvi_rf":
        raise ValueError(source)
    out = {}
    for name, g in fields.items():
        if name not in SEASON:
            out[name] = g
            continue
        c = g.cells.copy()
        v = rf_yield_kg_ha(name, c)
        raw_per_kg = float(np.nanmedian(c["yield_raw"] / c["yield_kg_ha"]))   # keep the field's raw unit
        c["yield_kg_ha"] = v
        c["yield_raw"] = v * raw_per_kg
        c["production_kg"] = v * c["area_ha"]
        for col in ("krig_var_raw", "krig_se_kg_ha"):           # kriging uncertainty does not apply to this surface
            if col in c:
                c[col] = np.nan
        out[name] = dataclasses.replace(g, cells=c)
    return out
