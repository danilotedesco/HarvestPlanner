"""Generate the SYNTHETIC demonstration test-dig file (clearly labelled; not field data).

The records exist only to show the test-dig -> readiness -> growth-curve workflow before
real repeated digs exist. Every row carries data_source = "synthetic demo"; the app shows
a red "Synthetic demo data" badge whenever they are loaded.

Run:  python scripts/make_synthetic_testdigs.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from harvestplanner.blocks import band_blocks  # noqa: E402
from harvestplanner.io import load_demo_fields  # noqa: E402


def logistic(t, K, r, t50):
    return K / (1 + np.exp(-r * (t - t50)))


def main(out: Path = ROOT / "data" / "examples" / "synthetic_test_digs_DEMO.csv") -> Path:
    rng = np.random.default_rng(20261118)
    fields = load_demo_fields()
    planting = pd.Timestamp("2026-06-01")
    dates = [pd.Timestamp(d) for d in ("2026-08-25", "2026-09-01", "2026-09-08", "2026-09-15", "2026-09-22")]
    # per-block made-up growth parameters (K kg/ha total roots, rate, t50 DAP, US1 trajectory)
    params = {
        ("AREA_1", "North"): (34000, 0.060, 88, 0.33, 0.0100),
        ("AREA_1", "Middle"): (30000, 0.055, 92, 0.25, 0.0080),
        ("AREA_1", "South"): (24000, 0.050, 97, 0.18, 0.0060),
        ("AREA_2", "North"): (42000, 0.065, 86, 0.40, 0.0120),
        ("AREA_2", "Middle"): (39000, 0.060, 90, 0.35, 0.0105),
        ("AREA_2", "South"): (36000, 0.055, 94, 0.22, 0.0070),
    }
    rows = []
    for fname, g in fields.items():
        cells = g.cells.copy()
        cells["block"] = band_blocks(cells, 3, 90.0)
        for block in ("North", "Middle", "South"):
            sub = cells[cells["block"] == block]
            K, r, t50, s0, ds = params[(fname, block)]
            for d in dates:
                dap = (d - planting).days
                for k in range(4):
                    c = sub.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
                    total = logistic(dap, K, r, t50) * rng.normal(1, 0.08)
                    us1_share = np.clip(s0 + ds * (dap - 86) + rng.normal(0, 0.03), 0.05, 0.85)
                    jumbo_share = np.clip(0.02 + 0.004 * max(dap - 100, 0) + rng.normal(0, 0.01), 0, 0.4)
                    cull_share = np.clip(rng.normal(0.06, 0.015), 0.01, 0.2)
                    canner_share = max(0.0, 1 - us1_share - jumbo_share - cull_share)
                    area_m2 = 50 * 0.3048 * 40 * 0.0254  # 50 ft x 40 in
                    kg = total * area_m2 / 1e4
                    rows.append({"field": fname, "block": block, "sample_id": f"{fname[-1]}{block[0]}{d:%m%d}{k + 1}",
                                 "date": d.date().isoformat(), "x": round(c["cx"] + rng.uniform(-4, 4), 1),
                                 "y": round(c["cy"] + rng.uniform(-4, 4), 1), "row_length_ft": 50, "row_spacing_in": 40,
                                 "plants": int(rng.integers(38, 46)),
                                 "us1_kg": round(kg * us1_share, 2), "canner_kg": round(kg * canner_share, 2),
                                 "jumbo_kg": round(kg * jumbo_share, 2), "cull_kg": round(kg * cull_share, 2),
                                 "data_source": "synthetic demo",
                                 "notes": "SYNTHETIC - generated for workflow demonstration only"})
    df = pd.DataFrame(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    blocks = pd.DataFrame([{"field": f, "block": b, "planting_date": planting.date().isoformat(),
                            "cultivar": "", "data_source": "synthetic demo"}
                           for f in fields for b in ("North", "Middle", "South")])
    blocks.to_csv(out.with_name("synthetic_blocks_DEMO.csv"), index=False)
    return out


def actuals(out: Path = ROOT / "data" / "examples" / "synthetic_actual_harvest_DEMO.csv") -> Path:
    """SYNTHETIC actual-harvest records for AREA_2 North (demo of the evaluation module only)."""
    rng = np.random.default_rng(20261119)
    days = ["2026-09-25", "2026-09-26", "2026-09-28", "2026-09-29", "2026-09-30"]
    areas = [1.20, 1.25, 0.95, 1.30, 0.68]                       # 5.38 ha in total
    rows = []
    for d, a in zip(days, areas):
        kg_ha = rng.normal(34500, 1500)
        us1, jumbo, cull = rng.normal(0.71, 0.02), rng.normal(0.09, 0.01), rng.normal(0.06, 0.01)
        tot = kg_ha * a
        delay = 3.0 if d == "2026-09-28" else 0.0
        rows.append({"field": "AREA_2", "block": "North", "season": "2026", "harvest_date": d,
                     "harvest_method": "progressive", "area_ha": round(a, 2), "total_kg": round(tot),
                     "us1_kg": round(tot * us1), "canner_kg": round(tot * (1 - us1 - jumbo - cull)),
                     "jumbo_kg": round(tot * jumbo), "cull_kg": round(tot * cull),
                     "crew_size": 40, "hours_per_worker": 9.0 - delay / 3, "equipment": "2-row chain digger + bins",
                     "delay_hours": delay, "delay_reason": "rain shower, soil too wet" if delay else "",
                     "data_source": "synthetic demo", "notes": "SYNTHETIC - workflow demonstration only"})
    pd.DataFrame(rows).to_csv(out, index=False)
    return out


if __name__ == "__main__":
    print(main())
    print(actuals())
