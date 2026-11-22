"""The refactored engine must reproduce the original AREA_1/AREA_2 outputs exactly.

Reference files in legacy/outputs/ were produced by the original GeoPandas-based code
on the user's machine; they are compared here with an independent loader (no GeoPandas).
"""
import numpy as np
import pandas as pd
import pytest

from harvestplanner import bulking
from harvestplanner.engine import ScenarioConfig, allocate_capacity, prepare_field, run_field, run_shared_crew
from tests.conftest import LEGACY_OUT

CFG = ScenarioConfig()  # legacy defaults: 12 workers x 400 kg, 5 days, kg/ha, quartiles, 8-neighbour


@pytest.fixture(scope="module")
def results(demo_fields):
    return {k: run_field(g.cells, CFG, g.cell_w) for k, g in demo_fields.items()}


def test_field_level_summary_matches(results):
    ref = pd.read_csv(LEGACY_OUT / "field_strategy_comparison.csv")
    new = pd.concat([r.summary for r in results.values()], ignore_index=True)
    m = ref.merge(new, on=["scope", "strategy"], suffixes=("_ref", "_new"))
    assert len(m) == 4
    for col in ["cells", "field_area_ha", "mean_yield_kg_ha", "potential_production_kg",
                "harvested_kg_in_planning_window", "harvested_area_ha_in_planning_window",
                "mean_yield_of_harvested_portion_kg_ha", "worker_days_used",
                "estimated_days_to_harvest_entire_field_at_this_crew_capacity",
                "workers_needed_to_harvest_entire_field_in_planning_window"]:
        np.testing.assert_allclose(m[f"{col}_new"].astype(float), m[f"{col}_ref"].astype(float), rtol=1e-9,
                                   err_msg=col)


def test_headline_numbers(results):
    s = {(r["scope"], r["strategy"]): r for r in pd.concat([x.summary for x in results.values()]).to_dict("records")}
    assert s[("AREA_1", "yield_first")]["harvested_area_ha_in_planning_window"] == pytest.approx(0.644039, abs=1e-6)
    assert s[("AREA_1", "conventional_sweep_proxy")]["harvested_area_ha_in_planning_window"] == pytest.approx(0.865552, abs=1e-6)
    assert s[("AREA_2", "yield_first")]["harvested_area_ha_in_planning_window"] == pytest.approx(0.491845, abs=1e-6)
    assert s[("AREA_2", "conventional_sweep_proxy")]["harvested_area_ha_in_planning_window"] == pytest.approx(0.622732, abs=1e-6)
    assert s[("AREA_1", "yield_first")]["potential_production_kg"] == pytest.approx(355970.4927, abs=1e-3)
    assert s[("AREA_2", "yield_first")]["potential_production_kg"] == pytest.approx(585596.5888, abs=1e-3)


def test_daily_schedule_matches(results):
    ref = pd.read_csv(LEGACY_OUT / "daily_schedule_by_field.csv")
    new = pd.concat([r.daily_all() for r in results.values()], ignore_index=True).rename(columns={"field": "area_name"})
    m = ref.merge(new, on=["area_name", "strategy", "day"], suffixes=("_ref", "_new"))
    assert len(m) == len(ref) == 20
    for col in ["harvested_kg", "harvested_area_ha", "cells_touched", "cumulative_harvested_kg",
                "cumulative_harvested_area_ha", "whole_workers_at_productivity"]:
        np.testing.assert_allclose(m[f"{col}_new"].astype(float), m[f"{col}_ref"].astype(float), rtol=1e-9, err_msg=col)


def test_subarea_summary_matches(results):
    ref = pd.read_csv(LEGACY_OUT / "yield_subarea_summary.csv")
    new = pd.concat([r.subareas for r in results.values()], ignore_index=True)
    # the legacy CSV lists only subareas within the reported top set per field; compare those
    m = ref.merge(new, on="subarea_id", suffixes=("_ref", "_new"))
    assert len(m) == len(ref)
    for col in ["subarea_priority", "cells", "area_ha", "mean_yield_kg_ha", "potential_production_kg",
                "planned_harvest_area_ha", "planned_harvest_kg", "workers_needed_if_subarea_harvested_in_one_day"]:
        np.testing.assert_allclose(m[f"{col}_new"].astype(float), m[f"{col}_ref"].astype(float), rtol=1e-9, err_msg=col)


def test_cell_level_results_match(results):
    ref = pd.read_csv(LEGACY_OUT / "cell_results_both_strategies.csv")
    ref = ref[ref["cell_id"].notna()]
    new = pd.concat([pd.concat(r.cells.values()) for r in results.values()], ignore_index=True)
    m = ref.merge(new, on=["cell_id", "strategy"], suffixes=("_ref", "_new"))
    assert len(m) == len(ref) == 2 * (1603 + 1614)
    assert (m["ObjectId"].astype(int) == m["source_object_id"]).all(), "cell_id <-> ObjectId mapping changed"
    assert (m["subarea_id_ref"] == m["subarea_id_new"]).all()
    assert (m["yield_class_num_ref"] == m["yield_class_num_new"]).all()
    np.testing.assert_array_equal(m["priority_rank_ref"].to_numpy(float), m["priority_rank_new"].to_numpy(float))
    np.testing.assert_allclose(m["planned_harvest_kg_new"], m["planned_harvest_kg_ref"], atol=1e-9)
    f_ref = m["first_harvest_day_ref"].fillna(-1).astype(int)
    f_new = m["first_harvest_day_new"].astype("Float64").fillna(-1).astype(int)
    assert (f_ref == f_new).all()


def test_shared_crew_legacy_mode_matches(results):
    ref = pd.read_csv(LEGACY_OUT / "shared_crew_daily_schedule.csv")
    _cells, daily, _alloc, by_field = run_shared_crew([r.prepared for r in results.values()], CFG, mode="cells_legacy")
    np.testing.assert_allclose(daily["harvested_area_ha"].to_numpy(float), ref["harvested_area_ha"], rtol=1e-9)
    ref_f = pd.read_csv(LEGACY_OUT / "shared_crew_allocation_by_field.csv").set_index("area_name")
    got = by_field.set_index("field")
    np.testing.assert_allclose(got.loc[ref_f.index, "harvested_kg_in_planning_window"], ref_f["harvested_kg_in_planning_window"])


def test_bulking_sensitivity_matches(results, demo_fields):
    ref = pd.read_csv(LEGACY_OUT / "bulking_sensitivity_summary.csv").set_index("field")
    ref_daily = pd.read_csv(LEGACY_OUT / "bulking_sensitivity_daily.csv")
    for f, r in results.items():
        exp = bulking.standing_exposure(r.daily["yield_first"], demo_fields[f].area_ha)
        tab = bulking.sensitivity_table(exp).set_index("scenario")
        assert exp["mean_standing_area_ha"].sum() == pytest.approx(ref.loc[f, "standing_area_days_over_5_days_ha_days"], rel=1e-9)
        for name, key in [("Low corner", "low_corner"), ("Central, lower density", "central_low_density"),
                          ("Central, higher density", "central_high_density"), ("High corner", "high_corner")]:
            assert tab.loc[name, "theoretical_bulking_kg"] == pytest.approx(ref.loc[f, f"theoretical_growth_{key}_kg"], rel=1e-9)
            assert tab.loc[name, "rate_kg_ha_day"] == pytest.approx(ref.loc[f, f"rate_{key}_kg_ha_day"], rel=1e-9)
        legacy_layout = bulking.legacy_daily_table(exp, f)
        rd = ref_daily[ref_daily["field"] == f].reset_index(drop=True)
        for col in rd.columns[1:]:
            np.testing.assert_allclose(legacy_layout[col].to_numpy(float), rd[col].to_numpy(float), rtol=1e-9, err_msg=col)


@pytest.mark.parametrize("workers,prod,days,dig", [(12, 400, 5, None), (7, 333.3, 9, None), (40, 900, 3, None)])
def test_allocator_equivalent_to_legacy_function(legacy_module, demo_fields, workers, prod, days, dig):
    """New array-based allocator == untouched legacy allocate_harvest_capacity (random orders too)."""
    cfg = ScenarioConfig(workers=workers, productivity_kg_per_person_day=prod, working_days=days)
    lcfg = legacy_module.ScenarioConfig(workers=workers, productivity_kg_per_person_day=prod, working_days=days)
    rng = np.random.default_rng(workers)
    for g in demo_fields.values():
        prep = prepare_field(g.cells, cfg)
        legacy_in = prep.rename(columns={"field": "area_name", "production_kg": "estimated_production_kg"})
        for order in (prep["cell_id"].tolist(), list(rng.permutation(prep["cell_id"].to_numpy()))):
            c_new, d_new, _ = allocate_capacity(prep, order, cfg, "x")
            c_old, d_old, _ = legacy_module.allocate_harvest_capacity(legacy_in, order, lcfg, "x")
            np.testing.assert_allclose(d_new["harvested_kg"].to_numpy(float), d_old["harvested_kg"].to_numpy(float), rtol=1e-9)
            np.testing.assert_allclose(d_new["harvested_area_ha"].to_numpy(float), d_old["harvested_area_ha"].to_numpy(float), rtol=1e-9)
            a = c_new.set_index("cell_id")["planned_harvest_kg"]
            b = c_old.set_index("cell_id")["planned_harvest_kg"]
            np.testing.assert_allclose(a.loc[b.index].to_numpy(), b.to_numpy(), atol=1e-9)


def test_legacy_quartiles_and_order_functions_agree(legacy_module, demo_fields):
    cfg = ScenarioConfig()
    for g in demo_fields.values():
        prep = prepare_field(g.cells, cfg)
        legacy_in = prep.rename(columns={"field": "area_name"}).drop(columns=["yield_class_num", "yield_class"])
        old = legacy_module.classify_yield_quartiles(legacy_in)
        assert (old["yield_class_num"].to_numpy() == prep["yield_class_num"].to_numpy()).all()
        from harvestplanner.engine import yield_first_order
        assert legacy_module.make_yield_first_order(prep) == yield_first_order(prep, cfg)
