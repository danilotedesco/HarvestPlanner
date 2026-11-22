"""v0.13.0: research data and yield-source switch (Tedesco et al., 2021). Page-level checks moved to test_v0140.py
when the five pages were redesigned (v0.14.0); the data, accuracy and planning checks below still apply.

* bundled research data: both areas, dates and GDD aligned, the right NDVI acquisition behind each map;
* accuracy values shown in the app recomputed from the saved per-split results (rf_all_repeats.csv);
* guided "Next:" chain through all eleven pages;
* yield-source switch: kriging stays the default (v0.12.0 results unchanged); the NDVI-based estimate, when chosen,
  reaches zones, production, boxes, crew time, schedule, outlook and the PDF report, for both areas.
"""
from __future__ import annotations

import io
from datetime import date

import numpy as np
import pandas as pd
import pytest

from harvestplanner import __version__
from harvestplanner import research as R
from tests.test_app_smoke import ALL, FARMER, RESEARCH, _go, _md, _ok, _plan, app  # noqa: F401  (fixture)

AREAS = ("AREA_1", "AREA_2")


# =========================================================================== bundled data
@pytest.mark.parametrize("f,n_img,n_pts,season", [("AREA_1", 14, 123, "Summer"), ("AREA_2", 13, 100, "Winter")])
def test_research_data_loads_for_both_areas(f, n_img, n_pts, season):
    assert R.available() and R.season(f) == season
    a = R.acquisitions(f)
    assert len(a) == n_img == R.FIELD_INFO[f]["images"] and list(a["image_number"]) == list(range(1, n_img + 1))
    assert a["excel_date"].is_monotonic_increasing and a["gdd"].is_monotonic_increasing
    p = R.sampling_points(f)
    assert len(p) == n_pts == R.FIELD_INFO[f]["n_points"] and p["sample_id"].is_unique
    for n in a["image_number"]:                                          # point NDVI exists for every acquisition
        assert len(R.ndvi_points(f, n)) == n_pts


def test_full_field_ndvi_maps_only_where_saved_and_never_filled():
    """Maps exist exactly where a grid was saved (summer image 4 at least, every winter image); never filled."""
    summer = R.acquisitions("AREA_1")
    winter = R.acquisitions("AREA_2")
    assert 4 in set(summer.loc[summer["has_ndvi_grid"], "image_number"])
    assert winter["has_ndvi_grid"].all()
    for f, a in (("AREA_1", summer), ("AREA_2", winter)):
        for r in a.itertuples():
            g = R.ndvi_grid(f, r.image_number)
            assert (g is not None) == bool(r.has_ndvi_grid)
            if g is not None:
                assert len(g) == len(R.yield_map(f)) and g["ndvi"].notna().all() and g["pixel_valid"].all()
    assert R.ndvi_scale() == (0.1, 0.85)                                  # one scale for every date and both fields


@pytest.mark.parametrize("f", AREAS)
def test_dates_and_gdd_are_aligned_across_files(f):
    a = R.acquisitions(f).set_index("image_number")
    pts = R._points()
    pts = pts[pts["field"] == f]
    gp = pts.groupby("image_number")["gdd"].agg(["min", "max"])
    assert np.allclose(gp["min"], gp["max"]) and np.allclose(gp["min"], a.loc[gp.index, "gdd"])
    m = R.yield_map(f)
    n = R.reference_image(f)
    assert (m["image_number"] == n).all() and np.allclose(m["gdd"], a.loc[n, "gdd"])
    # mean NDVI of the points (Table 4) matches the saved point values
    mean = pts.groupby("image_number")["ndvi"].mean()
    assert np.allclose(mean, a.loc[mean.index, "ndvi_mean"], atol=1e-6)


@pytest.mark.parametrize("f", AREAS)
def test_yield_map_uses_the_ndvi_of_its_own_acquisition(f):
    """The NDVI stored with the RF map is the full-field NDVI of the reference image (no other date)."""
    m = R.yield_map(f).set_index("cell_id")
    g = R.ndvi_grid(f, R.reference_image(f)).set_index("cell_id")
    assert set(m.index) == set(g.index)
    assert np.allclose(m["ndvi"], g.loc[m.index, "ndvi"], atol=1e-9)


def test_reference_dates_and_gdd():
    r1, r2 = R.acquisition("AREA_1", 4), R.acquisition("AREA_2", 11)
    assert f"{r1['excel_date']:%Y-%m-%d}" == "2018-03-09" and r1["gdd"] == pytest.approx(355.76, abs=0.01)
    assert f"{r2['excel_date']:%Y-%m-%d}" == "2018-09-05" and r2["gdd"] == pytest.approx(544.49, abs=0.01)


def test_documented_winter_date_issues_are_flagged_not_changed():
    w = R.acquisitions("AREA_2").set_index("image_number")
    assert list(w.index[w["date_conflict"]]) == [12]
    assert f"{w.loc[12, 'excel_date']:%Y-%m-%d}" == "2018-10-09" and f"{w.loc[12, 'granule_date']:%Y-%m-%d}" == "2018-09-10"
    assert w.loc[12, "gdd"] == pytest.approx(870, abs=1)                  # kept as published
    assert int(w["before_paper_planting"].sum()) == 4


@pytest.mark.parametrize("f", AREAS)
def test_coordinates_and_field_grid(f):
    p = R.sampling_points(f)
    assert p["lon"].between(-50.47, -50.40).all() and p["lat"].between(-22.05, -22.00).all()     # Herculândia, SP
    m = R.yield_map(f)
    assert p["x"].between(m["cx"].min() - 10, m["cx"].max() + 10).all()
    assert p["y"].between(m["cy"].min() - 10, m["cy"].max() + 10).all()
    a1, a2 = R.yield_map("AREA_1"), R.yield_map("AREA_2")
    assert not set(zip(a1["cx"], a1["cy"])) & set(zip(a2["cx"], a2["cy"]))   # two separate fields


# =========================================================================== accuracy values (verified)
def _recompute(season: str, image: int) -> dict:
    r = pd.read_csv(R.DATA / "rf_all_repeats.csv")
    r = r[(r["season"] == season) & (r["image_number"] == image)]
    sel = r.loc[r["rf_train_cv_mae"].idxmin()]                            # article's rule: lowest training CV MAE
    return dict(n=len(r), median=r["rf_test_mae"].median(), q25=r["rf_test_mae"].quantile(.25),
                q75=r["rf_test_mae"].quantile(.75), null=r["null_test_mae"].median(), r2=r["rf_test_r2"].median(),
                sel_train=sel["rf_train_cv_mae"], sel_test=sel["rf_test_mae"], sel_r2=sel["rf_test_r2"])


@pytest.mark.parametrize("f,expect", [
    ("AREA_1", dict(median=5.85, q25=5.61, q75=6.12, null=8.81, r2=0.43, sel_train=4.87, sel_test=7.51)),
    ("AREA_2", dict(median=5.94, q25=5.31, q75=6.88, null=6.40, r2=-0.10, sel_train=5.43, sel_test=8.04))])
def test_displayed_accuracy_matches_the_saved_splits(f, expect):
    ms = R.model_summary(f)
    rc = _recompute(R.season(f), R.reference_image(f))
    assert ms["n_repeats"] == rc["n"] == 20
    pairs = {"median": ("median_test_mae", "median"), "q25": ("q25_test_mae", "q25"), "q75": ("q75_test_mae", "q75"),
             "null": ("null_test_mae", "null"), "r2": ("median_test_r2", "r2"),
             "sel_train": ("selected_train_cv_mae", "sel_train"), "sel_test": ("selected_test_mae", "sel_test")}
    for k, (app_key, rc_key) in pairs.items():
        assert ms[app_key] == pytest.approx(rc[rc_key], abs=1e-6), k   # app value = recomputed from every split
        assert round(ms[app_key], 2) == pytest.approx(expect[k], abs=0.005), k


def test_published_automl_reference_values():
    s, w = R.model_summary("AREA_1"), R.model_summary("AREA_2")
    assert (s["automl_algorithm"], s["automl_train_mae"], s["automl_test_mae"]) == ("XRT", pytest.approx(2.63, abs=.005),
                                                                                    pytest.approx(5.61, abs=.005))
    assert (w["automl_algorithm"], w["automl_train_mae"], w["automl_test_mae"]) == ("XGBoost", pytest.approx(4.61, abs=.005),
                                                                                    pytest.approx(5.83, abs=.005))


@pytest.mark.parametrize("f,rf,kr,tot", [("AREA_1", 22.06, 22.21, 353.6), ("AREA_2", 36.98, 36.28, 596.9)])
def test_yield_map_values(f, rf, kr, tot):
    m = R.yield_map(f)
    assert m["rf_t_ha"].mean() == pytest.approx(rf, abs=0.01) and m["kriging_t_ha"].mean() == pytest.approx(kr, abs=0.01)
    assert (m["rf_t_ha"] * 0.01).sum() == pytest.approx(tot, abs=0.05)
    assert m["rf_t_ha"].notna().all() and m["kriging_t_ha"].notna().all()


def test_gompertz_reconstruction_and_critical_points():
    for f, M, Dx, Dy in (("AREA_1", 322.7, 191.5, 453.9), ("AREA_2", 308.6, 186.8, 430.4)):
        p = R.gompertz_params(f)
        cp = R.critical_points(f).set_index("critical_point")["gdd_reconstructed"]
        assert p["M"]["reconstructed"] == pytest.approx(M, abs=0.1) and cp["M"] == pytest.approx(M, abs=0.1)
        assert cp["Dx"] == pytest.approx(Dx, abs=0.1) and cp["Dy"] == pytest.approx(Dy, abs=0.1)
        k = p["k"]["reconstructed"]
        assert cp["Dx"] == pytest.approx(M - np.log((3 + 5 ** .5) / 2) / k, abs=0.2)
        c = R.growth_curve(f)
        W = R.gompertz(c["gdd"], p["W0"]["reconstructed"], p["Wf"]["reconstructed"], k, p["M"]["reconstructed"])
        assert np.allclose(W, c["ndvi"], atol=1e-6)
    assert [R.phase_of(g) for g in (0, 199.9, 200, 499.9, 500, 1200)] == [
        "Initial", "Initial", "Growth", "Growth", "Stabilization", "Stabilization"]


# =========================================================================== pages and navigation
@pytest.mark.parametrize("f", AREAS)
def test_every_research_page_renders_for_both_areas(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    for i, (page, title) in enumerate(RESEARCH.items(), start=1):
        _go(at, page).run()
        _ok(at)
        md = _md(at)
        assert f"<div class='hp-title'>{title}</div>" in md and f"Step {i} of 11" in md
        assert "Developed by Tedesco · Research prototype · Not an official UGA product" in md
        for gone in ("googleapis", "API key", "Google", "Earth Engine processing", "Upload"):
            assert gone not in md, (page, gone)
        for sp in [e.proto.spec for e in at.get("vega_lite_chart")]:
            assert "googleapis" not in sp and '"url"' not in sp                 # offline, data inlined


# =========================================================================== yield source for planning
def _plan_for(at, f, src, n=3):
    at.session_state["s_ysrc"] = src
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "zones").run()
    at.segmented_control(key="s_nblocks").set_value(n).run()
    _go(at, "plan").run()
    at.date_input(key="s_asof").set_value(date(2026, 11, 23)).run()
    _ok(at)
    return at


def test_kriging_default_gives_the_v0120_results(app):
    """Default (kriging) plan for Area 1, 3 zones: 14,239 boxes, as in v0.11.0 and v0.12.0."""
    import views.nav as nav
    at = _plan_for(app.run(), "AREA_1", "kriging")
    assert round(_plan(at)["totals"]["boxes"]) == 14239
    m = R.yield_map("AREA_1")
    c = nav.ctx().fields["AREA_1"].cells
    assert np.allclose(np.sort(c["yield_kg_ha"].to_numpy()) / 1000, np.sort(m["kriging_t_ha"].to_numpy()), atol=1e-6)
    assert "Yield map: NDVI-based estimate" not in _md(at)


@pytest.mark.parametrize("f", AREAS)
def test_ndvi_source_reaches_every_planning_step_and_the_pdf(app, f):
    import views.nav as nav
    from pypdf import PdfReader
    from views.interactive import plain
    at = _plan_for(app.run(), f, "ndvi_rf")
    c = nav.ctx()
    g = c.fields[f]
    rf_kg = R.rf_yield_kg_ha(f, g.cells)
    assert np.allclose(g.cells["yield_kg_ha"], rf_kg)                     # the planner's cells carry the RF map
    assert g.production_kg == pytest.approx(float((rf_kg * g.cells["area_ha"]).sum()), rel=1e-9)
    assert g.production_kg / 1000 == pytest.approx((R.yield_map(f)["rf_t_ha"] * 0.01).sum(), rel=2e-3)
    # zones: production of the zones adds up to the RF total
    zb = c.cells_blocks[f]
    assert zb["production_kg"].sum() == pytest.approx(g.production_kg)
    # plan: boxes = RF production / 25 kg
    tot = _plan(at)["totals"]
    assert tot["boxes"] == pytest.approx(g.production_kg / 25, rel=1e-6)
    assert tot["working_days"] == pytest.approx(tot["boxes"] / 120 / 12, rel=1e-3)
    assert "Yield map: NDVI-based estimate" in _md(at)
    # field overview, outlook
    _go(at, "today").run()
    _ok(at)
    md = _md(at)
    assert "NDVI-based estimate (research)" in md and f"{g.production_kg / 1000:,.1f} t" in md
    cols, rows, foot = (lambda t: ([plain(x) for x in t["columns"]], t["rows"], [plain(x) for x in t["foot"]]))(
        at.session_state["_tables"]["today_classes"])
    assert foot[2] == f"{g.production_kg / 1000:,.1f}"
    _go(at, "outlook").run()
    _ok(at)
    assert _plan(at)["totals"]["boxes"] == pytest.approx(g.production_kg / 25, rel=1e-6)
    # PDF
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    _ok(at)
    text = " ".join(" ".join(p.extract_text().split()) for p in PdfReader(io.BytesIO(at.session_state["rep_pdf"][1])).pages)
    assert "NDVI-based" in text and f"{round(tot['boxes']):,}" in text
    assert "interpolated from the yield measured" not in text.lower() or "NDVI" in text


@pytest.mark.parametrize("f", AREAS)
def test_switching_back_restores_kriging_exactly(app, f):
    import views.nav as nav
    at = _plan_for(app.run(), f, "ndvi_rf")
    nd = _plan(at)["totals"]["boxes"]
    at = _plan_for(at, f, "kriging")
    kr = _plan(at)["totals"]["boxes"]
    m = R.yield_map(f)
    assert nav.ctx().fields[f].production_kg / 1000 == pytest.approx((m["kriging_t_ha"] * 0.01).sum(), rel=2e-3)
    assert kr != pytest.approx(nd, rel=1e-4)
    assert kr == pytest.approx(nav.ctx().fields[f].production_kg / 25, rel=1e-6)


def test_ndvi_source_never_mixes_surfaces():
    from harvestplanner.io import load_demo_fields
    fields = load_demo_fields("kg/ha")
    g = fields["AREA_1"]
    bad = g.cells.copy()
    bad.loc[bad.index[0], "cx"] += 5000.0
    with pytest.raises(ValueError):
        R.rf_yield_kg_ha("AREA_1", bad)
    assert R.with_yield_source(fields, "kriging") is fields
    out = R.with_yield_source(fields, "ndvi_rf")
    assert out["AREA_1"].points.equals(g.points)                          # measured samples unchanged
    assert out["AREA_1"].cells["krig_se_kg_ha"].isna().all() if "krig_se_kg_ha" in g.cells else True
    with pytest.raises(ValueError):
        R.with_yield_source(fields, "automl")
