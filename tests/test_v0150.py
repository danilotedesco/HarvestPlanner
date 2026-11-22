"""v0.15.0: sweet potato yield colours, cleaner Growing season pages, NDVI classes, corrected Area 2 planting date,
days after planting and growth-phase illustrations. The harvest-planning calculations are unchanged (test_v0130,
test_v0120 and test_app_smoke still pass)."""
from __future__ import annotations

import base64
import re

import numpy as np
import pandas as pd
import pytest

from harvestplanner import __version__
from harvestplanner import research as R
from tests.test_app_smoke import _go, _md, _ok, _plan, app  # noqa: F401  (fixture)

AREAS = ("AREA_1", "AREA_2")
OLD_BLUES = ["#7fb0e8", "#5a98df", "#3a80cf", "#2a66ad", "#1d4f80"]


def _specs(at):
    return [e.proto.spec for e in at.get("vega_lite_chart")]


def _lum(h: str) -> float:
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    f = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4      # noqa: E731
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def test_version():
    assert __version__ >= "0.15.0"


# =========================================================================== yield colours
def test_yield_palette_is_the_sweet_potato_scale_light_to_dark():
    from views import theme as T
    assert T.YIELD_RAMP == ["#F7E6BD", "#EFA35A", "#C95C77", "#7B2F8B", "#3A1757"]
    lum = [_lum(c) for c in T.YIELD_RAMP]
    assert all(a > b for a, b in zip(lum, lum[1:]))                            # lighter = lower yield, everywhere
    assert [T.ramp_pick(T.YIELD_RAMP, k, 4) for k in range(4)] == ["#F7E6BD", "#EFA35A", "#7B2F8B", "#3A1757"]


@pytest.mark.parametrize("f", AREAS)
def test_same_yield_colours_on_every_page(app, f):
    from views import theme as T
    from views.pages_farmer import class_items
    import views.nav as nav
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    for page in ("yield", "today", "zones", "inspect"):
        _go(at, page).run()
        _ok(at)
        specs = " ".join(_specs(at))
        assert not any(b in specs for b in OLD_BLUES), page                   # the blue scale is gone
        assert any(c in specs for c in T.YIELD_RAMP), page
    items = class_items(nav.ctx(), f)                                          # field overview, zones, inspect, PDF
    assert [c for _, c in items] == ["#3A1757", "#7B2F8B", "#EFA35A", "#F7E6BD"]
    assert [n for n, _ in items] == ["Very high", "High", "Medium", "Low"]   # labels kept with the colours


# =========================================================================== Field
@pytest.mark.parametrize("f", AREAS)
def test_field_page_shows_only_the_selected_field(app, f):
    import views.nav as nav
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "location").run()
    _ok(at)
    md = _md(at)
    (spec,) = _specs(at)
    other = "Area 2" if f == "AREA_1" else "Area 1"
    assert other not in spec and spec.count("Planted ") == len(nav.ctx().fields[f].cells)
    for s in ("Field information", "Cultivar", "Climate", "Tropical, dry winter (Köppen Aw)", "Centre pivot",
              "Canadense"):                                                    # v0.16.0: no "Yield samples" row
        assert s in md, s
    labels = [e.label for e in at.expander]
    assert labels == ["About the experiment", "Notes on the data"]          # moved into expanders
    assert "<div class='hp-sec'>About the experiment" not in md


# =========================================================================== Area 2 planting date
def test_planting_dates_and_evidence():
    assert R.FIELD_INFO["AREA_1"]["planting"] == R.PAPER_PLANTING["AREA_1"] == "2018-02-02"
    assert R.FIELD_INFO["AREA_2"]["planting"] == "2018-06-15"                  # corrected by the author
    assert R.PAPER_PLANTING["AREA_2"] == "2018-07-15"                          # published value kept for reference
    s1, s2 = R.gdd_start_estimate("AREA_1"), R.gdd_start_estimate("AREA_2")
    assert abs((s1 - pd.Timestamp("2018-02-02")).days) <= 2                    # the check reproduces the summer date
    assert pd.Timestamp("2018-06-14") <= s2 <= pd.Timestamp("2018-06-21")      # winter warmth started mid-June
    for f in AREAS:                                                            # no image before planting any more
        assert (R.acquisitions(f)["excel_date"] >= pd.Timestamp(R.FIELD_INFO[f]["planting"])).all()
    a = R.acquisitions("AREA_2")                                               # published GDD untouched
    assert a.loc[a["image_number"] == 1, "gdd"].iloc[0] == pytest.approx(74.527083, abs=1e-5)


@pytest.mark.parametrize("f,dap", [("AREA_1", [20, 32, 43]), ("AREA_2", [28, 44, 66])])
def test_days_after_planting(f, dap):
    d = R.critical_dates(f)
    assert list(d["days_after_planting"]) == dap
    plant = pd.Timestamp(R.FIELD_INFO[f]["planting"])
    assert list((d["date"] - plant).dt.days) == dap


@pytest.mark.parametrize("f", AREAS)
def test_crop_growth_table_and_illustrations(app, f):
    from views.interactive import plain
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "growth").run()
    _ok(at)
    d = R.critical_dates(f)                                     # v0.17.0: cards instead of the table
    md = _md(at)
    for x in d["days_after_planting"]:
        assert f"about {int(x)} days after planting" in md
    assert md.count("data:image/svg+xml;base64,") == 3
    assert "Drawings are illustrations, not photographs of the 2018 fields" in md


def test_illustration_files_are_local_original_svg():
    from views.pages_research import ILL_DIR, ILLUSTRATION
    for name in ILLUSTRATION.values():
        svg = (ILL_DIR / name).read_text()
        assert svg.startswith("<svg") and "illustration" in svg.lower()
        assert not re.findall(r"https?://(?!www\.w3\.org/2000/svg)", svg)      # no external links or images
        assert "<image" not in svg
    readme = (ILL_DIR / "README.txt").read_text()
    assert "Original schematic artwork" in readme and "not photographs" in readme


# =========================================================================== Weather
@pytest.mark.parametrize("f", AREAS)
def test_weather_page_is_one_temperature_chart_then_gdd(app, f, monkeypatch):
    monkeypatch.setattr(R, "NASA_POWER_FILE", R.DATA / "does_not_exist.csv")
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "weather").run()
    _ok(at)
    md = _md(at)
    assert md.index("Temperature") < md.index("Rainfall") < md.index("Accumulated GDD")      # v0.16.0: one row
    assert len(_specs(at)) == 2 and "No daily rainfall data for this field" in md            # nothing invented
    for gone in ("Satellite image", "Crop stage"):                         # GDD columns are coloured by phase (G1)
        assert gone not in md
    assert not R.NASA_POWER_FILE.exists()


# =========================================================================== Vegetation monitoring
def test_selector_is_below_the_map():
    import inspect
    import views.pages_research as pr
    src = inspect.getsource(pr.ndvi)
    assert src.index("_field_map(f, cells, colors, tips, key=f\"map_ndvi_") < src.index("st.select_slider(")
    assert src.index("legend(") < src.index("st.select_slider(")              # v0.16.0: legend right under the map


@pytest.mark.parametrize("f", AREAS)
def test_every_date_continuous_and_classes(app, f):
    from views import theme as T
    from views.pages_research import ndvi_class
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "ndvi").run()
    assert at.segmented_control(key="ndvi_view").value == "Continuous"        # default
    a = R.acquisitions(f)
    for view in ("Continuous", "Classes"):
        at.segmented_control(key="ndvi_view").set_value(view).run()
        for n in a["image_number"]:
            at.select_slider(key=f"ndvi_img_{f}").set_value(int(n)).run()
            _ok(at)
            md = _md(at)
            r = R.acquisition(f, n)
            assert f"{r['excel_date']:%b %d, %Y}" in md and f"{r['field_ndvi_mean']:.2f}" in md
            spec = _specs(at)[0]
            if view == "Classes":
                g = R.ndvi_grid(f, n)
                k = ndvi_class(g["ndvi"])
                for i in set(k):                                               # colours = classes of the real values
                    assert T.NDVI_CLASS_COLORS[int(i)] in spec
                assert "Largest NDVI class" in md
    assert at.session_state["s_ysrc"] == "kriging"                             # viewing never changes planning


def test_ndvi_classes_are_fixed_and_documented():
    from views import theme as T
    from views.pages_research import ndvi_class
    assert T.NDVI_CLASS_BREAKS == [0.2, 0.4, 0.6, 0.8] and len(T.NDVI_CLASS_COLORS) == len(T.NDVI_CLASS_LABELS) == 5
    assert list(ndvi_class([0.1, 0.2, 0.39, 0.4, 0.75, 0.8, 0.95])) == [0, 1, 1, 2, 3, 4, 4]
    lum = [_lum(c) for c in T.NDVI_CLASS_COLORS]
    assert all(a > b for a, b in zip(lum, lum[1:]))


# =========================================================================== Yield maps
@pytest.mark.parametrize("f", AREAS)
def test_yield_page_without_sampling_point_toggle(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "yield").run()
    _ok(at)
    assert "yield_samples" not in [t.key for t in at.toggle] and not list(at.toggle)
    specs = _specs(at)
    assert len(specs) == 2 and not any("Sampling point" in sp for sp in specs)
    md = _md(at)
    ms = R.model_summary(f)
    assert f"{ms['selected_test_mae']:,.1f}" in md                            # map model's own error (v0.14.0)
    assert ("less accurate than simply using the field average" in md) == (f == "AREA_2")
    assert len(R.sampling_points(f)) == R.FIELD_INFO[f]["n_points"]           # samples still in the data


def test_weather_page_with_nasa_power_series(app, tmp_path, monkeypatch):
    """Test fixture in the notebook-C8 format (never bundled or shown): both fields, constant values."""
    rows = []
    for fid, a, b in (("AREA_1", "2018-01-19", "2018-06-07"), ("AREA_2", "2018-06-01", "2018-11-09")):
        d = pd.DataFrame({"date": pd.date_range(a, b, freq="D")})
        d["season"], d["field_id"] = ("Summer" if fid == "AREA_1" else "Winter"), fid
        d["tmin_c"], d["tmax_c"], d["tmean_c"], d["rain_mm"], d["rh_pct"] = 17.0, 29.0, 23.0, 1.5, 70.0
        rows.append(d)
    p = tmp_path / "weather_nasa_power_daily.csv"
    pd.concat(rows).to_csv(p, index=False, date_format="%Y-%m-%d")
    monkeypatch.setattr(R, "NASA_POWER_FILE", p)
    for f in AREAS:
        e = R.external_daily_weather(f)
        i = R.FIELD_INFO[f]
        assert e["date"].min() == pd.Timestamp(i["planting"]) and e["date"].max() == pd.Timestamp(i["harvest"])
        at = app.run()
        at.segmented_control(key="s_area").set_value(f).run()
        _go(at, "weather").run()
        _ok(at)
        md = _md(at).replace("\u00a0", " ")                                    # v0.16.0: units kept on one line
        assert "min 17.0 / max 29.0 °C" in md and f"{1.5 * len(e):,.0f} mm" in md
        assert "not the study's weather station" in md
        specs = _specs(at)
        assert len(specs) == 3 and "rain_mm" in specs[1] and "rain_mm" not in specs[0]   # v0.16.0: three charts
        assert "NASA POWER (external estimate)" in specs[0] and "NASA POWER (external estimate)" in specs[1]
        assert R.station_weather(f)["gdd_accum"].iloc[-1] == pytest.approx(R.acquisitions(f)["gdd"].iloc[-1])


@pytest.mark.parametrize("f", AREAS)
def test_bundled_nasa_power_weather(app, f):
    """The NASA POWER series from notebook v4 (section C8) is bundled, complete, and shown as an external estimate."""
    assert R.NASA_POWER_FILE.exists()
    e = R.external_daily_weather(f)
    i = R.FIELD_INFO[f]
    assert len(e) == (pd.Timestamp(i["harvest"]) - pd.Timestamp(i["planting"])).days + 1     # every season day
    assert (e["tmin_c"] <= e["tmean_c"] + 0.05).all() and (e["tmean_c"] <= e["tmax_c"] + 0.05).all()
    s = pd.read_csv(R.DATA / "weather_nasa_power_summary.csv").set_index("field_id").loc[f]
    assert e["tmin_c"].mean() == pytest.approx(s["tmin_mean_c"]) and e["rain_mm"].sum() == pytest.approx(s["rain_total_mm"])
    v = R.nasa_vs_station(f)
    assert v["n_days"] == len(R.station_weather(f)) and v["r"] > 0.8
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "weather").run()
    _ok(at)
    md = _md(at).replace("\u00a0", " ")
    assert f"min {s['tmin_mean_c']:.1f} / max {s['tmax_mean_c']:.1f} °C" in md and f"{s['rain_total_mm']:,.0f} mm" in md
    assert "not the study's weather station" in md and len(_specs(at)) == 3
    assert "rain_mm" in _specs(at)[1] and "Initial" in _specs(at)[2]                    # rain chart, phase columns
    a = R.acquisitions(f)
    assert np.allclose(R.station_weather(f)["gdd_accum"], a["gdd"])                       # published GDD untouched


def test_nasa_gdd_supports_the_corrected_planting_date():
    v = R.nasa_vs_station("AREA_2")
    assert v["first_date"] == "2018-06-27" and abs(v["first_nasa"] - v["first_published"]) < 10
