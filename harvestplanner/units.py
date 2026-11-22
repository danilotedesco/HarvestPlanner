"""Unit conversion, yield-unit plausibility screening and display formatting.

Internally everything is SI: kg, ha, kg/ha, m. Display can be metric or US customary
(acres, lb, 50-lb bushels) because Georgia growers usually plan in acres and bushels.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

import numpy as np

LB_PER_KG = 2.2046226218
KG_PER_LB = 1.0 / LB_PER_KG
HA_PER_ACRE = 0.40468564224
ACRE_PER_HA = 1.0 / HA_PER_ACRE
M_PER_FT = 0.3048
M_PER_IN = 0.0254
BUSHEL_LB = 50.0  # USDA sweet potato bushel

# Conversion factor from each supported source unit to kg/ha.
YIELD_UNITS_TO_KG_HA: Dict[str, float] = {
    "kg/ha": 1.0,
    "t/ha": 1000.0,
    "g/m2": 10.0,
    "lb/acre": KG_PER_LB * ACRE_PER_HA,               # 1.12085
    "cwt/acre": 100.0 * KG_PER_LB * ACRE_PER_HA,      # 112.085
    "bu/acre (50 lb)": BUSHEL_LB * KG_PER_LB * ACRE_PER_HA,  # 56.04
}

_ALIASES = {
    "kg ha-1": "kg/ha", "kg ha^-1": "kg/ha", "kg per ha": "kg/ha",
    "t ha-1": "t/ha", "tonne/ha": "t/ha", "tonnes/ha": "t/ha", "mg/ha": "t/ha",
    "lb/ac": "lb/acre", "bu/acre": "bu/acre (50 lb)", "bu/ac": "bu/acre (50 lb)",
}

# Plausibility window for mean FRESH storage-root yield of a commercial field.
# Deliberately wide (0.5-100 t/ha); it only screens out impossible unit choices.
PLAUSIBLE_MEAN_T_HA = (0.5, 100.0)


def canonical_unit(unit: str) -> str:
    u = unit.strip()
    if u in YIELD_UNITS_TO_KG_HA:
        return u
    low = u.lower()
    if low in YIELD_UNITS_TO_KG_HA:
        return low
    if low in _ALIASES:
        return _ALIASES[low]
    raise ValueError(f"Unsupported yield unit {unit!r}. Supported: {list(YIELD_UNITS_TO_KG_HA)}")


def to_kg_ha(values, unit: str):
    return np.asarray(values, dtype=float) * YIELD_UNITS_TO_KG_HA[canonical_unit(unit)]


@dataclass
class UnitCheck:
    unit: str
    mean_t_ha: float
    max_t_ha: float
    plausible: bool
    note: str


def screen_yield_units(raw_values) -> List[UnitCheck]:
    """Return, for every supported unit, the implied mean/max yield and a plausibility flag.

    This cannot *confirm* a unit; it can only exclude physically impossible ones.
    """
    raw = np.asarray(raw_values, dtype=float)
    raw = raw[np.isfinite(raw)]
    out = []
    for unit, f in YIELD_UNITS_TO_KG_HA.items():
        mean_t = float(np.mean(raw) * f / 1000.0) if raw.size else float("nan")
        max_t = float(np.max(raw) * f / 1000.0) if raw.size else float("nan")
        ok = PLAUSIBLE_MEAN_T_HA[0] <= mean_t <= PLAUSIBLE_MEAN_T_HA[1]
        note = "physically plausible" if ok else (
            "implausibly high" if mean_t > PLAUSIBLE_MEAN_T_HA[1] else "implausibly low")
        out.append(UnitCheck(unit, mean_t, max_t, ok, note))
    return out


# ---------------------------------------------------------------- display
@dataclass(frozen=True)
class DisplayUnits:
    system: str = "metric"  # "metric" or "us"

    @property
    def area_label(self) -> str:
        return "ha" if self.system == "metric" else "ac"

    @property
    def yield_label(self) -> str:
        return "t/ha" if self.system == "metric" else "bu/ac"

    @property
    def mass_label(self) -> str:
        return "t" if self.system == "metric" else "bu"

    def area(self, ha: float) -> float:
        return ha if self.system == "metric" else ha * ACRE_PER_HA

    def mass(self, kg: float) -> float:
        """kg -> tonnes (metric) or 50-lb bushels (US)."""
        return kg / 1000.0 if self.system == "metric" else kg * LB_PER_KG / BUSHEL_LB

    def yld(self, kg_ha: float) -> float:
        return kg_ha / 1000.0 if self.system == "metric" else kg_ha * LB_PER_KG / BUSHEL_LB / ACRE_PER_HA

    def fmt_area(self, ha: float, nd: int = 2) -> str:
        return f"{self.area(ha):,.{nd}f} {self.area_label}"

    def fmt_mass(self, kg: float, nd: int = 1) -> str:
        if self.system == "us":
            return f"{self.mass(kg):,.0f} bu"
        return f"{self.mass(kg):,.{nd}f} t"

    def fmt_yield(self, kg_ha: float, nd: int = 1) -> str:
        if self.system == "us":
            return f"{self.yld(kg_ha):,.0f} bu/ac"
        return f"{self.yld(kg_ha):,.{nd}f} t/ha"
