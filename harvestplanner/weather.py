"""Weather and growing-season context: thermal time, rainfall and a short forecast.

Weather is context for interpreting test-dig results and for operational feasibility. It
is not used to predict root size directly. The base temperature for growing degree days
is user-set; published sweet potato work uses different bases (commonly 10-15.5 C), so it
should be agreed with crop specialists (as the proposal states).

Data sources: a CSV upload (date, tmax_c, tmin_c, precip_mm) or the free Open-Meteo
archive/forecast APIs (no key required). Network calls are optional and fail gracefully.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
DAILY_VARS = "temperature_2m_max,temperature_2m_min,precipitation_sum"


def normalise_weather(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d.columns = [c.strip().lower() for c in d.columns]
    if "tmax_f" in d and "tmax_c" not in d:
        d["tmax_c"] = (pd.to_numeric(d["tmax_f"], errors="coerce") - 32) * 5 / 9
    if "tmin_f" in d and "tmin_c" not in d:
        d["tmin_c"] = (pd.to_numeric(d["tmin_f"], errors="coerce") - 32) * 5 / 9
    if "precip_in" in d and "precip_mm" not in d:
        d["precip_mm"] = pd.to_numeric(d["precip_in"], errors="coerce") * 25.4
    missing = {"date", "tmax_c", "tmin_c"} - set(d.columns)
    if missing:
        raise ValueError(f"Weather table missing columns: {sorted(missing)}")
    d["date"] = pd.to_datetime(d["date"], errors="coerce").dt.normalize()
    for c in ("tmax_c", "tmin_c", "precip_mm"):
        d[c] = pd.to_numeric(d.get(c, np.nan), errors="coerce")
    return d.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)[["date", "tmax_c", "tmin_c", "precip_mm"]]


def growing_degree_days(weather: pd.DataFrame, base_c: float = 15.5,
                        upper_c: Optional[float] = None) -> pd.Series:
    """Daily GDD by the simple average method, with an optional horizontal upper cutoff."""
    tmax = weather["tmax_c"].to_numpy(float)
    tmin = weather["tmin_c"].to_numpy(float)
    if upper_c is not None:
        tmax = np.minimum(tmax, upper_c)
        tmin = np.minimum(tmin, upper_c)
    return pd.Series(np.maximum(0.0, (tmax + tmin) / 2.0 - base_c), index=weather.index)


def season_summary(weather: pd.DataFrame, planting_date, base_c: float = 15.5,
                   upper_c: Optional[float] = None) -> pd.DataFrame:
    w = weather[weather["date"] >= pd.Timestamp(planting_date)].copy()
    w["gdd"] = growing_degree_days(w, base_c, upper_c)
    w["cum_gdd"] = w["gdd"].cumsum()
    w["cum_precip_mm"] = w["precip_mm"].fillna(0).cumsum()
    w["dap"] = (w["date"] - pd.Timestamp(planting_date)).dt.days
    return w.reset_index(drop=True)


def parse_open_meteo(payload: dict) -> pd.DataFrame:
    d = payload.get("daily") or {}
    if not d or "time" not in d:
        raise ValueError(payload.get("reason", "Open-Meteo response has no daily data"))
    return pd.DataFrame({"date": pd.to_datetime(d["time"]),
                         "tmax_c": d.get("temperature_2m_max"), "tmin_c": d.get("temperature_2m_min"),
                         "precip_mm": d.get("precipitation_sum")})


def fetch_open_meteo(lat: float, lon: float, start, end, forecast: bool = False,
                     timeout: float = 20.0) -> pd.DataFrame:  # pragma: no cover - network
    import requests
    if forecast:
        params = dict(latitude=lat, longitude=lon, daily=DAILY_VARS, timezone="auto", forecast_days=7)
        url = FORECAST_URL
    else:
        params = dict(latitude=lat, longitude=lon, daily=DAILY_VARS, timezone="auto",
                      start_date=pd.Timestamp(start).date().isoformat(), end_date=pd.Timestamp(end).date().isoformat())
        url = ARCHIVE_URL
    r = requests.get(url, params=params, timeout=timeout)
    r.raise_for_status()
    return parse_open_meteo(r.json())


def rain_next_hours(forecast: pd.DataFrame, today, days: int = 2) -> float:
    t = pd.Timestamp(today).normalize()
    m = (forecast["date"] > t) & (forecast["date"] <= t + pd.Timedelta(days=days))
    return float(forecast.loc[m, "precip_mm"].fillna(0).sum())
