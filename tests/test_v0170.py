"""v0.17.0 - stable demonstration candidate: the corrections and additions approved after the v0.17.0 audit.

C1 report staleness (every setting that changes the Harvest Plan PDF); C2 phone sidebar; C3 historical yield samples vs
hypothetical planning; Vegetation choices kept; Reset demonstration; Crop growth side by side; corrected illustrations;
the Growing season PDF; the demonstration scenario (Monday 2026-11-30); phone-only hints; no personal configuration.
Harvest-planning calculations are covered unchanged by test_v0110 / test_v0120 / test_v0130 / test_app_smoke."""
from __future__ import annotations

import datetime as dt
import hashlib
import inspect
import io
import re
from pathlib import Path

import pandas as pd
import pytest

from harvestplanner import __version__
from harvestplanner import research as R
from tests.test_app_smoke import _go, _md, _ok, app  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
AREAS = ("AREA_1", "AREA_2")
DEMO_DATE = dt.date(2026, 11, 30)                      # the demonstration script's Monday


def _pdf_text(pdf: bytes) -> str:
    from pypdf import PdfReader
    return "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)


def _primary(at):
    return [b.proto.label for b in at.button if b.proto.type == "primary"]


def test_version():
    assert __version__ == "0.17.0"


# =========================================================================== C1 - report staleness
CHANGES = [
    ("yield source", "yield", lambda at: at.segmented_control(key="s_ysrc").set_value("ndvi_rf")),
    ("zones", "zones", lambda at: at.segmented_control(key="s_nblocks").set_value(4)),
    ("workers", "plan", lambda at: at.number_input(key="s_workers").set_value(15)),
    ("boxes per person", "plan", lambda at: at.number_input(key="s_boxes_pp").set_value(100)),
    ("days per week", "plan", lambda at: at.number_input(key="s_dpw").set_value(5)),
    ("start date", "plan", lambda at: at.date_input(key="s_asof").set_value(dt.date(2026, 12, 7))),
    ("waiting period", "plan", lambda at: [n for n in at.number_input if n.key and n.key.startswith("w_")][0]
     .set_value(4)),
    ("crop condition", "outlook", lambda at: [s for s in at.segmented_control if s.key and s.key.startswith("cond_")][0]
     .set_value("Still growing")),
    ("new inspection points", "inspect", lambda at: at.button(key="regen_pts").click()),
]


@pytest.mark.parametrize("name,page,change", CHANGES, ids=[c[0] for c in CHANGES])
def test_harvest_plan_report_goes_out_of_date_after_every_change(app, name, page, change):
    at = app.run()
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    _ok(at)
    assert "settings have changed" not in _md(at)
    _go(at, page).run()
    change(at).run()
    _ok(at)
    _go(at, "reports").run()
    assert "settings have changed" in _md(at), name
    assert not [b for b in at.get("download_button") if b.proto.label == "Download PDF" and "rep_dl" in str(b.key)]
    at.button(key="rep_plan").click().run()                              # create again -> current again
    assert "settings have changed" not in _md(at)


def test_ndvi_source_report_name_and_text(app):
    at = app.run()
    _go(at, "yield").run()
    at.segmented_control(key="s_ysrc").set_value("ndvi_rf").run()
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    name, pdf = at.session_state["rep_pdf"]
    assert name.endswith("_NDVI.pdf")
    txt = _pdf_text(pdf)
    assert "NDVI" in txt and "Random Forest" in txt


def test_area_switch_message(app):
    at = app.run()
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    at.segmented_control(key="s_area").set_value("AREA_2").run()
    md = _md(at)
    assert "This report was made for Area 1. Create it again for Area 2." in md


# =========================================================================== C2 - phones start with the sidebar closed
def test_sidebar_starts_auto():
    src = (ROOT / "app.py").read_text()
    assert 'initial_sidebar_state="auto"' in src and 'initial_sidebar_state="expanded"' not in src


# =========================================================================== C3 - historical samples, hypothetical plan
OLD = ("inspection date", "field inspection samples", "field-inspection", "at the date of field inspection",
       "inspection samples")


@pytest.mark.parametrize("src", ["kriging", "ndvi_rf"])
def test_planning_pages_describe_historical_samples(app, src):
    at = app.run()
    _go(at, "yield").run()
    at.segmented_control(key="s_ysrc").set_value(src).run()
    for page in ("today", "zones", "inspect", "plan", "outlook", "reports"):
        _go(at, page).run()
        _ok(at)
        md = _md(at).lower()
        for old in OLD:
            assert old not in md, (page, old)
    _go(at, "today").run()
    md = _md(at)
    assert "hypothetical harvest plan" in md
    _go(at, "inspect").run()
    md = _md(at)
    assert "not the 2018 yield-sampling points" in md
    assert at.toggle(key="show_samples").label == "Show the 2018 yield-sampling points"


def test_harvest_plan_pdf_states_historical_samples(app):
    at = app.run()
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    txt = re.sub(r"\s+", " ", _pdf_text(at.session_state["rep_pdf"][1]))
    assert "collected at harvest in 2018" in txt and "hypothetical harvest-planning workflow" in txt
    assert "pre-harvest inspections would be needed" in txt
    assert "root samples dug at harvest in 2018" in txt and "not the 2018 sampling points" in txt
    for old in OLD:
        assert old not in txt.lower(), old


def test_yield_maps_caption(app):
    at = app.run()
    _go(at, "yield").run()
    md = _md(at)
    assert "root samples dug at harvest" in md and "hypothetical harvest plan" in md and "pre-harvest" in md


# =========================================================================== Vegetation choices are kept
def test_vegetation_choices_kept_after_leaving_the_page(app):
    at = app.run()
    _go(at, "ndvi").run()
    at.segmented_control(key="ndvi_view").set_value("Classes").run()
    at.select_slider(key="ndvi_img_AREA_1").set_value(9).run()
    _go(at, "growth").run()
    _go(at, "ndvi").run()
    _ok(at)
    assert at.segmented_control(key="ndvi_view").value == "Classes"
    assert at.select_slider(key="ndvi_img_AREA_1").value == 9
    assert not at.warning                                               # no Streamlit default/state warning


# =========================================================================== Reset demonstration
def _data_hash() -> str:
    h = hashlib.md5()
    for p in sorted((ROOT / "data").rglob("*")):
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


def test_reset_restores_every_setting_and_keeps_the_data(app):
    before = _data_hash()
    at = app.run()
    _go(at, "reports").run()
    at.button(key="season_rep").click().run()
    at.button(key="rep_plan").click().run()
    _go(at, "yield").run()
    at.segmented_control(key="s_ysrc").set_value("ndvi_rf").run()
    at.segmented_control(key="s_area").set_value("AREA_2").run()
    _go(at, "zones").run()
    at.segmented_control(key="s_nblocks").set_value(4).run()
    _go(at, "plan").run()
    at.number_input(key="s_workers").set_value(20).run()
    at.number_input(key="s_boxes_pp").set_value(90).run()
    at.number_input(key="s_dpw").set_value(5).run()
    at.date_input(key="s_asof").set_value(dt.date(2027, 1, 4)).run()
    [n for n in at.number_input if n.key and n.key.startswith("w_")][0].set_value(6).run()
    _go(at, "ndvi").run()
    at.segmented_control(key="ndvi_view").set_value("Classes").run()
    at.button(key="reset_demo").click().run()
    _ok(at)
    md = _md(at)
    assert "<div class='hp-title'>Field</div>" in md
    ss = at.session_state
    assert ss["s_ysrc"] == "kriging" and int(ss["s_nblocks"]) == 3 and int(ss["s_workers"]) == 12
    assert float(ss["s_boxes_pp"]) == 120 and int(ss["s_dpw"]) == 6 and ss["s_asof"] == dt.date.today()
    assert at.segmented_control(key="s_area").value in (None, "AREA_1")
    for k in ("rep_pdf", "season_pdf", "inspection_points", "pt_seeds", "_keep_ndvi_view"):
        assert k not in ss, k
    assert not [k for k in ss if str(k).startswith(("w_", "cond_"))]
    _go(at, "plan").run()
    assert at.session_state["last_plan"]["totals"]["wait_total"] == 0
    assert _data_hash() == before                                         # research data untouched


def test_reset_is_one_secondary_control_in_the_sidebar(app):
    at = app.run()
    for page in ("location", "today", "reports"):
        _go(at, page).run()
        assert "Reset now" not in _primary(at)
    src = (ROOT / "views" / "components.py").read_text()
    assert 'popover("Reset demonstration"' in src and 'type="tertiary"' in src


# =========================================================================== Crop growth layout and illustrations
@pytest.mark.parametrize("f", AREAS)
def test_crop_growth_side_by_side_keeps_every_value(app, f):
    import views.pages_research as pr
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "growth").run()
    _ok(at)
    md = _md(at)
    src = __import__("inspect").getsource(pr.growth)
    assert 'split("growth", [7, 5]' in src and "keynums(" not in src
    assert f"cp_dates_{f}" not in at.session_state.get("_tables", {})          # no separate table
    cd = R.critical_dates(f)
    for r in cd.itertuples():
        assert f"{r.gdd:,.0f} GDD" in md and f"about {int(r.days_after_planting)} days after planting" in md
        assert f"between images of {pd.Timestamp(r.date_before):%b %d} and {pd.Timestamp(r.date_after):%b %d}" in md
    for r in cd.itertuples():                                                   # each value once (no repetition)
        assert md.count(f">{r.gdd:,.0f} GDD</span>") == 1
    for k, m in pr.CP_MEANING.items():
        assert m in md
    assert ("corrected; see Field" in md) == (f == "AREA_2")


def test_illustrations_follow_the_botany():
    from views.pages_research import ILL_DIR, ILLUSTRATION
    svgs = {k: (ILL_DIR / v).read_text() for k, v in ILLUSTRATION.items()}
    for k, s in svgs.items():
        assert "#D77B8E" in s or k == "Initial"                               # Canadense: pink skin
        assert "purple" not in s.lower()
        assert s.count("stroke-width='1.0' fill='none' stroke-linecap='round'") >= 3   # leaves on petioles
    assert "#F4E6C2" in svgs["Stabilization"]                                  # one root cut: cream flesh
    assert "#F4E6C2" not in svgs["Initial"]
    for name in ILLUSTRATION.values():                                         # PNG copies for the PDF
        from PIL import Image
        im = Image.open(ILL_DIR / name.replace(".svg", ".png"))
        assert im.size == (960, 630)
    src = (ROOT / "tools" / "make_phase_illustrations.py").read_text()
    assert "pink skin" in src and "adventitious" in src and "stolons" in src


# =========================================================================== Growing season PDF
@pytest.mark.parametrize("f", AREAS)
def test_growing_season_report(app, f):
    from views.season_report import season_content
    at = app.run()
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "reports").run()
    _ok(at)
    assert _primary(at) == ["Create the harvest plan report (PDF)"]           # one primary button kept
    at.button(key="season_rep").click().run()
    _ok(at)
    name, pdf = at.session_state["season_pdf"]
    info = R.FIELD_INFO[f]
    assert name == f"Sweet-Potato-Growing-Season_Area-{f[-1]}_{info['season_word'].capitalize()}-{info['year']}.pdf"
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(pdf))
    assert 4 <= len(rd.pages) <= 7 and rd.metadata.subject == "Growing season"
    assert abs(float(rd.pages[0].mediabox.width) - 612) < 1 and abs(float(rd.pages[0].mediabox.height) - 792) < 1
    txt = re.sub(r"\s+", " ", _pdf_text(pdf))
    import views.nav as nav
    c = nav.CTX["ctx"]
    S = season_content(c, f)
    season = f"{info['season_word'].capitalize()} {info['year']}"
    for s in ("Sweet Potato Growing Season Report", f"Area {f[-1]} — {season}", "Historical research demonstration",
              "Canadense", f"{S['area_ha']:,.2f} ha", f"{S['t_mean']:.1f} °C", f"{S['rain']:,.0f} mm",
              f"{S['gdd_last']:,.0f}", f"{S['measured_mean']:.1f} t/ha", f"{S['kriging_mean']:.1f} t/ha",
              f"{S['rf_mean']:.1f} t/ha", f"{S['kriging_t']:,.1f} t", f"{S['rf_t']:,.1f} t",
              f"{S['ms']['selected_test_mae']:.1f} t/ha", f"{S['ms']['selected_null_test_mae']:.1f} t/ha",
              f"{S['ms']['automl_test_mae']:.2f} t/ha", "NASA POWER", "not the study's weather station",
              "Random Forest", "AutoML", "doi:10.1016/j.eja.2021.126337", "not measured root stages",
              "hypothetical harvest-planning workflow"):
        assert s in txt, s
    ref = {"AREA_1": ("Mar 09, 2018", 356), "AREA_2": ("Sep 05, 2018", 544)}[f]
    assert ref[0] in txt and f"{ref[1]}" in txt and "used by the satellite yield model" in txt
    assert ("worse than simply using the field average" in txt) == (f == "AREA_2")
    assert ("Jun 15, 2018 (corrected)" in txt) == (f == "AREA_2") and "Jul 15, 2018" in txt
    # production equals the planner's numbers for the same map (field samples)
    assert f"{c.fields[f].production_kg / 1000:,.1f} t" in txt
    for k in ("Dx", "M", "Dy"):
        r = S["cd"].loc[k]
        assert f"≈ {pd.Timestamp(r['date']):%b %d, %Y}" in txt and f"≈ {int(r['days_after_planting'])}" in txt


def test_reports_are_independent(app):
    at = app.run()
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    plan = at.session_state["rep_pdf"]
    at.button(key="season_rep").click().run()
    assert at.session_state["rep_pdf"] == plan                              # the season report replaced nothing
    season = at.session_state["season_pdf"]
    at.button(key="rep_plan").click().run()
    assert at.session_state["season_pdf"] == season
    _go(at, "plan").run()
    at.number_input(key="s_workers").set_value(9).run()
    _go(at, "reports").run()
    md = _md(at)
    assert "settings have changed" in md and "This report was made for" not in md   # season report still current
    assert [b.proto.label for b in at.get("download_button")] == ["Download PDF"]


# =========================================================================== demonstration scenario
EXPECTED = {"AREA_1": dict(boxes=14239, working=9.9, harvest_days=11, plan_days=12, finish=dt.date(2026, 12, 11),
                           production_t=356.0, ndvi_production_t=353.6),
            "AREA_2": dict(boxes=23424, working=16.3, harvest_days=18, plan_days=20, finish=dt.date(2026, 12, 19),
                           production_t=585.6, ndvi_production_t=596.9)}


@pytest.mark.parametrize("f", AREAS)
def test_demonstration_scenario(app, f):
    """docs/DEMO_SCRIPT.md: default settings, harvest start Monday Nov 30, 2026."""
    at = app.run()
    at.session_state["s_asof"] = DEMO_DATE
    at.segmented_control(key="s_area").set_value(f).run()
    _go(at, "plan").run()
    t = at.session_state["last_plan"]["totals"]
    e = EXPECTED[f]
    assert round(t["boxes"]) == e["boxes"] and round(t["working_days"], 1) == e["working"]
    assert t["harvest_days"] == e["harvest_days"] and t["plan_days"] == e["plan_days"]
    assert pd.Timestamp(t["finish_date"]).date() == e["finish"]
    import views.nav as nav
    assert round(nav.CTX["ctx"].fields[f].production_kg / 1000, 1) == e["production_t"]
    script = (ROOT / "docs" / "DEMO_SCRIPT.md").read_text()
    assert "Monday, November 30, 2026" in script
    assert f"{e['boxes']:,}" in script and f"{e['finish']:%a %b %d}" in script


def test_demonstration_scenario_ndvi_production(app):
    at = app.run()
    _go(at, "yield").run()
    at.segmented_control(key="s_ysrc").set_value("ndvi_rf").run()
    import views.nav as nav
    for f in AREAS:
        assert round(nav.CTX["ctx"].fields[f].production_kg / 1000, 1) == EXPECTED[f]["ndvi_production_t"]


# =========================================================================== phone-only adjustments
def test_phone_adjustments_do_not_touch_desktop():
    from views import theme as T
    from views.interactive import table_html
    from views.pages_farmer import map_hint
    css = T.css(True)
    assert "@media (hover: none) and (pointer: coarse)" in css and ".hp-hint-touch { display:none; }" in css
    h = map_hint()
    assert "hp-hint-mouse'>Hover over the map for details." in h and "hp-hint-touch'>Tap the map" in h
    t = table_html([{"label": "A"}], [["x"]])
    assert "class='hint'>Swipe sideways" in t and "scrollWidth>w.clientWidth" in t
    assert "addEventListener('resize',cut)" in t                     # re-checked when an expander opens


def test_report_buttons_are_short_enough_for_phones():
    import views.pages_farmer as pf
    src = inspect.getsource(pf)
    assert '"Create the growing season PDF"' in src and '"Create the harvest plan report (PDF)"' in src


# =========================================================================== release hygiene
def test_no_personal_configuration_in_the_package():
    hits = []
    for p in ROOT.rglob("*"):
        if p.is_file() and p.suffix in (".py", ".md", ".txt", ".ipynb", ".toml", ".json", ".csv") \
                and "__pycache__" not in p.parts:
            s = p.read_text(errors="ignore")
            if ("tedesco" + "map") in s or re.search(r"AIza[0-9A-Za-z_-]{20}|ghp_[0-9A-Za-z]{20}|BEGIN (RSA )?PRIVATE KEY", s):
                hits.append(p.name)
    assert not hits
    assert not (ROOT / ".streamlit" / "secrets.toml").exists()
    nb = (ROOT / "docs" / "notebook" / "SweetPotato_NDVI_Reconstruction_v4.ipynb").read_text()
    assert "YOUR_EARTH_ENGINE_PROJECT_ID" in nb and "Configuring Earth Engine" in nb


def test_tested_requirements_file():
    s = (ROOT / "requirements-tested.txt").read_text()
    assert "streamlit==1.67.0" in s and "reportlab==5.0.1" in s


def test_release_documents_exist():
    for name in ("DEMO_SCRIPT.md", "DEPLOYMENT.md", "FEEDBACK_QUESTIONNAIRE.md", "AUDIT_v0.17.0.md"):
        assert (ROOT / "docs" / name).exists(), name
    dep = (ROOT / "docs" / "DEPLOYMENT.md").read_text()
    assert "--server.address 0.0.0.0" in dep and "no login" in dep.lower()
