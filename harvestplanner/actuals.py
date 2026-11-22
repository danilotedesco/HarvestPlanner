"""Actual harvest records: import, performance metrics, and comparison with the plan.

This module reports what was MEASURED (OBSERVED evidence) and how it differs from what
was recommended. It does not by itself show that progressive harvesting is better:
a benefit claim needs comparable records for both methods under similar conditions,
and the comparison table says when the records are not sufficient for that.

Record = one harvest event (usually one block on one day). Template columns:
field, block, season, harvest_date, harvest_method, area_ha | area_ac,
total_kg | total_lb, us1_*, canner_*, jumbo_*, cull_* (kg or lb), crew_size,
hours_per_worker, worker_hours (optional; overrides crew_size x hours_per_worker),
equipment, delay_hours, delay_reason, data_source, notes.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from .testdig import GRADES, GRADE_LABELS, MARKETABLE
from .units import HA_PER_ACRE, KG_PER_LB

TEMPLATE_COLUMNS = ["field", "block", "season", "harvest_date", "harvest_method", "area_ha", "area_ac",
                    "total_kg", "us1_kg", "canner_kg", "jumbo_kg", "cull_kg",
                    "total_lb", "us1_lb", "canner_lb", "jumbo_lb", "cull_lb",
                    "crew_size", "hours_per_worker", "worker_hours", "equipment",
                    "delay_hours", "delay_reason", "data_source", "notes"]
MIN_RECORDS_PER_METHOD = 3


def template_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=TEMPLATE_COLUMNS)


def normalise(raw: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    df = raw.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    problems: List[str] = []
    for c in ("field", "block", "harvest_date"):
        if c not in df:
            problems.append(f"Missing required column '{c}'.")
    if problems:
        return pd.DataFrame(), problems
    df["harvest_date"] = pd.to_datetime(df["harvest_date"], errors="coerce").dt.normalize()
    bad = df["harvest_date"].isna()
    if bad.any():
        problems.append(f"{int(bad.sum())} rows without a readable harvest_date were dropped.")
        df = df[~bad].copy()

    def num(c):
        return pd.to_numeric(df[c], errors="coerce") if c in df else pd.Series(np.nan, index=df.index)

    df["area_ha"] = num("area_ha").fillna(num("area_ac") * HA_PER_ACRE)
    for g in GRADES:
        df[f"{g}_kg"] = num(f"{g}_kg").fillna(num(f"{g}_lb") * KG_PER_LB)
    graded = df[[f"{g}_kg" for g in GRADES]].sum(axis=1, min_count=1)
    df["total_kg"] = num("total_kg").fillna(num("total_lb") * KG_PER_LB).fillna(graded)
    mismatch = graded.notna() & df["total_kg"].notna() & (abs(graded - df["total_kg"]) > 0.02 * df["total_kg"])
    if mismatch.any():
        problems.append(f"{int(mismatch.sum())} rows: grade weights differ from total weight by >2% "
                        "(grade shares use the graded sum).")
    if "crew_hours" in df and "hours_per_worker" not in df:
        df["hours_per_worker"] = num("crew_hours")
        problems.append("Column 'crew_hours' interpreted as hours worked per crew member.")
    df["worker_hours"] = num("worker_hours").fillna(num("crew_size") * num("hours_per_worker"))
    df["crew_size"] = num("crew_size")
    df["delay_hours"] = num("delay_hours").fillna(0.0)
    for c in ("harvest_method", "equipment", "delay_reason", "notes", "season"):
        df[c] = df[c].fillna("").astype(str) if c in df else ""
    df["season"] = np.where(df["season"] == "", df["harvest_date"].dt.year.astype(str), df["season"])
    df["data_source"] = df["data_source"].fillna("field").astype(str) if "data_source" in df else "field"
    df["field"], df["block"] = df["field"].astype(str), df["block"].astype(str)
    no_area = ~(df["area_ha"] > 0)
    if no_area.any():
        problems.append(f"{int(no_area.sum())} rows without a positive harvested area: yield per area not computed.")
    no_kg = ~(df["total_kg"] > 0)
    if no_kg.any():
        problems.append(f"{int(no_kg.sum())} rows without harvested weight.")
    no_lab = ~(df["worker_hours"] > 0)
    if no_lab.any():
        problems.append(f"{int(no_lab.sum())} rows without crew size x hours: labour productivity not computed.")

    graded_sum = graded.replace(0, np.nan)
    for g in GRADES:
        df[f"{g}_share"] = df[f"{g}_kg"] / graded_sum
    df["marketable_kg"] = df[[f"{g}_kg" for g in MARKETABLE]].sum(axis=1, min_count=1)
    df["kg_ha"] = np.where(df["area_ha"] > 0, df["total_kg"] / df["area_ha"], np.nan)
    df["kg_per_worker_hour"] = np.where(df["worker_hours"] > 0, df["total_kg"] / df["worker_hours"], np.nan)
    return df.reset_index(drop=True), problems


def is_synthetic(df: pd.DataFrame) -> bool:
    return bool(len(df)) and df["data_source"].str.lower().str.contains("synthetic").any()


def block_performance(df: pd.DataFrame) -> pd.DataFrame:
    """Measured outcome per field x block (x season)."""
    if df.empty:
        return pd.DataFrame()
    g = df.groupby(["field", "block", "season"], as_index=False)
    out = g.agg(actual_start=("harvest_date", "min"), actual_end=("harvest_date", "max"),
                harvest_days=("harvest_date", "nunique"), area_ha=("area_ha", "sum"), total_kg=("total_kg", "sum"),
                worker_hours=("worker_hours", "sum"), delay_hours=("delay_hours", "sum"),
                methods=("harvest_method", lambda s: ", ".join(sorted(set(x for x in s if x)))),
                equipment=("equipment", lambda s: ", ".join(sorted(set(x for x in s if x)))),
                delay_reasons=("delay_reason", lambda s: "; ".join(sorted(set(x for x in s if x)))),
                data_source=("data_source", lambda s: ", ".join(sorted(set(s)))))
    for gname in GRADES:
        out[f"{gname}_kg"] = g[f"{gname}_kg"].sum(min_count=1)[f"{gname}_kg"].to_numpy()
    graded = out[[f"{x}_kg" for x in GRADES]].sum(axis=1, min_count=1).replace(0, np.nan)
    for gname in GRADES:
        out[f"{gname}_share"] = out[f"{gname}_kg"] / graded
    out["kg_ha"] = out["total_kg"] / out["area_ha"].where(out["area_ha"] > 0)
    out["kg_per_worker_hour"] = out["total_kg"] / out["worker_hours"].where(out["worker_hours"] > 0)
    return out


def compare_with_plan(perf: pd.DataFrame, plan: pd.DataFrame, hours_per_day: float = 8.0) -> pd.DataFrame:
    """Join measured block outcomes to a recorded plan (decision-log rows) by field + block.

    Differences are reported, never interpreted as benefits.
    """
    if perf.empty:
        return pd.DataFrame()
    p = plan.copy() if plan is not None and not plan.empty else pd.DataFrame(columns=["field", "block"])
    for c in ("planned_start", "planned_end"):
        if c in p:
            p[c] = pd.to_datetime(p[c], errors="coerce")
    keep = [c for c in ("field", "block", "plan_id", "as_of", "recommended_action", "final_action", "decided_by",
                        "planned_start", "planned_end", "planned_kg", "planned_area_ha", "est_marketable_kg_ha",
                        "estimate_source", "est_production_kg", "worker_days_needed", "us1_share", "data_source")
            if c in p]
    m = perf.merge(p[keep].rename(columns={"data_source": "plan_data_source", "us1_share": "last_dig_us1_share"}),
                   on=["field", "block"], how="left")
    m["in_plan"] = m["recommended_action"].notna() if "recommended_action" in m else False
    if "planned_start" in m:
        m["start_vs_plan_days"] = (m["actual_start"] - m["planned_start"]).dt.days
        m["end_vs_plan_days"] = (m["actual_end"] - m["planned_end"]).dt.days
    if "est_marketable_kg_ha" in m:
        mk = m[["us1_kg", "canner_kg", "jumbo_kg"]].sum(axis=1, min_count=1)
        m["actual_marketable_kg_ha"] = mk / m["area_ha"].where(m["area_ha"] > 0)
        m["estimate_error_pct"] = 100 * (pd.to_numeric(m["est_marketable_kg_ha"], errors="coerce")
                                         - m["actual_marketable_kg_ha"]) / m["actual_marketable_kg_ha"]
    if "worker_days_needed" in m:
        m["actual_worker_days"] = m["worker_hours"] / hours_per_day
        planned_wd = pd.to_numeric(m["worker_days_needed"], errors="coerce")
        frac = (m["area_ha"] / pd.to_numeric(m.get("planned_area_ha"), errors="coerce")).clip(upper=1.0) \
            if "planned_area_ha" in m else 1.0
        m["planned_worker_days_for_area"] = planned_wd * frac
        m["labour_vs_plan_pct"] = 100 * (m["actual_worker_days"] - m["planned_worker_days_for_area"]) \
            / m["planned_worker_days_for_area"]
    if "last_dig_us1_share" in m:
        m["us1_share_vs_last_dig_pts"] = 100 * (m["us1_share"] - pd.to_numeric(m["last_dig_us1_share"], errors="coerce"))
    return m


def method_comparison(df: pd.DataFrame) -> Tuple[pd.DataFrame, str]:
    """Descriptive statistics by harvest method with an explicit sufficiency verdict."""
    if df.empty or "harvest_method" not in df:
        return pd.DataFrame(), "No records."
    d = df[df["harvest_method"] != ""]
    methods = d["harvest_method"].unique().tolist()
    if len(methods) < 2:
        return (d.groupby("harvest_method").agg(records=("total_kg", "size"),
                                                kg_per_worker_hour=("kg_per_worker_hour", "mean"),
                                                kg_ha=("kg_ha", "mean")).reset_index() if len(methods) else pd.DataFrame(),
                "Only one harvest method is recorded, so no comparison between methods is possible. "
                "Record conventional harvests on comparable blocks to evaluate progressive harvesting.")
    t = d.groupby("harvest_method").agg(records=("total_kg", "size"),
                                        kg_per_worker_hour=("kg_per_worker_hour", "mean"),
                                        kg_per_worker_hour_sd=("kg_per_worker_hour", "std"),
                                        kg_ha=("kg_ha", "mean"), us1_share=("us1_share", "mean"),
                                        delay_hours=("delay_hours", "sum")).reset_index()
    if (t["records"] < MIN_RECORDS_PER_METHOD).any():
        verdict = (f"Fewer than {MIN_RECORDS_PER_METHOD} records for at least one method: descriptive only, "
                   "no conclusion about which method performs better.")
    else:
        verdict = ("Descriptive comparison of recorded harvests. Differences can reflect blocks, dates, crews or "
                   "weather as well as the method; a designed comparison is needed before claiming a benefit.")
    return t, verdict


def productivity_summary(df: pd.DataFrame, hours_per_day: float = 8.0) -> Dict[str, float]:
    ok = df[(df["worker_hours"] > 0) & (df["total_kg"] > 0)]
    if ok.empty:
        return {}
    kgwh = ok["total_kg"].sum() / ok["worker_hours"].sum()
    return {"records": int(len(ok)), "total_kg": float(ok["total_kg"].sum()),
            "worker_hours": float(ok["worker_hours"].sum()), "kg_per_worker_hour": float(kgwh),
            "kg_per_worker_day_equiv": float(kgwh * hours_per_day),
            "record_kg_per_worker_hour_min": float(ok["kg_per_worker_hour"].min()),
            "record_kg_per_worker_hour_max": float(ok["kg_per_worker_hour"].max())}


def by_equipment(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    d = df.assign(equipment=df["equipment"].replace("", "(not recorded)"))
    return d.groupby("equipment").agg(records=("total_kg", "size"), area_ha=("area_ha", "sum"),
                                      total_kg=("total_kg", "sum"), worker_hours=("worker_hours", "sum"),
                                      delay_hours=("delay_hours", "sum")).assign(
        kg_per_worker_hour=lambda x: x["total_kg"] / x["worker_hours"].where(x["worker_hours"] > 0)).reset_index()


GRADE_NAMES = GRADE_LABELS
