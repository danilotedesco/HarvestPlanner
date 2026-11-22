"""v0.10.0: growth horizon, PDF image proportions, calendar data (v0.11.0: offline-map checks replace Google)."""
import io
import json
import os
from datetime import date

import numpy as np
import pytest

from harvestplanner import sequence as Q
from harvestplanner import zones as Z
from harvestplanner.bulking import G_PER_PLANT_WEEK_CENTRAL, PLANTS_PER_ACRE_LOW, kg_ha_day
from harvestplanner.geo import to_lonlat
from harvestplanner.io import load_demo_fields
from harvestplanner.units import ACRE_PER_HA

MON = date(2026, 11, 23)
ORDER = ["Zone A", "Zone B", "Zone C"]


@pytest.fixture(scope="module")
def field():
    return load_demo_fields("kg/ha")["AREA_1"]


@pytest.fixture(scope="module")
def cells(field):
    c = field.cells.copy()
    c["block"] = Z.yield_blocks(c, 3).str.replace("Block ", "Zone ").to_numpy()
    return c


def crew():
    return Q.Crew(workers=12, boxes_per_person_day=16, days_per_week=6, start=MON)


# --------------------------------------------------------------------------- growth
def test_central_rate_and_unit_conversion():
    plants_ha = PLANTS_PER_ACRE_LOW * ACRE_PER_HA                    # plants per acre -> per hectare
    assert plants_ha == pytest.approx(26_365, rel=1e-3)
    rate = G_PER_PLANT_WEEK_CENTRAL / 1000 * plants_ha / 7           # g/plant/week -> kg/ha/day
    assert rate == pytest.approx(kg_ha_day(33, 10_670)) == pytest.approx(Q.TEXTBOOK_KG_HA_DAY["central"])
    assert rate == pytest.approx(124.3, abs=0.1)


def test_horizon_is_fixed_documented_and_used(cells):
    assert Q.GROWTH_HORIZON_DAYS == 21
    import inspect
    src = inspect.getsource(Q)
    assert "PROJECT-SELECTED COMPUTATIONAL LIMIT" in src and "not a crop-growth" in src
    p = Q.plan(cells, crew(), ORDER, {z: Q.GROWING for z in ORDER}, wait_after_previous={"Zone B": 5})
    assert p is not None
    hc = p["cells"]
    for z, r in p["blocks"].set_index("block").iterrows():
        m = hc["block"] == z
        w = hc.loc[m, "wait_days"].to_numpy()
        a = hc.loc[m, "area_ha"].to_numpy()
        expect = (Q.TEXTBOOK_KG_HA_DAY["central"] * a * np.minimum(w, 21)).sum()
        assert r["extra_kg_central"] == pytest.approx(expect)              # result = the actual calculation window
        assert r["growth_days"] == pytest.approx(np.average(np.minimum(w, 21), weights=a))
        assert r["share_beyond_horizon"] == pytest.approx(a[w > 21].sum() / a.sum())
    # a longer wait cannot raise growth for cells already counted to the horizon
    q = Q.plan(cells, crew(), ORDER, {z: Q.GROWING for z in ORDER}, wait_after_previous={"Zone B": 60})
    b5, b60 = p["blocks"].set_index("block"), q["blocks"].set_index("block")
    assert b60.loc["Zone B", "share_beyond_horizon"] == 1.0
    assert b60.loc["Zone B", "extra_kg_central"] == pytest.approx(
        Q.TEXTBOOK_KG_HA_DAY["central"] * b60.loc["Zone B", "area_ha"] * 21)
    assert b60.loc["Zone B", "extra_kg_central"] >= b5.loc["Zone B", "extra_kg_central"]


def test_no_growth_for_ready_or_not_checked_and_never_in_the_work(cells):
    p = Q.plan(cells, crew(), ORDER, {"Zone A": Q.READY, "Zone B": Q.NOT_CHECKED, "Zone C": Q.GROWING},
               wait_after_previous={"Zone B": 3, "Zone C": 3})
    b = p["blocks"].set_index("block")
    assert b.loc["Zone A", "extra_kg_central"] == 0 and b.loc["Zone B", "extra_kg_central"] == 0
    assert b.loc["Zone C", "extra_kg_central"] > 0
    q = Q.plan(cells, crew(), ORDER, {}, wait_after_previous={"Zone B": 3, "Zone C": 3})
    for k in ("production_kg", "boxes", "worker_days", "working_days", "plan_days"):
        assert p["totals"][k] == pytest.approx(q["totals"][k])


def test_explanation_matches_the_code():
    import inspect
    import views.pages_farmer as pf
    src = inspect.getsource(pf.growth_sources_md)
    for needed in ("G_PER_PLANT_WEEK_CENTRAL", "PLANTS_PER_ACRE_LOW", "TEXTBOOK_KG_HA_DAY", "GROWTH_HORIZON_DAYS",
                   "not a biological limit", "dry or fresh"):
        assert needed in src, needed
    assert "s_growth_cap" not in inspect.getsource(pf)                 # no slider, no hidden setting


# --------------------------------------------------------------------------- calendar data
def test_calendar_rows_come_from_the_engine(cells):
    from views import charts as CH
    p = Q.plan(cells, crew(), ORDER, {}, wait_after_previous={"Zone B": 5, "Zone C": 0})
    cols = {z: c for z, c in zip(ORDER, ("#111111", "#222222", "#333333"))}
    R = CH.calendar_rows(p, cols)
    cal = p["cells"].attrs["calendar"]
    assert [z["zone"] for z in R["zones"]] == ORDER
    for z in R["zones"]:
        assert z["start"].date() == cal[z["zone"]]["start"] and z["finish"].date() == cal[z["zone"]]["finish"]
        assert z["harvest_days"] == len(cal[z["zone"]]["dates"]) and z["color"] == cols[z["zone"]]
    b = R["zones"][1]
    assert b["wait"] == 5 and (b["wait_to"] - b["wait_from"]).days == 5
    assert R["zones"][2]["wait_from"] is None                                 # 0-day wait: no wait bar
    assert len(R["days"]) == sum(len(v["dates"]) for v in cal.values())
    fig = CH.plan_calendar_figure(p, cols)
    assert fig.axes


# --------------------------------------------------------------------------- offline maps (v0.11.0: no Google)
def test_offline_map_layers_align_with_the_field(field, cells):
    import json
    from views import interactive as IX
    from harvestplanner import inspection as I
    pts = I.random_points(cells, ORDER, field.cell_w, field.cell_h, field.epsg, 3, seed=2)
    tips = [IX._tip(t=b, b="x t/ha") for b in cells["block"]]
    spec = IX.map_spec(cells, field.cell_w, field.cell_h, ["#336699"] * len(cells), tips, labels={z: z for z in ORDER},
                       points=IX.points_xy(pts), samples=IX.samples_xy(field))
    txt = json.dumps(spec)
    assert "googleapis" not in txt and "tile" not in txt.lower() and '"url"' not in txt     # nothing downloaded
    assert len(spec["layer"][0]["data"]["values"]) == len(cells)               # one record per map cell
    vals = [v for L in spec["layer"] for v in (L.get("data") or {}).get("values", [])]
    xs = [v["x"] for v in vals if "x" in v]
    assert min(xs) > 5e5 and max(xs) < 6e5                                    # projected UTM metres, true scale
    w, h, xd, yd = IX.map_size(cells, field.cell_w, field.cell_h)
    assert w / h == pytest.approx((xd[1] - xd[0]) / (yd[1] - yd[0]), rel=0.02)   # equal scale on both axes
    assert "#336699" in txt and "x t/ha" in txt and all(p in txt for p in pts["point_id"])
    assert cells["cx"].between(5e5, 6e5).all() and cells["cy"].between(7.5e6, 7.6e6).all()


def test_google_integration_removed_and_no_key_in_source():
    root = os.path.dirname(os.path.dirname(__file__))
    assert not os.path.exists(os.path.join(root, "views", "gmap.py"))
    for dp, _, fs in os.walk(root):
        if any(x in dp for x in (".venv", "__pycache__", ".git", "legacy")):
            continue
        for fn in fs:
            if fn.endswith((".py", ".js", ".toml", ".json", ".md")):
                txt = open(os.path.join(dp, fn), encoding="utf-8", errors="ignore").read()
                assert not __import__("re").search(r"AIza[0-9A-Za-z_\-]{30,}", txt), fn   # no Google key committed
                if fn.endswith(".py") and "tests" not in dp:
                    assert "maps.googleapis.com" not in txt and "GOOGLE_MAPS_API_KEY" not in txt, fn
    assert not os.path.exists(os.path.join(root, ".streamlit", "secrets.toml"))


def test_pdf_never_uses_external_imagery():
    import inspect
    import views.pages_farmer as pf
    from harvestplanner import report
    for src in (inspect.getsource(pf.plan_pdf), inspect.getsource(pf.report_content), inspect.getsource(report)):
        assert "gmap" not in src and "googleapis" not in src and "GM." not in src and "contextily" not in src


# --------------------------------------------------------------------------- PDF proportions
def test_pdf_images_keep_their_true_proportions():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from harvestplanner.report import _fig_to_image, png_size
    fig, ax = plt.subplots(figsize=(8, 8))               # lots of white space that the tight crop removes
    ax.plot([0, 10], [0, 1])
    ax.set_aspect("equal")
    ax.set_axis_off()
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", pad_inches=0.04, facecolor="white")
    w, h = png_size(buf.getvalue())
    img = _fig_to_image(fig, 5.0)
    assert img.drawHeight / img.drawWidth == pytest.approx(h / w, rel=0.01)
    assert abs(h / w - 1.0) > 0.5                          # the old code would have drawn it square (stretched)
    fig2, ax2 = plt.subplots(figsize=(4, 8))
    ax2.plot([0, 1], [0, 1])
    img2 = _fig_to_image(fig2, 5.0, max_height_in=3.0)
    assert img2.drawHeight == pytest.approx(3.0 * 72) and img2.drawWidth < 5.0 * 72   # shrunk, never stretched


def test_pdf_maps_are_compact_and_north_up(field, cells):
    import views.nav  # noqa: F401
    from types import SimpleNamespace
    from views.fieldmap import pdf_figure
    ctx = SimpleNamespace(fields={"AREA_1": field}, cells_blocks={"AREA_1": cells})
    fig = pdf_figure(ctx, "AREA_1", ["#336699"] * len(cells), labels={"Zone A": "Zone A"},
                     legend_items=[("x", "#336699")])
    wi, hi = fig.get_size_inches()
    assert wi <= 5.4 + 1e-9 and hi <= 3.1 + 1e-9
    ax = fig.axes[0]
    xr, yr = np.ptp(ax.get_xlim()), np.ptp(ax.get_ylim())
    pos = ax.get_position()
    assert (pos.width * wi) / (pos.height * hi) == pytest.approx(xr / yr, rel=0.02)    # 1 m east = 1 m north
    assert ax.get_xlim()[0] < cells["cx"].min() and ax.get_ylim()[1] > cells["cy"].max()   # x east, y north
