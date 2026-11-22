"""One call that runs every analysis for a set of fields; shared by the app, CLI and report."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional

import pandas as pd

from . import bulking
from .engine import FieldResult, ScenarioConfig, run_field, run_shared_crew, strategy_comparison
from .io import FieldGrid


@dataclass
class ScenarioResults:
    config: ScenarioConfig
    fields: Dict[str, FieldGrid]
    results: Dict[str, FieldResult]
    shared: Optional[tuple] = None
    shared_mode: str = "zones"
    bulking: Dict[str, Dict[str, pd.DataFrame]] = field(default_factory=dict)

    def summary(self) -> pd.DataFrame:
        return pd.concat([r.summary for r in self.results.values()], ignore_index=True)

    def comparison(self) -> pd.DataFrame:
        return pd.DataFrame([{"field": k, **strategy_comparison(r)} for k, r in self.results.items()])


def run_all(fields: Dict[str, FieldGrid], cfg: ScenarioConfig, shared_mode: str = "zones",
            bulking_basis: str = "as reported", dry_matter_fraction: float = 0.25) -> ScenarioResults:
    results = {name: run_field(g.cells, cfg, g.cell_w) for name, g in fields.items()}
    shared = None
    if len(fields) > 1:
        shared = run_shared_crew([r.prepared for r in results.values()], cfg, mode=shared_mode,
                                 cell_size=next(iter(fields.values())).cell_w)
    bulk: Dict[str, Dict[str, pd.DataFrame]] = {}
    for name, r in results.items():
        bulk[name] = {}
        for strat, daily in r.daily.items():
            exp = bulking.standing_exposure(daily, fields[name].area_ha)
            bulk[name][strat] = bulking.sensitivity_table(exp, basis=bulking_basis,
                                                          dry_matter_fraction=dry_matter_fraction)
            bulk[name][f"{strat}__exposure"] = exp
    return ScenarioResults(cfg, fields, results, shared, shared_mode, bulk)
