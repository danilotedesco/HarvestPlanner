import sys
import types
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harvestplanner.io import load_demo_fields  # noqa: E402

LEGACY_OUT = ROOT / "legacy" / "outputs"


@pytest.fixture(scope="session")
def demo_fields():
    return load_demo_fields("kg/ha")


@pytest.fixture(scope="session")
def legacy_module():
    """Import the untouched legacy harvest_engine with a stub geopandas module.

    Only functions that do not need real geometry (classification, ordering,
    allocation, summaries) are called through this module.
    """
    if "geopandas" not in sys.modules:
        stub = types.ModuleType("geopandas")
        stub.GeoDataFrame = pd.DataFrame
        sys.modules["geopandas"] = stub
    sys.path.insert(0, str(ROOT / "legacy"))
    import harvest_engine as legacy  # type: ignore
    return legacy


def make_grid(values, field="F", cell=10.0):
    """Build a cells DataFrame from a 2-D array (row 0 = north). NaN = no cell."""
    arr = np.asarray(values, dtype=float)
    rows = []
    nr = arr.shape[0]
    for r in range(nr):
        for c in range(arr.shape[1]):
            if np.isfinite(arr[r, c]):
                rows.append({"cx": c * cell + cell / 2, "cy": (nr - 1 - r) * cell + cell / 2, "yield_raw": arr[r, c]})
    df = pd.DataFrame(rows).sort_values("yield_raw", ascending=False).reset_index(drop=True)
    df.insert(0, "field", field)
    df.insert(1, "cell_id", [f"{field}_C{i + 1:04d}" for i in range(len(df))])
    df["source_object_id"] = range(len(df))
    df["area_m2"] = cell * cell
    df["area_ha"] = df["area_m2"] / 1e4
    df["yield_kg_ha"] = df["yield_raw"]
    df["production_kg"] = df["yield_kg_ha"] * df["area_ha"]
    df["ix"] = np.rint((df["cx"] - df["cx"].min()) / cell).astype(int)
    df["iy"] = np.rint((df["cy"] - df["cy"].min()) / cell).astype(int)
    return df
