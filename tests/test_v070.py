"""v0.7.0: yield-based blocks, constrained inspection points, labour arithmetic, no double counting."""
import io
import zipfile
from datetime import date
from xml.etree import ElementTree as ET

import numpy as np
import pandas as pd
import pytest

from harvestplanner import inspection as I
from harvestplanner import sequence as Q
from harvestplanner import zones as Z
from harvestplanner.io import load_demo_fields
from harvestplanner.maps import boundary_segments
from harvestplanner.shapefile_lite import read_dbf, read_prj_epsg, read_shp


@pytest.fixture(scope="module")
def fields():
    return load_demo_fields("kg/ha")


@pytest.fixture(scope="module")
def blocked(fields):
    """{(area, k): cells with a block column}"""
    out = {}
    for f, g in fields.items():
        for k in (2, 3, 4):
            c = g.cells.copy()
            c["block"] = Z.yield_blocks(c, k).to_numpy()
            out[(f, k)] = c
    return out


# --------------------------------------------------------------------------- block delineation
@pytest.mark.parametrize("f", ["AREA_1", "AREA_2"])
@pytest.mark.parametrize("k", [2, 3, 4])
def test_blocks_partition_connected_balanced_and_reconcile(fields, blocked, f, k):
    g, c = fields[f], blocked[(f, k)]
    assert c["block"].notna().all() and len(c) == len(g.cells)                # every cell exactly once
    assert sorted(c["block"].unique()) == [f"Block {chr(65 + i)}" for i in range(k)]
    assert all(Z.check_blocks(c).values())                                     # each block one connected piece
    a = c.groupby("block")["area_ha"].sum()
    share = g.area_ha / k
    assert a.min() >= 0.75 * share - 0.02 and a.max() <= 1.25 * share * 1.05 + 0.02  # reasonably balanced
    assert a.sum() == pytest.approx(g.area_ha)
    assert c.groupby("block")["production_kg"].sum().sum() == pytest.approx(g.production_kg)
    st_ = Q.block_stats(c)
    assert list(st_.sort_values("mean_kg_ha", ascending=False)["block"]) == sorted(st_["block"])   # A = highest yield


def test_blocks_follow_yield_and_are_compact(blocked):
    """Area 1 has a strong yield pattern: blocks must separate it far better than chance, and be compact."""
    c = blocked[("AREA_1", 3)]
    y = c["yield_kg_ha"]
    r2 = 1 - sum(((s - s.mean()) ** 2).sum() for _, s in y.groupby(c["block"])) / ((y - y.mean()) ** 2).sum()
    assert r2 > 0.5
    for b, sub in c.groupby("block"):
        P = len(boundary_segments(sub, 10, 10, None)) * 10
        A = sub["area_m2"].sum()
        assert P * P / (4 * np.pi * A) < 4.5, b                               # no snakes or rings


def test_blocks_deterministic(fields):
    c = fields["AREA_2"].cells
    assert (Z.yield_blocks(c, 3) == Z.yield_blocks(c, 3)).all()


# --------------------------------------------------------------------------- inspection points
def _dist_to_boundary(p, sub, w=10.0, h=10.0):
    return I.distance_to_segments(np.array([p]), np.asarray(boundary_segments(sub, w, h, None), float))[0]


@pytest.mark.parametrize("f", ["AREA_1", "AREA_2"])
@pytest.mark.parametrize("k", [2, 3, 4])
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_points_obey_the_20_m_rules(fields, blocked, f, k, seed):
    g, c = fields[f], blocked[(f, k)]
    blocks = sorted(c["block"].unique())
    p = I.random_points(c, blocks, g.cell_w, g.cell_h, g.epsg, 3, seed=seed)
    assert p.attrs["problems"] == {}
    assert (p.groupby("block").size() == 3).all() and set(p["block"]) == set(blocks)
    field_segs = np.asarray(boundary_segments(c, g.cell_w, g.cell_h, None), float)
    for r in p.itertuples():
        own = c[c["block"] == r.block]
        inside = ((own["cx"] - r.x).abs() <= g.cell_w / 2) & ((own["cy"] - r.y).abs() <= g.cell_h / 2)
        assert inside.any()                                                    # inside its own block
        assert _dist_to_boundary((r.x, r.y), own, g.cell_w, g.cell_h) >= 20 - 1e-9          # 20 m inside block
        assert I.distance_to_segments(np.array([[r.x, r.y]]), field_segs)[0] >= 20 - 1e-9  # 20 m inside field
    for b, q in p.groupby("block"):
        xy = q[["x", "y"]].to_numpy()
        d = np.sqrt(((xy[:, None, :] - xy[None, :, :]) ** 2).sum(-1))
        assert d[np.triu_indices(len(xy), 1)].min() >= 20 - 1e-9              # 20 m apart


def test_regeneration_gives_a_new_valid_set(fields, blocked):
    g, c = fields["AREA_1"], blocked[("AREA_1", 3)]
    b = sorted(c["block"].unique())
    p1 = I.random_points(c, b, g.cell_w, g.cell_h, g.epsg, 3, seed=11)
    p2 = I.random_points(c, b, g.cell_w, g.cell_h, g.epsg, 3, seed=12)
    assert not np.allclose(p1[["x", "y"]].to_numpy(), p2[["x", "y"]].to_numpy())
    assert p2.attrs["problems"] == {} and len(p2) == 9


def test_too_small_block_is_reported_not_faked(fields):
    """A 40 m wide strip cannot hold points 20 m from both edges and 20 m apart: report, never fake."""
    g = fields["AREA_1"]
    c = g.cells.copy()
    x0 = c["cx"].min()
    c["block"] = np.where(c["cx"] < x0 + 40, "Block Z", "Block Y")
    p = I.random_points(c, ["Block Z"], g.cell_w, g.cell_h, g.epsg, 3, seed=1)
    assert "Block Z" in p.attrs["problems"] and p.attrs["problems"]["Block Z"] < 3
    assert len(p) == p.attrs["problems"]["Block Z"]


def test_exports_carry_the_same_points_and_crs(fields, blocked, tmp_path):
    g, c = fields["AREA_2"], blocked[("AREA_2", 3)]
    p = I.random_points(c, sorted(c["block"].unique()), g.cell_w, g.cell_h, g.epsg, 3, seed=4)
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    pms = ET.fromstring(I.to_kml(p, "t")).findall(".//k:Placemark", ns)
    assert [pm.find("k:name", ns).text for pm in pms] == list(p["point_id"])
    for pm, r in zip(pms, p.itertuples()):
        lon, lat, _ = map(float, pm.find(".//k:coordinates", ns).text.split(","))
        assert (lon, lat) == pytest.approx((r.lon, r.lat), abs=1e-7)
        assert -23 < lat < -21 and -51 < lon < -50                             # São Paulo state, WGS 84
    zipfile.ZipFile(io.BytesIO(I.to_shapefile_zip(p, "pts"))).extractall(tmp_path)
    assert read_prj_epsg(tmp_path / "pts.prj") == 4326
    st_, geoms = read_shp(tmp_path / "pts.shp")
    d = read_dbf(tmp_path / "pts.dbf")
    assert st_ == 1 and list(d["POINT_ID"]) == list(p["point_id"])
    assert d["UTM_X"].to_numpy() == pytest.approx(p["x"].to_numpy(), abs=0.01)
    assert (d["EPSG"].astype(int) == g.epsg).all()


# --------------------------------------------------------------------------- labour, calendar, growth
def test_person_days_and_working_days(blocked):
    c = blocked[("AREA_1", 3)]
    crew = Q.Crew(workers=12, boxes_per_person_day=50, days_per_week=6, start=date(2026, 11, 23))
    st_ = Q.block_stats(c)
    t = Q.compare(c, crew, list(st_["block"]), {})["progressive"]["totals"]
    assert t["boxes"] == pytest.approx(c["production_kg"].sum() / 25)        # 25 kg per box
    assert t["worker_days"] == pytest.approx(t["boxes"] / 50)                 # person-days = boxes / rate
    assert t["working_days"] == pytest.approx(t["worker_days"] / 12)          # time = person-days / workers
    # the review's worked example: 14,239 boxes / 50 = ~285 person-days; / 12 = ~23.7 days
    assert round(t["boxes"]) == 14239 and round(t["worker_days"]) == 285 and round(t["working_days"], 1) == 23.7


def test_finish_date_respects_days_per_week(blocked):
    c = blocked[("AREA_1", 2)]
    for dpw in (5, 6, 7):
        crew = Q.Crew(workers=12, boxes_per_person_day=16, days_per_week=dpw, start=date(2026, 11, 23))
        hc = Q.harvest_cells(c, crew, "progressive", sorted(c["block"].unique()))
        dates = hc.attrs["dates"]
        assert all(d.weekday() < dpw for d in dates)
        sb = Q.block_schedule(hc, crew, {})
        n = int(np.ceil(sb["end_wd"].max() - 1e-9))
        assert sb["finish_date"].max() == dates[n - 1]


def test_strategies_share_crew_and_production(blocked):
    c = blocked[("AREA_2", 4)]
    crew = Q.Crew(start=date(2026, 11, 23))
    cmp_ = Q.compare(c, crew, sorted(c["block"].unique()), {"Block D": Q.READY})
    a, b = cmp_["conventional"], cmp_["progressive"]
    for k in ("production_kg", "boxes", "worker_days", "working_days", "finish_date"):
        assert a["totals"][k] == b["totals"][k] or a["totals"][k] == pytest.approx(b["totals"][k])
    for name in ("conventional", "progressive"):                              # chart inputs agree with the schedule
        hc, sb = cmp_[name]["cells"], cmp_[name]["blocks"].set_index("block")
        act = Q.daily_activity(hc)
        assert act["kg"].sum() == pytest.approx(c["production_kg"].sum())
        for blk, g in act.groupby("block"):
            assert g["kg"].sum() == pytest.approx(sb.loc[blk, "production_kg"])
            assert g["day"].min() == int(np.floor(sb.loc[blk, "start_wd"] + 1e-9))
            assert g["day"].nunique() == sb.loc[blk, "working_days_active"]


def test_growth_is_a_separate_sensitivity_never_in_boxes_or_time(blocked):
    c = blocked[("AREA_1", 3)]
    crew = Q.Crew(start=date(2026, 11, 23))
    o = sorted(c["block"].unique())
    grow = Q.compare(c, crew, o, {}, growth_cap_days=60)["progressive"]
    ready = Q.compare(c, crew, o, {b: Q.READY for b in o}, growth_cap_days=60)["progressive"]
    for k in ("production_kg", "boxes", "worker_days", "working_days"):     # growth never changes the work
        assert grow["totals"][k] == pytest.approx(ready["totals"][k])
    assert ready["totals"]["extra_kg_central"] == 0
    assert 0 < grow["totals"]["extra_kg_low"] < grow["totals"]["extra_kg_central"] < grow["totals"]["extra_kg_high"]
    for b, r in grow["blocks"].set_index("block").iterrows():
        assert r["boxes"] == pytest.approx(r["production_kg"] / 25)           # boxes from the estimate only


def test_report_content_matches_the_screens(monkeypatch):
    """The PDF is built from report_content(), which calls the same functions as the pages (v0.9.0)."""
    import views.pages_farmer as pf
    import inspect
    assert "report_content(c, f)" in inspect.getsource(pf.plan_pdf)
    src = inspect.getsource(pf.report_content)
    for fn in ("stats", "order", "crew", "run_plan", "inspection_points", "class_table", "plan_waits"):
        assert f"{fn}(c, f" in src or f"{fn}(c)" in src, fn
