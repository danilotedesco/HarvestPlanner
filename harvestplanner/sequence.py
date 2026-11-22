"""Block-by-block harvest sequence: boxes, crew, days, and what happens to blocks that wait.

Used by the farmer presentation (v0.6.0). Everything here is a transparent calculation on the
estimated yield map (field inspection samples, interpolated) plus stated assumptions:

* production per block = sum of the estimated cell production (kg, at the inspection date);
* boxes = production / box size (25 kg);
* one crew works one place at a time: daily capacity = workers x boxes per person per day x box size;
* progressive = whole blocks in the chosen order, rows swept inside each block;
  conventional  = rows swept across the whole area (the farm's practice as described for the demo);
* waiting time = calendar days from the start date until each cell is harvested;
* a *scenario* status per block (Ready / Still growing) is set by the presenter, never inferred
  from yield. Still-growing blocks gain the textbook bulking range while they wait, up to a growth
  cap; Ready blocks gain nothing and their days in the ground are reported as a risk.

Data basis (v0.7.0): the yield surface is an *estimate of root yield at the date of field
inspection*, interpolated from inspection samples. Boxes, person-days and working days always use
this estimate. Possible extra growth while a block waits is a separate textbook sensitivity
(low / central / high) and is never added to boxes or harvest time, so nothing is counted twice.

v0.8.0: the farmer pages use :func:`plan` (one call per harvest scenario). The conventional
row-by-row simulation (:func:`compare`) is kept for the research code and tests only.

Nothing here is a field-calibrated prediction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, Iterable, List, Optional

import numpy as np
import pandas as pd

from .bulking import DEFAULT_SCENARIOS
from .engine import serpentine_order

BOX_KG = 25.0
READY, GROWING, NOT_CHECKED = "Ready", "Still growing", "Not checked"
# Published bulking rates as kg/ha/day (Lowe & Wilson 1974 x Georgia plant populations): low, central, high
# Growth illustration horizon (v0.10.0). A PROJECT-SELECTED COMPUTATIONAL LIMIT, not a crop-growth
# threshold: possible extra root mass is counted for at most this many days of waiting per mapped
# cell, so a single published linear bulking rate is never extrapolated over long waits. No source
# gives 21 days specifically; it is a short (three-week) horizon chosen when the feature was added
# (v0.6.0) and kept as a fixed safeguard. Waiting beyond it is reported, not estimated.
GROWTH_HORIZON_DAYS = 21.0

TEXTBOOK_KG_HA_DAY = {"low": DEFAULT_SCENARIOS[0].rate_kg_ha_day, "central": DEFAULT_SCENARIOS[1].rate_kg_ha_day,
                      "high": DEFAULT_SCENARIOS[3].rate_kg_ha_day}


@dataclass
class Crew:
    workers: int = 12
    boxes_per_person_day: float = 120.0         # 3,000 kg/person/day: demonstration planning assumption, not validated
    days_per_week: int = 6                      # harvest days per week (Mon..)
    start: date = field(default_factory=date.today)
    box_kg: float = BOX_KG

    @property
    def boxes_per_day(self) -> float:
        return self.workers * self.boxes_per_person_day

    @property
    def kg_per_day(self) -> float:
        return self.boxes_per_day * self.box_kg


def block_stats(cells: pd.DataFrame, box_kg: float = BOX_KG) -> pd.DataFrame:
    """Area, mapped production, mean yield and boxes per block, ranked by mean yield (high first)."""
    g = cells.groupby("block", sort=False).agg(area_ha=("area_ha", "sum"), production_kg=("production_kg", "sum"))
    g["mean_kg_ha"] = g["production_kg"] / g["area_ha"]
    g["boxes"] = g["production_kg"] / box_kg
    g = g.sort_values("mean_kg_ha", ascending=False)
    g["yield_rank"] = np.arange(1, len(g) + 1)
    return g.reset_index()


def progressive_order(stats: pd.DataFrame, status: Dict[str, str]) -> List[str]:
    """Default progressive order: scenario-Ready blocks first, each group by mean yield (high first)."""
    s = stats.sort_values("mean_kg_ha", ascending=False)
    ready = [b for b in s["block"] if status.get(b) == READY]
    return ready + [b for b in s["block"] if b not in ready]


def working_dates(start: date, n: int, days_per_week: int = 6) -> List[date]:
    """The first n harvest dates from ``start``; weekdays Mon..(days_per_week) are worked."""
    out, d = [], start
    dpw = int(min(max(days_per_week, 1), 7))
    while len(out) < n:
        if d.weekday() < dpw:
            out.append(d)
        d += timedelta(days=1)
    return out


def _calendar_offset(wd: np.ndarray, dates: List[date], start: date) -> np.ndarray:
    """Working-day position (0 = start of the first harvest day) -> calendar days since start."""
    i = np.clip(np.floor(wd).astype(int), 0, len(dates) - 1)
    base = np.array([(dates[k] - start).days for k in i], dtype=float)
    return base + (wd - np.floor(wd))


def first_working_day(d: date, days_per_week: int) -> date:
    """``d`` itself if it is a harvest day, otherwise the next harvest day."""
    dpw = int(min(max(days_per_week, 1), 7))
    while d.weekday() >= dpw:
        d += timedelta(days=1)
    return d


def zone_calendar(order: List[str], work_days: Dict[str, float], start: date, days_per_week: int,
                  wait_after_previous: Dict[str, int]) -> Dict[str, dict]:
    """Whole-day zone calendar with farmer-defined waiting periods (v0.9.0).

    * The first zone starts on ``start`` (or the next harvest day if ``start`` is not one).
    * A zone needing ``work_days`` (fractional) occupies ceil(work_days) consecutive harvest days.
    * The next zone may start once ``wait`` full calendar days have passed after the previous zone's
      finishing day, i.e. on the first harvest day on or after finish + wait + 1. A wait of 0 means
      the next harvest day after the previous zone finishes. The first zone's wait is always 0.
    * One crew: zones never overlap.
    Returns {zone: {"dates": [harvest dates], "start", "finish", "wait"}}.
    """
    out, earliest = {}, start
    for i, z in enumerate(order):
        w = 0 if i == 0 else int(max(0, wait_after_previous.get(z, 0) or 0))
        if i > 0:
            earliest = out[order[i - 1]]["finish"] + timedelta(days=w + 1)
        n = max(int(np.ceil(work_days[z] - 1e-9)), 1)
        dates = working_dates(first_working_day(earliest, days_per_week), n, days_per_week)
        out[z] = {"dates": dates, "start": dates[0], "finish": dates[-1], "wait": w}
    return out


def harvest_cells(cells: pd.DataFrame, crew: Crew, strategy: str, order: Optional[Iterable[str]] = None,
                  row_bearing_deg: float = 90.0, pass_width: Optional[float] = None,
                  far_side: bool = False, wait_after_previous: Optional[Dict[str, int]] = None) -> pd.DataFrame:
    """When each cell is harvested under a strategy.

    strategy="progressive": blocks one after another in ``order``, rows swept inside each block.
    strategy="conventional": rows swept across the whole area, ignoring blocks, starting from the
    near edge (``far_side=False``, e.g. north for east-west rows) or the far edge.
    Returns cell_id, block, area_ha, production_kg, seq, start_wd, end_wd, wait_days.
    """
    if pass_width is None:
        xs = np.sort(cells["cx"].unique())
        pass_width = float(np.median(np.diff(xs))) if len(xs) > 1 else 10.0
    c = cells.set_index("cell_id")
    if strategy == "progressive":
        ids: List[str] = []
        for b in order:
            sub = cells[cells["block"] == b]
            if len(sub):
                ids += serpentine_order(sub, row_bearing_deg, pass_width)
    elif strategy == "conventional":
        ids = serpentine_order(cells, row_bearing_deg, pass_width, far_side)
    else:
        raise ValueError(f"unknown strategy {strategy!r}")
    out = c.loc[ids, ["block", "area_ha", "production_kg"]].reset_index()
    out["seq"] = np.arange(1, len(out) + 1)
    if strategy == "progressive" and wait_after_previous is not None:
        return _cells_with_waits(out, crew, list(order), wait_after_previous)
    cum = out["production_kg"].cumsum().to_numpy()
    out["end_wd"] = cum / crew.kg_per_day
    out["start_wd"] = out["end_wd"] - out["production_kg"].to_numpy() / crew.kg_per_day
    n_days = int(np.ceil(out["end_wd"].max() + 1e-9)) + 1
    dates = working_dates(crew.start, n_days, crew.days_per_week)
    mid = (out["start_wd"].to_numpy() + out["end_wd"].to_numpy()) / 2
    out["wait_days"] = _calendar_offset(mid, dates, crew.start)
    out.attrs["dates"] = dates
    return out


def _cells_with_waits(out: pd.DataFrame, crew: Crew, order: List[str], waits: Dict[str, int]) -> pd.DataFrame:
    """Cell schedule on a calendar with whole-day zones and farmer-defined waits (see zone_calendar).

    start_wd / end_wd are positions on the global list of harvest days (``attrs["dates"]``), so
    the existing block_schedule() reads start and finish dates, days until start and the
    area-weighted days in the field from the same numbers.
    """
    order = [z for z in order if (out["block"] == z).any()]
    work = {z: float(out.loc[out["block"] == z, "production_kg"].sum()) / crew.kg_per_day for z in order}
    cal = zone_calendar(order, work, crew.start, crew.days_per_week, waits)
    first = first_working_day(crew.start, crew.days_per_week)
    last = cal[order[-1]]["finish"]
    dates, d = [], first
    while d <= last:
        if d.weekday() < int(min(max(crew.days_per_week, 1), 7)):
            dates.append(d)
        d += timedelta(days=1)
    dates.append(working_dates(last + timedelta(days=1), 1, crew.days_per_week)[0])     # one spare day
    idx = {d: i for i, d in enumerate(dates)}
    sw = np.zeros(len(out))
    ew = np.zeros(len(out))
    for z in order:
        m = (out["block"] == z).to_numpy()
        g0 = idx[cal[z]["start"]]
        cum = out.loc[m, "production_kg"].cumsum().to_numpy() / crew.kg_per_day
        ew[m] = g0 + cum
        sw[m] = g0 + cum - out.loc[m, "production_kg"].to_numpy() / crew.kg_per_day
    out["end_wd"], out["start_wd"] = ew, sw
    out["wait_days"] = _calendar_offset((sw + ew) / 2, dates, crew.start)
    out.attrs["dates"] = dates
    out.attrs["calendar"] = cal
    return out


def block_schedule(hc: pd.DataFrame, crew: Crew, status: Dict[str, str], growth_cap_days: float = GROWTH_HORIZON_DAYS,
                   rates: Optional[Dict[str, float]] = None) -> pd.DataFrame:
    """Per-block plan and waiting consequences from :func:`harvest_cells`.

    Columns: block, position, scenario, area_ha, production_kg, boxes, worker_days, crew_days,
    start_wd, end_wd, start_date, finish_date, wait_days (area-weighted), extra_kg_low/central/high
    (still-growing blocks only, textbook scenario), ready_days_in_ground (Ready blocks only).
    """
    rates = rates or TEXTBOOK_KG_HA_DAY
    dates = hc.attrs["dates"]
    rows = []
    for b, g in hc.groupby("block", sort=False):
        a = g["area_ha"].to_numpy()
        w = g["wait_days"].to_numpy()
        scen = status.get(b, GROWING)
        grow = np.minimum(w, growth_cap_days)
        prod = float(g["production_kg"].sum())
        boxes = prod / crew.box_kg
        sw, ew = float(g["start_wd"].min()), float(g["end_wd"].max())
        r = {"block": b, "scenario": scen, "area_ha": float(a.sum()), "production_kg": prod, "boxes": boxes,
             "worker_days": boxes / crew.boxes_per_person_day, "crew_days": prod / crew.kg_per_day,
             "start_wd": sw, "end_wd": ew,
             "days_to_start": float(_calendar_offset(np.array([sw]), dates, crew.start)[0]),
             "days_to_finish": float(_calendar_offset(np.array([ew]), dates, crew.start)[0]),
             "working_days_active": float(np.unique(np.floor(np.r_[g["start_wd"], g["end_wd"] - 1e-9])).size),
             "start_date": dates[min(int(np.floor(sw + 1e-9)), len(dates) - 1)],
             "finish_date": dates[min(max(int(np.ceil(ew - 1e-9)) - 1, 0), len(dates) - 1)],
             "wait_days": float(np.average(w, weights=a)),
             "wait_before": float(hc.attrs.get("calendar", {}).get(b, {}).get("wait", 0)),
             "first_wait_days": float(w.min()), "last_wait_days": float(w.max()),
             "growth_days": float(np.average(grow, weights=a)),
             "share_beyond_horizon": float(a[w > growth_cap_days + 1e-9].sum() / a.sum())}
        for k in ("low", "central", "high"):
            r[f"extra_kg_{k}"] = float(np.sum(rates[k] * a * grow)) if scen == GROWING else 0.0
        r["ready_days_in_ground"] = float(np.average(w, weights=a)) if scen == READY else np.nan
        rows.append(r)
    out = pd.DataFrame(rows).sort_values("start_wd").reset_index(drop=True)
    out.insert(1, "position", np.arange(1, len(out) + 1))
    return out


def daily_activity(hc: pd.DataFrame) -> pd.DataFrame:
    """Kilograms harvested per block on each working day (day 0 = first harvest day)."""
    rows = []
    for r in hc[["block", "start_wd", "end_wd", "production_kg"]].itertuples(index=False):
        d0, d1 = int(np.floor(r.start_wd)), int(np.floor(r.end_wd - 1e-9))
        span = max(r.end_wd - r.start_wd, 1e-12)
        for d in range(d0, d1 + 1):
            ov = min(r.end_wd, d + 1) - max(r.start_wd, d)
            if ov > 0:
                rows.append((d, r.block, r.production_kg * ov / span))
    out = pd.DataFrame(rows, columns=["day", "block", "kg"])
    return out.groupby(["day", "block"], as_index=False)["kg"].sum()


def runs(days) -> List[tuple]:
    """Consecutive runs of integer days: [3,4,5,9] -> [(3, 3), (9, 1)] as (start, length)."""
    days = sorted(set(int(d) for d in days))
    out = []
    for d in days:
        if out and d == out[-1][0] + out[-1][1]:
            out[-1] = (out[-1][0], out[-1][1] + 1)
        else:
            out.append((d, 1))
    return out


def workers_for(boxes: float, boxes_per_person_day: float, target_days: float) -> int:
    """People needed to fill ``boxes`` in ``target_days`` working days."""
    return int(np.ceil(boxes / (boxes_per_person_day * target_days) - 1e-9))


def totals(sched: pd.DataFrame, crew: Crew) -> dict:
    dates_last = sched["finish_date"].max()
    t = {"area_ha": sched["area_ha"].sum(), "production_kg": sched["production_kg"].sum(),
         "boxes": sched["boxes"].sum(), "worker_days": sched["worker_days"].sum(),
         "workers": crew.workers, "boxes_per_person_day": crew.boxes_per_person_day,
         "working_days": float(sched["crew_days"].sum()), "finish_date": dates_last,
         "calendar_days": (dates_last - crew.start).days + 1,
         "first_start": sched["start_date"].min(),
         "plan_days": (dates_last - sched["start_date"].min()).days + 1,
         "harvest_days": int(sched["working_days_active"].sum()),
         "wait_total": float(sched["wait_before"].sum()) if "wait_before" in sched else 0.0,
         "ready_area_days": float(np.nansum(sched["ready_days_in_ground"] * sched["area_ha"]))}
    ready = sched[sched["scenario"] == READY]
    t["ready_mean_days_in_ground"] = (float(np.average(ready["ready_days_in_ground"], weights=ready["area_ha"]))
                                      if len(ready) else np.nan)
    for k in ("low", "central", "high"):
        t[f"extra_kg_{k}"] = sched[f"extra_kg_{k}"].sum()
    return t


def plan(cells: pd.DataFrame, crew: Crew, order: List[str], status: Dict[str, str],
         growth_cap_days: float = GROWTH_HORIZON_DAYS, row_bearing_deg: float = 90.0,
         pass_width: Optional[float] = None, wait_after_previous: Optional[Dict[str, int]] = None) -> dict:
    """One harvest plan (v0.8.0): zones one after another in ``order``, rows swept inside each zone.

    Returns {"cells", "blocks", "totals"}. Every harvest scenario on the farmer pages is one call
    of this function with its own order and Ready / Still growing assumptions and the *same* crew,
    so different scenarios always share the same work (boxes, person-days, working days).

    v0.9.0: ``wait_after_previous`` ({zone: full calendar days to wait after the previous zone is
    finished}) switches to the whole-day calendar of :func:`zone_calendar`: each zone starts on a
    harvest day of its own and the waiting periods shift every later zone. ``None`` keeps the
    v0.8 continuous schedule (zones follow each other within the same day).
    """
    hc = harvest_cells(cells, crew, "progressive", order, row_bearing_deg, pass_width,
                       wait_after_previous=wait_after_previous)
    sc = block_schedule(hc, crew, status, growth_cap_days)
    t = totals(sc, crew)
    t["mean_days_in_field"] = float(np.average(sc["wait_days"], weights=sc["area_ha"]))
    return {"cells": hc, "blocks": sc, "totals": t}


def compare(cells: pd.DataFrame, crew: Crew, order: List[str], status: Dict[str, str],
            growth_cap_days: float = 21.0, row_bearing_deg: float = 90.0,
            pass_width: Optional[float] = None, conventional_far_side: bool = False) -> dict:
    """Progressive (block order) vs conventional (rows across the whole area), same crew and dates."""
    out = {}
    for name in ("progressive", "conventional"):
        hc = harvest_cells(cells, crew, name, order, row_bearing_deg, pass_width,
                           conventional_far_side if name == "conventional" else False)
        sc = block_schedule(hc, crew, status, growth_cap_days)
        out[name] = {"cells": hc, "blocks": sc, "totals": totals(sc, crew)}
    return out
