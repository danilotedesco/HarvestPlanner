"""Integrated progressive-harvest decision engine (Level 2: biological + operational).

Connects, per field block and crop season:

    test digs & grades -> readiness vs grower targets   (testdig.assess_block)
    repeated digs      -> calibrated growth increments  (growth.fit_block / projection)
    weather & access   -> operational blockers, no-harvest days
    crew, diggers, hauling, curing/storage -> daily capacity and binding constraint
                       -> ranked actions + block harvest calendar + labour requirement

Design rules
------------
* Crop readiness comes only from test digs. The estimated yield map is NEVER a
  readiness signal and never affects the ranking; when no dig-based mass exists it is
  shown only as a labelled retrospective quantity for the Level 1 demonstration.
* The ranking is lexicographic and fully explained (no hidden weights):
  action tier -> urgency within the tier -> confidence. The grower can override any
  priority or action; the schedule then follows the grower's decision.
* Every production figure carries its evidence source.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

from . import growth, testdig

ACTIONS = ["Harvest candidate", "Test-dig", "Revisit / defer", "Monitor"]
TIER = {a: i for i, a in enumerate(ACTIONS)}
GROWER_ACTIONS = ["(follow recommendation)", "Harvest", "Test-dig", "Wait / monitor", "Skip"]

SRC_CALIBRATED = "Calibrated estimate (latest dig + modelled growth)"
SRC_OBSERVED = "Observed (latest test dig)"
SRC_MAP = "Estimated yield map (field inspection, interpolated)"
SRC_NONE = "No estimate"


# --------------------------------------------------------------------------- operations
@dataclass
class Operations:
    """Farm resources. Any capacity left as None is treated as not limiting."""
    workers: int = 12
    kg_per_worker_day: float = 400.0
    hours_per_day: float = 8.0
    diggers: int = 0                                  # 0 = digging not limiting
    dig_ha_per_digger_day: float = 2.0
    haul_kg_per_day: Optional[float] = None           # trucks x loads x kg/load
    curing_intake_kg_per_day: Optional[float] = None  # receiving rate of curing rooms
    storage_remaining_kg: Optional[float] = None      # space left in curing/storage
    harvest_days_per_week: int = 6                    # Sundays off by default
    horizon_days: int = 21
    target_finish_days: int = 3                       # for "workers needed to finish a block in N days"

    @property
    def picking_kg_day(self) -> float:
        return self.workers * self.kg_per_worker_day

    @property
    def dig_ha_day(self) -> Optional[float]:
        return self.diggers * self.dig_ha_per_digger_day if self.diggers > 0 else None

    def daily_limits(self, kg_ha: float) -> Dict[str, float]:
        lim = {"picking (crew)": self.picking_kg_day}
        if self.dig_ha_day:
            lim["digging (equipment)"] = self.dig_ha_day * kg_ha if kg_ha > 0 else math.inf
        if self.haul_kg_per_day:
            lim["hauling (transport)"] = self.haul_kg_per_day
        if self.curing_intake_kg_per_day:
            lim["curing intake"] = self.curing_intake_kg_per_day
        return lim


# --------------------------------------------------------------------------- inventory
def block_inventory(cells_with_blocks: Dict[str, pd.DataFrame], planting: Optional[pd.DataFrame] = None) -> pd.DataFrame:
    """Block areas (and retrospective mapped yield) from map cells that carry a ``block`` column."""
    rows = []
    for f, c in cells_with_blocks.items():
        for b, g in c.groupby("block", sort=False):
            rows.append({"field": f, "block": str(b), "area_ha": float(g["area_ha"].sum()),
                         "mapped_final_kg_ha": float(g["production_kg"].sum() / g["area_ha"].sum()),
                         "cells": int(len(g))})
    inv = pd.DataFrame(rows)
    if planting is not None and not planting.empty:
        cols = [c for c in ("field", "block", "season", "planting_date", "cultivar") if c in planting]
        inv = inv.merge(planting[cols].astype({"field": str, "block": str}), on=["field", "block"], how="outer")
    return inv


# --------------------------------------------------------------------------- per-block decision
@dataclass
class DecisionInputs:
    events: pd.DataFrame                    # testdig.summarise_events output (may be empty)
    blocks: pd.DataFrame                    # field, block, area_ha, [season, planting_date, mapped_final_kg_ha]
    as_of: pd.Timestamp
    rules: testdig.ReadinessRules
    ops: Operations
    field_status: Dict[str, testdig.OperationalStatus] = field(default_factory=dict)
    growth_axis: str = "dap"
    weather: Optional[Dict[str, pd.DataFrame]] = None
    gdd_base: float = 15.5
    gdd_upper: Optional[float] = None
    synthetic: bool = False


def _confidence_rank(c: str) -> int:
    return {"good": 0, "moderate": 1}.get(str(c), 2)


def evaluate_blocks(inp: DecisionInputs) -> pd.DataFrame:
    """One row per block with readiness, growth, production estimate, labour and reasons."""
    as_of = pd.Timestamp(inp.as_of).normalize()
    ev = inp.events
    if ev is None or ev.empty:
        ev = pd.DataFrame({"field": pd.Series(dtype=str), "block": pd.Series(dtype=str),
                           "date": pd.Series(dtype="datetime64[ns]")})
    ev_t = growth.add_time_axis(ev, inp.blocks, inp.growth_axis, inp.weather, inp.gdd_base, inp.gdd_upper) \
        if not ev.empty else ev
    rows = []
    for _, b in inp.blocks.iterrows():
        f, blk = str(b["field"]), str(b["block"])
        season = b.get("season")
        season = None if season is None or pd.isna(season) or str(season) == "" else str(season)
        pdate = pd.to_datetime(b.get("planting_date"), errors="coerce")
        status = inp.field_status.get(f, testdig.OperationalStatus())
        a = testdig.assess_block(ev, f, blk, as_of, None if pd.isna(pdate) else pdate, inp.rules, status, season)
        area = float(b.get("area_ha")) if pd.notna(b.get("area_ha", np.nan)) else float("nan")
        row = a.as_row()
        row.update({"season": season, "area_ha": area, "planting_date": pdate,
                    "mapped_final_kg_ha": b.get("mapped_final_kg_ha", np.nan)})

        # ---- production estimate (marketable roots) with evidence source
        kg_ha, lo, hi, src, growth_status, rate = np.nan, np.nan, np.nan, SRC_NONE, "no digs", np.nan
        if not ev.empty and a.last_dig is not None:
            bg = growth.fit_block(ev_t, f, blk, "marketable_kg_ha", season, inp.growth_axis)
            growth_status = bg.status
            obs = float(bg.anchor_kg_ha)
            days_since = int((as_of - pd.Timestamp(a.last_dig)).days)
            t_per_day = 1.0
            if inp.growth_axis == "gdd" and inp.weather and f in inp.weather:
                t_per_day = growth.mean_daily_gdd(inp.weather[f], as_of, 14, inp.gdd_base, inp.gdd_upper)
            proj = bg.project(max(days_since, 0), t_per_day) if bg.best is not None and np.isfinite(t_per_day) else None
            if proj is not None and days_since > 0:
                kg_ha, lo, hi = (float(proj[c].iat[-1]) for c in ("projected_kg_ha", "lo_kg_ha", "hi_kg_ha"))
                src = SRC_CALIBRATED
                rate = float(bg.best.rate(bg.anchor_t) * t_per_day)
            else:
                kg_ha, src = obs, SRC_OBSERVED
                se = bg.anchor_se
                if np.isfinite(se):
                    lo, hi = obs - 1.645 * se, obs + 1.645 * se
                if bg.best is not None:
                    rate = float(bg.best.rate(bg.anchor_t) * t_per_day)
        elif pd.notna(row["mapped_final_kg_ha"]):
            kg_ha, src = float(row["mapped_final_kg_ha"]), SRC_MAP
        row.update({"est_marketable_kg_ha": kg_ha, "est_kg_ha_lo": lo, "est_kg_ha_hi": hi,
                    "estimate_source": src, "growth_model": growth_status, "growth_rate_kg_ha_day": rate})
        prod = kg_ha * area if np.isfinite(kg_ha) and np.isfinite(area) else np.nan
        row["est_production_kg"] = prod
        row["est_production_lo_kg"] = lo * area if np.isfinite(lo) and np.isfinite(area) else np.nan
        row["est_production_hi_kg"] = hi * area if np.isfinite(hi) and np.isfinite(area) else np.nan

        # ---- labour and capacity for this block
        o = inp.ops
        row["worker_days_needed"] = prod / o.kg_per_worker_day if np.isfinite(prod) else np.nan
        lims = o.daily_limits(kg_ha if np.isfinite(kg_ha) else 0.0)
        bind = min(lims, key=lims.get)
        row["daily_capacity_kg"] = lims[bind]
        row["binding_constraint"] = bind
        row["crew_days_needed"] = prod / lims[bind] if np.isfinite(prod) and lims[bind] > 0 else np.nan
        row["workers_to_finish_in_target_days"] = math.ceil(prod / (o.target_finish_days * o.kg_per_worker_day) - 1e-9) \
            if np.isfinite(prod) else np.nan
        row["operational_blockers"] = "; ".join(status.blockers())
        rows.append(row)
    return pd.DataFrame(rows)


def rank_blocks(ev_blocks: pd.DataFrame, rules: testdig.ReadinessRules) -> pd.DataFrame:
    """Lexicographic, explained ranking. The mapped yield is not used."""
    d = ev_blocks.copy()
    d["tier"] = d["state"].map(TIER)
    oversize = d["flags"].fillna("").str.contains("oversizing")
    margin = d["us1_share"].astype(float) - rules.target_us1_share
    proj = pd.to_datetime(d["projected_target_date"], errors="coerce")
    d["_k1"] = np.where(oversize, 0, 1)                                       # oversizing first
    d["_k2"] = -margin.fillna(-9)                                             # most mature first
    d["_k3"] = proj.fillna(pd.Timestamp.max).astype("int64") // 10 ** 9       # sooner target first
    d["_k4"] = d["confidence"].map(_confidence_rank)
    no_data = d["last_test_dig"].isna()
    d["_k0"] = np.where((d["state"] == "Test-dig") & no_data, 1, 0)           # undug blocks after near-ready ones
    d = d.sort_values(["tier", "_k0", "_k1", "_k2", "_k3", "_k4"]).reset_index(drop=True)
    d["rank"] = np.arange(1, len(d) + 1)

    def why(r) -> str:
        parts = [f"{r['state']} (tier {int(r['tier']) + 1} of 4)"]
        if "oversizing" in str(r["flags"]):
            parts.append("oversizing risk")
        if pd.notna(r["us1_share"]):
            sh = r["us1_share"]
            parts.append(f"U.S. No. 1 {sh:.1%}" if abs(sh - rules.target_us1_share) < 0.01 else f"U.S. No. 1 {sh:.0%}")
            parts[-1] += f" vs target {rules.target_us1_share:.0%}"
        else:
            parts.append("no test dig yet")
        if pd.notna(r.get("projected_target_date")):
            parts.append(f"target expected ~{pd.Timestamp(r['projected_target_date']):%b %d}")
        parts.append(f"confidence {r['confidence']}")
        if r.get("operational_blockers"):
            parts.append("blocked: " + r["operational_blockers"])
        return " · ".join(parts)

    d["rank_basis"] = d.apply(why, axis=1)
    return d.drop(columns=["_k0", "_k1", "_k2", "_k3", "_k4"])


def apply_overrides(ranked: pd.DataFrame, overrides: Optional[pd.DataFrame]) -> pd.DataFrame:
    """Merge grower priorities/actions. ``overrides``: field, block, grower_priority, grower_action, grower_note."""
    d = ranked.copy()
    for c, default in (("grower_priority", np.nan), ("grower_action", GROWER_ACTIONS[0]), ("grower_note", "")):
        d[c] = default
    if overrides is not None and not overrides.empty:
        o = overrides.set_index(["field", "block"])
        for i, r in d.iterrows():
            k = (r["field"], r["block"])
            if k in o.index:
                for c in ("grower_priority", "grower_action", "grower_note"):
                    if c in o.columns and pd.notna(o.at[k, c]) and str(o.at[k, c]) != "":
                        d.at[i, c] = o.at[k, c]
    gmap = {"Harvest": "Harvest candidate", "Test-dig": "Test-dig", "Wait / monitor": "Monitor", "Skip": "Revisit / defer"}
    d["final_action"] = [gmap.get(str(g), s) for g, s in zip(d["grower_action"], d["state"])]
    d["decided_by"] = np.where(d["grower_action"].astype(str).isin(gmap.keys()), "grower", "recommendation")
    gp = pd.to_numeric(d["grower_priority"], errors="coerce")
    d["final_priority"] = gp.fillna(d["rank"].astype(float))
    d["_grower_first"] = np.where(gp.notna(), 0, 1)      # a grower's priority wins ties
    d = d.sort_values(["final_priority", "_grower_first", "rank"]).drop(columns="_grower_first").reset_index(drop=True)
    d["final_priority"] = np.arange(1, len(d) + 1)
    return d


# --------------------------------------------------------------------------- scheduling
def schedule_harvest(decided: pd.DataFrame, ops: Operations, start, field_status=None,
                     not_before: Optional[Dict[tuple, pd.Timestamp]] = None) -> tuple:
    """Day-by-day harvest calendar for blocks whose final action is Harvest candidate.

    Blocks are taken in final priority order. Each day the crew works one block at a time
    (moving on when a block is finished) and the day's mass is limited by the tightest of:
    picking, digging (area x block yield), hauling, curing intake; total mass by remaining
    storage. Days off and per-field no-harvest dates (e.g. forecast rain) are skipped.
    ``not_before`` maps (field, block) to the earliest date that block may start (used by
    the "What if I wait?" scenarios). Returns (calendar, block_summary).
    """
    field_status = field_status or {}
    not_before = {k: pd.Timestamp(v).normalize() for k, v in (not_before or {}).items()}
    todo = decided[(decided["final_action"] == "Harvest candidate") & decided["est_production_kg"].notna()
                   & decided["area_ha"].notna() & (decided["est_marketable_kg_ha"] > 0)].copy()
    storage = ops.storage_remaining_kg if ops.storage_remaining_kg else math.inf
    cal = []
    day = pd.Timestamp(start).normalize()
    end = day + pd.Timedelta(days=ops.horizon_days - 1)
    queue = [r for _, r in todo.iterrows()]
    left_kg = {(r["field"], r["block"]): float(r["est_production_kg"]) for r in queue}
    first, last, why_stop = {}, {}, {}
    kg_limits = {"picking (crew)": ops.picking_kg_day}
    if ops.haul_kg_per_day:
        kg_limits["hauling (transport)"] = ops.haul_kg_per_day
    if ops.curing_intake_kg_per_day:
        kg_limits["curing intake"] = ops.curing_intake_kg_per_day
    while queue and day <= end and storage > 1e-9:
        if ops.harvest_days_per_week < 7 and day.dayofweek >= ops.harvest_days_per_week:
            day += pd.Timedelta(days=1)
            continue
        kg_left = dict(kg_limits)                       # remaining mass capacity per limit today
        ha_left = ops.dig_ha_day if ops.dig_ha_day else math.inf
        for r in list(queue):
            k = (r["field"], r["block"])
            st = field_status.get(r["field"])
            if st is not None and day.date() in {pd.Timestamp(x).date() for x in st.no_harvest_dates}:
                continue                                # this field is unworkable today
            if k in not_before and day < not_before[k]:
                continue                                # the grower chose to wait with this block
            kg_ha = float(r["est_marketable_kg_ha"])
            cands = dict(kg_left)
            cands["digging (equipment)"] = ha_left * kg_ha
            cands["storage space"] = storage
            cands["block finished"] = left_kg[k]
            bind = min(cands, key=cands.get)
            take = cands[bind]
            if take <= 1e-9:
                break
            left_kg[k] -= take
            storage -= take
            ha_left -= take / kg_ha
            for n in kg_left:
                kg_left[n] -= take
            first.setdefault(k, day)
            last[k] = day
            cal.append({"date": day, "field": r["field"], "block": r["block"], "harvest_kg": take,
                        "harvest_area_ha": take / kg_ha, "worker_days": take / ops.kg_per_worker_day,
                        "limited_by": bind})
            if bind == "block finished":
                queue = [q for q in queue if q is not r]     # by identity: rows are Series
                continue                                # capacity left: move to the next block
            if bind == "storage space":
                why_stop.update({(q["field"], q["block"]): "storage full" for q in queue})
            break                                       # today's capacity is used up
        day += pd.Timedelta(days=1)
    summ = []
    for _, r in todo.iterrows():
        k = (r["field"], r["block"])
        done = float(r["est_production_kg"]) - left_kg[k]
        summ.append({"field": r["field"], "block": r["block"], "planned_start": first.get(k),
                     "planned_end": last.get(k), "planned_kg": done,
                     "planned_area_ha": done / float(r["est_marketable_kg_ha"]),
                     "complete_in_horizon": left_kg[k] <= 1e-6,
                     "note": why_stop.get(k, "" if left_kg[k] <= 1e-6 else "not finished within planning horizon")})
    return pd.DataFrame(cal), pd.DataFrame(summ)


def calendar_constraints(calendar: pd.DataFrame) -> pd.DataFrame:
    """Which constraint limited each harvest day (the 'what limits us' summary)."""
    if calendar.empty:
        return pd.DataFrame(columns=["limited_by", "days"])
    daily = calendar.groupby("date")["limited_by"].agg(lambda s: s.iloc[-1])
    return daily.value_counts().rename_axis("limited_by").reset_index(name="days")


# --------------------------------------------------------------------------- zones inside a block
def zone_summary(cells: pd.DataFrame, field_name: str, block: str, kg_per_worker_day: float) -> pd.DataFrame:
    """Connected yield zones within one block (retrospective map information, Level 1)."""
    c = cells[(cells["field"] == field_name) & (cells["block"] == block)]
    if c.empty or "subarea_id" not in c:
        return pd.DataFrame()
    z = c.groupby(["subarea_id", "yield_class_label"], as_index=False).agg(
        cells=("cell_id", "count"), area_ha=("area_ha", "sum"), mapped_kg_ha=("yield_kg_ha", "mean"),
        mapped_production_kg=("production_kg", "sum"), priority=("subarea_priority", "first"))
    z["worker_days_at_map_yield"] = z["mapped_production_kg"] / kg_per_worker_day
    return z.sort_values("priority").reset_index(drop=True)


# --------------------------------------------------------------------------- one call
@dataclass
class DecisionResult:
    table: pd.DataFrame
    calendar: pd.DataFrame
    block_plan: pd.DataFrame
    constraints: pd.DataFrame
    inputs: DecisionInputs

    def answers(self) -> Dict[str, object]:
        """Plain answers to the grower's questions (used by the app and the report)."""
        t = self.table
        harvest = t[t["final_action"] == "Harvest candidate"]
        dig = t[t["final_action"] == "Test-dig"]
        blocked = t[t["final_action"] == "Revisit / defer"]
        nxt = harvest.iloc[0] if len(harvest) else None
        return {
            "harvest_next": None if nxt is None else f"{nxt['field']} · {nxt['block']}",
            "harvest_next_row": nxt,
            "test_dig": [f"{r['field']} · {r['block']}" for _, r in dig.iterrows()],
            "harvest_area_ha": float(harvest["area_ha"].sum()) if len(harvest) else 0.0,
            "harvest_kg": float(harvest["est_production_kg"].sum()) if len(harvest) else 0.0,
            "worker_days": float(harvest["worker_days_needed"].sum()) if len(harvest) else 0.0,
            "calendar_days": int(self.calendar["date"].nunique()) if not self.calendar.empty else 0,
            "unfinished": [f"{r['field']} · {r['block']}" + ("" if r["note"] == "not finished within planning horizon"
                                                             else f" ({r['note']})")
                           for _, r in self.block_plan.iterrows() if not r["complete_in_horizon"]]
                          if not self.block_plan.empty else [],
            "crew_days_total": float(harvest["crew_days_needed"].sum()) if len(harvest) else 0.0,
            "constraints": self.constraints,
            "blocked": [f"{r['field']} · {r['block']}: {r['operational_blockers'] or r['reasons']}"
                        for _, r in blocked.iterrows()],
        }


def decide(inp: DecisionInputs, overrides: Optional[pd.DataFrame] = None, start=None) -> DecisionResult:
    ranked = rank_blocks(evaluate_blocks(inp), inp.rules)
    decided = apply_overrides(ranked, overrides)
    cal, plan = schedule_harvest(decided, inp.ops, start or inp.as_of, inp.field_status)
    return DecisionResult(decided, cal, plan, calendar_constraints(cal), inp)


# =========================================================================== "What if I wait?"
DEFAULT_DELAYS = (0, 2, 3, 5, 7, 10, 14)


def _trend(events: pd.DataFrame, f: str, b: str, col: str, season=None):
    """Least-squares slope (per day) of a share over all digs, and the latest value/date."""
    e = events[(events["field"] == f) & (events["block"] == b)]
    if season is not None and "season" in e:
        e = e[e["season"].astype(str) == str(season)]
    e = e.dropna(subset=[col]).sort_values("date")
    if e.empty:
        return np.nan, np.nan, None
    last, last_date = float(e[col].iat[-1]), e["date"].iat[-1]
    if len(e) < 2:
        return np.nan, last, last_date
    d = (e["date"] - e["date"].iat[0]).dt.days.to_numpy(float)
    slope = float(np.polyfit(d, e[col].to_numpy(float), 1)[0]) if len(e) >= 3 else \
        float((e[col].iat[-1] - e[col].iat[0]) / max(d[-1], 1))
    return slope, last, last_date


def postpone_scenario(result: "DecisionResult", field_name: str, block: str,
                      delays=DEFAULT_DELAYS, literature_rates_kg_ha_day=None) -> pd.DataFrame:
    """Compare starting one block now with starting it 2, 3, 5 ... days later.

    For each delay the block's marketable yield at its start date comes from:
      * the CALIBRATED growth (latest dig + fitted increment, with a 90 % range) when the
        block's digs support a growth fit; otherwise
      * a LITERATURE sensitivity range (low / central / high kg/ha/day added to the
        latest dig value) - clearly a textbook scenario, not a prediction.
    Grade shares are straight-line TRENDS of the digs (bounded 0-100 %). The whole harvest
    calendar is re-simulated with the block held back, so effects on other blocks, crew
    days and finishing dates are shown. Losses, prices and storage quality are not modelled.
    """
    from . import bulking as _bulk
    inp = result.inputs
    t = result.table
    row = t[(t["field"] == field_name) & (t["block"] == block)]
    if row.empty:
        raise KeyError(f"{field_name} / {block} not in the decision table")
    r = row.iloc[0]
    season = r.get("season") if pd.notna(r.get("season")) else None
    area = float(r["area_ha"])
    ev = inp.events if inp.events is not None else pd.DataFrame()
    as_of = pd.Timestamp(inp.as_of).normalize()

    # growth source
    bg, source, t_per_day = None, "none", 1.0
    if not ev.empty:
        ev_t = growth.add_time_axis(ev, inp.blocks, inp.growth_axis, inp.weather, inp.gdd_base, inp.gdd_upper)
        bg = growth.fit_block(ev_t, field_name, block, "marketable_kg_ha", season, inp.growth_axis)
        if inp.growth_axis == "gdd" and inp.weather and field_name in inp.weather:
            t_per_day = growth.mean_daily_gdd(inp.weather[field_name], as_of, 14, inp.gdd_base, inp.gdd_upper)
        if bg.best is not None and np.isfinite(bg.anchor_t) and np.isfinite(t_per_day):
            source = "calibrated"
        elif bg.anchor_date is not None:
            source = "literature"
    # Without any dig there is no observed starting mass: the estimated yield map is not used here.
    lit = literature_rates_kg_ha_day or {
        "low": _bulk.DEFAULT_SCENARIOS[0].rate_kg_ha_day, "central": _bulk.DEFAULT_SCENARIOS[1].rate_kg_ha_day,
        "high": _bulk.DEFAULT_SCENARIOS[3].rate_kg_ha_day}

    us1_slope, us1_last, us1_date = _trend(ev, field_name, block, "us1_share", season) if not ev.empty else (np.nan, np.nan, None)
    jum_slope, jum_last, _ = _trend(ev, field_name, block, "jumbo_share", season) if not ev.empty else (np.nan, np.nan, None)

    base_plan = result.block_plan
    base_row = base_plan[(base_plan["field"] == field_name) & (base_plan["block"] == block)] if not base_plan.empty else base_plan
    start0 = pd.Timestamp(base_row["planned_start"].iat[0]) if len(base_row) and pd.notna(base_row["planned_start"].iat[0]) \
        else as_of
    decided = result.table.copy()
    in_plan = bool((decided.loc[row.index, "final_action"] == "Harvest candidate").iat[0])
    if not in_plan:                                    # evaluate as if the grower decided to harvest it
        decided.loc[row.index, "final_action"] = "Harvest candidate"

    import dataclasses
    ops_long = dataclasses.replace(inp.ops, horizon_days=inp.ops.horizon_days + int(max(delays)))
    rows = []
    for dly in delays:
        start = start0 + pd.Timedelta(days=int(dly))
        days_from_anchor = (start - (bg.anchor_date if bg is not None and bg.anchor_date is not None else as_of)).days
        if source == "calibrated":
            proj = bg.project(max(days_from_anchor, 0), t_per_day)
            kg_ha = float(proj["projected_kg_ha"].iat[-1])
            lo, hi = float(proj["lo_kg_ha"].iat[-1]), float(proj["hi_kg_ha"].iat[-1])
        elif source == "literature":
            base = float(bg.anchor_kg_ha)
            dd = max(days_from_anchor, 0)
            kg_ha = base + lit["central"] * dd
            lo, hi = base + lit["low"] * dd, base + lit["high"] * dd
        else:
            kg_ha = lo = hi = np.nan
        days_since_dig = (start - us1_date).days if us1_date is not None else np.nan
        us1 = float(np.clip(us1_last + us1_slope * days_since_dig, 0, 1)) if np.isfinite(us1_slope) else us1_last
        jum = float(np.clip(jum_last + jum_slope * days_since_dig, 0, 1)) if np.isfinite(jum_slope) else jum_last

        d2 = decided.copy()
        d2.loc[row.index, "est_marketable_kg_ha"] = kg_ha
        d2.loc[row.index, "est_production_kg"] = kg_ha * area if np.isfinite(kg_ha) else np.nan
        cal, plan = schedule_harvest(d2, ops_long, as_of, inp.field_status,
                                     not_before={(field_name, block): start})
        me = plan[(plan["field"] == field_name) & (plan["block"] == block)] if not plan.empty else plan
        rain = 0
        st = inp.field_status.get(field_name)
        if st is not None and st.no_harvest_dates:
            rain = sum(1 for x in st.no_harvest_dates if start <= pd.Timestamp(x) <= start + pd.Timedelta(days=7))
        rows.append({
            "delay_days": int(dly), "start": start,
            "block_finish": me["planned_end"].iat[0] if len(me) else pd.NaT,
            "block_complete": bool(me["complete_in_horizon"].iat[0]) if len(me) else False,
            "all_finish": cal["date"].max() if not cal.empty else pd.NaT,
            "harvest_days": int(cal["date"].nunique()) if not cal.empty else 0,
            "est_kg_ha": kg_ha, "est_kg_ha_lo": lo, "est_kg_ha_hi": hi,
            "block_kg": kg_ha * area if np.isfinite(kg_ha) else np.nan,
            "block_worker_days": kg_ha * area / inp.ops.kg_per_worker_day if np.isfinite(kg_ha) else np.nan,
            "us1_share": us1, "jumbo_share": jum,
            "jumbo_over_limit": bool(np.isfinite(jum) and jum > inp.rules.max_jumbo_share),
            "rain_days_first_week": rain,
            "planned_total_kg": float(cal["harvest_kg"].sum()) if not cal.empty else 0.0,
            "mass_source": source, "block_in_plan": in_plan,
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        b0 = out.iloc[0]
        out["extra_kg_vs_now"] = out["block_kg"] - b0["block_kg"]
        out["extra_worker_days_vs_now"] = out["block_worker_days"] - b0["block_worker_days"]
        out["all_finish_shift_days"] = (pd.to_datetime(out["all_finish"]) - pd.to_datetime(b0["all_finish"])).dt.days
    out.attrs.update(field=field_name, block=block, area_ha=area, source=source,
                     literature_rates=lit, us1_slope=us1_slope, jumbo_slope=jum_slope)
    return out
