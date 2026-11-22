"""Evidence-class labels shown next to every number in the app and the PDF report."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Evidence:
    key: str
    label: str
    color: str  # streamlit badge colour
    meaning: str


OBSERVED = Evidence("observed", "Observed", "green",
                    "Measured in the field: yield sample points, test digs, weather records.")
INTERPOLATED = Evidence("interpolated", "Interpolated", "blue",
                        "Spatial estimate from observed samples (kriging). Smoother than reality; "
                        "uncertainty grows away from sample points.")
ASSUMED = Evidence("assumed", "Assumed", "orange",
                   "Planning input chosen by the user or a default (crew, productivity, yield unit). "
                   "Change it to match the farm.")
SIMULATED = Evidence("simulated", "Simulated", "violet",
                     "Deterministic result of the data plus the assumptions above. Not a forecast.")
LITERATURE = Evidence("literature", "Literature sensitivity", "gray",
                      "Uncalibrated published reference values used only to show a plausible range. "
                      "Not a prediction for these fields.")
PREDICTED = Evidence("predicted", "Calibrated estimate", "red",
                     "Latest observed test dig plus growth estimated from repeated local digs, with uncertainty.")
SYNTHETIC = Evidence("synthetic", "Synthetic demo data", "red",
                     "Made-up example records used only to demonstrate the workflow. Not field data.")

ALL = [OBSERVED, INTERPOLATED, ASSUMED, SIMULATED, LITERATURE, PREDICTED, SYNTHETIC]
BY_KEY = {e.key: e for e in ALL}
