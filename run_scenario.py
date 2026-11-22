"""Reproducible batch run: config file in, every table / map / report out.

    python run_scenario.py                                  # uses config/demo_scenario.json
    python run_scenario.py --config my.json --out outputs/my_run

Writes a manifest with input-file SHA-256 hashes, the full configuration and package
versions so a result can be traced back to exactly the data and settings that made it.
Raw data are only read, never modified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from harvestplanner import __version__, actuals, bulking, decision, decisions_log, testdig  # noqa: E402
from harvestplanner.blocks import band_blocks  # noqa: E402
from harvestplanner.engine import ScenarioConfig  # noqa: E402
from harvestplanner.io import DEMO_SOURCES, HAS_GEOPANDAS, load_demo_fields  # noqa: E402
from harvestplanner.maps import day_colors, sequential_colors, static_map  # noqa: E402
from harvestplanner.report import build_decision_report, build_field_report  # noqa: E402
from harvestplanner.scenario import run_all  # noqa: E402
from harvestplanner.units import DisplayUnits  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    h.update(path.read_bytes())
    return h.hexdigest()


def main(argv=None) -> Path:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--config", default=str(ROOT / "config" / "demo_scenario.json"))
    ap.add_argument("--out", default=str(ROOT / "outputs" / "demo_run"))
    args = ap.parse_args(argv)
    conf = json.loads(Path(args.config).read_text())
    cfg = ScenarioConfig.from_dict(conf["scenario"])
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    fields = load_demo_fields(cfg.yield_unit)
    res = run_all(fields, cfg, shared_mode=conf.get("shared_crew_mode", "zones"),
                  bulking_basis=conf.get("bulking_basis", "as reported"),
                  dry_matter_fraction=conf.get("dry_matter_fraction", 0.25))
    u = DisplayUnits(conf.get("display_units", "metric"))

    res.summary().to_csv(out / "field_strategy_comparison.csv", index=False)
    res.comparison().to_csv(out / "strategy_area_comparison.csv", index=False)
    pd.concat([r.daily_all() for r in res.results.values()]).to_csv(out / "daily_schedule_by_field.csv", index=False)
    pd.concat([r.subareas for r in res.results.values()]).to_csv(out / "yield_subarea_summary.csv", index=False)
    cells = pd.concat([pd.concat(r.cells.values()) for r in res.results.values()], ignore_index=True)
    cells.to_csv(out / "cell_results_both_strategies.csv", index=False)
    pd.concat([pd.concat(r.allocations.values()) for r in res.results.values()]).to_csv(
        out / "cell_day_allocations.csv", index=False)
    if res.shared is not None:
        _c, d, a, byf = res.shared
        d.to_csv(out / "shared_crew_daily_schedule.csv", index=False)
        byf.assign(crew_moves_between_fields=byf.attrs.get("crew_moves_between_fields")).to_csv(
            out / "shared_crew_allocation_by_field.csv", index=False)
    brows = []
    for f, d in res.bulking.items():
        for k, v in d.items():
            if not k.endswith("__exposure"):
                brows.append(v.assign(field=f, strategy=k))
    pd.concat(brows).to_csv(out / "bulking_sensitivity_LITERATURE_ONLY.csv", index=False)

    for name, g in fields.items():
        fr = res.results[name]
        fig, axes = plt.subplots(1, 3, figsize=(15, 5.2))
        static_map(axes[0], g.cells, sequential_colors(g.cells["yield_kg_ha"].to_numpy()), g.cell_w, g.cell_h,
                   f"{name}: final-harvest yield (interpolated)")
        nd = int(max(1, max(fr.cells[s]["last_harvest_day"].max(skipna=True) or 1 for s in fr.cells)))
        for ax, s in zip(axes[1:], ("yield_first", "conventional_sweep_proxy")):
            days = fr.cells[s]["first_harvest_day"].astype("Float64").to_numpy(dtype=float, na_value=np.nan)
            static_map(ax, fr.cells[s], day_colors(days, nd), g.cell_w, g.cell_h,
                       {"yield_first": "Progressive plan", "conventional_sweep_proxy": "Conventional sweep (proxy)"}[s],
                       scalebar=False)
        fig.savefig(out / f"{name.lower()}_maps.png", dpi=180, bbox_inches="tight")
        plt.close(fig)

    # ---------------------------------------------------------------- Level 2 decisions
    readiness, synthetic, dres, cmp_, act_syn = None, False, None, None, False
    td = conf.get("test_digs")
    if td:
        recs, problems = testdig.normalise_records(pd.read_csv(ROOT / td["records"]))
        ev = testdig.summarise_events(recs)
        info = pd.read_csv(ROOT / td["blocks"]).astype({"field": str, "block": str})
        rules = testdig.ReadinessRules(**td.get("rules", {}))
        synthetic = testdig.is_synthetic(recs)
        tag = "_SYNTHETIC_DEMO" if synthetic else ""
        nb, brg = td.get("blocks_per_field", 3), td.get("block_row_bearing_deg", 90.0)
        cells_blocks = {}
        for name, r in res.results.items():
            c = r.prepared.copy()
            c["block"] = band_blocks(c, nb, brg)
            cells_blocks[name] = c
        inv = decision.block_inventory(cells_blocks, info)
        o = decision.Operations(**conf.get("operations", {}))
        status = {f: testdig.OperationalStatus(**v) for f, v in conf.get("field_status", {}).items()}
        inp = decision.DecisionInputs(ev, inv, pd.Timestamp(td["assess_as_of"]), rules, o, status,
                                      td.get("growth_axis", "dap"), synthetic=synthetic)
        dres = decision.decide(inp, start=pd.Timestamp(td.get("calendar_start", td["assess_as_of"])))
        readiness = dres.table
        dres.table.to_csv(out / f"decisions{tag}.csv", index=False)
        dres.calendar.to_csv(out / f"harvest_calendar{tag}.csv", index=False)
        dres.block_plan.to_csv(out / f"block_plan{tag}.csv", index=False)
        plan = decisions_log.snapshot(dres.table, dres.block_plan, td["assess_as_of"], synthetic, plan_id="batch")
        plan.to_csv(out / f"decision_log{tag}.csv", index=False)
        ah = conf.get("actual_harvest")
        if ah:
            arec, _ = actuals.normalise(pd.read_csv(ROOT / ah))
            act_syn = actuals.is_synthetic(arec)
            perf = actuals.block_performance(arec)
            cmp_ = actuals.compare_with_plan(perf, plan, o.hours_per_day)
            cmp_.to_csv(out / f"actual_vs_plan{'_SYNTHETIC_DEMO' if act_syn else ''}.csv", index=False)
        (out / f"harvest_decision_report{tag}.pdf").write_bytes(build_decision_report(
            dres.table, dres.calendar, dres.block_plan, dres.constraints, dres.answers(), o, rules,
            td["assess_as_of"], u, cells_blocks, synthetic, cmp_, act_syn, conf.get("farm_name", "")))
    for name in fields:
        (out / f"{name.lower()}_report.pdf").write_bytes(
            build_field_report(res, name, u, readiness, synthetic, conf.get("farm_name", "")))

    if HAS_GEOPANDAS:  # optional spatial export
        import geopandas as gpd
        from shapely.geometry import box
        for name, g in fields.items():
            c = res.results[name].cells["yield_first"]
            gdf = gpd.GeoDataFrame(c.drop(columns=[x for x in c.columns if x.startswith("_")]),
                                   geometry=[box(x - g.cell_w / 2, y - g.cell_h / 2, x + g.cell_w / 2, y + g.cell_h / 2)
                                             for x, y in zip(c["cx"], c["cy"])], crs=g.epsg)
            gdf.to_file(out / "harvest_plan.gpkg", layer=name.lower(), driver="GPKG")

    manifest = {
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "software_version": __version__, "python": platform.python_version(),
        "pandas": pd.__version__, "numpy": np.__version__, "geopandas_available": HAS_GEOPANDAS,
        "config_file": str(Path(args.config).name), "config": conf,
        "inputs": {name: {k: {"path": str(Path(v).relative_to(ROOT)), "sha256": sha256(Path(v))}
                          for k, v in src.items() if isinstance(v, Path) and Path(v).exists()}
                   for name, src in DEMO_SOURCES.items()},
        "evidence_notes": {
            "yield_map": "INTERPOLATED final-harvest yield; unit " + cfg.yield_unit +
                         (" (confirmed)" if cfg.yield_unit_confirmed else " (NOT confirmed)"),
            "schedules": "SIMULATED from map + ASSUMED capacity",
            "bulking": "LITERATURE sensitivity only; not added to the map",
            "readiness": "from SYNTHETIC demo test digs" if synthetic else "from test-dig records",
            "actual_harvest": "SYNTHETIC demo records" if act_syn else "field records or none",
        },
    }
    (out / "run_manifest.json").write_text(json.dumps(manifest, indent=2, default=str))
    print(f"Wrote outputs to {out}")
    return out


if __name__ == "__main__":
    main()
