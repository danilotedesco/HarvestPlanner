"""v0.6.0: box-based crew plan, block sequences and waiting blocks, inspection points and exports."""
import io
import json
import zipfile
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd
import pytest

from harvestplanner import inspection as I
from harvestplanner import sequence as Q
from harvestplanner.blocks import band_blocks
from harvestplanner.io import load_demo_fields
from harvestplanner.shapefile_lite import read_dbf, read_prj_epsg, read_shp

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def area1():
    g = load_demo_fields("kg/ha")["AREA_1"]
    c = g.cells.copy()
    c["block"] = band_blocks(c, 3, 90.0).to_numpy()
    return g, c


# --------------------------------------------------------------------------- presentation settings
def test_presentation_defaults_and_locks():
    from harvestplanner.engine import ScenarioConfig
    from views.state import BOX_KG, LOCKED, PRESENTATION
    assert BOX_KG == Q.BOX_KG == 25.0
    assert PRESENTATION["s_workers"] == 12 and PRESENTATION["s_boxes_pp"] == 120.0     # v0.11.0: = 3,000 kg / 25 kg
    assert PRESENTATION["s_boxes_pp"] * BOX_KG == 3000.0                          # farmer planning default
    assert ScenarioConfig().productivity_kg_per_person_day == 400.0                 # legacy reproduction unchanged
    assert LOCKED["s_research"] is False and LOCKED["s_demo"] is False
    assert LOCKED["s_large"] is True and LOCKED["s_static"] is True and LOCKED["s_unit_ok"] is True
    batch = json.loads((ROOT / "config" / "demo_scenario.json").read_text())
    assert (batch["operations"]["workers"], batch["operations"]["kg_per_worker_day"]) == (12, 400.0)


def test_synthetic_sources_need_the_demo_switch(monkeypatch):
    import views.state as vs
    monkeypatch.setattr(vs, "S", lambda k: {"s_demo": False}.get(k))
    assert vs.effective_source("Synthetic demo") == "None"
    assert vs.effective_source("Upload CSV") == "Upload CSV"


def test_four_block_names():
    from harvestplanner.blocks import default_band_names
    assert default_band_names(2) == ["North", "South"]
    assert default_band_names(4) == ["North", "North middle", "South middle", "South"]


# --------------------------------------------------------------------------- boxes, crew, days
def test_box_arithmetic_matches_the_requirements(area1):
    g, c = area1
    crew = Q.Crew(workers=18, boxes_per_person_day=16, start=date(2026, 11, 23))   # a Monday
    st = Q.block_stats(c).set_index("block")
    north = st.loc["North"]
    assert north["boxes"] == pytest.approx(north["production_kg"] / 25)
    assert crew.boxes_per_day == 18 * 16 and crew.kg_per_day == 18 * 16 * 25
    days = north["boxes"] / crew.boxes_per_day                                        # boxes / daily team capacity
    sb = Q.block_schedule(Q.harvest_cells(c, crew, "progressive", ["North", "Middle", "South"]), crew, {})
    assert sb.set_index("block").loc["North", "crew_days"] == pytest.approx(days)
    # the review's example: North 5.34 ha, 159.1 (t) -> at 18 people x 16 boxes it is ~22 days, not 5
    assert north["area_ha"] == pytest.approx(5.34, abs=0.01)
    assert north["production_kg"] / 1000 == pytest.approx(159.1, abs=0.1)
    assert days == pytest.approx(22.1, abs=0.1)
    assert Q.workers_for(north["boxes"], 16, 5) == int(np.ceil(north["boxes"] / (16 * 5)))
    assert Q.workers_for(north["boxes"], 16, 5) == 80


def test_working_dates_skip_days_off():
    d = Q.working_dates(date(2026, 11, 21), 3, 6)            # Saturday start, Sundays off
    assert d == [date(2026, 11, 21), date(2026, 11, 23), date(2026, 11, 24)]
    assert len(Q.working_dates(date(2026, 11, 21), 10, 7)) == 10


def test_progressive_order_puts_scenario_ready_first(area1):
    _, c = area1
    st = Q.block_stats(c)
    assert Q.progressive_order(st, {}) == list(st.sort_values("mean_kg_ha", ascending=False)["block"])
    assert Q.progressive_order(st, {"South": Q.READY})[0] == "South"


def test_both_strategies_do_the_same_work(area1):
    _, c = area1
    crew = Q.Crew(start=date(2026, 11, 23))
    cmp_ = Q.compare(c, crew, ["North", "Middle", "South"], {})
    ta, tb = cmp_["progressive"]["totals"], cmp_["conventional"]["totals"]
    for k in ("area_ha", "production_kg", "boxes", "worker_days", "working_days"):
        assert ta[k] == pytest.approx(tb[k])
    assert ta["production_kg"] == pytest.approx(c["production_kg"].sum())


def test_waiting_growth_and_ready_risk(area1):
    _, c = area1
    crew = Q.Crew(start=date(2026, 11, 23))
    status = {"North": Q.READY}
    sb = Q.block_schedule(Q.harvest_cells(c, crew, "progressive", ["North", "Middle", "South"]), crew, status,
                          growth_cap_days=1000).set_index("block")
    assert sb.loc["North", "extra_kg_central"] == 0 and sb.loc["North", "ready_days_in_ground"] > 0
    # still-growing: textbook rate x area x days waited (no cap)
    hc = Q.harvest_cells(c, crew, "progressive", ["North", "Middle", "South"])
    m = hc[hc["block"] == "Middle"]
    assert sb.loc["Middle", "extra_kg_central"] == pytest.approx(
        (Q.TEXTBOOK_KG_HA_DAY["central"] * m["area_ha"] * m["wait_days"]).sum())
    assert sb.loc["South", "wait_days"] > sb.loc["Middle", "wait_days"] > sb.loc["North", "wait_days"]
    capped = Q.block_schedule(hc, crew, status, growth_cap_days=10).set_index("block")
    assert capped.loc["South", "extra_kg_central"] <= Q.TEXTBOOK_KG_HA_DAY["central"] * capped.loc["South", "area_ha"] * 10 + 1e-6


def test_order_matters_only_through_waiting(area1):
    """A Ready block harvested last waits longest; harvested first it waits least."""
    _, c = area1
    crew = Q.Crew(start=date(2026, 11, 23))
    st = {"South": Q.READY}
    first = Q.compare(c, crew, ["South", "North", "Middle"], st)["progressive"]["totals"]
    last = Q.compare(c, crew, ["North", "Middle", "South"], st)["progressive"]["totals"]
    assert first["ready_mean_days_in_ground"] < last["ready_mean_days_in_ground"]
    assert first["extra_kg_central"] >= last["extra_kg_central"]


def test_conventional_start_edge(area1):
    _, c = area1
    crew = Q.Crew(start=date(2026, 11, 23))
    near = Q.block_schedule(Q.harvest_cells(c, crew, "conventional"), crew, {})
    far = Q.block_schedule(Q.harvest_cells(c, crew, "conventional", far_side=True), crew, {})
    assert near["block"].iat[0] == "North" and far["block"].iat[0] == "South"


# --------------------------------------------------------------------------- inspection points
def test_points_inside_their_blocks_and_reproducible(area1):
    g, c = area1
    p = I.random_points(c, ["Middle", "South"], g.cell_w, g.cell_h, g.epsg, 3, seed=5)
    assert list(p.groupby("block").size()) == [3, 3] and "North" not in set(p["block"])
    for r in p.itertuples():
        sub = c[c["block"] == r.block]
        inside = ((sub["cx"] - r.x).abs() <= g.cell_w / 2) & ((sub["cy"] - r.y).abs() <= g.cell_h / 2)
        assert inside.any(), r.point_id
    assert p.equals(I.random_points(c, ["Middle", "South"], g.cell_w, g.cell_h, g.epsg, 3, seed=5))
    assert not p.equals(I.random_points(c, ["Middle", "South"], g.cell_w, g.cell_h, g.epsg, 3, seed=6))
    assert list(p["point_id"]) == ["M1", "M2", "M3", "S1", "S2", "S3"]
    assert I.random_points(c, [], g.cell_w, g.cell_h, g.epsg).empty


def test_kml_points_match(area1):
    g, c = area1
    p = I.random_points(c, ["North"], g.cell_w, g.cell_h, g.epsg, 3, seed=1)
    root = ET.fromstring(I.to_kml(p, "test"))
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    pms = root.findall(".//k:Placemark", ns)
    assert len(pms) == 3
    lon, lat, _ = map(float, pms[0].find(".//k:coordinates", ns).text.split(","))
    assert lon == pytest.approx(p["lon"].iat[0], abs=1e-6) and lat == pytest.approx(p["lat"].iat[0], abs=1e-6)


def test_shapefile_zip_round_trip(area1, tmp_path):
    g, c = area1
    p = I.random_points(c, ["North", "South"], g.cell_w, g.cell_h, g.epsg, 3, seed=2)
    z = zipfile.ZipFile(io.BytesIO(I.to_shapefile_zip(p, "pts")))
    assert sorted(z.namelist()) == ["pts.cpg", "pts.dbf", "pts.prj", "pts.shp", "pts.shx"]
    z.extractall(tmp_path)
    shape_type, geoms = read_shp(tmp_path / "pts.shp")
    assert shape_type == 1 and len(geoms) == 6
    d = read_dbf(tmp_path / "pts.dbf")
    assert list(d["POINT_ID"]) == list(p["point_id"]) and list(d["BLOCK"]) == list(p["block"])
    assert d["LON"].to_numpy() == pytest.approx(p["lon"].to_numpy(), abs=1e-7)
    assert d["UTM_X"].to_numpy() == pytest.approx(p["x"].to_numpy(), abs=0.01)
    assert read_prj_epsg(tmp_path / "pts.prj") == 4326


# --------------------------------------------------------------------------- yield classes and report
def test_class_production_reconciles(area1):
    g, c = area1
    from views import theme as T
    assert [T.class_name(k, 4) for k in (1, 2, 3, 4)] == ["Low", "Medium", "High", "Very high"]
    from harvestplanner.engine import classify_yield_quantiles
    q = classify_yield_quantiles(g.cells.copy(), 4)
    by = q.groupby("yield_class_num").agg(kg=("production_kg", "sum"), n=("cell_id", "size"))
    assert by["kg"].sum() == pytest.approx(g.production_kg)                  # classes add up to the area total
    assert len(by) == 4 and by["n"].max() - by["n"].min() <= 1               # quarters of the cells


def test_simple_report_is_a_pdf():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from harvestplanner.report import build_simple_report
    fig, ax = plt.subplots()
    ax.plot([0, 1], [0, 1])
    pdf = build_simple_report("Area 1", "Farmer report", "test", [
        ("h", "Next"), ("fig", fig, 5.0), ("nums", [("Area", "5 ha", "left")]),
        ("table", [["a", "b"], ["1", "2"]], [2, 2]), ("note", "n"), ("small", "s"), ("p", "p")])
    assert pdf[:4] == b"%PDF" and len(pdf) > 2000
