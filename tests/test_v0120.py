"""v0.12.0: UX/UI refinements from docs/UX_UI_AUDIT_v0.11.0.md - wait steppers, small screens, units, legends,
zone chips on map labels, neutral selected state, wording, local font, one primary action, Reports preview,
PDF pagination. Presentation only: the plan results must not change."""
from __future__ import annotations

import io
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from harvestplanner import __version__
from tests.test_app_smoke import FARMER, _go, _md, _ok, _plan, app  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
WAIT = "w_AREA_1_{n}_{z}"


def _plan_page(at, n=3):
    _go(at, "zones").run()
    at.segmented_control(key="s_nblocks").set_value(n).run()
    _go(at, "plan").run()
    at.date_input(key="s_asof").set_value(date(2026, 11, 23)).run()
    _ok(at)
    return at


def _wait_inputs(at):
    return {e.key: e for e in at.number_input if (e.key or "").startswith("w_")}


# --------------------------------------------------------------------------- waiting-period steppers
@pytest.mark.parametrize("n", [2, 3, 4])
def test_wait_steppers_on_every_zone_after_the_first(app, n):
    at = _plan_page(app.run(), n)
    order = _plan(at)["order"]
    w = _wait_inputs(at)
    assert set(w) == {WAIT.format(n=n, z=z) for z in order[1:]}        # no control for the first zone
    assert WAIT.format(n=n, z=order[0]) not in w
    for e in w.values():
        assert e.min == 0 and e.step == 1 and e.value == 0               # − / + one day, never below 0
        assert e.proto.label == "Wait (days)"
    assert "Starts first" in _md(at)


def test_plus_and_minus_change_the_whole_plan(app):
    at = _plan_page(app.run(), 3)
    z = _plan(at)["order"]
    k = WAIT.format(n=3, z=z[1])
    base = _plan(at)
    at.number_input(key=k).increment().run()                            # +1 day
    _ok(at)
    p1 = _plan(at)
    assert p1["waits"][z[1]] == 1
    assert p1["blocks"].set_index("block").loc[z[1], "start_date"] > base["blocks"].set_index("block").loc[z[1], "start_date"]
    assert p1["totals"]["wait_total"] == base["totals"]["wait_total"] + 1
    for _ in range(4):
        at.number_input(key=k).increment().run()
    assert _plan(at)["waits"][z[1]] == 5
    at.number_input(key=k).decrement().run()                            # −1 day
    p4 = _plan(at)
    assert p4["waits"][z[1]] == 4 and p4["totals"]["wait_total"] == 4
    assert p4["totals"]["boxes"] == pytest.approx(base["totals"]["boxes"])        # production never changes
    assert p4["totals"]["working_days"] == pytest.approx(base["totals"]["working_days"])
    # the same values reach the outlook (calendar, growth) and the report
    _go(at, "outlook").run()
    at.segmented_control(key=f"cond_AREA_1_3_{z[1]}").set_value("Still growing").run()
    _ok(at)
    cal = [json.loads(e.proto.spec) for e in at.get("vega_lite_chart")][1]
    assert "wait 4 d" in json.dumps(cal)
    grown = _plan(at)["blocks"].set_index("block").loc[z[1], "extra_kg_central"]
    assert grown > 0
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    _ok(at)
    from pypdf import PdfReader
    text = " ".join(" ".join(p.extract_text().split()) for p in PdfReader(io.BytesIO(at.session_state["rep_pdf"][1])).pages)
    fin = pd.Timestamp(_plan(at)["totals"]["finish_date"])
    assert f"{fin:%a %b %d}" in text and f"+{grown / 1000:,.1f}" in text


def test_wait_cannot_go_below_zero(app):
    at = _plan_page(app.run(), 2)
    k = WAIT.format(n=2, z=_plan(at)["order"][1])
    at.number_input(key=k).set_value(1).run()
    at.number_input(key=k).decrement().run()
    assert at.number_input(key=k).value == 0 and _plan(at)["waits"][_plan(at)["order"][1]] == 0
    assert at.number_input(key=k).min == 0                               # the browser stepper stops at 0


def test_steppers_are_wide_enough_to_show_minus_and_plus():
    """Streamlit hides − / + when a number input is narrower than 7.5 rem (120 px). The wait column gets at
    least 125 px of the schedule's minimum width."""
    import views.pages_farmer as pf
    from views import theme as T
    mw = int(re.search(r"st-key-wide_sched \[data-testid=\"stHorizontalBlock\"\] \{\{ min-width:(\d+)px",
                       Path(T.__file__).read_text()).group(1))
    assert mw * pf.GRID[pf.WAIT_COL] / sum(pf.GRID) >= 125
    assert pf.GRID_HEAD[pf.WAIT_COL].replace("<br>", " ") == "Planned waiting period (days)"


# --------------------------------------------------------------------------- small screens
def test_narrow_screen_rules():
    from views import theme as T
    css = T.css()
    assert f"@media (max-width: {T.NARROW_PX}px)" in css
    assert "st-key-split_" in css and "flex:1 1 100% !important" in css            # maps and panels stack
    assert "overflow-x:auto" in css and "st-key-wide_sched" in css and "st-key-wide_cond" in css
    assert re.search(r"st-key-wide_cond \[data-testid=\"stHorizontalBlock\"\] \{ min-width:(\d+)px", css)
    assert "font-size:22px" in css and "font-size:1" in css                         # no tiny text
    from views.interactive import _TABLE_CSS
    assert "min-width:max-content" in _TABLE_CSS and "text-overflow:ellipsis" not in _TABLE_CSS   # never truncated


def test_every_map_page_uses_the_shared_split_and_map_height():
    import inspect
    import views.pages_farmer as pf
    from views import theme as T
    for fn, name in ((pf.today, "today"), (pf.zones_page, "zones"), (pf.inspect, "inspect"),
                     (pf.outlook, "outlook"), (pf.reports, "reports")):
        assert f'split("{name}"' in inspect.getsource(fn)
    assert "height=560" not in inspect.getsource(pf) and "height=600" not in inspect.getsource(pf)
    assert T.MAP_H == 520 and T.MAP_SPLIT == [6, 5]


# --------------------------------------------------------------------------- units, legends, chips, selection
def test_units_stay_lowercase():
    from views import interactive as IX
    from views import theme as T
    assert "text-transform:none" in IX._TABLE_CSS.split("th{{")[0] + IX._TABLE_CSS        # table headers
    assert ".hp-tab th {{" not in T.css() and "text-transform:none" in T.css()
    import views.pages_farmer as pf
    heads = " ".join(pf.GRID_HEAD)
    assert "(ha)" in heads and "(t/ha)" in heads and "(t)" in heads and "(25 kg)" in heads
    from harvestplanner.report import _summary_grid, _pro_styles
    t = _summary_grid([("Total boxes (25 kg)", "1", "x")], _pro_styles())
    assert "TOTAL BOXES (25 kg)" in t._cellvalues[0][0].text


def test_legends_match_the_map_symbols(app):
    at = app.run()
    _go(at, "zones").run()
    md = _md(at)
    assert "class='sw line'" in md and "Zone boundary" in md                   # white line with a dark edge
    _go(at, "inspect").run()
    at.toggle(key="show_samples").set_value(True).run()
    _ok(at)
    md = _md(at)
    assert "class='sw ring'" in md and "2018 yield-sampling point" in md and "class='sw dot'" in md   # v0.17.0
    # planned-wait legend only when a wait exists
    _go(at, "outlook").run()
    assert "Planned waiting period" not in _md(at).split("hp-legend")[-1].split("</div>")[0]
    assert "No planned waiting periods" in _md(at)
    _go(at, "plan").run()
    k = WAIT.format(n=3, z=_plan(at)["order"][1])
    at.number_input(key=k).set_value(3).run()
    _go(at, "outlook").run()
    assert "class='sw thin'" in _md(at) and "Planned waiting period" in _md(at)


def test_zone_colour_chips_on_map_labels(app):
    from views import theme as T
    at = app.run()
    _go(at, "zones").run()
    spec = json.loads([e.proto.spec for e in at.get("vega_lite_chart")][0])
    sq = [L for L in spec["layer"] if L["mark"].get("shape") == "square"]
    assert sq, "zone labels need a colour chip"
    cols = {v["text"]: v["fill"] for v in sq[0]["data"]["values"]}
    assert cols == {f"Zone {z}": T.BLOCK_COLORS[i] for i, z in enumerate("ABC")}


def test_zone_labels_avoid_inspection_points(app):
    at = app.run()
    _go(at, "inspect").run()
    spec = json.loads([e.proto.spec for e in at.get("vega_lite_chart")][0])
    pts = [v for L in spec["layer"] if L["mark"].get("type") == "point" and L["mark"].get("size") == 210
           for v in L["data"]["values"]]
    labs = [v for L in spec["layer"] if L["mark"].get("shape") == "square" for v in L["data"]["values"]]
    mpp = (spec["layer"][0]["encoding"]["x"]["scale"]["domain"][1] - spec["layer"][0]["encoding"]["x"]["scale"]["domain"][0]) / spec["width"]
    for lab in labs:
        for p in pts:                    # label box (to the right of the anchor) clear of each point and its label
            w = (len(lab["text"]) * 8.5 + 18) * mpp
            bx = lab["x"] + w / 2 - 12 * mpp
            assert abs(p["x"] - bx) > w / 2 + 16 * mpp or abs(p["y"] + 8 * mpp - lab["y"]) > 27 * mpp, (lab, p)


def test_selected_choices_are_neutral_not_red():
    from views import theme as T
    css = T.css()
    rule = css[css.index('button[data-variant="segmented_control"][aria-checked="true"]'):]
    rule = rule[:rule.index("}}") if "}}" in rule[:200] else rule.index("}")]
    assert T.COLOR["accent"] not in rule and T.COLOR["text"] in rule


# --------------------------------------------------------------------------- wording, header, font
def test_header_shows_step_and_plan_start_not_today(app):
    at = app.run()
    for i, page in enumerate(FARMER, start=6):                           # v0.13.0: after the five research pages
        _go(at, page).run()
        md = _md(at)
        assert f"Step {i} of 11" in md
        assert f"{date.today():%a %b %d, %Y}</span>" not in md.split("hp-title")[0] or page in ("plan", "outlook", "reports")
    _go(at, "plan").run()
    at.date_input(key="s_asof").set_value(date(2026, 11, 23)).run()
    assert "Harvest start Mon Nov 23, 2026" in _md(at)


def test_misleading_wording_removed(app):
    at = app.run()
    _go(at, "inspect").run()
    md = _md(at)
    assert "No test digs have been recorded" not in md and "Dig at these points" in md
    _go(at, "outlook").run()
    assert "does not change the harvest order or the dates" in _md(at).replace("It does not", "does not")
    src = (ROOT / "views" / "pages_farmer.py").read_text()
    assert "Google Earth" not in src


def test_inter_font_served_locally():
    cfg = (ROOT / ".streamlit" / "config.toml").read_text()
    assert "googleapis" not in cfg and "enableStaticServing = true" in cfg
    faces = re.findall(r'url = "app/static/fonts/(Inter-\w+\.woff)"', cfg)
    assert sorted(faces) == ["Inter-Bold.woff", "Inter-Medium.woff", "Inter-Regular.woff", "Inter-SemiBold.woff"]
    for f in faces:
        assert (ROOT / "static" / "fonts" / f).stat().st_size > 50_000
    assert "Open Font License" in (ROOT / "static" / "fonts" / "OFL.txt").read_text()
    from views import theme as T
    assert not hasattr(T, "FONT_URL") and "googleapis" not in T.css()


# --------------------------------------------------------------------------- one primary action, Reports
def _primary(at):
    return [b.proto.label for b in at.button if getattr(b.proto, "type", "") == "primary"]


def test_one_primary_button_per_page(app):
    at = app.run()
    for page in list(FARMER)[:-1]:
        _go(at, page).run()
        assert len(_primary(at)) == 1, (page, _primary(at))
        assert _primary(at)[0].startswith("Next:")


def test_reports_create_then_download_and_stale_warning(app):
    at = app.run()
    _go(at, "reports").run()
    assert _primary(at) == ["Create the harvest plan report (PDF)"]
    assert "appears here after you create it" in _md(at)
    at.button(key="rep_plan").click().run()
    _ok(at)
    assert [b.proto.label for b in at.button if b.key == "rep_plan"] == ["Create again"]
    assert not _primary(at)                                            # Download is now the primary action
    name, pdf = at.session_state["rep_pdf"]
    assert name == "Sweet-Potato-Harvest-Plan_Area-1_3-zones_" + f"{pd.Timestamp(at.session_state['s_asof']):%Y-%m-%d}.pdf"
    assert at.session_state["rep_pages"] >= 4
    try:
        import pypdfium2  # noqa: F401
        assert at.session_state["rep_img"][:8] == b"\x89PNG\r\n\x1a\n"
    except ImportError:
        pass
    _go(at, "plan").run()
    at.number_input(key="s_workers").set_value(8).run()
    _go(at, "reports").run()
    assert "settings have changed" in _md(at)
    assert _primary(at) == ["Create the harvest plan report (PDF)"]


def test_pdf_is_compact_and_legends_match(app):
    at = app.run()
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(at.session_state["rep_pdf"][1]))
    assert len(r.pages) <= 5
    text = " ".join(" ".join(p.extract_text().split()) for p in r.pages)
    assert "Item Value" not in text and "Figure 1 (right)" in text            # key/value list beside Figure 1
    assert f"v{__version__}" in text and "TOTAL BOXES (25 kg)" in text


# --------------------------------------------------------------------------- results unchanged
def test_presentation_changes_do_not_change_results(app):
    """Default plan for Area 1, 3 zones, 12 workers, 120 boxes, 6 days, start Mon Nov 23 2026: same as v0.11.0."""
    at = _plan_page(app.run(), 3)
    t = _plan(at)["totals"]
    assert round(t["boxes"]) == 14239 and t["working_days"] == pytest.approx(14239 / 120 / 12, rel=1e-3)
    assert pd.Timestamp(t["first_start"]) == pd.Timestamp("2026-11-23")
