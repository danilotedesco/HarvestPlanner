"""Session settings and the single data pipeline every page reads from.

Pages only *render*; all data is loaded and every calculation runs here, once per script
run, so Today, Harvest plan, Results and the reports always agree. Settings live in
``st.session_state`` under ``s_*`` keys (kept alive across pages by ``keep_alive``).
"""
from __future__ import annotations

import dataclasses
import json
import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
import streamlit as st

from harvestplanner import actuals as A
from harvestplanner import decision, decisions_log, testdig, weather
from harvestplanner.blocks import band_blocks
from harvestplanner.zones import yield_blocks
from harvestplanner.engine import ScenarioConfig
from harvestplanner.harvested import block_progress, harvested_to_date
from harvestplanner.io import FieldGrid, load_demo_fields
from harvestplanner.scenario import ScenarioResults, run_all
from harvestplanner.units import ACRE_PER_HA, DisplayUnits

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "data" / "examples"
RECORDS = ROOT / "records"
LOG_PATH = RECORDS / "decision_log.csv"
DEMO_AS_OF = date(2026, 9, 28)      # demo: two days of (synthetic) harvest already recorded

DEFAULTS = {
    "s_source": "Demo fields", "s_unit": "kg/ha", "s_unit_ok": False, "s_display": "Metric", "s_large": False,
    "s_basemap": "Plain (offline)", "s_static": False, "s_farm": "Demo farm",
    "s_research": False, "s_area": None, "s_demo": False, "s_ysrc": "kriging",
    "s_workers": 12, "s_kg_pw": 400.0, "s_hours": 8.0, "s_dpw": 6, "s_diggers": 0, "s_dig_rate": 2.0,
    "s_haul": 0.0, "s_cure": 0.0, "s_store": 0.0, "s_horizon": 21, "s_finish": 3,
    "s_l1_horizon": "Fixed window", "s_l1_days": 5, "s_l1_dig": False, "s_quant": 4, "s_conn": 8,
    "s_inzone": "yield", "s_bearing": 90, "s_far": False, "s_passw": 10.0, "s_shared_mode": "zones",
    "s_bulk_basis": "as reported", "s_dmf": 0.25,
    "s_nblocks": 3, "s_block_bearing": 90,
    "s_td_src": "Synthetic demo", "s_act_src": "Synthetic demo",
    "s_tgt": 0.65, "s_jmax": 0.20, "s_cmax": 0.15, "s_us1kg": 0.0, "s_nmin": 3, "s_dap0": 85, "s_stale": 7,
    "s_lb": False, "s_gdd_base": 15.5, "s_gdd_upper": 0.0, "s_rain_lim": 12.7, "s_axis": "dap",
}


# Presentation assumptions shared by Today, Inspect, Harvest plan and Results.
# Productivity is entered in 25-kg boxes; the presentation default of 120 boxes = 3,000 kg/person/day
# is an operational planning assumption for the demonstration, not a validated rate.
BOX_KG = 25.0
PRESENTATION = {"s_workers": 12, "s_boxes_pp": 120.0, "s_dpw": 6, "s_growth_cap": 21, "s_target_days": 5}
# Fixed in this demonstration edition (no research workspace, no synthetic records, projector display).
LOCKED = {"s_research": False, "s_demo": False, "s_large": True, "s_static": True, "s_basemap": "Plain (offline)",
          "s_unit": "kg/ha", "s_unit_ok": True, "s_quant": 4, "s_source": "Demo fields", "s_display": "Metric"}


def effective_source(src: str) -> str:
    """Synthetic records load only when demonstration data is switched on."""
    return "None" if src == "Synthetic demo" and not S("s_demo") else src


def on_demo_change() -> None:
    """Demo records describe late September 2026; real use starts from today."""
    st.session_state["s_asof"] = DEMO_AS_OF if st.session_state.get("s_demo") else date.today()


def init_defaults() -> None:
    for k, v in {**DEFAULTS, **PRESENTATION}.items():
        st.session_state.setdefault(k, v)
    research_dev = os.environ.get("HARVEST_PLANNER_RESEARCH") == "1"     # developer switch, not in the UI
    if research_dev:
        st.session_state["s_research"] = True
    for k, v in LOCKED.items():
        if research_dev and k in ("s_research", "s_demo"):
            continue
        st.session_state[k] = v
    if int(st.session_state.get("s_nblocks", 3)) not in (2, 3, 4):
        st.session_state["s_nblocks"] = 3
    # the decision engine and the map simulation read kg/person/day; it follows the box setting
    st.session_state["s_kg_pw"] = float(st.session_state["s_boxes_pp"]) * BOX_KG


def reset_demo() -> None:
    """v0.17.0 - Reset demonstration: forget every choice made in this browser session (area, yield source, zones,
    crew, dates, waits, crop condition, inspection points, NDVI view, saved reports). ``init_defaults`` then restores
    the original settings on the next run. Only session settings are cleared: no data file is read, changed or
    deleted, and no calculation changes."""
    st.session_state.clear()


def keep_alive() -> None:
    """Streamlit drops a widget's state when its page is not shown; re-assigning keeps it."""
    for k in list(st.session_state.keys()):
        if isinstance(k, str) and k.startswith("s_"):
            st.session_state[k] = st.session_state[k]


def S(key: str):
    return st.session_state.get(key, PRESENTATION.get(key, DEFAULTS.get(key)))


# --------------------------------------------------------------------------- caches
@st.cache_data(show_spinner="Loading field data…")
def _demo(unit: str):
    return load_demo_fields(unit)


@st.cache_data(show_spinner="Loading the NDVI-based yield map…")
def _demo_source(unit: str, source: str):
    """v0.13.0: the demo fields with the chosen yield surface. 'kriging' = v0.12.0 data unchanged."""
    from harvestplanner import research as R
    return R.with_yield_source(_demo(unit), source)


def yield_source() -> str:
    """Yield surface used by every planning step: 'kriging' (default) or 'ndvi_rf' (research reconstruction)."""
    return "ndvi_rf" if S("s_ysrc") == "ndvi_rf" else "kriging"


@st.cache_data(show_spinner="Preparing yield-map scenarios…")
def _level1(fields_key: str, cfg_json: str, shared_mode: str, basis: str, dmf: float, _fields):
    return run_all(_fields, ScenarioConfig.from_dict(json.loads(cfg_json)), shared_mode=shared_mode,
                   bulking_basis=basis, dry_matter_fraction=dmf)


# --------------------------------------------------------------------------- context
@dataclass
class Ctx:
    fields: Dict[str, FieldGrid]
    fields_key: str
    U: DisplayUnits
    cfg: ScenarioConfig
    res: ScenarioResults
    ops: decision.Operations
    rules: testdig.ReadinessRules
    cells_blocks: Dict[str, pd.DataFrame]
    records: pd.DataFrame
    events: pd.DataFrame
    digs_synthetic: bool
    blocks: pd.DataFrame            # all blocks (full area)
    weather: Dict[str, pd.DataFrame]
    field_status: Dict[str, testdig.OperationalStatus]
    actual: pd.DataFrame
    actual_synthetic: bool
    as_of: pd.Timestamp
    done: pd.DataFrame              # harvest records before as_of
    progress: pd.DataFrame          # per block harvested / remaining
    decision: Optional[decision.DecisionResult]
    comparison: pd.DataFrame
    plan_for_comparison: pd.DataFrame
    log: pd.DataFrame
    unit: str
    unit_confirmed: bool
    errors: List[str] = field(default_factory=list)

    @property
    def field_names(self) -> List[str]:
        return list(self.fields)

    @property
    def demo(self) -> bool:
        return self.digs_synthetic or self.actual_synthetic

    def block_order(self, f: str) -> List[str]:
        c = self.cells_blocks.get(f)
        return list(dict.fromkeys(c["block"])) if c is not None else []


def _ops() -> decision.Operations:
    return decision.Operations(
        workers=int(S("s_workers")), kg_per_worker_day=float(S("s_kg_pw")), hours_per_day=float(S("s_hours")),
        diggers=int(S("s_diggers")), dig_ha_per_digger_day=float(S("s_dig_rate")),
        haul_kg_per_day=float(S("s_haul")) or None, curing_intake_kg_per_day=float(S("s_cure")) or None,
        storage_remaining_kg=float(S("s_store")) or None, harvest_days_per_week=int(S("s_dpw")),
        horizon_days=int(S("s_horizon")), target_finish_days=int(S("s_finish")))


def _rules(U: DisplayUnits) -> testdig.ReadinessRules:
    us1kg = float(S("s_us1kg"))
    target_kg = None
    if us1kg > 0:
        target_kg = us1kg * 1000 if U.system == "metric" else us1kg / U.yld(1.0)
    return testdig.ReadinessRules(
        target_us1_share=float(S("s_tgt")), max_jumbo_share=float(S("s_jmax")), min_samples=int(S("s_nmin")),
        use_lower_bound=bool(S("s_lb")), min_dap_for_test_dig=int(S("s_dap0")), stale_after_days=int(S("s_stale")),
        target_us1_kg_ha=target_kg, max_cull_share=float(S("s_cmax")) or None)


@st.cache_data(show_spinner="Drawing harvest blocks…")
def _yield_blocks(fields_key: str, f: str, k: int, _cells: pd.DataFrame) -> pd.Series:
    """Yield-based contiguous blocks (cached per area and number of blocks)."""
    return yield_blocks(_cells, k)


def default_blocks(cells_blocks, recs: pd.DataFrame, synthetic: bool) -> pd.DataFrame:
    inv = decision.block_inventory(cells_blocks)
    base = inv[["field", "block", "area_ha", "mapped_final_kg_ha"]].copy()
    if not recs.empty:
        base = recs[["field", "block", "season"]].drop_duplicates().merge(base, on=["field", "block"], how="outer")
    if "season" not in base:
        base["season"] = ""
    info = pd.read_csv(EXAMPLES / "synthetic_blocks_DEMO.csv") if synthetic else pd.DataFrame()
    if not info.empty:
        info = info.astype({"field": str, "block": str})
        base = base.merge(info[["field", "block", "planting_date", "cultivar"]], on=["field", "block"], how="left")
    for c in ("planting_date", "cultivar", "season"):
        base[c] = base[c].fillna("").astype(str) if c in base else ""
    base["area_ha"] = pd.to_numeric(base["area_ha"], errors="coerce")
    base["mapped_final_kg_ha"] = pd.to_numeric(base.get("mapped_final_kg_ha"), errors="coerce")
    order = {(f, b): i for i, (f, b) in enumerate(zip(inv["field"], inv["block"]))}
    base["_o"] = [order.get((f, b), 999) for f, b in zip(base["field"], base["block"])]
    return base.sort_values(["_o", "field", "block"]).drop(columns="_o").reset_index(drop=True)[
        ["field", "block", "season", "planting_date", "cultivar", "area_ha", "mapped_final_kg_ha"]]


def default_access(field_names, wx, fc, as_of, lim) -> pd.DataFrame:
    rows = []
    for f in field_names:
        w, f_ = wx.get(f), fc.get(f)
        next48 = weather.rain_next_hours(f_, as_of, 2) if f_ is not None else 0.0
        recent = float(w[(w["date"] <= as_of) & (w["date"] > as_of - pd.Timedelta(days=2))]["precip_mm"].fillna(0).sum()) \
            if w is not None else 0.0
        rain_days = ", ".join(d.strftime("%Y-%m-%d") for d in f_.loc[f_["precip_mm"].fillna(0) > lim, "date"]) \
            if f_ is not None else ""
        rows.append({"field": f, "trafficable": True, "crew_available": True, "rain_next_48h_mm": next48,
                     "rain_last_48h_mm": recent, "no_harvest_dates": rain_days, "note": ""})
    return pd.DataFrame(rows)


def build() -> Ctx:
    """Load everything and run the analyses for this script run."""
    errors: List[str] = []
    unit = S("s_unit")
    U = DisplayUnits("us" if S("s_display") == "US (acres, bushels)" else "metric")

    # ---- fields
    if S("s_source") == "Upload" and st.session_state.get("upload_grid"):
        fields, fields_key = st.session_state["upload_grid"]
    elif yield_source() == "ndvi_rf":                    # NDVI-based estimate chosen on the Yield maps page
        fields, fields_key = _demo_source(unit, "ndvi_rf"), f"demo-{unit}-ndvi_rf"
    else:
        fields, fields_key = _demo(unit), f"demo-{unit}"

    ops = _ops()
    cfg = ScenarioConfig(workers=ops.workers, productivity_kg_per_person_day=ops.kg_per_worker_day,
                         working_days=int(S("s_l1_days")), yield_unit=unit, yield_unit_confirmed=bool(S("s_unit_ok")),
                         quantiles=int(S("s_quant")), connectivity=int(S("s_conn") or 8),
                         dig_capacity_ha_per_day=ops.dig_ha_day if S("s_l1_dig") and ops.dig_ha_day else None,
                         run_to_completion=S("s_l1_horizon") == "Whole field", within_zone_order=S("s_inzone") or "yield",
                         row_bearing_deg=float(S("s_bearing")), pass_width_m=float(S("s_passw")),
                         start_far_side=bool(S("s_far")))
    res = _level1(fields_key + str(sorted((k, len(v.cells)) for k, v in fields.items())), cfg.to_json(),
                  S("s_shared_mode"), S("s_bulk_basis"), float(S("s_dmf")), fields)

    cells_blocks = {}
    for f, fr in res.results.items():
        c = fr.prepared.copy()
        if S("s_research"):                              # research workspace keeps the v0.4 compass bands
            c["block"] = band_blocks(c, int(S("s_nblocks")), float(S("s_block_bearing")))
        else:                                             # farmer demonstration: yield-based blocks
            # farmer words: "Zone A".."Zone D" (the column keeps its internal name "block")
            c["block"] = _yield_blocks(fields_key, f, int(S("s_nblocks")), c).str.replace(
                "Block ", "Zone ", regex=False).to_numpy()
        cells_blocks[f] = c

    if S("s_area") not in fields:
        st.session_state["s_area"] = next(iter(fields))

    # ---- test digs
    src = effective_source(S("s_td_src"))
    raw = None
    if src == "Synthetic demo":
        raw = pd.read_csv(EXAMPLES / "synthetic_test_digs_DEMO.csv")
    elif src == "Upload CSV":
        raw = st.session_state.get("td_upload_df")
    elif src == "Enter by hand":
        raw = st.session_state.get("td_manual_df")
    recs = pd.DataFrame()
    if raw is not None and not raw.empty:
        recs, probs = testdig.normalise_records(raw)
        errors += probs
    synthetic = testdig.is_synthetic(recs) if not recs.empty else False
    events = testdig.summarise_events(recs) if not recs.empty else pd.DataFrame()

    # ---- blocks (user-edited table wins when it matches the current fields and digs)
    sig = (fields_key, int(S("s_nblocks")), int(S("s_block_bearing")), src, bool(S("s_research")))
    if st.session_state.get("blocks_sig") != sig or "blocks_df" not in st.session_state:
        st.session_state["blocks_df"] = default_blocks(cells_blocks, recs, synthetic)
        st.session_state["blocks_sig"] = sig
    blocks = st.session_state["blocks_df"].copy()
    blocks["area_ha"] = pd.to_numeric(blocks["area_ha"], errors="coerce")

    # ---- as-of date
    if st.session_state.get("s_asof") is None:
        if synthetic:
            st.session_state["s_asof"] = DEMO_AS_OF
        elif not events.empty:
            st.session_state["s_asof"] = (events["date"].max() + pd.Timedelta(days=3)).date()
        else:
            st.session_state["s_asof"] = date.today()
    as_of = pd.Timestamp(st.session_state["s_asof"]).normalize()

    # ---- weather & access
    wx = st.session_state.get("wx", {})
    fc = st.session_state.get("fc", {})
    lim = float(S("s_rain_lim"))
    acc = st.session_state.get("access_df")
    if acc is None or set(acc["field"]) != set(fields):
        acc = default_access(list(fields), wx, fc, as_of, lim)
        st.session_state["access_df"] = acc
    field_status = {}
    for _, r in acc.iterrows():
        dates = tuple(pd.to_datetime([x.strip() for x in str(r["no_harvest_dates"]).split(",") if x.strip()],
                                     errors="coerce").dropna())
        field_status[str(r["field"])] = testdig.OperationalStatus(
            trafficable=bool(r["trafficable"]), crew_available=bool(r["crew_available"]),
            rain_next_48h_mm=float(r["rain_next_48h_mm"] or 0), rain_limit_mm=lim,
            recent_rain_mm=float(r["rain_last_48h_mm"] or 0), recent_rain_limit_mm=2 * lim,
            no_harvest_dates=dates, notes=str(r.get("note", "") or ""))

    # ---- actual harvest records
    asrc = effective_source(S("s_act_src"))
    araw = None
    if asrc == "Synthetic demo":
        araw = pd.read_csv(EXAMPLES / "synthetic_actual_harvest_DEMO.csv")
    elif asrc == "Upload CSV":
        araw = st.session_state.get("act_upload_df")
    elif asrc == "Enter by hand":
        araw = st.session_state.get("act_manual_df")
    actual = pd.DataFrame()
    if araw is not None and not araw.empty:
        actual, probs = A.normalise(araw)
        errors += probs
    act_syn = A.is_synthetic(actual) if not actual.empty else False

    # ---- harvest progress -> what is left to plan
    done = harvested_to_date(actual, as_of)
    progress = block_progress(blocks, done)
    remaining = blocks.merge(progress[["field", "block", "remaining_area_ha", "status"]], on=["field", "block"], how="left")
    remaining["area_ha"] = remaining["remaining_area_ha"].fillna(remaining["area_ha"])
    remaining = remaining[remaining["status"].fillna("Not started") != "Harvested"].drop(
        columns=["remaining_area_ha", "status"])

    # ---- decisions
    rules = _rules(U)
    dres = None
    axis = S("s_axis") if (S("s_axis") != "gdd" or wx) else "dap"
    if not remaining.empty:
        inp = decision.DecisionInputs(events, remaining, as_of, rules, ops, field_status, axis, wx or None,
                                      float(S("s_gdd_base")), float(S("s_gdd_upper")) or None, synthetic)
        ranked = decision.rank_blocks(decision.evaluate_blocks(inp), rules)
        decided = decision.apply_overrides(ranked, st.session_state.get("overrides"))
        cal, plan = decision.schedule_harvest(decided, ops, as_of, field_status)
        dres = decision.DecisionResult(decided, cal, plan, decision.calendar_constraints(cal), inp)

    # ---- recorded plans and comparison
    log = decisions_log.load(LOG_PATH)
    if log.empty and "session_log" in st.session_state:
        log = st.session_state["session_log"]
    if st.session_state.get("log_upload") is not None:
        log = st.session_state["log_upload"]
    choice = st.session_state.get("s_cmp_plan")
    plan_cmp = pd.DataFrame()
    if choice and not log.empty and str(choice).split(" · ")[0] in set(log["plan_id"].astype(str)):
        plan_cmp = log[log["plan_id"].astype(str) == str(choice).split(" · ")[0]]
    elif not log.empty:
        plan_cmp = decisions_log.latest_plan(log)
    elif dres is not None:
        plan_cmp = decisions_log.snapshot(dres.table, dres.block_plan, as_of, synthetic, plan_id="current")
    comparison = A.compare_with_plan(A.block_performance(done), plan_cmp, ops.hours_per_day) \
        if not done.empty else pd.DataFrame()

    return Ctx(fields, fields_key, U, cfg, res, ops, rules, cells_blocks, recs, events, synthetic, blocks, wx,
               field_status, actual, act_syn, as_of, done, progress, dres, comparison, plan_cmp, log, unit,
               bool(S("s_unit_ok")), errors)
