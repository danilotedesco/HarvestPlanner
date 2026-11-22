"""Integrated decision engine: readiness + growth + operations -> ranked actions + calendar."""
import numpy as np
import pandas as pd
import pytest

from harvestplanner import decision, decisions_log, testdig


def _records(spec, dates=("2026-09-01", "2026-09-08", "2026-09-15", "2026-09-22")):
    """spec: {(field, block): (us1 shares per date, marketable kg per 10 m2 per date, jumbo)}"""
    rows = []
    for (f, b), (shares, kgs, jumbo) in spec.items():
        for d, s, kg in zip(dates, shares, kgs):
            for k in range(4):
                tot = kg * (1 + 0.02 * (k - 1.5))
                rows.append({"field": f, "block": b, "date": d, "row_length_m": 10, "row_spacing_m": 1,
                             "us1_kg": tot * s, "jumbo_kg": tot * jumbo, "canner_kg": tot * (1 - s - jumbo),
                             "cull_kg": 0.0})
    recs, _ = testdig.normalise_records(pd.DataFrame(rows))
    return testdig.summarise_events(recs)


SPEC = {
    ("F1", "Ready"): ([0.50, 0.60, 0.68, 0.75], [20, 24, 28, 32], 0.05),
    ("F1", "Close"): ([0.40, 0.48, 0.53, 0.60], [18, 21, 24, 27], 0.03),
    ("F1", "Young"): ([0.10, 0.15, 0.20, 0.25], [8, 10, 12, 14], 0.01),
    ("F2", "Big"): ([0.50, 0.58, 0.62, 0.66], [30, 34, 38, 42], 0.26),   # oversizing
}
BLOCKS = pd.DataFrame({"field": ["F1", "F1", "F1", "F2", "F2"], "block": ["Ready", "Close", "Young", "Big", "Undug"],
                       "area_ha": [2.0, 2.0, 2.0, 1.0, 3.0], "planting_date": ["2026-06-01"] * 5,
                       "mapped_final_kg_ha": [99999.0, 1.0, 50000.0, 1.0, 88888.0]})


def _inputs(**kw):
    ev = _records(SPEC)
    ops = kw.pop("ops", decision.Operations(workers=10, kg_per_worker_day=1000))
    return decision.DecisionInputs(ev, BLOCKS, pd.Timestamp("2026-09-25"), testdig.ReadinessRules(), ops, **kw)


def test_actions_and_ranking_order():
    res = decision.decide(_inputs())
    t = res.table.set_index("block")
    assert t.loc["Ready", "state"] == "Harvest candidate"
    assert t.loc["Big", "state"] == "Harvest candidate"          # oversizing makes it a candidate
    assert t.loc["Close", "state"] == "Test-dig"
    assert t.loc["Young", "state"] == "Monitor"
    assert t.loc["Undug", "state"] == "Test-dig"                  # no digs after 85 DAP
    order = res.table["block"].tolist()
    assert order[:2] == ["Big", "Ready"]                          # oversizing first within tier 1
    assert order.index("Close") < order.index("Undug")            # near-ready before undug
    assert order[-1] == "Young"


def test_mapped_yield_never_affects_rank():
    a = decision.decide(_inputs()).table["block"].tolist()
    blocks2 = BLOCKS.assign(mapped_final_kg_ha=BLOCKS["mapped_final_kg_ha"][::-1].to_numpy())
    inp = _inputs()
    inp.blocks = blocks2
    b = decision.decide(inp).table["block"].tolist()
    assert a == b


def test_production_estimate_sources():
    t = decision.decide(_inputs()).table.set_index("block")
    # 4 dates -> validated linear growth; 3 days since the last dig -> calibrated estimate
    assert t.loc["Ready", "estimate_source"] == decision.SRC_CALIBRATED
    obs = 32 * 1000.0               # 32 kg / 10 m2 = 32,000 kg/ha marketable (no culls)
    assert t.loc["Ready", "est_marketable_kg_ha"] == pytest.approx(obs + 3 * t.loc["Ready", "growth_rate_kg_ha_day"], rel=1e-6)
    assert t.loc["Ready", "est_production_kg"] == pytest.approx(t.loc["Ready", "est_marketable_kg_ha"] * 2.0)
    # undug block: falls back to the retrospective map, clearly labelled
    assert t.loc["Undug", "estimate_source"] == decision.SRC_MAP
    # same-day assessment -> observed value, no modelled growth
    inp = _inputs()
    inp.as_of = pd.Timestamp("2026-09-22")
    t2 = decision.decide(inp).table.set_index("block")
    assert t2.loc["Ready", "estimate_source"] == decision.SRC_OBSERVED
    assert t2.loc["Ready", "est_marketable_kg_ha"] == pytest.approx(32000.0, rel=1e-9)


def test_operational_blocker_defers_ready_block():
    st = {"F1": testdig.OperationalStatus(trafficable=False)}
    t = decision.decide(_inputs(field_status=st)).table.set_index("block")
    assert t.loc["Ready", "state"] == "Revisit / defer"
    assert "not trafficable" in t.loc["Ready", "operational_blockers"]
    assert t.loc["Big", "state"] == "Harvest candidate"           # other field unaffected


def test_recent_rain_is_a_blocker():
    st = testdig.OperationalStatus(recent_rain_mm=40)
    assert any("last 48 h" in b for b in st.blockers())


def test_labour_numbers():
    t = decision.decide(_inputs()).table.set_index("block")
    prod = t.loc["Ready", "est_production_kg"]
    assert t.loc["Ready", "worker_days_needed"] == pytest.approx(prod / 1000.0)
    assert t.loc["Ready", "crew_days_needed"] == pytest.approx(prod / 10000.0)
    assert t.loc["Ready", "workers_to_finish_in_target_days"] == int(np.ceil(prod / 3000.0))


def test_schedule_respects_capacity_storage_and_days_off():
    ops = decision.Operations(workers=10, kg_per_worker_day=1000, haul_kg_per_day=8000,
                              storage_remaining_kg=50000, harvest_days_per_week=6, horizon_days=30)
    res = decision.decide(_inputs(ops=ops), start=pd.Timestamp("2026-09-26"))   # Saturday
    cal = res.calendar
    assert cal.groupby("date")["harvest_kg"].sum().max() <= 8000 + 1e-6
    assert cal["harvest_kg"].sum() == pytest.approx(50000.0)
    assert not (pd.to_datetime(cal["date"]).dt.dayofweek == 6).any()            # no Sundays
    assert "hauling (transport)" in set(cal["limited_by"])
    assert "storage space" in set(cal["limited_by"])
    assert (res.block_plan["note"] == "storage full").any()


def test_digging_limit_depends_on_block_yield():
    ops = decision.Operations(workers=100, kg_per_worker_day=1000, diggers=1, dig_ha_per_digger_day=0.5)
    res = decision.decide(_inputs(ops=ops))
    day1 = res.calendar[res.calendar["date"] == res.calendar["date"].min()]
    assert day1["harvest_area_ha"].sum() == pytest.approx(0.5)
    assert day1["limited_by"].iloc[-1] == "digging (equipment)"


def test_rain_days_skip_field():
    rain_day = pd.Timestamp("2026-09-25")
    st = {"F2": testdig.OperationalStatus(no_harvest_dates=(rain_day,))}
    res = decision.decide(_inputs(field_status=st))
    first_day = res.calendar[res.calendar["date"] == rain_day]
    assert set(first_day["field"]) == {"F1"}


def test_grower_override_changes_order_and_action():
    ov = pd.DataFrame({"field": ["F1", "F1"], "block": ["Close", "Ready"], "grower_priority": [1, np.nan],
                       "grower_action": ["Harvest", "Skip"], "grower_note": ["buyer wants canners", "wet corner"]})
    res = decision.decide(_inputs(), overrides=ov)
    t = res.table
    assert t.iloc[0]["block"] == "Close" and t.iloc[0]["final_action"] == "Harvest candidate"
    assert t.iloc[0]["decided_by"] == "grower"
    assert t.set_index("block").loc["Ready", "final_action"] == "Revisit / defer"
    assert "Ready" not in set(res.calendar["block"])
    assert res.calendar["block"].iloc[0] == "Close"


def test_answers_and_log_roundtrip(tmp_path):
    res = decision.decide(_inputs())
    ans = res.answers()
    assert ans["harvest_next"] == "F2 · Big"
    assert "F1 · Close" in ans["test_dig"]
    assert ans["harvest_kg"] > 0 and ans["worker_days"] == pytest.approx(ans["harvest_kg"] / 1000.0)
    snap = decisions_log.snapshot(res.table, res.block_plan, "2026-09-25", synthetic=True)
    log = decisions_log.append(tmp_path / "log.csv", snap)
    log = decisions_log.append(tmp_path / "log.csv", decisions_log.snapshot(res.table, res.block_plan, "2026-09-24", True))
    assert log["plan_id"].nunique() == 2
    latest = decisions_log.latest_plan(decisions_log.load(tmp_path / "log.csv"))
    assert len(latest) == len(res.table) and (latest["data_source"] == "synthetic demo").all()


def test_no_test_digs_at_all():
    inp = _inputs()
    inp.events = pd.DataFrame()
    t = decision.decide(inp).table
    assert set(t["state"]) <= {"Test-dig", "Monitor"}
    assert (t["estimate_source"] == decision.SRC_MAP).all()
    assert decision.decide(inp).calendar.empty
