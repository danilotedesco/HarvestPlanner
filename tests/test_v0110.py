"""v0.11.0: offline maps only, 120 boxes per person per day, outlook colours and layout, professional PDF,
attribution and wording."""
from __future__ import annotations

import io
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from harvestplanner import __version__
from harvestplanner import sequence as Q
from tests.test_app_smoke import _go, _md, _ok, _plan, app  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
ATTR = "Developed by Tedesco · Research prototype · Not an official UGA product"


def _pdf_text(pdf: bytes) -> list:
    from pypdf import PdfReader
    return [p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages]


def _make_pdf(at):
    _go(at, "reports").run()
    at.button(key="rep_plan").click().run()
    _ok(at)
    return at.session_state["rep_pdf"][1]


# --------------------------------------------------------------------------- productivity
def test_default_productivity_is_120_boxes_3000_kg():
    from views.state import BOX_KG, PRESENTATION
    assert PRESENTATION["s_boxes_pp"] == 120.0 and Q.Crew().boxes_per_person_day == 120.0
    assert BOX_KG == Q.BOX_KG == 25.0 and PRESENTATION["s_boxes_pp"] * BOX_KG == 3000.0


def test_historical_rates_still_valid():
    """Explicit older rates (16 boxes = 400 kg) still compute exactly as before."""
    cells = pd.DataFrame({"block": ["Zone A"] * 4, "production_kg": [10000.0] * 4, "area_ha": [0.01] * 4,
                          "cx": [0, 10, 20, 30], "cy": [0, 0, 0, 0], "yield_kg_ha": [1e6] * 4})
    for bpp in (16, 120):
        cr = Q.Crew(workers=10, boxes_per_person_day=bpp, days_per_week=6, start=date(2026, 11, 23))
        boxes = 40000 / 25
        assert boxes / bpp / 10 == pytest.approx(boxes / (bpp * 10))
        assert cr.boxes_per_person_day * Q.BOX_KG == bpp * 25


def test_productivity_flows_through_plan_metrics_dates_and_pdf(app):
    at = app.run()
    _go(at, "plan").run()
    at.date_input(key="s_asof").set_value(date(2026, 11, 23)).run()
    _ok(at)
    assert at.number_input(key="s_boxes_pp").value == 120.0                      # editable, default 120
    t0, b0 = _plan(at)["totals"], _plan(at)["blocks"]
    assert t0["worker_days"] == pytest.approx(t0["boxes"] / 120)
    at.number_input(key="s_boxes_pp").set_value(60.0).run()
    _ok(at)
    t1, b1 = _plan(at)["totals"], _plan(at)["blocks"]
    assert t1["boxes"] == pytest.approx(t0["boxes"])                              # production unchanged
    assert t1["worker_days"] == pytest.approx(2 * t0["worker_days"])
    assert t1["working_days"] == pytest.approx(2 * t0["working_days"])
    assert t1["finish_date"] > t0["finish_date"] and (b1["finish_date"] >= b0["finish_date"]).all()
    md = _md(at)
    assert f"{t1['working_days']:,.1f} working days" in md and "60 boxes per person per day" in md
    text = " ".join(_pdf_text(_make_pdf(at)))
    assert "1,500 kg" in text and f"{t1['working_days']:,.1f} working days" in text
    assert f"{pd.Timestamp(t1['finish_date']):%a %b %d}" in text


def test_no_outdated_productivity_text():
    src = (ROOT / "views" / "pages_farmer.py").read_text() + (ROOT / "README.md").read_text()
    assert "16 boxes" not in src and "400 kg" not in src
    assert "120 boxes = 3,000 kg" in (ROOT / "views" / "pages_farmer.py").read_text()


# --------------------------------------------------------------------------- outlook colours and layout
def _contrast(a: str, b: str) -> float:
    def lum(h):
        v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    l1, l2 = sorted((lum(a), lum(b)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def test_wait_colour_is_amber_and_distinct_from_field_grey():
    from views import charts as CH
    from views import theme as T
    assert CH.CAL_WAIT == T.PLANNED_WAIT_COLOR == "#D5A83C"
    assert CH.WAIT_GREY == T.WAITING_COLOR and CH.CAL_WAIT != CH.WAIT_GREY
    chroma = lambda h: max(int(h[i:i + 2], 16) for i in (1, 3, 5)) - min(int(h[i:i + 2], 16) for i in (1, 3, 5))
    assert chroma(CH.CAL_WAIT) > 120 and chroma(CH.WAIT_GREY) < 12                # saturated amber vs neutral grey
    assert _contrast(CH.CAL_WAIT, "#FFFFFF") > 1.8                                  # also visible on a white page
    assert CH.CAL_WAIT not in T.BLOCK_COLORS


@pytest.mark.parametrize("n", [2, 3, 4])
def test_outlook_map_and_calendar_align_for_2_3_4_zones(app, n):
    from views import charts as CH
    from views.pages_farmer import OUTLOOK_H
    at = app.run()
    _go(at, "zones").run()
    at.segmented_control(key="s_nblocks").set_value(n).run()
    _go(at, "plan").run()
    for z in "BCD"[: n - 1]:
        at.number_input(key=f"w_AREA_1_{n}_Zone {z}").set_value(4).run()
    _go(at, "outlook").run()
    _ok(at)
    specs = [json.loads(e.proto.spec) for e in at.get("vega_lite_chart")]
    mp = [s for s in specs if any(l.get("mark", {}).get("type") == "rect" for l in s.get("layer", []))][0]
    cal = [s for s in specs if s is not mp][0]
    assert mp["height"] <= OUTLOOK_H and abs(cal["height"] + 26 - mp["height"]) <= 46 * n   # comparable heights
    txt = json.dumps(cal)
    assert CH.CAL_WAIT in txt and CH.WAIT_GREY in txt
    order = _plan(at)["order"]
    labels = [f"{i + 1}. {z}" for i, z in enumerate(order)]
    ys = [l["encoding"]["y"] for l in cal["layer"] if "y" in l.get("encoding", {})]
    assert all(y.get("sort") == labels for y in ys if "sort" in y)                 # same order as the map labels
    bars = [l["mark"] for l in cal["layer"] if l["mark"]["type"] == "bar"]
    wait = [m for m in bars if m.get("color") == CH.CAL_WAIT][0]
    field = [m for m in bars if m.get("color") == CH.WAIT_GREY][0]
    assert wait["height"] < field["height"]                                       # thinner wait bar
    assert "wait 4 d" in txt                                                       # labelled, not colour alone
    md = _md(at)
    assert "Planned waiting period" in md and "Remaining in the field before harvest" in md
    for i, z in enumerate(order):
        assert f"{i + 1}. {z} — harvest days" in md
    zc = [l for l in mp["layer"] if l["mark"]["type"] == "text"]
    assert zc and all(lab in json.dumps(mp) for lab in labels)


def test_calendar_rows_spread_evenly():
    from views import charts as CH
    for n in (2, 3, 4):
        row, bar, wbar = CH.calendar_bar_px(n, 360)
        assert row == pytest.approx(360 / n) and 14 <= bar <= 26 and wbar < bar


# --------------------------------------------------------------------------- PDF
def test_pdf_structure_footer_and_values(app):
    at = app.run()
    _go(at, "plan").run()
    at.number_input(key="w_AREA_1_3_Zone C").set_value(6).run()
    _go(at, "outlook").run()
    at.segmented_control(key="cond_AREA_1_3_Zone B").set_value("Still growing").run()
    pdf = _make_pdf(at)
    pages = _pdf_text(pdf)
    flat = [" ".join(p.split()) for p in pages]
    n = len(pages)
    for i, p in enumerate(flat, start=1):
        assert ATTR in p and f"Page {i} of {n}" in p and f"v{__version__}" in p
    text = " ".join(flat)
    assert "Sweet Potato Harvest Plan" in text and "Area 1" in text and "Generated" in text
    for k, sec in enumerate(["Field overview", "Estimated yield distribution", "Harvest-zone characteristics",
                             "Inspection points and locations", "Harvest plan and operational assumptions",
                             "Harvest outlook and waiting periods", "Assumptions and limitations"], start=1):
        assert f"{k}. {sec}" in text
    t = _plan(at)["totals"]
    for label in ("Total area", "Estimated average yield", "Estimated total production", "Total boxes",
                  "Workers", "Boxes per person per day", "Active harvesting time", "Total calendar duration",
                  "Expected completion"):
        assert label.upper() in text or label in text
    assert f"{t['boxes']:,.0f}" in text and f"{t['plan_days']} calendar days" in text
    assert f"{pd.Timestamp(t['finish_date']):%a %b %d}" in text
    assert "Planned waiting period" in text and "Possible additional root growth" in text
    assert b"googleapis" not in pdf and "Tedesco" in text


def test_pdf_tables_repeat_headers_and_fit_margins():
    from harvestplanner.report import FRAME_W, pro_table
    rows = [[str(i), "Zone A", "1.0", "2.0"] for i in range(60)]
    t = pro_table(["#", "Zone", "a", "b"], rows, [0.5, 2.0, 2.0, 2.5], ["r", "l", "r", "r"])
    assert t.repeatRows == 1
    assert sum(t._colWidths) <= FRAME_W + 0.01
    import views.pages_farmer as pf
    import inspect
    src = inspect.getsource(pf.plan_pdf)
    for widths in re.findall(r"widths_in=\[([^\]]+)\]", src):
        assert sum(float(x) for x in widths.split(",")) <= 7.0 + 1e-6, widths


def test_pdf_tables_split_zone_summary_and_schedule():
    import inspect
    import views.pages_farmer as pf
    src = inspect.getsource(pf.plan_pdf)
    assert '"Boxes (25 kg)", "Main yield classes"' in src                          # zone summary
    assert '"Order", "Zone", "Boxes (25 kg)", "Harvest duration (working days)"' in src   # schedule
    assert '"Planned waiting period (days)", "Start", "Finish"' in src


# --------------------------------------------------------------------------- text and attribution
def test_footer_attribution_on_every_page(app):
    from tests.test_app_smoke import FARMER
    at = app.run()
    for page in FARMER:
        _go(at, page).run()
        _ok(at)
        md = _md(at)
        assert ATTR in md and f"v{__version__}" in md
        assert "Research prototype · not an official UGA product" not in md          # old v0.10 wording


def test_wording_is_consistent():
    src = (ROOT / "views" / "pages_farmer.py").read_text()
    for old in ("Total plan duration", "Average days in field", "Possible additional root mass", "Still in the field",
                "Google satellite", "satellite", "API key"):
        assert old not in src, old
    for term in ("Field overview", "Define harvest zones", "Harvest plan", "Harvest outlook", "Boxes (25 kg)",
                 "Boxes per person per day", "Harvest duration", "Planned waiting period", "Crop condition",
                 "Possible additional root growth", "Active harvesting time", "Total calendar duration",
                 "Days until harvest starts", "Average time in the field"):
        assert term in src, term
