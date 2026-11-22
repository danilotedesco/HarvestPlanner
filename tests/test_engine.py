"""Unit tests for the geospatial and capacity calculations on small hand-checkable grids."""
import numpy as np
import pandas as pd
import pytest

from harvestplanner.engine import (ScenarioConfig, allocate_capacity, assign_connected_subareas,
                                   classify_yield_quantiles, prepare_field, run_field, run_shared_crew,
                                   serpentine_order, start_edge_name, yield_first_order)
from tests.conftest import make_grid

NaN = np.nan


def test_quartiles_are_equal_count_and_ordered():
    cells = make_grid(np.arange(1, 17).reshape(4, 4) * 1000.0)
    out = classify_yield_quantiles(cells, 4)
    assert out["yield_class_num"].value_counts().to_dict() == {1: 4, 2: 4, 3: 4, 4: 4}
    means = out.groupby("yield_class_num")["yield_kg_ha"].mean()
    assert means.is_monotonic_increasing


def test_quartiles_with_ties_still_equal_count():
    cells = make_grid(np.full((4, 4), 5000.0))
    out = classify_yield_quantiles(cells, 4)
    assert sorted(out["yield_class_num"].value_counts()) == [4, 4, 4, 4]


def test_connectivity_diagonal_cells():
    # two high cells touching only at a corner
    grid = [[9000, 1000], [1000, 9000]]
    cells = make_grid(grid)
    cells = classify_yield_quantiles(cells, 2)
    eight = assign_connected_subareas(cells, 8)
    four = assign_connected_subareas(cells, 4)
    hi8 = eight[eight["yield_class_num"] == 2]["subarea_id"].nunique()
    hi4 = four[four["yield_class_num"] == 2]["subarea_id"].nunique()
    assert hi8 == 1 and hi4 == 2


def test_subarea_priority_class_then_mean():
    grid = [[9000, 9000, NaN, 9500], [1000, 1000, 1000, 1000]]
    cells = classify_yield_quantiles(make_grid(grid), 2)
    out = assign_connected_subareas(cells, 8)
    zones = out.drop_duplicates("subarea_id").sort_values("subarea_priority")
    # 9500 single cell is diagonal-adjacent? no: column gap -> separate zone, higher mean -> first
    assert zones.iloc[0]["yield_kg_ha"] == 9500
    assert zones.iloc[-1]["yield_class_num"] == 1


def test_cell_area_and_production():
    cells = make_grid([[20000.0]])
    assert cells["area_ha"].iat[0] == pytest.approx(0.01)
    assert cells["production_kg"].iat[0] == pytest.approx(200.0)


def test_partial_cell_allocation_and_capacity_accounting():
    # 4 cells x 0.01 ha at 30,000 kg/ha = 300 kg each; capacity 450 kg/day
    cells = prepare_field(make_grid([[30000.0, 30000.0, 30000.0, 30000.0]]), ScenarioConfig(quantiles=2))
    cfg = ScenarioConfig(workers=1, productivity_kg_per_person_day=450, working_days=2, quantiles=2)
    order = cells["cell_id"].tolist()
    out, daily, alloc = allocate_capacity(cells, order, cfg, "t")
    assert daily["harvested_kg"].tolist() == pytest.approx([450.0, 450.0])
    assert out["planned_harvest_kg"].sum() == pytest.approx(900.0)
    fr = out.set_index("cell_id").loc[order, "planned_harvest_fraction"].tolist()
    assert fr == pytest.approx([1.0, 1.0, 1.0, 0.0])
    # second cell split across day 1 and 2
    split = alloc[alloc["cell_id"] == order[1]]
    assert split["day"].tolist() == [1, 2]
    assert split["allocated_kg"].sum() == pytest.approx(300.0)
    assert split["allocated_area_ha"].sum() == pytest.approx(0.01)
    # harvested area fraction equals mass fraction inside a cell (uniform-yield assumption)
    assert out["planned_harvest_area_ha"].sum() == pytest.approx(0.03)


def test_field_finishing_early_pads_zero_days():
    cells = prepare_field(make_grid([[10000.0, 10000.0]]), ScenarioConfig(quantiles=2))
    cfg = ScenarioConfig(workers=1, productivity_kg_per_person_day=1000, working_days=4, quantiles=2)
    _, daily, _ = allocate_capacity(cells, cells["cell_id"].tolist(), cfg, "t")
    assert len(daily) == 4
    assert daily["harvested_kg"].tolist() == pytest.approx([200.0, 0, 0, 0])
    assert daily["cumulative_harvested_kg"].tolist() == pytest.approx([200.0] * 4)


def test_area_limited_digging_capacity():
    # high-yield vs low-yield cells, digging limited to 0.02 ha/day (2 cells), picking unlimited
    cells = prepare_field(make_grid([[40000.0, 40000.0, 10000.0, 10000.0]]), ScenarioConfig(quantiles=2))
    cfg = ScenarioConfig(workers=100, productivity_kg_per_person_day=1000, working_days=1,
                         dig_capacity_ha_per_day=0.02, quantiles=2)
    yf = yield_first_order(cells, cfg)
    _, d1, _ = allocate_capacity(cells, yf, cfg, "yf")
    worst = list(reversed(yf))
    _, d2, _ = allocate_capacity(cells, worst, cfg, "worst")
    assert d1["harvested_area_ha"].iat[0] == pytest.approx(0.02)
    assert d1["harvested_kg"].iat[0] == pytest.approx(800.0)
    assert d2["harvested_kg"].iat[0] == pytest.approx(200.0)
    assert d1["binding_constraint"].iat[0] in ("digging (ha)", "field complete")


def test_run_to_completion_harvests_everything(demo_fields):
    g = demo_fields["AREA_1"]
    cfg = ScenarioConfig(workers=60, productivity_kg_per_person_day=1500, run_to_completion=True)
    fr = run_field(g.cells, cfg, g.cell_w)
    for strat, c in fr.cells.items():
        assert c["planned_harvest_kg"].sum() == pytest.approx(g.production_kg, rel=1e-9)
        assert c["planned_harvest_area_ha"].sum() == pytest.approx(g.area_ha, rel=1e-9)
        d = fr.daily[strat]
        assert len(d) == int(np.ceil(g.production_kg / cfg.daily_capacity_kg - 1e-9))


def test_mass_capacity_is_strategy_independent(demo_fields):
    """With kg/person/day fixed, both strategies harvest identical kg - no labor saving."""
    for g in demo_fields.values():
        fr = run_field(g.cells, ScenarioConfig(), g.cell_w)
        kg = fr.summary.set_index("strategy")["harvested_kg_in_planning_window"]
        assert kg["yield_first"] == pytest.approx(kg["conventional_sweep_proxy"])


def test_generalised_sweep_reproduces_legacy_directions(legacy_module, demo_fields):
    g = demo_fields["AREA_2"]
    prep = prepare_field(g.cells, ScenarioConfig())
    for direction, bearing in (("east-west", 90.0), ("north-south", 0.0)):
        shim = prep.copy()

        class _Geo:
            def __init__(self, df):
                self.df = df

            @property
            def centroid(self):
                return pd.DataFrame({"x": self.df["cx"], "y": self.df["cy"]})

            @property
            def bounds(self):
                return pd.DataFrame({"minx": self.df["cx"] - 5, "maxx": self.df["cx"] + 5,
                                     "miny": self.df["cy"] - 5, "maxy": self.df["cy"] + 5})

        class _Frame(pd.DataFrame):
            @property
            def _constructor(self):
                return _Frame

            @property
            def geometry(self):
                return _Geo(self)

        legacy = legacy_module.make_conventional_sweep_order(_Frame(shim), direction=direction)
        assert serpentine_order(prep, bearing, 10.0) == legacy


def test_start_edge_names():
    assert start_edge_name(90, False) == "north"
    assert start_edge_name(90, True) == "south"
    assert start_edge_name(0, False) == "west"
    assert start_edge_name(0, True) == "east"


def test_rows_within_zone_keeps_zone_totals(demo_fields):
    g = demo_fields["AREA_1"]
    a = run_field(g.cells, ScenarioConfig(run_to_completion=True, workers=50, productivity_kg_per_person_day=2000), g.cell_w)
    b = run_field(g.cells, ScenarioConfig(run_to_completion=True, workers=50, productivity_kg_per_person_day=2000,
                                          within_zone_order="rows"), g.cell_w)
    za = a.cells["yield_first"].groupby("subarea_id")["first_harvest_day"].min()
    zb = b.cells["yield_first"].groupby("subarea_id")["first_harvest_day"].min()
    # zones start on the same day (same zone sequence & totals); only in-zone order differs
    assert (za.sort_index() == zb.sort_index()).all()


def test_shared_crew_modes(demo_fields):
    cfg = ScenarioConfig()
    preps = [prepare_field(g.cells, cfg) for g in demo_fields.values()]
    for mode in ("cells_legacy", "zones", "sequence"):
        cells, daily, alloc, by_field = run_shared_crew(preps, cfg, mode=mode, field_sequence=["AREA_1", "AREA_2"])
        assert daily["harvested_kg"].sum() == pytest.approx(cfg.total_capacity_kg)
        assert "crew_moves_between_fields" in by_field.attrs
    _, _, alloc, by_field = run_shared_crew(preps, cfg, mode="sequence", field_sequence=["AREA_1", "AREA_2"])
    assert set(alloc["field"]) == {"AREA_1"}


def test_config_roundtrip():
    cfg = ScenarioConfig(workers=20, dig_capacity_ha_per_day=1.5, row_bearing_deg=45)
    import json
    assert ScenarioConfig.from_dict(json.loads(cfg.to_json())) == cfg
