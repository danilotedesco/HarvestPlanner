"""End-to-end smoke tests of the app with Streamlit's AppTest.

The farmer demonstration (the only visible mode) is tested first. The v0.4 research interface is
still in the code; its tests unlock it with the developer environment switch
HARVEST_PLANNER_RESEARCH=1.

Every page is opened with ``switch_page``; key widgets are changed and the page re-run,
failing on any exception. If pyarrow is missing (minimal CI images), table/chart elements
are replaced by validating stubs: tables must be DataFrames whose column_config keys exist,
and Altair charts must serialise to a valid Vega-Lite spec.
"""
import importlib.util

import pandas as pd
import pytest

st_spec = importlib.util.find_spec("streamlit")
pytestmark = pytest.mark.skipif(st_spec is None, reason="streamlit not installed")

from tests.conftest import ROOT  # noqa: E402

RESEARCH = {"location": "Field", "weather": "Weather", "ndvi": "Vegetation",
            "growth": "Crop growth", "yield": "Yield maps"}            # Growing season pages (v0.13.0; renamed v0.14.0)
FARMER = {"today": "Field overview", "zones": "Define harvest zones", "inspect": "Inspect", "plan": "Harvest plan",
          "outlook": "Harvest outlook", "reports": "Reports"}
ALL = {**RESEARCH, **FARMER}

@pytest.fixture()
def app(monkeypatch, tmp_path):
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    import views.state as vs
    import views.pages_decide as pdx
    monkeypatch.setattr(vs, "LOG_PATH", tmp_path / "decision_log.csv")
    monkeypatch.setattr(pdx, "LOG_PATH", tmp_path / "decision_log.csv")
    if importlib.util.find_spec("pyarrow") is None:
        def fake_df(data=None, *a, column_config=None, **k):
            assert isinstance(data, pd.DataFrame)
            for key in (column_config or {}):
                assert key in data.columns, f"column_config key {key!r} not in table"
            return st.empty()

        def fake_editor(data, *a, column_config=None, **k):
            assert isinstance(data, pd.DataFrame)
            for key in (column_config or {}):
                assert key in data.columns, f"column_config key {key!r} not in editor"
            return data

        def fake_chart(chart, *a, **k):
            assert "$schema" in chart.to_dict()
            return st.empty()

        monkeypatch.setattr(st, "dataframe", fake_df)
        monkeypatch.setattr(st, "data_editor", fake_editor)
        monkeypatch.setattr(st, "altair_chart", fake_chart)
        DG = st.delta_generator.DeltaGenerator
        monkeypatch.setattr(DG, "altair_chart", lambda self, c, *a, **k: fake_chart(c))
        monkeypatch.setattr(DG, "dataframe", lambda self, d=None, *a, **k: fake_df(d, **k))
        monkeypatch.setattr(DG, "data_editor", lambda self, d, *a, **k: fake_editor(d, **k))
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=240)


def _ok(at):
    assert not at.exception, [e.message for e in at.exception]


def _md(at):
    """Visible page text (markdown + captions), without the theme's <style> block."""
    return " ".join([m.value for m in at.markdown if not m.value.lstrip().startswith("<style")]
                    + [c.value for c in at.caption])


def _go(at, key):
    """Pages are built from callables, so AppTest.switch_page (file paths) cannot address them."""
    at.session_state["_goto"] = key
    return at


def _research(app, monkeypatch):
    """Research workspace with demonstration data (developer switch, not in the UI)."""
    from datetime import date
    monkeypatch.setenv("HARVEST_PLANNER_RESEARCH", "1")
    app.session_state["s_research"] = True
    app.session_state["s_demo"] = True
    app.session_state["s_asof"] = date(2026, 9, 28)
    at = app.run()
    _ok(at)
    return at


# =========================================================================== farmer harvest planner
def _tab(at, key):
    """Plain text of a sortable table rendered on the page (kept in session state)."""
    from views.interactive import plain
    t = at.session_state["_tables"][key]
    rows = [[plain(v) for v in r] for r in t["rows"]]
    foot = [plain(v) for v in t["foot"]] if t["foot"] else None
    return [plain(c) for c in t["columns"]], rows, foot


def test_opens_on_field_location_then_field_overview_unchanged(app):
    """Eleven pages (five Growing season pages, then the six v0.12.0 planning pages); the app opens on Field.
    The Field overview content is checked as in v0.12.0."""
    import views.nav as nav
    at = app.run()
    _ok(at)
    assert list(nav.PAGES) == list(ALL)                                   # 5 research + 6 planning pages, in order
    assert "<div class='hp-title'>Field</div>" in _md(at)
    assert not list(at.toggle)                                            # v0.14.0: no toggles on the Field page
    _go(at, "today").run()
    _ok(at)
    assert at.session_state["s_large"] is True and at.session_state["s_static"] is True
    md = _md(at)
    assert "<div class='hp-title'>Field overview</div>" in md
    for word in ("Very high", "High", "Medium", "Low", "t/ha", "Estimated total production",
                 "Historical yield map from root samples dug at harvest in 2018, used here for a hypothetical "
                 "harvest plan.",                                                  # v0.17.0 wording
                 "Hover over the map for details."):
        assert word in md, word
    for gone in ("Demo farm", "DEMO DATA", "last season", "final harvest", "Dig to check", "Block A", "Ready",
                 "interpolated from the inspection samples (source unit"):
        assert gone.lower() not in md.lower(), gone
    assert len(at.get("vega_lite_chart")) == 1                            # the interactive yield map


def test_today_classes_add_up(app):
    import views.nav as nav
    from views.pages_farmer import class_table
    at = app.run()
    _go(at, "today").run()
    for f in ("AREA_1", "AREA_2"):
        at.segmented_control(key="s_area").set_value(f).run()
        _ok(at)
        c = nav.ctx()
        d = class_table(c, f)
        assert d["kg"].sum() == pytest.approx(c.fields[f].production_kg)
        assert d["ha"].sum() == pytest.approx(c.fields[f].area_ha)
        assert list(d["name"]) == ["Very high", "High", "Medium", "Low"]
        cols, rows, foot = _tab(at, "today_classes")
        assert [r[0].rsplit(" ", 2)[0] for r in rows] == ["Very high", "High", "Medium", "Low"]
        assert sum(float(r[0].rsplit(" ", 2)[1]) for r in rows) == pytest.approx(c.fields[f].area_ha, abs=0.03)
        assert foot[2] == f"{c.fields[f].production_kg / 1000:,.1f}"                     # total row = headline


def test_locked_settings_cannot_be_switched_on(app):
    app.session_state["s_research"] = True
    app.session_state["s_demo"] = True
    app.session_state["s_static"] = False
    at = app.run()
    _ok(at)
    import views.nav as nav
    assert list(nav.PAGES) == list(ALL)
    assert at.session_state["s_demo"] is False and at.session_state["s_static"] is True
    assert nav.ctx().events.empty and nav.ctx().actual.empty            # no synthetic records anywhere


@pytest.mark.parametrize("page", list(FARMER))
def test_every_screen_renders_without_scenarios_demo_or_profit_words(app, page):
    at = app.run()
    _go(at, page).run()
    _ok(at)
    md = _md(at)
    assert f"<div class='hp-title'>{FARMER[page]}</div>" in md
    tables = " ".join(str(t) for t in at.session_state["_tables"].values()) if "_tables" in at.session_state else ""
    for gone in ("Demo farm", "DEMO DATA", "last season", "final harvest", "Planned vs actual", "conventional",
                 "progressive", "scenario", "profitable", "Block A", "person-days</b>", "Target days",
                 "low (t)", "high (t)"):
        assert gone.lower() not in md.lower(), (page, gone)
        assert gone.lower() not in tables.lower(), (page, gone)


def test_next_buttons_walk_the_story(app):
    at = app.run()
    _go(at, "today").run()
    for btn, nxt in (("go_today", "Define harvest zones"), ("go_zones", "Inspect"), ("go_inspect", "Harvest plan"),
                     ("go_plan", "Harvest outlook"), ("go_outlook", "Reports")):
        at.button(key=btn).click().run()
        _ok(at)
        assert f"<div class='hp-title'>{nxt}</div>" in _md(at), btn


@pytest.mark.parametrize("n", [2, 3, 4])
def test_zone_count_updates_every_page_and_the_report(app, n):
    import views.nav as nav
    at = app.run()
    _go(at, "zones").run()
    at.segmented_control(key="s_nblocks").set_value(n).run()
    _ok(at)
    for page in ("inspect", "plan", "outlook"):
        _go(at, page).run()
        _ok(at)
    c = nav.ctx()
    zones = set(c.cells_blocks["AREA_1"]["block"])
    assert zones == {f"Zone {chr(65 + i)}" for i in range(n)}
    assert set(at.session_state["last_plan"]["blocks"]["block"]) == zones
    sig, pts = at.session_state["inspection_points"][("AREA_1", n)]
    assert set(pts["block"]) == zones and (pts.groupby("block").size() == 3).all()
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    _ok(at)
    name, pdf = at.session_state["rep_pdf"]
    assert f"_{n}-zones_" in name and name.endswith(".pdf") and pdf[:4] == b"%PDF"


def test_area_selection_persists(app):
    at = app.run()
    at.segmented_control(key="s_area").set_value("AREA_2").run()
    for page in FARMER:
        _go(at, page).run()
        _ok(at)
        assert at.segmented_control(key="s_area").value == "AREA_2"
        assert "Area 2" in _md(at)


def test_inspection_points_stable_and_regenerated(app):
    at = app.run()
    _go(at, "inspect").run()
    _ok(at)
    p1 = at.session_state["inspection_points"][("AREA_1", 3)][1].copy()
    _go(at, "plan").run()
    _go(at, "inspect").run()
    p2 = at.session_state["inspection_points"][("AREA_1", 3)][1]
    assert p1[["x", "y"]].equals(p2[["x", "y"]])
    at.button(key="regen_pts").click().run()
    _ok(at)
    p3 = at.session_state["inspection_points"][("AREA_1", 3)][1]
    assert not p1[["x", "y"]].equals(p3[["x", "y"]]) and len(p3) == 9
    md = _md(at)
    assert "Dig at these points to check root size and readiness before harvest." in md and "Dig at each point" in md
    assert "20 m inside each zone" in md
    assert [r[0] for r in _tab(at, "inspect_points")[1]] == list(p3["point_id"])


def test_inspect_map_has_three_layers_and_point_tooltips(app):
    import json
    at = app.run()
    _go(at, "inspect").run()
    at.toggle(key="show_samples").set_value(True).run()
    _ok(at)
    spec = json.loads(at.get("vega_lite_chart")[0].proto.spec)
    marks = [l["mark"]["type"] for l in spec["layer"]]
    assert marks.index("rect") < marks.index("rule") < marks.index("point")          # yield -> zones -> points
    pts = [l for l in spec["layer"] if l["mark"].get("fill") == "#B3122E"][0]["data"]["values"]
    assert pts[0]["t"] == "A1" and "Latitude" in pts[0]["b"] and "UTM" in pts[0]["d"]
    smp = [l for l in spec["layer"] if l["mark"]["type"] == "point" and l["mark"].get("size") == 45][0]
    assert "Not a new inspection point" in smp["data"]["values"][0]["e"]
    cell = spec["layer"][0]["data"]["values"][0]
    assert cell["t"].startswith("Zone ") and "t/ha" in cell["b"] and "boxes" in cell["c"]
    assert "url" not in json.dumps(spec) and not at.get("deck_gl_json_chart")


def _plan(at):
    return at.session_state["last_plan"]


def test_plan_order_is_by_yield_and_condition_never_reorders(app):
    import views.nav as nav
    at = app.run()
    _go(at, "outlook").run()
    _ok(at)
    st_ = nav.ctx().cells_blocks["AREA_1"].groupby("block").apply(
        lambda g: (g["production_kg"].sum() / g["area_ha"].sum()), include_groups=False)
    assert _plan(at)["order"] == list(st_.sort_values(ascending=False).index) == ["Zone A", "Zone B", "Zone C"]
    assert set(_plan(at)["status"].values()) == {"Not checked"}
    at.segmented_control(key="cond_AREA_1_3_Zone C").set_value("Ready").run()
    at.segmented_control(key="cond_AREA_1_3_Zone B").set_value("Still growing").run()
    _ok(at)
    assert _plan(at)["order"] == ["Zone A", "Zone B", "Zone C"]                         # unchanged
    b = _plan(at)["blocks"].set_index("block")
    assert b.loc["Zone C", "extra_kg_central"] == 0 and b.loc["Zone B", "extra_kg_central"] > 0
    assert b.loc["Zone A", "extra_kg_central"] == 0                                       # Not checked: no estimate


def test_waits_shift_later_zones_and_persist_across_pages(app):
    from datetime import date, timedelta
    at = app.run()
    _go(at, "plan").run()
    at.date_input(key="s_asof").set_value(date(2026, 11, 23)).run()          # a Monday
    _ok(at)
    b0 = _plan(at)["blocks"].set_index("block")
    t0 = _plan(at)["totals"]
    at.number_input(key="w_AREA_1_3_Zone B").set_value(5).run()
    at.number_input(key="w_AREA_1_3_Zone C").set_value(10).run()
    _ok(at)
    b1 = _plan(at)["blocks"].set_index("block")
    t1 = _plan(at)["totals"]
    assert b1.loc["Zone A", "start_date"] == b0.loc["Zone A", "start_date"] == date(2026, 11, 23)
    assert b1.loc["Zone B", "start_date"] >= b1.loc["Zone A", "finish_date"] + timedelta(days=6)
    assert b1.loc["Zone C", "start_date"] >= b1.loc["Zone B", "finish_date"] + timedelta(days=11)
    assert t1["boxes"] == pytest.approx(t0["boxes"]) and t1["working_days"] == pytest.approx(t0["working_days"])
    assert t1["plan_days"] > t0["plan_days"] and t1["finish_date"] > t0["finish_date"]
    assert _plan(at)["waits"] == {"Zone A": 0, "Zone B": 5, "Zone C": 10}
    _go(at, "today").run()
    _go(at, "plan").run()
    _ok(at)
    assert _plan(at)["waits"] == {"Zone A": 0, "Zone B": 5, "Zone C": 10}                # kept between pages
    assert at.number_input(key="w_AREA_1_3_Zone B").value == 5
    assert not [w for w in at.number_input if w.key == "w_AREA_1_3_Zone A"]              # first zone: no wait input
    assert "Starts first" in _md(at)


def test_plan_follows_crew_settings_and_shows_the_two_times(app):
    from datetime import date
    import views.nav as nav
    at = app.run()
    _go(at, "plan").run()
    _ok(at)
    t1 = _plan(at)["totals"]
    at.number_input(key="s_workers").set_value(24).run()
    _ok(at)
    t2 = _plan(at)["totals"]
    assert t2["working_days"] == pytest.approx(t1["working_days"] / 2)
    assert t2["worker_days"] == pytest.approx(t1["worker_days"])
    at.number_input(key="s_boxes_pp").set_value(50.0).run()
    at.number_input(key="s_dpw").set_value(5).run()
    at.date_input(key="s_asof").set_value(date(2026, 12, 5)).run()                 # a Saturday
    _ok(at)
    t3 = _plan(at)["totals"]
    b = _plan(at)["blocks"]
    assert t3["worker_days"] == pytest.approx(t3["boxes"] / 50)
    assert t3["working_days"] == pytest.approx(t3["worker_days"] / 24)
    assert b["start_date"].min() == date(2026, 12, 7)                              # next harvest day (Monday)
    assert all(d.weekday() < 5 for d in b["start_date"]) and all(d.weekday() < 5 for d in b["finish_date"])
    md = _md(at)
    assert "Active harvesting time" in md and "Total calendar duration" in md and "Expected completion" in md
    assert f"{t3['working_days']:,.1f} working days" in md and f"{t3['plan_days']} calendar days" in md
    assert "Total labour required" not in md
    assert not [w for w in at.number_input if w.key == "s_target_days"]
    assert nav.ctx().ops.kg_per_worker_day == 50 * 25 and nav.ctx().cfg.workers == 24


def test_report_uses_the_screen_plan(app):
    import io
    at = app.run()
    _go(at, "plan").run()
    at.number_input(key="s_workers").set_value(18).run()
    at.number_input(key="w_AREA_1_3_Zone B").set_value(7).run()
    _go(at, "outlook").run()
    at.segmented_control(key="cond_AREA_1_3_Zone C").set_value("Still growing").run()
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    _ok(at)
    name, pdf = at.session_state["rep_pdf"]
    try:
        from pypdf import PdfReader
    except ImportError:
        pytest.skip("pypdf not installed")
    text = " ".join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
    sb = _plan(at)["blocks"]
    t = _plan(at)["totals"]
    for _, r in sb.iterrows():
        assert f"{pd.Timestamp(r['start_date']):%a %b %d}" in text
    assert f"{t['plan_days']} calendar days" in text and f"{t['working_days']:.1f}" in text
    assert "Still growing" in text and f"+{t['extra_kg_central'] / 1000:,.1f}" in text      # same as Harvest outlook
    assert "/Subtype /Image" in pdf.decode("latin-1") and b"googleapis" not in pdf
    for gone in ("scenario", "conventional", "progressive", "Demo farm"):
        assert gone.lower() not in text.lower(), gone


def test_plan_page_has_no_calendar_map_or_waiting_table(app):
    at = app.run()
    _go(at, "plan").run()
    _ok(at)
    md = _md(at)
    assert not at.get("vega_lite_chart")                                  # no calendar, no map
    assert not [w for w in at.segmented_control if w.key and w.key.startswith("cond_")]
    assert "Zones that remain in the field" not in md and "Harvest calendar" not in md
    assert not [w for w in at.slider if w.key == "s_growth_cap"]
    assert "Active harvesting time" in md and "Total calendar duration" in md and "Expected completion" in md
    assert at.button(key="go_plan").label == "Next: view harvest outlook"


def test_outlook_map_calendar_and_table_share_one_plan(app):
    import json
    at = app.run()
    _go(at, "plan").run()
    at.number_input(key="w_AREA_1_3_Zone B").set_value(4).run()
    _go(at, "outlook").run()
    _ok(at)
    P = _plan(at)
    specs = [json.loads(e.proto.spec) for e in at.get("vega_lite_chart")]
    assert len(specs) == 2                                                   # map + calendar
    mp = next(s_ for s_ in specs if s_["layer"][0]["mark"]["type"] == "rect")
    cal = next(s_ for s_ in specs if s_ is not mp)
    labels = [l["text"] for lay in mp["layer"] if lay["mark"]["type"] == "text" and lay["encoding"]["text"]["field"]
              == "text" for l in lay["data"]["values"]]
    rows = list(dict.fromkeys(r["label"] for lay in cal["layer"] for r in lay["data"]["values"] if "range_s" in r))
    order = [f"{i + 1}. {z}" for i, z in enumerate(P["order"])]
    assert rows == order and sorted(set(labels)) == sorted(order)          # same order on map and calendar
    zr = {r["zone"]: r for lay in cal["layer"] for r in lay["data"]["values"] if "range_s" in r}
    for _, r in P["blocks"].iterrows():
        assert zr[r["block"]]["start_iso"] == str(r["start_date"])           # dates straight from the engine
        assert zr[r["block"]]["wait"] == int(r["wait_before"])
    assert zr["Zone B"]["wait"] == 4
    gaps = {r["g0"][:10] for lay in cal["layer"] for r in lay["data"]["values"] if "g0" in r}
    from datetime import timedelta
    for z, info in P["calendar"].items():                 # non-harvest days inside each zone = the gaps drawn
        d, expect = info["start"], set()
        while d <= info["finish"]:
            if d not in info["dates"]:
                expect.add(str(d))
            d += timedelta(days=1)
        assert expect <= gaps
        assert not ({str(x) for x in info["dates"]} & gaps)
    md = _md(at)
    assert "Zones that remain in the field" in md
    assert "How this estimate is calculated" in [e.label for e in at.expander]
    assert at.button(key="go_outlook").label == "Next: create the report"


def test_wait_change_updates_outlook_and_condition_never_moves_dates(app):
    at = app.run()
    _go(at, "outlook").run()
    d0 = _plan(at)["blocks"].set_index("block")["start_date"]
    _go(at, "plan").run()
    at.number_input(key="w_AREA_1_3_Zone C").set_value(9).run()
    _go(at, "outlook").run()
    d1 = _plan(at)["blocks"].set_index("block")["start_date"]
    assert d1["Zone C"] > d0["Zone C"] and d1["Zone A"] == d0["Zone A"]
    at.segmented_control(key="cond_AREA_1_3_Zone A").set_value("Still growing").run()
    _ok(at)
    d2 = _plan(at)["blocks"].set_index("block")["start_date"]
    assert (d2 == d1).all() and _plan(at)["order"] == ["Zone A", "Zone B", "Zone C"]
    _go(at, "reports").run()
    _go(at, "outlook").run()
    assert _plan(at)["status"]["Zone A"] == "Still growing"                        # kept between pages
    assert at.segmented_control(key="cond_AREA_1_3_Zone A").value == "Still growing"


def test_maps_are_offline_vega_lite_with_no_background_selector(app, monkeypatch):
    """v0.11.0: Google satellite removed. Every map page draws the offline Vega-Lite map; no key, no selector."""
    monkeypatch.delenv("GOOGLE_MAPS_API_KEY", raising=False)
    at = app.run()
    for page in ("today", "zones", "inspect", "outlook"):
        _go(at, page).run()
        _ok(at)
        assert "s_bg" not in at.session_state
        assert not [s for s in at.segmented_control if "Google" in str(s.options)]
        specs = [e.proto.spec for e in at.get("vega_lite_chart")]
        assert specs, page
        for sp in specs:
            assert "googleapis" not in sp and "mapbox" not in sp.lower() and '"url"' not in sp   # data inlined
        assert not [e for e in at.get("iframe") + at.get("unknown") if "googleapis" in str(e.proto)]
        assert "API key" not in _md(at) and "satellite" not in _md(at).lower()


# =========================================================================== research workspace
def test_research_today_is_harvest_next(app, monkeypatch):
    at = _research(app, monkeypatch)
    md = _md(at)
    assert "Today" in md and "What should we do next?" in md
    assert "Harvest next" in md or "Inspect next" in md
    assert "Crop" in md and "Field &amp; crew" in md                  # biological vs operational shown separately
    assert "Demo data." in md                                          # synthetic records always labelled
    assert "Harvest progress" in md and "AREA_2 · North" in md         # demo has harvest recorded before Sep 28


TITLES = {"inspect": "Inspect", "plan": "Harvest plan", "wait": "What if I wait?", "results": "Results",
          "reports": "Reports", "yieldmaps": "Yield maps &amp; zones", "growth": "Growth from test digs",
          "textbook": "Textbook bulking range", "methods": "Data checks &amp; methods", "s_fields": "Fields &amp; map",
          "s_digs": "Test digs &amp; targets", "s_crew": "Crew &amp; equipment",
          "s_weather": "Weather &amp; field access", "s_records": "Harvest records"}


@pytest.mark.parametrize("page", list(TITLES))
def test_every_research_page_renders(app, page, monkeypatch):
    at = _research(app, monkeypatch)
    _go(at, page).run()
    _ok(at)
    assert f"<div class='hp-title'>{TITLES[page]}</div>" in _md(at)


def test_research_wait_page_labels_evidence(app, monkeypatch):
    at = _research(app, monkeypatch)
    _go(at, "wait").run()
    _ok(at)
    md = _md(at)
    assert "What if I wait?" in md
    assert "Not modelled" in md
    assert "Start now" in md


def test_research_settings_persist_across_pages(app, monkeypatch):
    at = _research(app, monkeypatch)
    _go(at, "s_crew").run()
    _ok(at)
    at.number_input(key="s_workers").set_value(30).run()
    _ok(at)
    at.number_input(key="s_diggers").set_value(1).run()
    _ok(at)
    _go(at, "plan").run()
    _ok(at)
    assert at.session_state["s_workers"] == 30
    assert "30 people" in _md(at)


def test_research_record_plan_writes_log(app, tmp_path, monkeypatch):
    at = _research(app, monkeypatch)
    _go(at, "plan").run()
    _ok(at)
    at.button(key="rec_plan").click().run()
    _ok(at)
    assert (tmp_path / "decision_log.csv").exists()


def test_research_without_records_nothing_is_harvested(app, monkeypatch):
    at = _research(app, monkeypatch)
    _go(at, "s_records").run()
    at.segmented_control(key="s_act_src").set_value("None").run()
    _ok(at)
    _go(at, "today").run()
    _ok(at)
    assert "No harvest recorded before this date." in _md(at)
