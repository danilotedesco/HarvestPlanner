"""v0.8.0: harvest zones, harvest scenarios, interactive maps / charts / tables, growth kept separate."""
from datetime import date

import numpy as np
import pandas as pd
import pytest

from harvestplanner import inspection as I
from harvestplanner import sequence as Q
from harvestplanner import zones as Z
from harvestplanner.io import load_demo_fields


@pytest.fixture(scope="module")
def fields():
    return load_demo_fields("kg/ha")


@pytest.fixture(scope="module")
def zoned(fields):
    out = {}
    for f, g in fields.items():
        for k in (2, 3, 4):
            c = g.cells.copy()
            c["block"] = Z.yield_blocks(c, k).str.replace("Block ", "Zone ").to_numpy()
            out[(f, k)] = c
    return out


CREW = Q.Crew(workers=12, boxes_per_person_day=16, days_per_week=6, start=date(2026, 11, 23))


# --------------------------------------------------------------------------- plan() = one scenario
def test_plan_equals_the_old_progressive_schedule(zoned):
    c = zoned[("AREA_1", 3)]
    o = ["Zone B", "Zone A", "Zone C"]
    st = {"Zone C": Q.READY}
    p = Q.plan(c, CREW, o, st, 21)
    old = Q.compare(c, CREW, o, st, 21)["progressive"]
    pd.testing.assert_frame_equal(p["blocks"], old["blocks"])
    assert list(p["blocks"]["block"]) == o


@pytest.mark.parametrize("k", [2, 3, 4])
def test_every_order_has_the_same_work(zoned, k):
    import itertools
    c = zoned[("AREA_1", k)]
    zones = sorted(c["block"].unique())
    tots = [Q.plan(c, CREW, list(o), {})["totals"] for o in itertools.permutations(zones)]
    for t in tots[1:]:
        for key in ("production_kg", "boxes", "worker_days", "working_days"):
            assert t[key] == pytest.approx(tots[0][key])
        assert t["finish_date"] == tots[0]["finish_date"]
    assert tots[0]["boxes"] == pytest.approx(c["production_kg"].sum() / 25)


def test_days_until_start_and_days_in_field_are_different_measures(zoned):
    c = zoned[("AREA_1", 3)]
    p = Q.plan(c, CREW, ["Zone A", "Zone B", "Zone C"], {})
    sb, hc = p["blocks"].set_index("block"), p["cells"]
    assert sb.loc["Zone A", "days_to_start"] == 0                           # first zone starts on day 0 ...
    assert sb.loc["Zone A", "wait_days"] > 5                                # ... but its parts still wait
    for z, g in hc.groupby("block"):
        w = np.average(g["wait_days"], weights=g["area_ha"])                # area-weighted time in the field
        assert sb.loc[z, "wait_days"] == pytest.approx(w)
        assert sb.loc[z, "wait_days"] >= sb.loc[z, "days_to_start"]
    assert p["totals"]["mean_days_in_field"] == pytest.approx(np.average(hc["wait_days"], weights=hc["area_ha"]))


def test_order_changes_timing_and_growth_but_not_boxes(zoned):
    c = zoned[("AREA_1", 3)]
    a = Q.plan(c, CREW, ["Zone A", "Zone B", "Zone C"], {}, 60)
    b = Q.plan(c, CREW, ["Zone C", "Zone B", "Zone A"], {}, 60)
    sa, sb = a["blocks"].set_index("block"), b["blocks"].set_index("block")
    assert sa.loc["Zone C", "days_to_start"] > sb.loc["Zone C", "days_to_start"] == 0
    assert (sa["boxes"] == sb.loc[sa.index, "boxes"]).all()
    assert a["totals"]["extra_kg_central"] != pytest.approx(b["totals"]["extra_kg_central"])


def test_growth_cap_is_a_calculation_limit(zoned):
    c = zoned[("AREA_1", 3)]
    o = ["Zone A", "Zone B", "Zone C"]
    t0, t21, t60 = (Q.plan(c, CREW, o, {}, cap)["totals"] for cap in (0, 21, 60))
    assert t0["extra_kg_central"] == 0 < t21["extra_kg_central"] < t60["extra_kg_central"]
    for k in ("boxes", "worker_days", "working_days"):                     # never changes the work
        assert t0[k] == pytest.approx(t60[k])
    hc = Q.plan(c, CREW, o, {}, 21)["cells"]
    rate = Q.TEXTBOOK_KG_HA_DAY["central"]
    assert t21["extra_kg_central"] == pytest.approx((rate * hc["area_ha"] * np.minimum(hc["wait_days"], 21)).sum())


def test_zone_names_and_point_labels(zoned):
    assert I.point_label("Zone A", 2) == "A2" and I.point_label("Block C", 1) == "C1"
    g = load_demo_fields("kg/ha")["AREA_2"]
    c = zoned[("AREA_2", 4)]
    p = I.random_points(c, sorted(c["block"].unique()), g.cell_w, g.cell_h, g.epsg, 3, seed=5)
    assert set(p["point_id"].str[0]) == {"A", "B", "C", "D"} and p.attrs["problems"] == {}


# --------------------------------------------------------------------------- scenario charts & tables
def _results(c):
    return [{"name": "1 · first", "idx": 0, "plan": Q.plan(c, CREW, ["Zone A", "Zone B", "Zone C"], {})},
            {"name": "2 · second", "idx": 1, "plan": Q.plan(c, CREW, ["Zone C", "Zone A", "Zone B"],
                                                             {"Zone C": Q.READY})}]


def test_chart_data_match_the_schedule(zoned):
    from views import charts as CH
    res = _results(zoned[("AREA_1", 3)])
    d = CH.zone_rows(res)
    assert len(d) == 6
    for r in res:
        sb = r["plan"]["blocks"].set_index("block")
        g = d[d["scenario"] == r["name"]].set_index("zone")
        assert (g["days_in_field"] == sb.loc[g.index, "wait_days"]).all()
        assert (g["extra_central_t"] * 1000).to_numpy() == pytest.approx(sb.loc[g.index, "extra_kg_central"].to_numpy())
        assert (g["start"] == pd.to_datetime(sb.loc[g.index, "start_date"])).all()
    assert d.loc[(d["scenario"] == "2 · second") & (d["zone"] == "Zone C"), "extra_central_t"].iloc[0] == 0


def test_charts_render_inline_without_pyarrow_and_with_hover(zoned):
    from views import charts as CH
    from views import interactive as IX
    res = _results(zoned[("AREA_1", 3)])
    for ch in (CH.timeline_chart(res), CH.waiting_chart(res), CH.extra_chart(res)):
        spec = IX.chart_spec(ch)
        assert "data" not in spec and "datasets" not in spec                # nothing for Streamlit to Arrow-encode
        txt = IX.as_json(spec)
        assert '"values"' in txt and '"tooltip"' in txt
    for fig in (CH.timeline_figure(res), CH.waiting_figure(res), CH.extra_figure(res)):   # PDF versions
        assert fig.axes


def test_table_html_sorts_and_explains():
    from views import interactive as IX
    html = IX.table_html([{"label": "Zone"}, {"label": "Boxes", "help": "Production ÷ 25 kg"}],
                         [[IX.cell("<b>Zone A</b>", "Zone A"), IX.cell("7,194", 7194.4)],
                          ["Zone B", IX.cell("3,321", 3321.4)]], foot=["Total", "10,516"])
    assert "data-v=\"7194.4\"" in html and "Production ÷ 25 kg" in html and "<tfoot>" in html
    assert "sort" in html and "col-resize" in html
    assert IX.plain(IX.cell("<b>Zone A</b><br>x", "Zone A")) == "Zone A x"


def test_inline_spec_handles_single_and_concat_charts():
    from views import interactive as IX
    one = {"data": {"values": [{"a": 1}]}, "mark": "bar", "encoding": {}, "width": "container"}
    out = IX._inline(dict(one))
    assert "data" not in out and out["layer"][0]["data"]["values"] == [{"a": 1}] and "width" not in out
    cat = {"data": {"values": [{"a": 1}]}, "vconcat": [{"mark": "bar"}, {"layer": [{"mark": "bar"}]}]}
    out = IX._inline(cat)
    assert all(s["data"]["values"] == [{"a": 1}] for s in out["vconcat"])


def test_field_map_spec_offline_equal_scale_with_tooltips(fields, zoned):
    from views import interactive as IX
    g, c = fields["AREA_1"], zoned[("AREA_1", 3)]
    pts = I.random_points(c, sorted(c["block"].unique()), g.cell_w, g.cell_h, g.epsg, 3, seed=1)
    tips = [IX._tip(t=b, b="x t/ha") for b in c["block"]]
    spec = IX.map_spec(c, g.cell_w, g.cell_h, ["#336699"] * len(c), tips, labels={"Zone A": "Zone A"},
                       points=IX.points_xy(pts), samples=IX.samples_xy(g))
    L = spec["layer"]
    assert L[0]["mark"]["type"] == "rect" and len(L[0]["data"]["values"]) == len(c)
    assert L[0]["params"][0]["bind"] == "scales"                                    # drag / zoom
    xd = L[0]["encoding"]["x"]["scale"]["domain"]
    yd = L[0]["encoding"]["y"]["scale"]["domain"]
    assert spec["width"] / (xd[1] - xd[0]) == pytest.approx(spec["height"] / (yd[1] - yd[0]), rel=0.02)  # 1 m = 1 m
    assert "data" not in spec and "datasets" not in spec                             # inline, no pyarrow
    assert all("tooltip" in l["encoding"] for l in L if l["mark"]["type"] in ("rect", "point"))
    assert [v["t"] for v in IX.points_xy(pts).to_dict("records")] == list(pts["point_id"])
    assert IX.samples_xy(g)["e"].eq("Not a new inspection point").all()


def test_no_profit_or_conventional_wording_in_farmer_code():
    import inspect
    import views.pages_farmer as pf
    src = inspect.getsource(pf)
    for word in ("Conventional", "conventional", "most profitable", "higher profit", "farmer_pdf"):
        assert word not in src.replace("more profitable", ""), word
