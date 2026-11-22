"""v0.14.0: the five Growing season pages redesigned (Comments.pdf and the technical review).

* names: section "Growing season"; pages Field, Weather, Vegetation monitoring, Crop growth, Yield maps;
* Field: no country map, no sampling-point toggle; field description and experiment text;
* Weather: station temperatures on the image days only (no fabricated daily series), published accumulated GDD,
  optional external series kept apart and labelled;
* Vegetation monitoring: selector next to the map, whole-field vs sampling-point averages, cloud quality marker;
* Crop growth: Dx / M / Dy table with estimated dates (or "Not reliably determined");
* Yield maps: both maps, the map model's own test error next to the same-split baseline, planning source
  separate from viewing;
* the six harvest-planning pages and their results are unchanged (see test_v0130 / test_v0120 / test_app_smoke).
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from harvestplanner import __version__
from harvestplanner import research as R
from tests.test_app_smoke import ALL, FARMER, RESEARCH, _go, _md, _ok, _plan, app  # noqa: F401  (fixture)

AREAS = ("AREA_1", "AREA_2")


def _specs(at):
    return [e.proto.spec for e in at.get("vega_lite_chart")]


# =========================================================================== names and navigation
def test_version():
    assert __version__ >= "0.14.0"


def test_section_and_page_names():
    import views.nav as nav
    from views.components import FARMER_STEPS
    assert nav.SECTIONS == ("Growing season", "Harvest planning")
    assert [d[2] for d in nav.research_page_defs()] == ["Field", "Weather", "Vegetation", "Crop growth",
                                                        "Yield maps"]
    assert [d[0] for d in nav.farmer_defs()] == list(FARMER)                 # planning pages: same keys, same order
    assert FARMER_STEPS == list(ALL.values())


def test_next_buttons_walk_all_eleven_pages(app):
    at = app.run()
    assert "<div class='hp-title'>Field</div>" in _md(at)
    chain = [("go_location", "Weather", "Next: weather"),
             ("go_weather", "Vegetation", "Next: vegetation"),            # renamed in v0.16.0
             ("go_ndvi", "Crop growth", "Next: crop growth"),
             ("go_growth", "Yield maps", "Next: yield maps"),
             ("go_yield", "Field overview", "Next: continue to harvest planning"),
             ("go_today", "Define harvest zones", None), ("go_zones", "Inspect", None),
             ("go_inspect", "Harvest plan", None), ("go_plan", "Harvest outlook", None),
             ("go_outlook", "Reports", None)]
    for key, nxt, label in chain:
        b = at.button(key=key)
        assert b.proto.type == "primary" and b.proto.icon == ":material/arrow_forward:", key
        if label:
            assert b.label == label
        b.click().run()
        _ok(at)
        assert f"<div class='hp-title'>{nxt}</div>" in _md(at), key
    assert not [b for b in at.button if (b.key or "").startswith("go_")]


@pytest.mark.parametrize("f", AREAS)
def test_every_growing_season_page_for_both_areas(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    for i, (page, title) in enumerate(RESEARCH.items(), start=1):
        _go(at, page).run()
        _ok(at)
        md = _md(at)
        assert f"<div class='hp-title'>{title}</div>" in md and f"Step {i} of 11" in md
        assert "Developed by Tedesco · Research prototype · Not an official UGA product" in md
        for gone in ("googleapis", "API key", "Google", "Upload", "Research and crop monitoring"):
            assert gone not in md, (page, gone)
        for sp in _specs(at):
            assert "googleapis" not in sp and '"url"' not in sp


def test_pages_use_shared_components_and_compute_nothing():
    import inspect
    import views.pages_research as pr
    src = inspect.getsource(pr)
    assert src.count("go(\"Next: ") == 5 and "st.button(" not in src
    for bad in ("st.file_uploader", "import ee", "earthengine", "RandomForestRegressor", "curve_fit", "griddata",
                "requests.", "urlopen"):
        assert bad not in src, bad
    import re
    assert not re.findall(r"#[0-9A-Fa-f]{6}\b", src)                         # colours come from theme tokens


# =========================================================================== 1 · Field
@pytest.mark.parametrize("f", AREAS)
def test_field_page(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "location").run()
    _ok(at)
    md = _md(at)
    i = R.FIELD_INFO[f]
    assert "Location in Brazil" not in md and "Natural Earth" not in md       # country map removed
    assert not list(at.toggle)                                               # sampling-point toggle removed
    assert not (R.DATA / "context" / "brazil_outline.csv").exists()
    for s in ("Herculândia, São Paulo, Brazil", "Canadense", "Centre pivot", f"{pd.Timestamp(i['planting']):%b %d, %Y}",
              f"{pd.Timestamp(i['harvest']):%b %d, %Y}", "were followed in 2018"):   # v0.16.0 wording
        assert s in md, s
    assert len(_specs(at)) == 1 and "Sampling point" not in _specs(at)[0]


# =========================================================================== 2 · Weather
@pytest.mark.parametrize("f,n", [("AREA_1", 14), ("AREA_2", 13)])
def test_station_weather_data(f, n):
    w = R.station_weather(f)
    a = R.acquisitions(f)
    assert len(w) == n and list(w["date"]) == list(a["excel_date"])          # the image days, nothing in between
    assert np.allclose(w["gdd_accum"], a["gdd"])                             # published accumulated GDD
    assert np.allclose(w["t_mean_c"], (w["hourly_max_mean_c"] + w["hourly_min_mean_c"]) / 2)
    assert np.allclose(w["gdd_day"], w["t_mean_c"] - R.BASE_TEMP_C)
    assert w["t_mean_c"].between(10, 35).all()                               # °C, plausible for SP state
    assert R.external_daily_weather(f) is None or R.NASA_POWER_FILE.exists()


@pytest.mark.parametrize("f", AREAS)
def test_weather_page_without_external_data(app, f, monkeypatch):
    monkeypatch.setattr(R, "NASA_POWER_FILE", R.DATA / "does_not_exist.csv")
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "weather").run()
    _ok(at)
    md = _md(at)
    w = R.station_weather(f)
    assert "measure the warmth available for crop development" in md         # v0.16.0 wording
    assert "15 °C" in md and f"Only {len(w)} days are recorded" in md          # limited coverage stated (v0.15.0)
    assert f"{w['t_mean_c'].mean():.1f} °C" in md and f"{w['gdd_accum'].iloc[-1]:,.0f} GDD" in md
    for gone in ("Crop stage", "Satellite image", "NASA POWER estimate"):        # phase names now colour the GDD columns
        assert gone not in md, gone                                          # no satellite table, no crop stages
    temp, gdd = _specs(at)
    assert temp.count("Weather station used in the article") in (len(w), 2 * len(w))   # station days only (dots + link)
    assert "tmax_c" not in temp and "tmin_c" not in temp                     # no min-max band without real data
    assert gdd.count('"gdd_accum"') >= 1                                     # v0.15.0: line + light area


def test_weather_page_labels_an_external_series_separately(app, tmp_path, monkeypatch):
    """Test fixture only (never shown in the app): a short file in the external-series format."""
    d = pd.DataFrame({"date": pd.date_range("2018-02-01", "2018-05-31", freq="D")})
    d["season"], d["field_id"] = "Summer", "AREA_1"
    d["tmin_c"], d["tmax_c"] = 18.0, 30.0
    d["tmean_c"], d["rain_mm"] = 24.0, 2.0
    p = tmp_path / "ext.csv"
    d.to_csv(p, index=False)
    monkeypatch.setattr(R, "NASA_POWER_FILE", p)
    at = app.run()
    _go(at, "weather").run()
    _ok(at)
    md = _md(at)
    assert "NASA POWER" in md and "not the study's weather station" in md
    temp = _specs(at)[0]
    assert "NASA POWER (external estimate)" in temp and "Weather station used in the article" not in temp
    assert "GDD: published values from the study's weather station" in md   # v0.16.0: station = published GDD
    assert R.station_weather("AREA_1")["gdd_accum"].iloc[-1] == pytest.approx(R.acquisitions("AREA_1")["gdd"].iloc[-1])


# =========================================================================== 3 · Vegetation monitoring
def test_vegetation_page_selector_maps_and_averages(app):
    at = app.run()
    _go(at, "ndvi").run()
    _ok(at)
    assert at.select_slider(key="ndvi_img_AREA_1").value == 4
    md = _md(at)
    r = R.acquisition("AREA_1", 4)
    assert "Whole-field average" in md and "Sampling-point average" in md
    assert f"{r['field_ndvi_mean']:.2f}" in md and f"{r['ndvi_mean']:.2f}" in md
    a = R.acquisitions("AREA_1")
    missing = a[~a["has_ndvi_grid"]]
    if len(missing):                                                        # until every summer map is bundled
        n = int(missing["image_number"].iloc[0])
        at.select_slider(key="ndvi_img_AREA_1").set_value(n).run()
        _ok(at)
        md = _md(at)
        assert "No full-field map for this date" in md and "nothing is filled in between them" in md
        assert _specs(at)[0].count("Sampling point ") == 123


@pytest.mark.parametrize("n,flag", [(3, True), (4, True), (5, False), (6, True), (11, False)])
def test_cloud_quality_marker(app, n, flag):
    at = app.run()
    at.segmented_control(key="s_area").set_value("AREA_2").run()
    _go(at, "ndvi").run()
    at.select_slider(key="ndvi_img_AREA_2").set_value(n).run()
    _ok(at)
    md = _md(at)
    assert ("Possible thin cloud" in md) == flag
    q = R.quality_flag("AREA_2", n)
    assert (q is not None) == flag
    if flag:
        assert q["points_cloudprob"] == 0 and q["median_cloud_prob"] <= 5      # independent check finds little cloud


# =========================================================================== 4 · Crop growth
def test_critical_dates():
    s = R.critical_dates("AREA_1").set_index("critical_point")
    assert [f"{d:%Y-%m-%d}" for d in s["date"]] == ["2018-02-22", "2018-03-06", "2018-03-17"]
    assert list(s["image_before"]) == [1, 3, 4] and list(s["image_after"]) == [2, 4, 5]
    w = R.critical_dates("AREA_2").set_index("critical_point")
    assert f"{w.loc['Dx', 'date']:%Y-%m-%d}" == "2018-07-13"                 # v0.15.0: planting corrected to Jun 15
    assert f"{w.loc['M', 'date']:%Y-%m-%d}" == "2018-07-29" and f"{w.loc['Dy', 'date']:%Y-%m-%d}" == "2018-08-20"
    for f in AREAS:                                                         # dates lie between their two images
        d = R.critical_dates(f).dropna(subset=["date"])
        assert ((d["date"] >= d["date_before"]) & (d["date"] <= d["date_after"])).all()
        assert (d["gap_days"] <= R.MAX_BRACKET_DAYS).all()
        cp = R.critical_points(f).set_index("critical_point")["gdd_reconstructed"]
        assert np.allclose(R.critical_dates(f)["gdd"], cp.loc[["Dx", "M", "Dy"]])


@pytest.mark.parametrize("f", AREAS)
def test_crop_growth_page(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "growth").run()
    _ok(at)
    md = _md(at)
    assert "not the roots" in md and "not the yield model" in md
    cd = R.critical_dates(f)                                    # v0.17.0: Dx / M / Dy cards beside the chart
    for d in cd["date"]:
        assert f"≈ {pd.Timestamp(d):%b %d, %Y}" in md
    assert "Date not reliably determined" not in md                        # every date determined (v0.15.0)
    spec = _specs(at)[0]
    from views import theme as T
    for strip, tint in T.PHASE_COLORS.values():                             # article's phase colours, muted
        assert strip in spec and tint in spec


# =========================================================================== 5 · Yield maps
@pytest.mark.parametrize("f,sel,null,better", [("AREA_1", 7.51, 9.57, True), ("AREA_2", 8.04, 7.41, False)])
def test_selected_map_model_accuracy_recomputed(f, sel, null, better):
    r = pd.read_csv(R.DATA / "rf_all_repeats.csv")
    s, n = R.season(f), R.reference_image(f)
    r = r[(r["season"] == s) & (r["image_number"] == n)]
    pick = r.loc[r["rf_train_cv_mae"].idxmin()]                              # the article's selection rule
    ms = R.model_summary(f)
    assert int(pick["repeat"]) == ms["selected_repeat"]
    assert ms["selected_test_mae"] == pytest.approx(pick["rf_test_mae"]) and round(ms["selected_test_mae"], 2) == sel
    assert ms["selected_null_test_mae"] == pytest.approx(pick["null_test_mae"])
    assert round(ms["selected_null_test_mae"], 2) == null
    assert R.map_model_beats_baseline(f) is better


@pytest.mark.parametrize("f", AREAS)
def test_yield_maps_page(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "yield").run()
    _ok(at)
    md = _md(at)
    ms = R.model_summary(f)
    m = R.yield_map(f)
    assert "A · From field samples" in md and "B · From satellite NDVI" in md
    assert f"{m['kriging_t_ha'].mean():,.1f} t/ha" in md and f"{m['rf_t_ha'].mean():,.1f} t/ha" in md
    assert f"{ms['selected_test_mae']:,.1f} t/ha" in md and f"{ms['selected_null_test_mae']:,.1f}" in md
    assert "MAE (mean absolute error)" in md
    assert ("less accurate than simply using the field average" in md) == (f == "AREA_2")
    assert ("did better than the field average" in md) == (f == "AREA_1")
    assert "classes of the article" not in md and "six yield classes" in md   # classification described accurately
    assert "root samples dug at harvest" in md and "hypothetical harvest plan" in md        # v0.17.0 wording
    specs = _specs(at)
    assert len(specs) == 2                                                  # map A and map B side by side
    from views import theme as T
    for sp in specs:                                                        # one class scale on both maps
        assert set(c for c in T.YIELD_RAMP if c in sp) <= set(T.YIELD_RAMP)
    from views.interactive import plain
    acc = at.session_state["_tables"][f"yield_acc_{f}"]
    assert plain(acc["rows"][0][1]) == f"{ms['selected_test_mae']:.2f}"
    assert plain(acc["rows"][0][2]) == f"{ms['selected_null_test_mae']:.2f}"
    assert plain(acc["rows"][1][1]) == f"{ms['median_test_mae']:.2f}"


def test_viewing_never_changes_the_planning_source(app):
    import views.nav as nav
    at = app.run()
    _go(at, "yield").run()
    assert at.segmented_control(key="s_ysrc").value == "kriging"
    _go(at, "ndvi").run()                                                   # viewing controls elsewhere
    at.segmented_control(key="ndvi_view").set_value("Classes").run()
    _go(at, "yield").run()
    _ok(at)
    assert at.session_state["s_ysrc"] == "kriging" and "Active: <b>From field samples</b>" in _md(at)
    assert nav.ctx().fields["AREA_1"].production_kg / 1000 == pytest.approx((R.yield_map("AREA_1")["kriging_t_ha"] * 0.01).sum(), rel=2e-3)
    at.segmented_control(key="s_ysrc").set_value("ndvi_rf").run()           # the planning control
    _ok(at)
    assert "Active: <b>From satellite NDVI</b>" in _md(at)
    _go(at, "today").run()
    assert "Yield map: NDVI-based estimate" in _md(at)
    assert nav.ctx().fields["AREA_1"].production_kg / 1000 == pytest.approx((R.yield_map("AREA_1")["rf_t_ha"] * 0.01).sum(), rel=2e-3)


def test_methodology_keeps_published_automl_apart(app):
    at = app.run()
    at.segmented_control(key="s_area").set_value("AREA_2").run()
    _go(at, "yield").run()
    md = _md(at)
    ms = R.model_summary("AREA_2")
    assert "H2O AutoML" in md and f"{ms['automl_test_mae']:,.2f}" in md and "not the model behind Map B" in md
    assert "GNDVI" in md


# =========================================================================== all 27 full-field maps (notebook v3, C7)
def test_every_date_has_a_full_field_map_checked_against_the_points():
    q = pd.read_csv(R.DATA / "ndvi_grid_qc.csv")
    assert len(q) == 27 and (q["n_valid"] == q["n_cells"]).all()
    assert set(q.loc[q["season"] == "Summer", "n_cells"]) == {1603} and set(q.loc[q["season"] == "Winter", "n_cells"]) == {1614}
    assert (q["r_point_vs_cell"] > 0.999).all()                              # point NDVI = NDVI of its grid cell
    assert int(q.loc[q["season"] == "Summer", "n_qa60_cloud_or_cirrus"].sum()) == 0
    for f in AREAS:
        a = R.acquisitions(f)
        assert a["has_ndvi_grid"].all()
        for r in a.itertuples():
            g = R.ndvi_grid(f, r.image_number)
            row = q[(q["season"] == R.season(f)) & (q["image_number"] == r.image_number)].iloc[0]
            assert g["ndvi"].mean() == pytest.approx(row["field_ndvi_mean"], abs=1e-9)
            assert r.field_ndvi_mean == pytest.approx(row["field_ndvi_mean"], abs=1e-9)
            assert g["ndvi"].between(*R.ndvi_scale()).mean() > 0.95            # fixed scale still fits the data


def test_area1_first_image_now_shows_a_map(app):
    at = app.run()
    _go(at, "ndvi").run()
    at.select_slider(key="ndvi_img_AREA_1").set_value(1).run()
    _ok(at)
    md = _md(at)
    r = R.acquisition("AREA_1", 1)
    assert "No full-field map for this date" not in md and f"{r['field_ndvi_mean']:.2f}" in md
    assert "Whole-field average" in md
    spec = _specs(at)[0]
    assert spec.count("NDVI 0.") >= 1600 and "Sampling point " not in spec
