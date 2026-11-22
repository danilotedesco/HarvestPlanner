import numpy as np
import pandas as pd
import pytest

from harvestplanner import actuals as A
from harvestplanner import decision, decisions_log
from tests.conftest import ROOT


def _rows():
    return pd.DataFrame([
        {"field": "F", "block": "B1", "harvest_date": "2026-10-01", "harvest_method": "progressive", "area_ha": 1.0,
         "us1_kg": 20000, "canner_kg": 6000, "jumbo_kg": 2000, "cull_kg": 2000, "crew_size": 20,
         "hours_per_worker": 8, "equipment": "digger A", "delay_hours": 0},
        {"field": "F", "block": "B1", "harvest_date": "2026-10-02", "harvest_method": "progressive", "area_ac": 2.0,
         "total_lb": 44092.45, "us1_lb": 30000, "canner_lb": 8000, "jumbo_lb": 3000, "cull_lb": 3092.45,
         "worker_hours": 100, "equipment": "digger A", "delay_hours": 2, "delay_reason": "breakdown"},
    ])


def test_normalise_units_and_metrics():
    d, probs = A.normalise(_rows())
    assert not [p for p in probs if "Missing" in p]
    r0, r1 = d.iloc[0], d.iloc[1]
    assert r0["total_kg"] == pytest.approx(30000)                 # from graded sum
    assert r0["worker_hours"] == 160 and r0["kg_per_worker_hour"] == pytest.approx(187.5)
    assert r0["kg_ha"] == pytest.approx(30000) and r0["us1_share"] == pytest.approx(2 / 3)
    assert r1["area_ha"] == pytest.approx(2 * 0.40468564224)
    assert r1["total_kg"] == pytest.approx(20000, rel=1e-6)
    assert r1["kg_per_worker_hour"] == pytest.approx(200, rel=1e-6)


def test_block_performance_aggregates():
    d, _ = A.normalise(_rows())
    p = A.block_performance(d).iloc[0]
    assert p["harvest_days"] == 2 and p["delay_hours"] == 2
    assert p["total_kg"] == pytest.approx(50000, rel=1e-6)
    assert p["kg_per_worker_hour"] == pytest.approx(50000 / 260, rel=1e-6)
    assert p["delay_reasons"] == "breakdown"


def test_compare_with_plan_reports_differences():
    d, _ = A.normalise(_rows())
    perf = A.block_performance(d)
    plan = pd.DataFrame({"field": ["F"], "block": ["B1"], "plan_id": ["p1"], "recommended_action": ["Harvest candidate"],
                         "final_action": ["Harvest candidate"], "decided_by": ["recommendation"],
                         "planned_start": ["2026-09-29"], "planned_end": ["2026-10-01"], "planned_kg": [60000.0],
                         "planned_area_ha": [2.0], "est_marketable_kg_ha": [25000.0], "estimate_source": ["Observed"],
                         "est_production_kg": [60000.0], "worker_days_needed": [40.0], "us1_share": [0.60]})
    c = A.compare_with_plan(perf, plan, hours_per_day=8).iloc[0]
    assert c["start_vs_plan_days"] == 2 and c["end_vs_plan_days"] == 1
    assert c["actual_worker_days"] == pytest.approx(260 / 8)
    # actual area (1.809 ha) < planned area (2 ha): planned labour scaled to the harvested area
    frac = (1 + 2 * 0.40468564224) / 2.0
    assert c["planned_worker_days_for_area"] == pytest.approx(40 * frac)
    mk = (20000 + 6000 + 2000) + (30000 + 8000 + 3000) * 0.45359237
    assert c["actual_marketable_kg_ha"] == pytest.approx(mk / (1 + 2 * 0.40468564224))
    assert np.isfinite(c["estimate_error_pct"])


def test_unplanned_block_and_method_verdicts():
    d, _ = A.normalise(_rows())
    c = A.compare_with_plan(A.block_performance(d), pd.DataFrame())
    assert not c["in_plan"].any() if "in_plan" in c else True
    t, verdict = A.method_comparison(d)
    assert "Only one harvest method" in verdict
    d2 = pd.concat([d, d.assign(harvest_method="conventional")])
    t, verdict = A.method_comparison(d2)
    assert len(t) == 2 and "descriptive only" in verdict


def test_productivity_feedback():
    d, _ = A.normalise(_rows())
    s = A.productivity_summary(d, hours_per_day=8)
    assert s["kg_per_worker_hour"] == pytest.approx(50000 / 260, rel=1e-6)
    assert s["kg_per_worker_day_equiv"] == pytest.approx(8 * 50000 / 260, rel=1e-6)


def test_missing_columns_reported():
    d, probs = A.normalise(pd.DataFrame({"field": ["F"]}))
    assert d.empty and any("block" in p for p in probs)


def test_synthetic_example_file_is_labelled_and_loads():
    d, probs = A.normalise(pd.read_csv(ROOT / "data" / "examples" / "synthetic_actual_harvest_DEMO.csv"))
    assert A.is_synthetic(d) and not probs
    assert d["area_ha"].sum() == pytest.approx(5.38)
