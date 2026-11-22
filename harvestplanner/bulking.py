"""Literature-based storage-root bulking SENSITIVITY during a harvest window (uncalibrated).

What this is
------------
A transparent "what-if" bound: if the crop that is still standing kept bulking at a
published per-plant rate, how much root mass *could* accumulate on the standing area
while the harvest is under way? The arithmetic is unchanged from the original
``bulking_sensitivity.py`` (kept in ``legacy/``) and is reproduced exactly by the tests.

What this is NOT
----------------
* It is NOT added to the yield map. The supplied maps are an estimated yield surface at the
  inspection date; any growth after that is shown only as a separate sensitivity (see
  ``sequence.py``), never added to the map, boxes or harvest time.
* It is NOT a forecast for AREA_1/AREA_2. Cultivar, plant population, crop age, weather
  and the mass basis of the literature rate are unknown for these fields.

Mass basis caveat (audit finding)
---------------------------------
The 26-47 g/plant/week range is quoted from Wilson (1982) summarising Lowe & Wilson
(1974). Growth-analysis studies of that period typically report DRY matter; the basis
could not be verified from the abstract. If the rates are dry mass, the fresh-weight
equivalent is rate / dry-matter fraction (sweet potato roots are roughly 18-35 % dry
matter), i.e. about 3-5x larger. The app therefore lets the user choose the basis and
shows both, instead of silently treating the numbers as fresh weight.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

import pandas as pd

from .units import ACRE_PER_HA

# UGA Extension Bulletin 1489, Table 1 (36-42 in rows x 10-14 in in-row spacing).
PLANTS_PER_ACRE_LOW = 10_670
PLANTS_PER_ACRE_HIGH = 17_420
# Lowe & Wilson (1974) as summarised by Wilson (1982): six cultivars, linear phase.
G_PER_PLANT_WEEK_LOW = 26.0
G_PER_PLANT_WEEK_CENTRAL = 33.0
G_PER_PLANT_WEEK_HIGH = 47.0

SOURCES = [
    "University of Georgia Cooperative Extension, Bulletin 1489, Sweet Potato Production and Pest "
    "Management in Georgia - Table 1 plant populations.",
    "Lowe, S.B. & Wilson, L.A. (1974) Annals of Botany 38(2):307-317, doi:10.1093/oxfordjournals.aob.a084814; "
    "rates as summarised by Wilson (1982) in Sweet Potato: Proceedings of the First International Symposium.",
    "Bararyenya, A. et al. (2020) Gates Open Research 3:83 - genotype-specific (determinate vs continuous) "
    "bulking patterns; a single fixed rate is therefore only a sensitivity device.",
]


def kg_ha_day(g_per_plant_week: float, plants_per_acre: float) -> float:
    """g/plant/week x plants/acre -> kg/ha/day (same formula as the legacy script)."""
    return (g_per_plant_week / 1000.0) * (plants_per_acre * ACRE_PER_HA) / 7.0


@dataclass(frozen=True)
class BulkingScenario:
    name: str
    g_per_plant_week: float
    plants_per_acre: float

    @property
    def rate_kg_ha_day(self) -> float:
        return kg_ha_day(self.g_per_plant_week, self.plants_per_acre)


DEFAULT_SCENARIOS: List[BulkingScenario] = [
    BulkingScenario("Low corner", G_PER_PLANT_WEEK_LOW, PLANTS_PER_ACRE_LOW),
    BulkingScenario("Central, lower density", G_PER_PLANT_WEEK_CENTRAL, PLANTS_PER_ACRE_LOW),
    BulkingScenario("Central, higher density", G_PER_PLANT_WEEK_CENTRAL, PLANTS_PER_ACRE_HIGH),
    BulkingScenario("High corner", G_PER_PLANT_WEEK_HIGH, PLANTS_PER_ACRE_HIGH),
]


def standing_exposure(daily: pd.DataFrame, field_area_ha: float) -> pd.DataFrame:
    """Standing area per day and mean standing area (ha-days of exposure).

    Harvest is assumed to be spread evenly through each day, so the area exposed to a
    day of bulking is the mean of start- and end-of-day standing area (legacy rule).
    """
    d = daily.sort_values("day")
    rows, standing = [], float(field_area_ha)
    for _, r in d.iterrows():
        harvested = float(r["harvested_area_ha"] or 0.0)
        end = max(0.0, standing - harvested)
        rows.append({"day": int(r["day"]), "standing_area_start_ha": standing,
                     "harvested_area_during_day_ha": harvested, "standing_area_end_ha": end,
                     "mean_standing_area_ha": (standing + end) / 2.0})
        standing = end
    out = pd.DataFrame(rows)
    out["cumulative_ha_days"] = out["mean_standing_area_ha"].cumsum() if not out.empty else []
    return out


def sensitivity_table(exposure: pd.DataFrame, scenarios: Optional[List[BulkingScenario]] = None,
                      basis: str = "as reported", dry_matter_fraction: float = 0.25) -> pd.DataFrame:
    """Cumulative theoretical bulking (kg) on the standing area for each scenario.

    basis="as reported" uses the literature numbers unchanged (legacy behaviour).
    basis="dry -> fresh" divides by ``dry_matter_fraction`` to give fresh-weight equivalents.
    """
    scenarios = scenarios or DEFAULT_SCENARIOS
    if basis not in ("as reported", "dry -> fresh"):
        raise ValueError("basis must be 'as reported' or 'dry -> fresh'")
    if basis == "dry -> fresh" and not (0 < dry_matter_fraction <= 1):
        raise ValueError("dry_matter_fraction must be in (0, 1]")
    factor = 1.0 if basis == "as reported" else 1.0 / dry_matter_fraction
    ha_days = float(exposure["mean_standing_area_ha"].sum()) if not exposure.empty else 0.0
    rows = []
    for s in scenarios:
        rate = s.rate_kg_ha_day * factor
        rows.append({"scenario": s.name, "g_per_plant_week": s.g_per_plant_week,
                     "plants_per_acre": s.plants_per_acre, "basis": basis,
                     "rate_kg_ha_day": rate, "standing_ha_days": ha_days,
                     "theoretical_bulking_kg": ha_days * rate})
    return pd.DataFrame(rows)


def legacy_daily_table(exposure: pd.DataFrame, field: str,
                       scenarios: Optional[List[BulkingScenario]] = None) -> pd.DataFrame:
    """Reproduce the column layout of legacy ``bulking_sensitivity_daily.csv``."""
    keys = {"Low corner": "low_corner", "Central, lower density": "central_low_density",
            "Central, higher density": "central_high_density", "High corner": "high_corner"}
    scenarios = scenarios or DEFAULT_SCENARIOS
    out = exposure.drop(columns=["cumulative_ha_days"]).copy()
    out.insert(0, "field", field)
    for s in scenarios:
        k = keys.get(s.name, s.name.lower().replace(" ", "_"))
        out[f"growth_{k}_kg_day"] = out["mean_standing_area_ha"] * s.rate_kg_ha_day
        out[f"cumulative_growth_{k}_kg"] = out[f"growth_{k}_kg_day"].cumsum()
    return out


def implied_mean_rate_check(mean_final_yield_kg_ha: float, bulking_days: float) -> float:
    """Average fresh bulking rate implied by a final yield over an assumed bulking period.

    Used only as a plausibility cross-check of the literature rates (e.g. 22 t/ha over 90
    days implies ~245 kg/ha/day on average).
    """
    return mean_final_yield_kg_ha / bulking_days if bulking_days > 0 else float("nan")
