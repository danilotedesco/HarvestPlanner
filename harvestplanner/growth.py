"""Field-calibrated storage-root growth from repeated test digs (CALIBRATED ESTIMATE evidence).

Only enabled when a block-season has repeated digs. A single final-yield map cannot
identify a growth curve, so this module never reads the yield map.

Time axis (v0.3.0)
------------------
Growth is fitted against crop age, never day-of-year:

* ``dap`` - days after transplanting, from each block-season's planting date;
* ``gdd`` - cumulative growing degree days since transplanting, from that field's weather.

Each fit belongs to one field x block x season, so different plantings never share a curve.

Models (fitted to block-mean mass, kg/ha)
-----------------------------------------
* linear:   Y(t) = a + b t                        fitted from 3 dates; validated from 4
* logistic: Y(t) = K / (1 + exp(-r (t - t50)))    only from 6 dates, so each
  leave-one-date-out training fold keeps 5 points for 3 parameters.

Model choice is conservative: the logistic model is selected only if it validates and
its leave-one-date-out error is at least 10 % lower than the linear model's, and the
digs show the curve bending (inflection observed). Otherwise the linear model is used
over the observed range, which is what the data can support.

Projections never start from a model level: they start from the latest OBSERVED dig and
add the model's growth increment. Their interval combines increment uncertainty with the
sampling error of that observation.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from scipy import optimize, stats

MIN_DATES_LINEAR = 3          # to fit
MIN_DATES_LINEAR_LOO = 4      # to validate (3 points per fold for 2 parameters)
MIN_DATES_LOGISTIC = 6        # 5 points per fold for 3 parameters
LOGISTIC_IMPROVEMENT = 0.10   # required reduction in LOO error to prefer the logistic
AXES = {"dap": "days after planting", "gdd": "growing degree days since planting (°C·d)"}


def logistic(t, K, r, t50):
    return K / (1.0 + np.exp(-r * (t - t50)))


@dataclass
class GrowthFit:
    model: str
    params: Dict[str, float]
    n: int
    rss: float
    aicc: float
    loo_rmse: float
    t_min: float
    t_max: float
    sigma: float
    cov: Optional[np.ndarray] = None
    notes: List[str] = field(default_factory=list)
    validated: bool = False

    def predict(self, t) -> np.ndarray:
        t = np.asarray(t, dtype=float)
        if self.model == "linear":
            return self.params["a"] + self.params["b"] * t
        return logistic(t, self.params["K"], self.params["r"], self.params["t50"])

    def rate(self, t) -> np.ndarray:
        """Instantaneous growth rate dY/dt (kg/ha per unit of the time axis)."""
        t = np.asarray(t, dtype=float)
        if self.model == "linear":
            return np.full_like(t, self.params["b"])
        K, r, t50 = self.params["K"], self.params["r"], self.params["t50"]
        e = np.exp(-r * (t - t50))
        return K * r * e / (1 + e) ** 2

    def _draws(self, n_boot: int, seed: int) -> Optional[np.ndarray]:
        if self.cov is None or not np.all(np.isfinite(self.cov)):
            return None
        p = np.array(list(self.params.values()))
        rng = np.random.default_rng(seed)
        return rng.multivariate_normal(p, self.cov, size=n_boot, check_valid="ignore")

    def interval(self, t, level: float = 0.90, n_boot: int = 2000, seed: int = 0):
        """Prediction interval for a NEW block-mean observation at t (fit + residual)."""
        t = np.atleast_1d(np.asarray(t, dtype=float))
        dof = max(self.n - len(self.params), 1)
        q = stats.t.ppf(0.5 + level / 2, dof)
        if self.model == "linear" and self.cov is not None:
            X = np.column_stack([np.ones_like(t), t])
            se = np.sqrt(np.einsum("ij,jk,ik->i", X, self.cov, X) + self.sigma ** 2)
            m = self.predict(t)
            return m - q * se, m + q * se
        draws = self._draws(n_boot, seed)
        if draws is None:
            m = self.predict(t)
            return m - q * self.sigma, m + q * self.sigma
        rng = np.random.default_rng(seed + 1)
        sims = np.array([logistic(t, *d) for d in draws]) + rng.normal(0, self.sigma, (len(draws), len(t)))
        a = (1 - level) / 2
        return np.quantile(sims, a, axis=0), np.quantile(sims, 1 - a, axis=0)

    def increment(self, t0: float, t) -> np.ndarray:
        t = np.asarray(t, dtype=float)
        return self.predict(t) - self.predict(t0)

    def increment_halfwidth(self, t0: float, t, level: float = 0.90, n_boot: int = 2000, seed: int = 0) -> np.ndarray:
        """Half-width of the interval for the growth increment f(t) - f(t0) (parameter uncertainty)."""
        t = np.atleast_1d(np.asarray(t, dtype=float))
        dof = max(self.n - len(self.params), 1)
        if self.model == "linear" and self.cov is not None:
            q = stats.t.ppf(0.5 + level / 2, dof)
            return q * np.abs(t - t0) * np.sqrt(self.cov[1, 1])
        draws = self._draws(n_boot, seed)
        if draws is None:
            return np.full(len(t), np.nan)
        inc = np.array([logistic(t, *d) - logistic(t0, *d) for d in draws])
        a = (1 - level) / 2
        return (np.quantile(inc, 1 - a, axis=0) - np.quantile(inc, a, axis=0)) / 2


def _aicc(rss: float, n: int, k: int) -> float:
    if n - k - 1 <= 0 or rss <= 0:
        return float("nan")
    return n * np.log(rss / n) + 2 * k + 2 * k * (k + 1) / (n - k - 1)


def _fit_linear(t, y) -> Optional[GrowthFit]:
    n = len(t)
    if n < MIN_DATES_LINEAR:
        return None
    X = np.column_stack([np.ones(n), t])
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    rss = float(resid @ resid)
    sigma = np.sqrt(rss / max(n - 2, 1))
    cov = sigma ** 2 * np.linalg.inv(X.T @ X)
    notes, loo_rmse, validated = [], float("nan"), False
    if n >= MIN_DATES_LINEAR_LOO:
        loo = []
        for i in range(n):
            m = np.arange(n) != i
            b, *_ = np.linalg.lstsq(X[m], y[m], rcond=None)
            loo.append(y[i] - X[i] @ b)
        loo_rmse, validated = float(np.sqrt(np.mean(np.square(loo)))), True
    else:
        notes.append(f"Only {n} dates: fitted but not cross-validated (needs {MIN_DATES_LINEAR_LOO}).")
    if beta[1] <= 0:
        notes.append("Fitted growth rate is not positive; check the digs (sampling noise or end of bulking).")
    return GrowthFit("linear", {"a": float(beta[0]), "b": float(beta[1])}, n, rss, _aicc(rss, n, 2),
                     loo_rmse, float(t.min()), float(t.max()), float(sigma), cov, notes, validated)


def _fit_logistic_raw(t, y):
    K0 = max(y.max() * 1.2, 1.0)
    t50_0 = float(np.median(t))
    r0 = 4.0 / max(np.ptp(t), 1.0)
    span = max(np.ptp(t), 1.0)
    popt, pcov = optimize.curve_fit(logistic, t, y, p0=[K0, r0, t50_0], maxfev=20000,
                                    bounds=([y.max() * 0.5, 1e-5, t.min() - 2 * span],
                                            [y.max() * 10, 2.0, t.max() + 2 * span]))
    return popt, pcov


def _fit_logistic(t, y) -> Optional[GrowthFit]:
    n = len(t)
    if n < MIN_DATES_LOGISTIC:
        return None
    try:
        popt, pcov = _fit_logistic_raw(t, y)
    except Exception:
        return None
    resid = y - logistic(t, *popt)
    rss = float(resid @ resid)
    sigma = np.sqrt(rss / max(n - 3, 1))
    loo, failed = [], 0
    for i in range(n):
        m = np.arange(n) != i
        try:
            p, _ = _fit_logistic_raw(t[m], y[m])
            loo.append(y[i] - logistic(t[i], *p))
        except Exception:
            failed += 1
    notes = []
    validated = failed == 0
    if failed:
        notes.append(f"{failed} validation fold(s) failed to converge; logistic not validated.")
    if popt[0] > 3 * y.max() or not (t.min() < popt[2] < t.max()):
        notes.append("Inflection (t50) not inside the observed digs: plateau not yet seen, K poorly identified.")
    return GrowthFit("logistic", {"K": float(popt[0]), "r": float(popt[1]), "t50": float(popt[2])}, n, rss,
                     _aicc(rss, n, 3), float(np.sqrt(np.mean(np.square(loo)))) if loo else float("nan"),
                     float(t.min()), float(t.max()), float(sigma), pcov, notes, validated)


def fit_growth(t, y) -> Dict[str, GrowthFit]:
    """Fit every model the data support; {} if fewer than 3 distinct dates."""
    t = np.asarray(t, dtype=float)
    y = np.asarray(y, dtype=float)
    ok = np.isfinite(t) & np.isfinite(y)
    t, y = t[ok], y[ok]
    fits: Dict[str, GrowthFit] = {}
    if len(np.unique(t)) < MIN_DATES_LINEAR:
        return fits
    lin = _fit_linear(t, y)
    if lin:
        fits["linear"] = lin
    lg = _fit_logistic(t, y)
    if lg:
        fits["logistic"] = lg
    return fits


def best_fit(fits: Dict[str, GrowthFit]) -> Optional[GrowthFit]:
    """Conservative selection (see module docstring); records the reason in ``notes``."""
    if not fits:
        return None
    lin, lg = fits.get("linear"), fits.get("logistic")
    if lg is not None and lin is not None and lg.validated and lin.validated \
            and not any("Inflection" in n for n in lg.notes) \
            and lg.loo_rmse < (1 - LOGISTIC_IMPROVEMENT) * lin.loo_rmse:
        lg.notes.append("Selected: validated and >=10% lower leave-one-date-out error than linear.")
        return lg
    if lin is not None:
        if lg is not None:
            lin.notes.append("Selected over logistic: logistic not clearly better or plateau not observed.")
        return lin
    return lg


# --------------------------------------------------------------------------- crop age
def add_time_axis(events: pd.DataFrame, blocks: pd.DataFrame, axis: str = "dap",
                  weather: Optional[Dict[str, pd.DataFrame]] = None, gdd_base: float = 15.5,
                  gdd_upper: Optional[float] = None) -> pd.DataFrame:
    """Attach crop age ``t`` (DAP or cumulative GDD) using each block-season's planting date.

    ``blocks`` needs field, block, planting_date and optionally season. Rows without a
    planting date (or without weather covering the period, for GDD) get t = NaN and are not
    used for fitting.
    """
    from .weather import growing_degree_days
    if axis not in AXES:
        raise ValueError(f"axis must be one of {list(AXES)}")
    ev = events.copy()
    b = blocks.copy()
    b["planting_date"] = pd.to_datetime(b.get("planting_date"), errors="coerce")
    keys = ["field", "block"] + (["season"] if "season" in b and "season" in ev and b["season"].notna().any()
                                 and (b["season"].astype(str) != "").any() else [])
    if "season" in keys:
        b["season"] = b["season"].astype(str)
        ev["season"] = ev["season"].astype(str)
    ev = ev.drop(columns=[c for c in ("planting_date", "t", "dap") if c in ev]) \
        .merge(b[keys + ["planting_date"]].drop_duplicates(keys), on=keys, how="left")
    ev["dap"] = (ev["date"] - ev["planting_date"]).dt.days.astype(float)
    if axis == "dap":
        ev["t"] = ev["dap"]
        return ev
    ev["t"] = np.nan
    for f, idx in ev.groupby("field").groups.items():
        w = (weather or {}).get(f)
        if w is None or w.empty:
            continue
        w = w.sort_values("date").copy()
        w["gdd"] = growing_degree_days(w, gdd_base, gdd_upper).to_numpy()
        for i in idx:
            pdt, d = ev.at[i, "planting_date"], ev.at[i, "date"]
            if pd.isna(pdt):
                continue
            seg = w[(w["date"] >= pdt) & (w["date"] <= d)]
            expected = (d - pdt).days + 1
            if len(seg) >= expected and seg["gdd"].notna().all():   # complete record only
                ev.at[i, "t"] = float(seg["gdd"].sum())
    return ev


def mean_daily_gdd(weather: pd.DataFrame, until, days: int = 14, base: float = 15.5,
                   upper: Optional[float] = None) -> float:
    """Recent mean GDD/day, used to convert a projection horizon in days to thermal time."""
    from .weather import growing_degree_days
    w = weather[weather["date"] <= pd.Timestamp(until)].sort_values("date").tail(days)
    if w.empty:
        return float("nan")
    return float(growing_degree_days(w, base, upper).mean())


# --------------------------------------------------------------------------- block fits
QUANTITIES = {"us1_kg_ha": "U.S. No. 1", "marketable_kg_ha": "Marketable roots", "total_kg_ha": "Total roots"}


@dataclass
class BlockGrowth:
    field: str
    block: str
    season: Optional[str]
    quantity: str
    axis: str
    fits: Dict[str, GrowthFit]
    best: Optional[GrowthFit]
    anchor_date: Optional[pd.Timestamp]
    anchor_t: float
    anchor_kg_ha: float
    anchor_se: float
    n_dates: int

    @property
    def status(self) -> str:
        if self.best is None:
            return f"observations only ({self.n_dates} date(s) with crop age; needs {MIN_DATES_LINEAR})"
        v = "validated" if self.best.validated else "not yet validated"
        return f"{self.best.model} growth, {v} ({self.n_dates} dates)"

    def project(self, horizon_days: int, t_per_day: float = 1.0, level: float = 0.90) -> Optional[pd.DataFrame]:
        if self.best is None or not np.isfinite(self.anchor_t):
            return None
        return prospective_projection(self.best, self.anchor_t, self.anchor_kg_ha, horizon_days,
                                      level=level, anchor_se=self.anchor_se, t_per_day=t_per_day,
                                      start_date=self.anchor_date)


def fit_block(events_t: pd.DataFrame, field_name: str, block: str, quantity: str = "us1_kg_ha",
              season: Optional[str] = None, axis: str = "dap") -> BlockGrowth:
    e = events_t[(events_t["field"] == field_name) & (events_t["block"] == block)]
    if season is not None and "season" in e:
        e = e[e["season"].astype(str) == str(season)]
    e = e.sort_values("date")
    usable = e[np.isfinite(e["t"].astype(float))] if "t" in e else e.iloc[0:0]
    fits = fit_growth(usable["t"], usable[quantity]) if len(usable) else {}
    best = best_fit(fits)
    if len(e):
        last = e.iloc[-1]
        a_t = float(last["t"]) if "t" in e and pd.notna(last.get("t")) else float("nan")
        a_se = float(last.get(f"{quantity}_se", np.nan))
        return BlockGrowth(field_name, block, season, quantity, axis, fits, best, last["date"], a_t,
                           float(last[quantity]), a_se, int(usable["date"].nunique()))
    return BlockGrowth(field_name, block, season, quantity, axis, {}, None, None, float("nan"),
                       float("nan"), float("nan"), 0)


def data_readiness(events: pd.DataFrame) -> pd.DataFrame:
    """How far each block-season is from supporting a calibrated curve."""
    keys = ["field", "block"] + (["season"] if "season" in events else [])
    if events.empty:
        return pd.DataFrame(columns=keys + ["dig_dates", "status"])
    g = events.groupby(keys)["date"].nunique().reset_index(name="dig_dates")
    g["status"] = np.select(
        [g["dig_dates"] >= MIN_DATES_LOGISTIC, g["dig_dates"] >= MIN_DATES_LINEAR_LOO,
         g["dig_dates"] >= MIN_DATES_LINEAR],
        ["linear (validated) + logistic candidate",
         f"linear, validated (logistic needs {MIN_DATES_LOGISTIC} dates)",
         f"linear, not validated (add a date; logistic needs {MIN_DATES_LOGISTIC})"],
        default=f"observations only (needs {MIN_DATES_LINEAR} dates)")
    return g


def prospective_projection(fit: GrowthFit, start_t: float, observed_start_kg_ha: float,
                           horizon_days: int, level: float = 0.90, anchor_se: float = float("nan"),
                           t_per_day: float = 1.0, start_date=None) -> pd.DataFrame:
    """Project mass from an OBSERVED starting value, adding only modelled growth after it.

        Y_proj(t) = Y_obs(t0) + [f(t) - f(t0)]

    The model contributes growth increments only; the start value is the latest field
    observation, never the final-yield map. ``t_per_day`` converts calendar days to the
    model's time axis (1 for DAP; recent mean GDD/day for thermal time). Interval:
    increment uncertainty and the observation's sampling error combined in quadrature.
    """
    days = np.arange(0, horizon_days + 1)
    t = start_t + days * t_per_day
    inc = fit.increment(start_t, t)
    hw_inc = fit.increment_halfwidth(start_t, t, level)
    z = stats.norm.ppf(0.5 + level / 2)
    hw_obs = z * anchor_se if np.isfinite(anchor_se) else 0.0
    hw = np.sqrt(np.nan_to_num(hw_inc) ** 2 + hw_obs ** 2)
    out = pd.DataFrame({"day": days, "t": t, "projected_kg_ha": observed_start_kg_ha + inc,
                        "lo_kg_ha": observed_start_kg_ha + inc - hw, "hi_kg_ha": observed_start_kg_ha + inc + hw,
                        "extrapolated": t > fit.t_max})
    if start_date is not None:
        out.insert(1, "date", pd.Timestamp(start_date) + pd.to_timedelta(days, unit="D"))
    return out
