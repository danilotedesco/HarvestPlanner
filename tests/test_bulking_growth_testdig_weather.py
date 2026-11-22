import numpy as np
import pandas as pd
import pytest

from harvestplanner import bulking, growth, testdig, weather
from harvestplanner.engine import ScenarioConfig, run_field


# ------------------------------------------------------------------ bulking
def test_literature_rate_conversion():
    assert bulking.kg_ha_day(26, 10670) == pytest.approx(97.931, abs=1e-3)
    assert bulking.kg_ha_day(33, 10670) == pytest.approx(124.298, abs=1e-3)
    assert bulking.kg_ha_day(33, 17420) == pytest.approx(202.930, abs=1e-3)
    assert bulking.kg_ha_day(47, 17420) == pytest.approx(289.022, abs=1e-3)


def test_exposure_accounting():
    daily = pd.DataFrame({"day": [1, 2, 3], "harvested_area_ha": [1.0, 2.0, 0.0]})
    exp = bulking.standing_exposure(daily, 10.0)
    assert exp["standing_area_start_ha"].tolist() == [10.0, 9.0, 7.0]
    assert exp["mean_standing_area_ha"].tolist() == [9.5, 8.0, 7.0]
    tab = bulking.sensitivity_table(exp, [bulking.BulkingScenario("x", 70, 10000 / 2.4710538147)])
    # 70 g/plant/wk x 10,000 plants/ha = 100 kg/ha/day; 24.5 ha-days -> 2,450 kg
    assert tab["theoretical_bulking_kg"].iat[0] == pytest.approx(2450.0, rel=1e-6)


def test_dry_to_fresh_basis():
    exp = pd.DataFrame({"mean_standing_area_ha": [1.0]})
    a = bulking.sensitivity_table(exp)
    b = bulking.sensitivity_table(exp, basis="dry -> fresh", dry_matter_fraction=0.25)
    np.testing.assert_allclose(b["theoretical_bulking_kg"], 4 * a["theoretical_bulking_kg"])
    with pytest.raises(ValueError):
        bulking.sensitivity_table(exp, basis="dry -> fresh", dry_matter_fraction=0)


def test_bulking_never_changes_map_production(demo_fields):
    """Guardrail: running the sensitivity must not alter mapped final yield/production."""
    g = demo_fields["AREA_1"]
    before = g.cells["production_kg"].sum()
    fr = run_field(g.cells, ScenarioConfig(), g.cell_w)
    exp = bulking.standing_exposure(fr.daily["yield_first"], g.area_ha)
    bulking.sensitivity_table(exp)
    assert g.cells["production_kg"].sum() == before
    assert fr.cells["yield_first"]["production_kg"].sum() == pytest.approx(before)


# ------------------------------------------------------------------ test digs
def _records(rows):
    return testdig.normalise_records(pd.DataFrame(rows))


def test_testdig_unit_normalisation_and_kg_ha():
    recs, probs = _records([
        {"field": "F", "block": "B1", "date": "2026-09-01", "row_length_m": 10, "row_spacing_m": 1.0,
         "us1_kg": 20, "canner_kg": 5, "jumbo_kg": 3, "cull_kg": 2},
        {"field": "F", "block": "B1", "date": "2026-09-01", "row_length_ft": 50, "row_spacing_in": 40,
         "us1_lb": 44.0924524, "canner_lb": 0, "jumbo_lb": 0, "cull_lb": 0},
    ])
    assert not probs
    # 20 kg on 10 m2 -> 20,000 kg/ha
    assert recs.loc[0, "us1_kg_ha"] == pytest.approx(20000.0)
    assert recs.loc[0, "us1_share"] == pytest.approx(20 / 30)
    # 50 ft x 40 in = 15.24 m x 1.016 m = 15.484 m2 ; 20 kg -> 12,916 kg/ha
    assert recs.loc[1, "sample_area_m2"] == pytest.approx(15.24 * 1.016)
    assert recs.loc[1, "us1_kg_ha"] == pytest.approx(20.0 / (15.24 * 1.016) * 1e4, rel=1e-6)


def test_testdig_rejects_rows_without_area():
    recs, probs = _records([{"field": "F", "block": "B", "date": "2026-09-01", "us1_kg": 3}])
    assert recs.empty and any("row length" in p for p in probs)


def _events(shares, dates, n=4, jumbo=0.05):
    rows = []
    for d, s in zip(dates, shares):
        for k in range(n):
            us1 = 10 * s + 0.05 * (k - 1.5)
            rows.append({"field": "F", "block": "B", "date": d, "row_length_m": 10, "row_spacing_m": 1,
                         "us1_kg": us1, "jumbo_kg": 10 * jumbo, "canner_kg": 10 - us1 - 10 * jumbo, "cull_kg": 0})
    recs, _ = testdig.normalise_records(pd.DataFrame(rows))
    return testdig.summarise_events(recs)


def test_readiness_states():
    rules = testdig.ReadinessRules(target_us1_share=0.65)
    plant = pd.Timestamp("2026-06-01")
    ev = _events([0.40, 0.55, 0.70], ["2026-09-01", "2026-09-08", "2026-09-15"])
    a = testdig.assess_block(ev, "F", "B", pd.Timestamp("2026-09-16"), plant, rules)
    assert a.state == "Harvest candidate" and a.confidence in ("moderate", "good")
    blocked = testdig.assess_block(ev, "F", "B", pd.Timestamp("2026-09-16"), plant, rules,
                                   testdig.OperationalStatus(trafficable=False))
    assert blocked.state == "Revisit / defer" and "not trafficable" in "; ".join(blocked.reasons)
    early = testdig.assess_block(ev, "F", "B", pd.Timestamp("2026-09-09"), plant, rules)
    assert early.state in ("Monitor", "Test-dig")
    assert early.projected_target_date is not None  # rate from first two digs
    none = testdig.assess_block(ev.iloc[0:0], "F", "B", pd.Timestamp("2026-07-01"), plant, rules)
    assert none.state == "Monitor"
    none_late = testdig.assess_block(ev.iloc[0:0], "F", "B", pd.Timestamp("2026-09-20"), plant, rules)
    assert none_late.state == "Test-dig"


def test_single_sample_is_low_confidence():
    ev = _events([0.80], ["2026-09-15"], n=1)
    a = testdig.assess_block(ev, "F", "B", pd.Timestamp("2026-09-15"), None, testdig.ReadinessRules())
    assert a.state == "Test-dig" and a.confidence.startswith("low")


def test_oversizing_flag():
    ev = _events([0.50], ["2026-09-15"], n=4, jumbo=0.30)
    a = testdig.assess_block(ev, "F", "B", pd.Timestamp("2026-09-15"), None, testdig.ReadinessRules())
    assert any("oversizing" in f for f in a.flags)


# ------------------------------------------------------------------ growth
def test_growth_gating_and_logistic_recovery():
    assert growth.fit_growth([100, 110], [10000, 15000]) == {}
    t = np.array([80, 90, 100, 110, 120, 130], float)
    true = growth.logistic(t, 40000, 0.08, 100)
    rng = np.random.default_rng(3)
    y = true + rng.normal(0, 300, len(t))
    fits = growth.fit_growth(t, y)
    assert set(fits) == {"linear", "logistic"}
    lg = fits["logistic"]
    assert lg.params["K"] == pytest.approx(40000, rel=0.08)
    assert lg.params["t50"] == pytest.approx(100, abs=3)
    assert growth.best_fit(fits).model == "logistic"
    lo, hi = lg.interval([115])
    assert lo[0] < lg.predict([115])[0] < hi[0]


def test_projection_starts_from_observation_not_map():
    t = np.array([90, 100, 110], float)
    fit = growth.fit_growth(t, 10000 + 300 * (t - 90))["linear"]
    proj = growth.prospective_projection(fit, 110, observed_start_kg_ha=12345.0, horizon_days=5)
    assert proj["projected_kg_ha"].iat[0] == pytest.approx(12345.0)
    assert proj["projected_kg_ha"].iat[5] == pytest.approx(12345.0 + 5 * 300.0)
    assert proj["extrapolated"].iat[5]


# ------------------------------------------------------------------ weather
def test_gdd_and_units():
    w = weather.normalise_weather(pd.DataFrame({"date": ["2026-06-01", "2026-06-02"], "tmax_f": [95, 59],
                                                "tmin_f": [77, 50], "precip_in": [1, 0]}))
    assert w["tmax_c"].iat[0] == pytest.approx(35.0) and w["precip_mm"].iat[0] == pytest.approx(25.4)
    gdd = weather.growing_degree_days(w, base_c=15.5)
    assert gdd.iat[0] == pytest.approx(30.0 - 15.5) and gdd.iat[1] == 0.0
    capped = weather.growing_degree_days(w, base_c=15.5, upper_c=32)
    assert capped.iat[0] == pytest.approx((32 + 25) / 2 - 15.5)


def test_open_meteo_parser():
    payload = {"daily": {"time": ["2026-09-01", "2026-09-02"], "temperature_2m_max": [31, 30],
                         "temperature_2m_min": [20, 19], "precipitation_sum": [0, 14.2]}}
    df = weather.parse_open_meteo(payload)
    assert weather.rain_next_hours(df, "2026-09-01", 2) == pytest.approx(14.2)
    with pytest.raises(ValueError):
        weather.parse_open_meteo({"error": True, "reason": "bad"})


# ------------------------------------------------------------------ growth v0.3.0
def test_logistic_requires_six_dates_and_loo_folds_have_five_points():
    t = np.array([80, 90, 100, 110, 120], float)
    y = growth.logistic(t, 40000, 0.08, 100)
    fits = growth.fit_growth(t, y)
    assert "logistic" not in fits and fits["linear"].validated
    assert growth.MIN_DATES_LOGISTIC - 1 >= 5


def test_linear_with_three_dates_is_not_validated():
    fits = growth.fit_growth([90, 100, 110], [10000, 13000, 16500])
    assert not fits["linear"].validated and np.isnan(fits["linear"].loo_rmse)


def test_logistic_not_selected_without_observed_inflection():
    t = np.arange(60, 120, 10, dtype=float)                      # 6 dates, all before t50 = 150
    y = growth.logistic(t, 40000, 0.05, 150) + np.array([50, -40, 30, -20, 10, -30])
    best = growth.best_fit(growth.fit_growth(t, y))
    assert best.model == "linear"


def _blocks_events():
    rows = []
    for d, us1 in zip(["2026-08-20", "2026-08-30", "2026-09-09", "2026-09-19"], [8, 11, 14, 17]):
        for k in range(3):
            rows.append({"field": "F", "block": "B", "date": d, "row_length_m": 10, "row_spacing_m": 1,
                         "us1_kg": us1 + 0.2 * (k - 1), "canner_kg": 5, "jumbo_kg": 1, "cull_kg": 1})
    recs, _ = testdig.normalise_records(pd.DataFrame(rows))
    ev = testdig.summarise_events(recs)
    blocks = pd.DataFrame({"field": ["F"], "block": ["B"], "planting_date": ["2026-06-01"], "season": ["2026"]})
    return ev, blocks


def test_time_axis_is_days_after_planting_not_day_of_year():
    ev, blocks = _blocks_events()
    et = growth.add_time_axis(ev, blocks, "dap")
    assert et["t"].tolist() == [80.0, 90.0, 100.0, 110.0]
    bg = growth.fit_block(et, "F", "B", "us1_kg_ha", season="2026")
    assert bg.best.model == "linear" and bg.best.validated
    # 3 kg per 10 m2 every 10 days = 300 kg/ha/day
    assert bg.best.params["b"] == pytest.approx(300.0, rel=1e-6)


def test_missing_planting_date_gives_no_fit():
    ev, blocks = _blocks_events()
    blocks["planting_date"] = None
    bg = growth.fit_block(growth.add_time_axis(ev, blocks, "dap"), "F", "B")
    assert bg.best is None and "observations only" in bg.status


def test_gdd_axis_requires_complete_weather():
    ev, blocks = _blocks_events()
    dates = pd.date_range("2026-06-01", "2026-09-30")
    w = pd.DataFrame({"date": dates, "tmax_c": 32.0, "tmin_c": 20.0, "precip_mm": 0.0})   # 10.5 GDD/day
    et = growth.add_time_axis(ev, blocks, "gdd", {"F": w}, gdd_base=15.5)
    assert et["t"].iat[0] == pytest.approx(10.5 * 81)
    et2 = growth.add_time_axis(ev, blocks, "gdd", {"F": w.iloc[:50]})
    assert et2["t"].isna().all()
    assert growth.mean_daily_gdd(w, "2026-09-19") == pytest.approx(10.5)


def test_block_projection_anchored_on_latest_observation():
    ev, blocks = _blocks_events()
    bg = growth.fit_block(growth.add_time_axis(ev, blocks, "dap"), "F", "B", "us1_kg_ha")
    proj = bg.project(horizon_days=10)
    last_obs = ev["us1_kg_ha"].iat[-1]
    assert proj["projected_kg_ha"].iat[0] == pytest.approx(last_obs)
    assert proj["projected_kg_ha"].iat[10] == pytest.approx(last_obs + 10 * bg.best.params["b"])
    # interval at day 0 reflects only the observation's sampling error
    se = ev["us1_kg_ha_se"].iat[-1]
    assert (proj["hi_kg_ha"].iat[0] - proj["lo_kg_ha"].iat[0]) / 2 == pytest.approx(1.6449 * se, rel=1e-3)
    assert (proj["hi_kg_ha"] - proj["lo_kg_ha"]).is_monotonic_increasing
    assert proj["date"].iat[0] == ev["date"].iat[-1]


def test_season_separates_plantings():
    ev, blocks = _blocks_events()
    ev2 = ev.copy()
    ev2["season"] = "2025"
    both = pd.concat([ev, ev2])
    bg = growth.fit_block(growth.add_time_axis(both, pd.concat([blocks, blocks.assign(season="2025",
                          planting_date="2025-06-01")]), "dap"), "F", "B", season="2025")
    assert bg.n_dates == 4 and bg.best.params["b"] == pytest.approx(300.0, rel=1e-6)


def test_share_trend_uses_all_digs():
    ev = _events([0.30, 0.40, 0.45, 0.60], ["2026-09-01", "2026-09-08", "2026-09-15", "2026-09-22"])
    slope = ev["us1_share_trend_per_day"].iat[-1]
    d = np.array([0, 7, 14, 21.0])
    assert slope == pytest.approx(np.polyfit(d, ev["us1_share"].to_numpy(), 1)[0])
