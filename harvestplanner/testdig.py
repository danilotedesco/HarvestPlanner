"""Repeated test digs, commercial root grades and the four-action readiness cycle.

Test digs are the ground truth for harvest readiness (OBSERVED evidence). This module:

1. validates and normalises test-dig records (metric or US units);
2. converts sample weights to kg/ha by grade using the sampled row length x bed width;
3. aggregates samples per field/block/date with n, SD, SE and a t-based interval;
4. classifies each block into Monitor / Test-dig / Harvest candidate / Revisit-defer
   using transparent, editable grower rules and separate operational feasibility checks.

The yield map is never used here: high mapped yield is not evidence of readiness.

Grade definitions follow the USDA *United States Standards for Grades of Sweetpotatoes*
(U.S. No. 1: 3-9 in long, 1-3/4 to 3-1/2 in diameter, max 20 oz) plus the canner, jumbo
and cull categories commonly used in field grading. Buyer-specific grades can be mapped
onto these four columns.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from .units import KG_PER_LB, M_PER_FT, M_PER_IN

GRADES = ["us1", "canner", "jumbo", "cull"]
GRADE_LABELS = {"us1": "U.S. No. 1", "canner": "Canner", "jumbo": "Jumbo", "cull": "Cull"}
MARKETABLE = ["us1", "canner", "jumbo"]

TEMPLATE_COLUMNS = [
    "field", "block", "season", "sample_id", "date", "x", "y", "lon", "lat",
    "row_length_m", "row_spacing_m", "row_length_ft", "row_spacing_in", "plants",
    "us1_kg", "canner_kg", "jumbo_kg", "cull_kg",
    "us1_lb", "canner_lb", "jumbo_lb", "cull_lb",
    "us1_count", "canner_count", "jumbo_count", "cull_count",
    "data_source", "notes",
]

STATES = ["Monitor", "Test-dig", "Harvest candidate", "Revisit / defer"]
STATE_ACTIONS = {
    "Monitor": "Continue routine monitoring; schedule the next review.",
    "Test-dig": "Dig a representative 50-100 ft row section (or the agreed sample) and grade it.",
    "Harvest candidate": "Consider harvesting this block or a defined portion, within crew and storage limits.",
    "Revisit / defer": "Do not harvest now; record the reason and set a revisit date.",
}
from .brand import STATE_COLORS  # noqa: E402  (status palette; always shown with its label)


# --------------------------------------------------------------------------- records
def normalise_records(raw: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Return records in SI units with kg/ha per grade, plus a list of problems."""
    df = raw.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    problems: List[str] = []
    for col in ("field", "block", "date"):
        if col not in df.columns:
            problems.append(f"Missing required column '{col}'.")
    if problems:
        return pd.DataFrame(), problems
    df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
    if df["date"].isna().any():
        problems.append(f"{int(df['date'].isna().sum())} rows have an unreadable date and were dropped.")
        df = df[df["date"].notna()].copy()

    def pick(metric: str, us: str, factor: float) -> pd.Series:
        m = pd.to_numeric(df[metric], errors="coerce") if metric in df else pd.Series(np.nan, index=df.index)
        u = pd.to_numeric(df[us], errors="coerce") * factor if us in df else pd.Series(np.nan, index=df.index)
        return m.fillna(u)

    df["row_length_m"] = pick("row_length_m", "row_length_ft", M_PER_FT)
    df["row_spacing_m"] = pick("row_spacing_m", "row_spacing_in", M_PER_IN)
    for g in GRADES:
        df[f"{g}_kg"] = pick(f"{g}_kg", f"{g}_lb", KG_PER_LB).fillna(0.0)
        df[f"{g}_count"] = pd.to_numeric(df[f"{g}_count"], errors="coerce") if f"{g}_count" in df else np.nan
    bad_area = ~(df["row_length_m"] > 0) | ~(df["row_spacing_m"] > 0)
    if bad_area.any():
        problems.append(f"{int(bad_area.sum())} rows lack a positive row length and row spacing "
                        "(needed to convert sample weight to yield per area) and were dropped.")
        df = df[~bad_area].copy()
    neg = (df[[f"{g}_kg" for g in GRADES]] < 0).any(axis=1)
    if neg.any():
        problems.append(f"{int(neg.sum())} rows with negative weights dropped.")
        df = df[~neg].copy()
    if "sample_id" not in df:
        df["sample_id"] = [f"S{i + 1}" for i in range(len(df))]
    if "data_source" not in df:
        df["data_source"] = "field"
    df["data_source"] = df["data_source"].fillna("field").astype(str)
    df["field"] = df["field"].astype(str)
    df["block"] = df["block"].astype(str)
    # Crop season identifies one planting of a block; defaults to the calendar year of the dig.
    if "season" in df:
        df["season"] = df["season"].astype(str).where(df["season"].notna() & (df["season"].astype(str) != ""),
                                                      df["date"].dt.year.astype(str))
    else:
        df["season"] = df["date"].dt.year.astype(str)

    df["sample_area_m2"] = df["row_length_m"] * df["row_spacing_m"]
    to_ha = 10000.0 / df["sample_area_m2"]
    for g in GRADES:
        df[f"{g}_kg_ha"] = df[f"{g}_kg"] * to_ha
    df["total_kg_ha"] = df[[f"{g}_kg_ha" for g in GRADES]].sum(axis=1)
    df["marketable_kg_ha"] = df[[f"{g}_kg_ha" for g in MARKETABLE]].sum(axis=1)
    tot = df["total_kg_ha"].replace(0, np.nan)
    for g in GRADES:
        df[f"{g}_share"] = df[f"{g}_kg_ha"] / tot
    if "plants" in df:
        df["plants_per_ha"] = pd.to_numeric(df["plants"], errors="coerce") * to_ha
    return df.reset_index(drop=True), problems


def is_synthetic(records: pd.DataFrame) -> bool:
    return bool(len(records)) and records["data_source"].str.lower().str.contains("synthetic").any()


# --------------------------------------------------------------------------- aggregation
def _ci(values: np.ndarray, level: float = 0.90) -> Tuple[float, float, float]:
    v = values[np.isfinite(values)]
    n = len(v)
    if n == 0:
        return np.nan, np.nan, np.nan
    if n == 1:
        return float(v[0]), np.nan, np.nan
    m, se = float(v.mean()), float(v.std(ddof=1) / np.sqrt(n))
    t = stats.t.ppf(0.5 + level / 2, n - 1)
    return m, m - t * se, m + t * se


def summarise_events(records: pd.DataFrame, level: float = 0.90) -> pd.DataFrame:
    """One row per field x block x date with means and intervals across samples."""
    rows = []
    recs = records if "season" in records else records.assign(season=records["date"].dt.year.astype(str))
    for (f, b, ssn, d), g in recs.groupby(["field", "block", "season", "date"]):
        row = {"field": f, "block": b, "season": str(ssn), "date": d, "n_samples": len(g),
               "data_source": ",".join(sorted(g["data_source"].unique()))}
        for col in ["total_kg_ha", "marketable_kg_ha"] + [f"{x}_kg_ha" for x in GRADES]:
            m, lo, hi = _ci(g[col].to_numpy(float), level)
            row[col] = m
            row[f"{col}_lo"], row[f"{col}_hi"] = lo, hi
            v = g[col].to_numpy(float)
            row[f"{col}_se"] = float(np.nanstd(v, ddof=1) / np.sqrt(np.isfinite(v).sum())) if np.isfinite(v).sum() > 1 else np.nan
        for x in GRADES:
            m, lo, hi = _ci(g[f"{x}_share"].to_numpy(float), level)
            row[f"{x}_share"] = m
            row[f"{x}_share_lo"], row[f"{x}_share_hi"] = lo, hi
        row["cv_total_pct"] = float(100 * g["total_kg_ha"].std(ddof=1) / g["total_kg_ha"].mean()) \
            if len(g) > 1 and g["total_kg_ha"].mean() > 0 else np.nan
        rows.append(row)
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out = out.sort_values(["field", "block", "season", "date"]).reset_index(drop=True)
    keys = ["field", "block", "season"]
    out["days_since_previous"] = out.groupby(keys)["date"].diff().dt.days
    for col in ("us1_kg_ha", "total_kg_ha", "us1_share", "jumbo_share"):
        out[f"{col}_change_per_day"] = out.groupby(keys)[col].diff() / out["days_since_previous"]
    # Trend of the U.S. No. 1 share: least-squares slope over all digs so far (>= 3 dates),
    # otherwise the change between the last two digs. Short-term trend, not a growth model.
    trend = np.full(len(out), np.nan)
    for _, idx in out.groupby(keys).groups.items():
        idx = list(idx)
        d = (out.loc[idx, "date"] - out.loc[idx[0], "date"]).dt.days.to_numpy(float)
        y = out.loc[idx, "us1_share"].to_numpy(float)
        for k in range(len(idx)):
            if k >= 2:
                trend[idx[k]] = np.polyfit(d[:k + 1], y[:k + 1], 1)[0]
            elif k == 1:
                trend[idx[k]] = (y[1] - y[0]) / (d[1] - d[0]) if d[1] > d[0] else np.nan
    out["us1_share_trend_per_day"] = trend
    return out


# --------------------------------------------------------------------------- readiness
@dataclass
class ReadinessRules:
    """Grower-editable thresholds. Defaults are discussion starting points, not rules.

    UGA Extension reports that growers often begin harvest at roughly 65-75 % U.S. No. 1;
    the proposal treats that as a benchmark to test, so it is only a default here.
    """
    target_us1_share: float = 0.65
    approach_margin: float = 0.10            # within 10 points of target -> confirm with a dig
    max_jumbo_share: float = 0.20            # oversizing risk
    min_samples: int = 3                     # fewer -> low confidence
    use_lower_bound: bool = False            # require the CI lower bound to meet the target
    min_dap_for_test_dig: int = 85           # days after planting before routine test digs
    stale_after_days: int = 7                # re-dig if the latest dig is older than this
    max_projection_days: int = 30            # do not extrapolate further than this
    target_us1_kg_ha: Optional[float] = None
    max_cull_share: Optional[float] = None   # buyer limit on culls (flag only)


@dataclass
class OperationalStatus:
    trafficable: bool = True
    rain_next_48h_mm: float = 0.0
    rain_limit_mm: float = 12.7              # 0.5 in
    crew_available: bool = True
    storage_capacity_ok: bool = True
    recent_rain_mm: float = 0.0              # rain in the last 48 h (from weather records)
    recent_rain_limit_mm: float = 25.4       # above this, ask the grower to confirm soil conditions
    no_harvest_dates: tuple = ()             # e.g. forecast rain days; used by the scheduler
    notes: str = ""

    def blockers(self) -> List[str]:
        out = []
        if not self.trafficable:
            out.append("field not trafficable")
        if self.rain_next_48h_mm > self.rain_limit_mm:
            out.append(f"rain forecast {self.rain_next_48h_mm:.0f} mm > {self.rain_limit_mm:.0f} mm limit")
        if self.recent_rain_mm > self.recent_rain_limit_mm:
            out.append(f"{self.recent_rain_mm:.0f} mm rain in the last 48 h - confirm soil is dry enough to dig")
        if not self.crew_available:
            out.append("crew not available")
        if not self.storage_capacity_ok:
            out.append("curing/storage capacity limited")
        return out


@dataclass
class BlockAssessment:
    field: str
    block: str
    state: str
    reasons: List[str]
    confidence: str
    last_dig: Optional[pd.Timestamp]
    dap: Optional[int]
    us1_share: Optional[float]
    jumbo_share: Optional[float]
    n_samples: int
    projected_target_date: Optional[pd.Timestamp] = None
    next_review: Optional[pd.Timestamp] = None
    flags: List[str] = field(default_factory=list)

    def as_row(self) -> Dict[str, object]:
        return {"field": self.field, "block": self.block, "state": self.state,
                "action": STATE_ACTIONS[self.state], "reasons": "; ".join(self.reasons),
                "flags": "; ".join(self.flags), "confidence": self.confidence,
                "last_test_dig": self.last_dig, "days_after_planting": self.dap,
                "us1_share": self.us1_share, "jumbo_share": self.jumbo_share,
                "samples_last_dig": self.n_samples, "projected_target_date": self.projected_target_date,
                "next_review": self.next_review}


def _pct(x: float, target: float) -> str:
    """Percent with one decimal when close to the target, so 64.9% is not shown as 65%."""
    return f"{x:.1%}" if abs(x - target) < 0.01 else f"{x:.0%}"


def assess_block(events: pd.DataFrame, field_name: str, block: str, as_of: pd.Timestamp,
                 planting_date: Optional[pd.Timestamp], rules: ReadinessRules,
                 ops: Optional[OperationalStatus] = None, season: Optional[str] = None) -> BlockAssessment:
    """Apply the four-action rules to one block. Crop readiness and operations are separate."""
    as_of = pd.Timestamp(as_of).normalize()
    ev = events[(events["field"] == field_name) & (events["block"] == block) & (events["date"] <= as_of)]
    if season is not None and "season" in ev:
        ev = ev[ev["season"].astype(str) == str(season)]
    dap = int((as_of - pd.Timestamp(planting_date)).days) if planting_date is not None and pd.notna(planting_date) else None
    ops = ops or OperationalStatus()
    reasons: List[str] = []
    flags: List[str] = []

    if ev.empty:
        if dap is not None and dap < rules.min_dap_for_test_dig:
            nr = as_of + timedelta(days=min(7, rules.min_dap_for_test_dig - dap))
            return BlockAssessment(field_name, block, "Monitor",
                                   [f"{dap} days after planting; routine test digs start at {rules.min_dap_for_test_dig}"],
                                   "n/a (no digs)", None, dap, None, None, 0, None, nr)
        why = "no test-dig data yet" + (f" at {dap} days after planting" if dap is not None else "")
        return BlockAssessment(field_name, block, "Test-dig", [why], "n/a (no digs)", None, dap, None, None, 0,
                               None, as_of)

    last = ev.iloc[-1]
    us1, jumbo, n = float(last["us1_share"]), float(last["jumbo_share"]), int(last["n_samples"])
    lo = last.get("us1_share_lo", np.nan)
    confidence = "low" if n < rules.min_samples else ("moderate" if n < 2 * rules.min_samples else "good")
    if n >= rules.min_samples and np.isfinite(last.get("us1_share_hi", np.nan)) and \
            (last["us1_share_hi"] - last["us1_share_lo"]) > 0.25:
        confidence = "low (samples disagree)"
    age = int((as_of - last["date"]).days)
    us1_for_test = float(lo) if rules.use_lower_bound and np.isfinite(lo) else us1
    meets = us1_for_test >= rules.target_us1_share
    if rules.target_us1_kg_ha is not None:
        meets = meets and float(last["us1_kg_ha"]) >= rules.target_us1_kg_ha
    approaching = us1 >= rules.target_us1_share - rules.approach_margin
    oversize = jumbo > rules.max_jumbo_share

    # projected date when the US1 share reaches the target, from the latest two digs
    proj = None
    rate = last.get("us1_share_trend_per_day", last.get("us1_share_change_per_day", np.nan))
    if not meets and np.isfinite(rate) and rate > 0:
        days_needed = float((rules.target_us1_share - us1) / rate)
        if days_needed < 1:
            flags.append("practically at the target - confirm with another dig")
        elif days_needed <= rules.max_projection_days:
            proj = (last["date"] + timedelta(days=days_needed)).normalize()
            flags.append("target date extrapolates the recent U.S. No. 1 trend (straight line)")
        else:
            flags.append(f"target not expected within {rules.max_projection_days} days at the recent rate")

    cull = float(last.get("cull_share", np.nan))
    if rules.max_cull_share is not None and np.isfinite(cull) and cull > rules.max_cull_share:
        flags.append(f"cull share {cull:.0%} above the {rules.max_cull_share:.0%} buyer limit")
    if oversize:
        flags.append(f"jumbo share {jumbo:.0%} above {rules.max_jumbo_share:.0%}: oversizing risk")

    if meets or oversize:
        reasons.append(f"U.S. No. 1 share {_pct(us1, rules.target_us1_share)} vs target {rules.target_us1_share:.0%}"
                       + (" (lower bound used)" if rules.use_lower_bound else ""))
        if confidence.startswith("low"):
            reasons.append(f"only {n} sample(s) on {last['date'].date()} - confirm with more digs")
            state = "Test-dig"
        else:
            state = "Harvest candidate"
        if age > rules.stale_after_days:
            reasons.append(f"latest dig is {age} days old")
            state = "Test-dig" if state == "Harvest candidate" else state
        blockers = ops.blockers()
        if state == "Harvest candidate" and blockers:
            state = "Revisit / defer"
            reasons.append("operational: " + ", ".join(blockers))
        next_review = as_of + timedelta(days=2 if state == "Revisit / defer" else 0)
    elif approaching:
        reasons.append(f"U.S. No. 1 share {_pct(us1, rules.target_us1_share)} is within {rules.approach_margin:.0%} of the "
                       f"{rules.target_us1_share:.0%} target")
        state = "Test-dig" if age >= 3 else "Monitor"
        if state == "Monitor":
            reasons.append(f"dug {age} day(s) ago; re-dig in a few days")
        next_review = as_of + timedelta(days=max(0, 3 - age))
    else:
        reasons.append(f"U.S. No. 1 share {us1:.0%} is well below the {rules.target_us1_share:.0%} target")
        state = "Monitor" if age < rules.stale_after_days else "Test-dig"
        next_review = last["date"] + timedelta(days=rules.stale_after_days)
    return BlockAssessment(field_name, block, state, reasons, confidence, last["date"], dap, us1, jumbo, n,
                           proj, next_review, flags)


def assess_all(events: pd.DataFrame, blocks: pd.DataFrame, as_of, rules: ReadinessRules,
               ops: Optional[Dict[str, OperationalStatus]] = None) -> pd.DataFrame:
    """``blocks`` has columns field, block, and optionally planting_date and season."""
    ops = ops or {}
    rows = []
    for _, b in blocks.iterrows():
        pdate = pd.to_datetime(b.get("planting_date"), errors="coerce")
        season = b.get("season")
        season = None if season is None or pd.isna(season) or str(season) == "" else str(season)
        a = assess_block(events, str(b["field"]), str(b["block"]), pd.Timestamp(as_of),
                         None if pd.isna(pdate) else pdate, rules, ops.get(str(b["field"])), season)
        row = a.as_row()
        row["season"] = season
        rows.append(row)
    return pd.DataFrame(rows)


def template_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=TEMPLATE_COLUMNS)
