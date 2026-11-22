"""v0.16.0: presentation of the five Growing season pages (Field, Weather, Vegetation, Crop growth, Yield maps).

Checked here: Crop and Cultivar as separate Field rows and no yield-sample row; three weather charts (temperature,
weekly rainfall, published accumulated GDD) with a plain season summary; "Vegetation" page name; no published-curve
option on Crop growth; whole-plant cross-section illustrations; small Yield maps wording changes. Harvest-planning
calculations are unchanged (test_v0130, test_v0120 and test_app_smoke still pass)."""
from __future__ import annotations

import inspect
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from harvestplanner import __version__
from harvestplanner import research as R
from tests.test_app_smoke import _go, _md, _ok, app  # noqa: F401  (fixture)

AREAS = ("AREA_1", "AREA_2")
ROOT = Path(__file__).resolve().parents[1]


def _specs(at):
    return [e.proto.spec for e in at.get("vega_lite_chart")]


def test_version():
    assert __version__ >= "0.16.0"


# =========================================================================== names and navigation
def test_vegetation_page_is_renamed_everywhere():
    import views.nav as nav
    from views.components import RESEARCH_STEPS
    assert [d[2] for d in nav.research_page_defs()][2] == "Vegetation" and RESEARCH_STEPS[2] == "Vegetation"
    for p in list((ROOT / "views").glob("*.py")) + [ROOT / "app.py", ROOT / "README.md"]:
        assert "Vegetation monitoring" not in p.read_text(encoding="utf-8"), p.name
        assert "vegetation monitoring" not in p.read_text(encoding="utf-8").lower(), p.name


def test_next_button_to_vegetation(app):
    at = app.run()
    _go(at, "weather").run()
    b = at.button(key="go_weather")
    assert b.label == "Next: vegetation" and b.proto.type == "primary" and b.proto.icon == ":material/arrow_forward:"
    b.click().run()
    md = _md(at)
    assert "<div class='hp-title'>Vegetation</div>" in md and "Step 3 of 11" in md


@pytest.mark.parametrize("f", AREAS)
def test_area_choice_is_kept_across_the_five_pages(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    for page in ("location", "weather", "ndvi", "growth", "yield"):
        _go(at, page).run()
        _ok(at)
        assert at.segmented_control(key="s_area").value == f, page


# =========================================================================== Field
@pytest.mark.parametrize("f", AREAS)
def test_field_information_rows(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "location").run()
    _ok(at)
    card = next(m.value for m in at.markdown if ">Location</div>" in m.value)
    rows = re.findall(r"<div style='color:var\(--text3\)[^>]*>([^<]+)</div><div[^>]*>(.*?)</div></div>", card)
    d = dict(rows)
    assert d["Crop"] == "Sweet potato" and d["Cultivar"] == "Canadense"           # two separate entries
    assert "sampl" not in card.lower() and "Yield samples" not in d               # no yield-sample row
    assert list(d)[:5] == ["Location", "Season", "Planting date", "Harvest date", "Field area"]
    assert d["Spacing"] == R.SITE_DETAILS["spacing"] and d["Irrigation"] == "Centre pivot"
    assert ("corrected" in d["Planting date"]) == (f == "AREA_2")
    assert [e.label for e in at.expander] == ["About the experiment", "Notes on the data"]
    assert len(_specs(at)) == 1                                                    # the field map
    assert len(R.sampling_points(f)) == R.FIELD_INFO[f]["n_points"]                # samples kept in the data
    md = _md(at)
    assert f"{R.FIELD_INFO[f]['n_points']} points" in md                           # ... and in "About the experiment"
    assert "Jul 15, 2018" in md                                                    # the article's date, in the notes


# =========================================================================== Weather
@pytest.mark.parametrize("f", AREAS)
def test_weather_three_charts_in_one_row(app, f):
    from views.pages_research import CHART_H
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "weather").run()
    _ok(at)
    temp, rain, gdd = _specs(at)
    md = _md(at)
    assert md.index(">Temperature<") < md.index(">Rainfall<") < md.index(">Accumulated GDD<")
    for s in (temp, rain, gdd):
        assert f'"height": {CHART_H}' in s and '"orient": "right"' not in s       # same height, one y-axis each
    assert all(k in temp for k in ("tmin_c", "tmax_c", "tmean_c")) and "rain_mm" not in temp
    assert "rain_mm" in rain and "tmean_c" not in rain and '"type": "rect"' in rain
    assert "Weekly totals (mm)" in md and "Daily range and mean (°C)" in md and "base 15 °C" in md
    assert "gdd_accum" in gdd and "NASA" not in gdd                                # published GDD only
    assert "image_number" not in gdd and "Image " not in gdd                       # no satellite-image labels
    a = R.acquisitions(f)
    w = R.station_weather(f)
    assert np.allclose(w["gdd_accum"], a["gdd"])                                   # published values unchanged
    assert "not the study's weather station" in md and "published values from the study's weather station" in md
    assert [e.label for e in at.expander] == ["About the weather data"]


def test_weather_row_uses_the_responsive_split():
    import views.pages_research as pr
    src = inspect.getsource(pr.weather)
    assert 'split("weather", [1, 1, 1]' in src                                      # stacks below theme.NARROW_PX


@pytest.mark.parametrize("f", AREAS)
def test_weekly_rain_adds_up(f):
    from views.pages_research import weekly_rain
    e = R.external_daily_weather(f)
    info = R.FIELD_INFO[f]
    g = weekly_rain(e, info)
    assert g["rain"].sum() == pytest.approx(e["rain_mm"].sum())                    # nothing lost or added
    assert g["days"].sum() == len(e) and g["start"].iloc[0] == pd.Timestamp(info["planting"])
    assert (g["days"].iloc[:-1] == 7).all() and 4 <= g["days"].iloc[-1] <= 10      # short stub joins the last week


@pytest.mark.parametrize("f", AREAS)
def test_season_summary_matches_the_data(app, f):
    from views.pages_research import weather_summary
    e = R.external_daily_weather(f)
    w = R.station_weather(f)
    items = weather_summary(f, w, e)
    assert [i[0] for i in items] == ["Temperature", "Rainfall", "Accumulated GDD"]
    assert items[0][1] == f"{e['tmean_c'].mean():.1f} °C"
    assert items[1][1] == f"{e['rain_mm'].sum():,.0f} mm"
    assert items[2][1] == f"{w['gdd_accum'].iloc[-1]:,.0f} GDD"
    text = " ".join(i[2] for i in items).lower().replace("\u00a0", " ")
    for claim in ("drought", "stress", "deficit", "yield", "performance"):         # no unsupported claims
        assert claim not in text, claim
    assert "irrigated" in text                                                     # rain is not the only water


def test_season_summary_patterns():
    from views.pages_research import weather_summary
    s1 = [[t.replace("\u00a0", " ") for t in i] for i in
          weather_summary("AREA_1", R.station_weather("AREA_1"), R.external_daily_weather("AREA_1"))]
    s2 = [[t.replace("\u00a0", " ") for t in i] for i in
          weather_summary("AREA_2", R.station_weather("AREA_2"), R.external_daily_weather("AREA_2"))]
    assert "Cooler towards harvest" in s1[0][2] and "Warmer towards harvest" in s2[0][2]
    assert "Most fell in Feb–Mar" in s1[1][2] and "Apr–May were drier" in s1[1][2]
    assert "Most fell in Sep–Oct" in s2[1][2] and "Jun–Jul were almost dry" in s2[1][2]


# =========================================================================== Vegetation
@pytest.mark.parametrize("f", AREAS)
def test_vegetation_page_keeps_its_functions(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "ndvi").run()
    _ok(at)
    md = _md(at)
    assert "<div class='hp-title'>Vegetation</div>" in md
    assert at.segmented_control(key="ndvi_view").options == ["Continuous", "Classes"]
    assert len(at.select_slider(key=f"ndvi_img_{f}").options) == len(R.acquisitions(f))
    assert [e.label for e in at.expander] == ["About NDVI and image quality"]
    if f == "AREA_2":                                                               # image-quality warning kept
        at.select_slider(key=f"ndvi_img_{f}").set_value(3).run()
        md = _md(at)
        assert "Possible thin cloud" in md and "QA60" in md


# =========================================================================== Crop growth
@pytest.mark.parametrize("f", AREAS)
def test_crop_growth_without_the_published_curve_option(app, f):
    import views.pages_research as pr
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "growth").run()
    _ok(at)
    assert not list(at.toggle) and "growth_pub" not in inspect.getsource(pr)
    (spec,) = _specs(at)
    assert "strokeDash" not in spec                                                 # the dashed published curve
    md = _md(at)
    assert "Curve published in the article" not in md
    cd = R.critical_dates(f).set_index("critical_point")
    for k in ("Dx", "M", "Dy"):                                                     # Dx, M, Dy, dates and DAP kept
        assert f"{cd.loc[k, 'gdd']:,.0f} GDD" in md and f"about {int(cd.loc[k, 'days_after_planting'])} days" in md
    p = R.gompertz_params(f)
    assert np.isfinite(p["M"]["paper"]) and np.isfinite(p["k"]["paper"])             # published parameters kept
    assert "not measured root stages" in md and md.count("data:image/svg+xml;base64,") == 3
    assert "aspect-ratio:32/21" in md


def test_illustrations_are_whole_plant_cross_sections():
    from views.pages_research import ILL_DIR, ILLUSTRATION
    svgs = {k: (ILL_DIR / v).read_text() for k, v in ILLUSTRATION.items()}
    boxes = {re.search(r"viewBox='([^']+)'", s).group(1) for s in svgs.values()}
    assert boxes == {"0 0 320 210"}                                                 # same proportions
    for k, s in svgs.items():
        assert "url(#soil)" in s and "#F2E7CF" in s and "<image" not in s           # soil section, fibrous roots
        assert "illustration" in s.lower() and not re.findall(r"https?://(?!www\.w3\.org/2000/svg)", s)
    roots = {k: s.count("fill='url(#skin)'") for k, s in svgs.items()}
    assert roots["Initial"] == 0 < roots["Growth"] < roots["Stabilization"]          # storage roots appear later
    assert svgs["Stabilization"].count("<path d='M0,-5 C") > svgs["Growth"].count("<path d='M0,-5 C") > \
        svgs["Initial"].count("<path d='M0,-5 C")                                   # more leaves each phase
    readme = (ILL_DIR / "README.txt").read_text()
    assert "not measured root-development stages" in readme and "not photographs" in readme


# =========================================================================== Yield maps
@pytest.mark.parametrize("f", AREAS)
def test_yield_maps_kept_with_small_wording_changes(app, f):
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "yield").run()
    _ok(at)
    md = _md(at)
    assert len(_specs(at)) == 2 and "A · From field samples" in md and "B · From satellite NDVI" in md
    assert "Yield in t/ha · same classes on both maps" in md
    assert [e.label for e in at.expander] == ["Detailed comparison and accuracy", "Methods: how map B was made"]
    assert at.segmented_control(key="s_ysrc").value == "kriging"                    # default planning source
    assert at.button(key="go_yield").label == "Next: continue to harvest planning"
