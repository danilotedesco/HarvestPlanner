import numpy as np
import pandas as pd
import pytest

from harvestplanner import geo, units
from harvestplanner.io import cells_from_xy_table, load_yield_grid, parse_variogram, DEMO_SOURCES
from harvestplanner.shapefile_lite import read_dbf


def test_demo_cells_nodata_and_duplicates(demo_fields):
    a1, a2 = demo_fields["AREA_1"], demo_fields["AREA_2"]
    assert len(a1.cells) == 1603 and len(a2.cells) == 1614
    assert a1.report.stats["input_records"] == 3206 and a2.report.stats["input_records"] == 3228
    assert a1.report.stats["nodata_records"] == 1603 and a2.report.stats["nodata_records"] == 1614
    assert a1.cells["source_object_id"].is_unique and a2.cells["source_object_id"].is_unique
    assert np.allclose(a1.cells["area_m2"], 100.0) and np.allclose(a2.cells["area_m2"], 100.0)
    assert a1.area_ha == pytest.approx(16.03) and a2.area_ha == pytest.approx(16.14)
    assert a1.epsg == 32722 and a2.epsg == 32722
    assert not a1.report.errors and not a2.report.errors


def test_no_valid_data_silently_lost():
    """Every ObjectId with a valid value is kept (exactly one valid record per ObjectId)."""
    for name, src in DEMO_SOURCES.items():
        dbf = read_dbf(src["grid"].with_suffix(".dbf"))
        y = dbf[src["yield_field"]]
        valid_ids = set(dbf.loc[y != -9999, "ObjectId"].astype(int))
        g = load_yield_grid(src["grid"], name, src["yield_field"])
        assert set(g.cells["source_object_id"]) == valid_ids


def test_kriging_variance_detected(demo_fields):
    c = demo_fields["AREA_1"].cells
    assert "krig_se_kg_ha" in c and np.all(c["krig_se_kg_ha"] > 0)
    assert "krig_se_kg_ha" not in demo_fields["AREA_2"].cells


def test_points_are_observed_and_inside(demo_fields):
    assert len(demo_fields["AREA_1"].points) == 123 and len(demo_fields["AREA_2"].points) == 100
    assert demo_fields["AREA_1"].points["inside_grid"].all()


def test_variogram_parse(demo_fields):
    v = parse_variogram(demo_fields["AREA_2"].variogram_text)
    assert v["model"] == "Spherical" and v["range_m"] == pytest.approx(80.8861)


def test_unit_conversions():
    assert units.to_kg_ha([1.0], "t/ha")[0] == 1000
    assert units.to_kg_ha([1.0], "lb/acre")[0] == pytest.approx(1.12085, rel=1e-4)
    assert units.to_kg_ha([1.0], "bu/acre (50 lb)")[0] == pytest.approx(56.0425, rel=1e-4)
    with pytest.raises(ValueError):
        units.canonical_unit("bananas/acre")


def test_unit_screen_excludes_impossible_units(demo_fields):
    scr = {u.unit: u for u in demo_fields["AREA_1"].report.stats["unit_screen"]}
    assert scr["kg/ha"].plausible and scr["lb/acre"].plausible  # cannot be told apart by magnitude
    assert not scr["t/ha"].plausible and not scr["g/m2"].plausible and not scr["bu/acre (50 lb)"].plausible


def test_display_units():
    d = units.DisplayUnits("us")
    assert d.area(1.0) == pytest.approx(2.4710538)
    # 1 t/ha = 892.18 lb/ac = 17.84 bu/ac
    assert d.yld(1000) == pytest.approx(17.844, rel=1e-3)


def test_utm_roundtrip_and_reference_points():
    lon, lat = geo.utm_to_lonlat(500000.0, 10000000.0, 22, True)
    assert lon == pytest.approx(-51.0) and lat == pytest.approx(0.0, abs=1e-9)
    x, y = geo.lonlat_to_utm(-51.0, 1.0, 22, False)
    assert x == pytest.approx(500000.0) and y == pytest.approx(110574.39 * 0.9996, abs=0.5)  # WGS84 meridian arc 0-1 deg x k0
    rng = np.random.default_rng(1)
    lons, lats = rng.uniform(-53.5, -48.5, 50), rng.uniform(-30, -5, 50)
    x, y = geo.lonlat_to_utm(lons, lats, 22, True)
    lo2, la2 = geo.utm_to_lonlat(x, y, 22, True)
    assert np.max(np.abs(lo2 - lons)) < 1e-7 and np.max(np.abs(la2 - lats)) < 1e-7


def test_xy_table_import():
    t = pd.DataFrame({"x": [5, 15, 5, 15], "y": [5, 5, 15, 15], "yld": [20000, 30000, -9999, 25000]})
    g = cells_from_xy_table(t, "x", "y", "yld", "T", 10.0, 32616, "kg/ha")
    assert len(g.cells) == 3 and g.production_kg == pytest.approx(750.0)
