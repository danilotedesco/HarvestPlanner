"""Pure helpers that shape engine outputs into display tables (unit-aware, testable)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .engine import STRATEGY_LABELS
from .units import DisplayUnits


def strategy_table(summary: pd.DataFrame, u: DisplayUnits) -> pd.DataFrame:
    s = summary.copy()
    return pd.DataFrame({
        "Field": s["scope"],
        "Plan": s["strategy"].map(STRATEGY_LABELS).fillna(s["strategy"]),
        f"Harvested ({u.mass_label})": [u.mass(v) for v in s["harvested_kg_in_planning_window"]],
        f"Area ({u.area_label})": [u.area(v) for v in s["harvested_area_ha_in_planning_window"]],
        "Share of field area (%)": s["field_area_harvested_pct"],
        f"Mean yield of harvested area ({u.yield_label})": [u.yld(v) for v in s["mean_yield_of_harvested_portion_kg_ha"]],
        "Worker-days": s["worker_days_used"],
    })


def daily_table(daily: pd.DataFrame, u: DisplayUnits) -> pd.DataFrame:
    d = daily.copy()
    return pd.DataFrame({
        "Day": d["day"].astype(int),
        f"Harvested ({u.mass_label})": [u.mass(v) for v in d["harvested_kg"]],
        f"Area ({u.area_label})": [u.area(v) for v in d["harvested_area_ha"]],
        "Worker-days": d["equivalent_workers_used"].astype(float),
        "Cells touched": d["cells_touched"].astype(int),
        "Limited by": d["binding_constraint"].fillna(""),
        f"Cumulative ({u.mass_label})": [u.mass(v) for v in d["cumulative_harvested_kg"]],
        f"Cumulative area ({u.area_label})": [u.area(v) for v in d["cumulative_harvested_area_ha"]],
    })


def zones_table(sub: pd.DataFrame, field: str, u: DisplayUnits) -> pd.DataFrame:
    z = sub.sort_values("subarea_priority")
    first = z["first_harvest_day"].astype("Float64")
    return pd.DataFrame({
        "Priority": z["subarea_priority"].astype(int),
        "Zone": z["subarea_id"].str.replace(field + "_", "", regex=False),
        "Yield class": z["yield_class_label"],
        "Cells": z["cells"].astype(int),
        f"Area ({u.area_label})": [u.area(v) for v in z["area_ha"]],
        f"Mean yield ({u.yield_label})": [u.yld(v) for v in z["mean_yield_kg_ha"]],
        f"Production ({u.mass_label})": [u.mass(v) for v in z["potential_production_kg"]],
        "Planned in window (%)": 100 * z["planned_harvest_kg"] / z["potential_production_kg"],
        "Starts day": first.astype(object).where(first.notna(), None),
        "Crew-days to finish": z["days_for_current_crew_to_harvest_full_subarea"],
    })


def daily_long_for_chart(daily_by_strategy: dict, u: DisplayUnits) -> pd.DataFrame:
    rows = []
    for strat, d in daily_by_strategy.items():
        for _, r in d.iterrows():
            rows.append({"Day": int(r["day"]), "Plan": STRATEGY_LABELS.get(strat, strat),
                         "Area": u.area(float(r["harvested_area_ha"] or 0)),
                         "Harvested": u.mass(float(r["harvested_kg"] or 0)),
                         "Cumulative area": u.area(float(r["cumulative_harvested_area_ha"] or 0)),
                         "Cumulative harvested": u.mass(float(r["cumulative_harvested_kg"] or 0))})
    return pd.DataFrame(rows)


def classification_confidence(cells: pd.DataFrame) -> np.ndarray:
    """P(cell's true yield is in its assigned top class or above), from kriging SE.

    Uses a normal approximation around the kriged estimate. Only meaningful when the
    kriging variance is available (AREA_1). Returns NaN otherwise.
    """
    from scipy.stats import norm
    if "krig_se_kg_ha" not in cells:
        return np.full(len(cells), np.nan)
    thr = cells.groupby("yield_class_num")["yield_kg_ha"].min()
    lo = cells["yield_class_num"].map(thr).to_numpy(float)
    nxt = cells["yield_class_num"].map(lambda k: thr.get(k + 1, np.inf)).to_numpy(float)
    est, se = cells["yield_kg_ha"].to_numpy(float), cells["krig_se_kg_ha"].to_numpy(float)
    return norm.cdf((nxt - est) / se) - norm.cdf((lo - est) / se)
