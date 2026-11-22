"""v0.4.0: postpone scenarios, start-not-before scheduling, harvested areas, design tokens."""
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from harvestplanner import decision, testdig
from harvestplanner.harvested import block_progress, harvested_cells, harvested_to_date
from tests.test_decision import BLOCKS, SPEC, _inputs, _records

ROOT = Path(__file__).resolve().parent.parent


# --------------------------------------------------------------------------- What if I wait?
@pytest.fixture(scope="module")
def res():
    return decision.decide(_inputs())


def test_postpone_calibrated_source_and_columns(res):
    sc = decision.postpone_scenario(res, "F1", "Ready", (0, 3, 7))
    assert list(sc["delay_days"]) == [0, 3, 7]
    assert sc.attrs["source"] == "calibrated"            # 4 digs -> validated linear fit
    assert (sc["est_kg_ha_lo"] <= sc["est_kg_ha"]).all() and (sc["est_kg_ha"] <= sc["est_kg_ha_hi"]).all()
    assert sc["est_kg_ha"].is_monotonic_increasing        # roots still bulking in the synthetic digs
    assert sc["extra_kg_vs_now"].iat[0] == pytest.approx(0.0)
    assert (sc["start"].diff().dropna() >= pd.Timedelta(days=3)).all()
    assert ((sc["us1_share"] >= 0) & (sc["us1_share"] <= 1)).all()


def test_postpone_never_uses_the_yield_map(res):
    a = decision.postpone_scenario(res, "F1", "Ready", (0, 5))
    inp = _inputs()
    inp.blocks = BLOCKS.assign(mapped_final_kg_ha=1e9)
    b = decision.postpone_scenario(decision.decide(inp), "F1", "Ready", (0, 5))
    np.testing.assert_allclose(a["est_kg_ha"], b["est_kg_ha"])


def test_postpone_undug_block_has_no_estimate(res):
    sc = decision.postpone_scenario(res, "F2", "Undug", (0, 3))
    assert sc.attrs["source"] == "none"
    assert sc["est_kg_ha"].isna().all()


def test_postpone_literature_when_too_few_digs():
    ev = _records({("F1", "Ready"): ([0.70, 0.72], [30, 31], 0.05)}, dates=("2026-09-15", "2026-09-22"))
    blocks = BLOCKS[BLOCKS["block"] == "Ready"]
    inp = decision.DecisionInputs(ev, blocks, pd.Timestamp("2026-09-25"), testdig.ReadinessRules(),
                                  decision.Operations(workers=10, kg_per_worker_day=1000))
    sc = decision.postpone_scenario(decision.decide(inp), "F1", "Ready", (0, 7))
    assert sc.attrs["source"] == "literature"
    lr = sc.attrs["literature_rates"]
    gain = sc["est_kg_ha"].iat[1] - sc["est_kg_ha"].iat[0]
    assert gain == pytest.approx(7 * lr["central"], rel=1e-6)
    days_since_dig = (sc["start"].iat[1] - pd.Timestamp("2026-09-22")).days      # range widens from the last dig
    assert sc["est_kg_ha_hi"].iat[1] - sc["est_kg_ha_lo"].iat[1] == pytest.approx(
        days_since_dig * (lr["high"] - lr["low"]), rel=1e-6)


def test_postpone_delays_the_whole_plan(res):
    first = res.table[res.table["final_action"] == "Harvest candidate"].iloc[0]
    sc = decision.postpone_scenario(res, first["field"], first["block"], (0, 14))
    assert sc["block_finish"].iat[1] > sc["block_finish"].iat[0]
    assert pd.notna(sc["all_finish_shift_days"].iat[1])


def test_schedule_not_before():
    r = decision.decide(_inputs())
    start = pd.Timestamp("2026-09-25")
    key = (r.block_plan["field"].iat[0], r.block_plan["block"].iat[0])
    later = start + pd.Timedelta(days=4)
    cal, plan = decision.schedule_harvest(r.table, r.inputs.ops, start, not_before={key: later})
    rows = cal[(cal["field"] == key[0]) & (cal["block"] == key[1])]
    assert rows["date"].min() >= later


# --------------------------------------------------------------------------- harvested areas
def _cells():
    xs, ys = np.meshgrid(np.arange(10) * 10.0 + 5, np.arange(4) * 10.0 + 5)
    c = pd.DataFrame({"cx": xs.ravel(), "cy": ys.ravel()})
    c["cell_id"] = np.arange(len(c))
    c["area_ha"] = 0.01
    c["field"] = "F"
    c["block"] = np.where(c["cx"] < 50, "West", "East")
    return c


def test_harvested_to_date_excludes_the_planning_day():
    a = pd.DataFrame({"field": "F", "block": "West", "harvest_date": pd.to_datetime(["2026-09-25", "2026-09-26"]),
                      "area_ha": [0.05, 0.05], "total_kg": [100.0, 100.0]})
    assert len(harvested_to_date(a, "2026-09-26")) == 1
    assert harvested_to_date(pd.DataFrame(), "2026-09-26").empty


def test_block_progress_status():
    blocks = pd.DataFrame({"field": "F", "block": ["West", "East", "South"], "area_ha": [0.20, 0.20, 1.0]})
    done = pd.DataFrame({"field": "F", "block": ["West", "East"], "harvest_date": pd.to_datetime(["2026-09-20"] * 2),
                         "area_ha": [0.20, 0.08], "total_kg": [400.0, 160.0]})
    p = block_progress(blocks, done).set_index("block")
    assert p.loc["West", "status"] == "Harvested" and p.loc["West", "remaining_area_ha"] == pytest.approx(0)
    assert p.loc["East", "status"] == "Partly harvested"
    assert p.loc["East", "remaining_area_ha"] == pytest.approx(0.12)
    assert p.loc["South", "status"] == "Not started"


def test_harvested_cells_match_recorded_area():
    c = _cells()
    done = pd.DataFrame({"field": "F", "block": "West", "harvest_date": pd.to_datetime(["2026-09-20", "2026-09-21"]),
                         "area_ha": [0.06, 0.04], "total_kg": [1.0, 1.0]})
    h = harvested_cells(c, done, 90.0, 10.0).merge(c, on="cell_id")
    assert h["harvested"].sum() == 10                     # 0.10 ha of 0.01-ha cells
    assert set(h.loc[h["harvested"], "block"]) == {"West"}
    assert h.loc[h["harvested"], "harvest_date"].nunique() == 2
    assert not harvested_cells(c, done.iloc[0:0], 90.0, 10.0)["harvested"].any()


def test_pipeline_plans_only_the_remaining_area():
    """Fully harvested blocks leave the plan; partly harvested ones keep their remaining area."""
    blocks = BLOCKS.copy()
    done = pd.DataFrame({"field": "F1", "block": ["Ready", "Close"], "harvest_date": pd.to_datetime(["2026-09-20"] * 2),
                         "area_ha": [2.0, 0.5], "total_kg": [1.0, 1.0]})
    prog = block_progress(blocks, done)
    rem = blocks.merge(prog[["field", "block", "remaining_area_ha", "status"]], on=["field", "block"])
    rem = rem[rem["status"] != "Harvested"].assign(area_ha=lambda d: d["remaining_area_ha"])
    inp = _inputs()
    inp.blocks = rem.drop(columns=["remaining_area_ha", "status"])
    t = decision.decide(inp).table.set_index(["field", "block"])
    assert ("F1", "Ready") not in t.index
    assert t.loc[("F1", "Close"), "area_ha"] == pytest.approx(1.5)


# --------------------------------------------------------------------------- design tokens
def test_config_toml_mirrors_theme_tokens():
    from views import theme as T
    cfg = (ROOT / ".streamlit" / "config.toml").read_text()
    for key, tok in [("primaryColor", "accent"), ("backgroundColor", "bg"), ("textColor", "text"),
                     ("borderColor", "border"), ("secondaryBackgroundColor", "subtle")]:
        m = re.search(rf'^{key}\s*=\s*"([^"]+)"', cfg, re.M)
        assert m and m.group(1).upper() == T.COLOR[tok].upper(), key


def test_views_use_tokens_not_hard_coded_colours():
    """Colour literals live only in theme.py (one source of truth)."""
    for p in (ROOT / "views").glob("*.py"):
        if p.name == "theme.py":
            continue
        hexes = re.findall(r"#[0-9A-Fa-f]{6}\b", p.read_text())
        assert not hexes, f"{p.name} hard-codes {hexes}"


def test_grower_vocabulary_complete():
    from views import theme as T
    assert set(T.GROWER.values()) == {"Ready", "Dig to check", "Hold", "Not yet"}
    for s in T.GROWER.values():
        assert s in T.STATUS_COLOR and s in T.GROWER_HELP
    assert T.COLOR["accent"].upper() == "#B3122E"


def test_block_outline_sits_on_the_block_not_the_field_origin():
    """A highlighted block's outline must be drawn around that block's own cells."""
    from harvestplanner.maps import boundary_segments
    c = _cells()
    c["ix"] = ((c["cx"] - 5) // 10).astype(int)
    c["iy"] = ((c["cy"] - 5) // 10).astype(int)
    east = c[c["block"] == "East"]
    xs = np.array(boundary_segments(east, 10.0, 10.0, None))[:, :, 0]
    assert xs.min() == pytest.approx(50.0) and xs.max() == pytest.approx(100.0)


def test_share_text_never_rounds_up_to_the_target():
    from views.pages_decide import _share
    assert _share(0.6486, 0.65) == "64.9%"
    assert _share(0.6496, 0.65) != "65%"
    assert _share(0.40, 0.65) == "40%"
