"""Literature-based, uncalibrated sweetpotato bulking sensitivity calculation.

IMPORTANT:
- The supplied yield maps are final-harvest maps. Their values already include
  growth that occurred before the recorded harvest; do NOT add the sensitivity
  estimate below to mapped final production.
- This script calculates a separate theoretical standing-crop bulking exposure
  over a simulated harvest window. It is a sensitivity analysis, not a field
  forecast. Replace the literature defaults with repeated local test-dig data.

Sources for default ranges:
- UGA Cooperative Extension Bulletin 1489, Table 1: 10,670-17,420 plants/acre
  for 42 in x 14 in through 36 in x 10 in spacing.
- Lowe & Wilson (1974) cultivar work, summarized in the Sweet Potato technical
  literature: linear bulking rates 26-47 g/plant/week, mean 33 g/plant/week.
"""
from __future__ import annotations

from pathlib import Path
import json
import pandas as pd

ACRE_PER_HA = 2.4710538147

# UGA Bulletin 1489 Table 1: min/max population for common 36-42 in rows,
# 10-14 in within-row spacing. The exact density in the user's fields is unknown.
PLANTS_PER_ACRE_LOW = 10_670
PLANTS_PER_ACRE_HIGH = 17_420

# Literature summary for six cultivars; not calibrated to AREA_1 or AREA_2.
BULKING_G_PER_PLANT_WEEK_LOW = 26
BULKING_G_PER_PLANT_WEEK_CENTRAL = 33
BULKING_G_PER_PLANT_WEEK_HIGH = 47


def kg_ha_day(g_per_plant_week: float, plants_per_acre: float) -> float:
    """Convert g/plant/week to kg/ha/day using the assumed plant density."""
    plants_per_ha = plants_per_acre * ACRE_PER_HA
    return (g_per_plant_week / 1000.0) * plants_per_ha / 7.0


def run_sensitivity(
    schedule_csv: Path,
    output_dir: Path,
    field_areas_ha: dict[str, float],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Calculate daily bulking exposure for unharvested area.

    Uses the yield-first, per-field schedules from the existing five-day engine.
    The 12-person crew is treated as a separate crew for each field, as in that
    scenario. Within each day, area is assumed to be harvested evenly; therefore
    mean standing area = average of start- and end-of-day standing area.
    """
    schedule = pd.read_csv(schedule_csv)
    required = {"strategy", "day", "harvested_area_ha", "area_name"}
    missing = required.difference(schedule.columns)
    if missing:
        raise ValueError(f"Schedule file missing columns: {sorted(missing)}")

    scenario_defs = {
        "low_corner": (BULKING_G_PER_PLANT_WEEK_LOW, PLANTS_PER_ACRE_LOW),
        "central_low_density": (BULKING_G_PER_PLANT_WEEK_CENTRAL, PLANTS_PER_ACRE_LOW),
        "central_high_density": (BULKING_G_PER_PLANT_WEEK_CENTRAL, PLANTS_PER_ACRE_HIGH),
        "high_corner": (BULKING_G_PER_PLANT_WEEK_HIGH, PLANTS_PER_ACRE_HIGH),
    }
    rates = {
        name: kg_ha_day(gpw, density)
        for name, (gpw, density) in scenario_defs.items()
    }

    rows: list[dict] = []
    summaries: list[dict] = []
    yield_first = schedule[schedule["strategy"] == "yield_first"].copy()

    for field, total_area in field_areas_ha.items():
        fs = yield_first[yield_first["area_name"] == field].sort_values("day")
        if fs.empty:
            raise ValueError(f"No yield-first schedule rows found for {field}")

        standing_start = float(total_area)
        cumulative = {name: 0.0 for name in scenario_defs}
        ha_days = 0.0

        for _, row in fs.iterrows():
            day = int(row["day"])
            harvested = float(row["harvested_area_ha"])
            standing_end = max(0.0, standing_start - harvested)
            # Approximate area exposed to one day of bulking when harvest is
            # distributed through the day rather than occurring at midnight.
            mean_standing = (standing_start + standing_end) / 2.0
            ha_days += mean_standing

            daily_growth = {}
            for name, rate in rates.items():
                increment = mean_standing * rate
                cumulative[name] += increment
                daily_growth[f"growth_{name}_kg_day"] = increment
                daily_growth[f"cumulative_growth_{name}_kg"] = cumulative[name]

            rows.append({
                "field": field,
                "day": day,
                "standing_area_start_ha": standing_start,
                "harvested_area_during_day_ha": harvested,
                "standing_area_end_ha": standing_end,
                "mean_standing_area_ha": mean_standing,
                **daily_growth,
            })
            standing_start = standing_end

        summaries.append({
            "field": field,
            "initial_field_area_ha": total_area,
            "area_harvested_in_5_days_ha": total_area - standing_start,
            "standing_area_end_day_5_ha": standing_start,
            "standing_area_days_over_5_days_ha_days": ha_days,
            "rate_low_corner_kg_ha_day": rates["low_corner"],
            "rate_central_low_density_kg_ha_day": rates["central_low_density"],
            "rate_central_high_density_kg_ha_day": rates["central_high_density"],
            "rate_high_corner_kg_ha_day": rates["high_corner"],
            **{f"theoretical_growth_{name}_kg": val for name, val in cumulative.items()},
            "interpretation": (
                "Uncalibrated literature sensitivity only. Do not add to the final-yield map; "
                "the map already represents final-harvest yield."
            ),
        })

    daily_df = pd.DataFrame(rows)
    summary_df = pd.DataFrame(summaries)
    output_dir.mkdir(parents=True, exist_ok=True)
    daily_df.to_csv(output_dir / "bulking_sensitivity_daily.csv", index=False)
    summary_df.to_csv(output_dir / "bulking_sensitivity_summary.csv", index=False)
    return daily_df, summary_df


if __name__ == "__main__":
    project_dir = Path(__file__).resolve().parent
    config_path = project_dir / "outputs" / "scenario_config.json"
    with config_path.open() as f:
        config = json.load(f)
    if not config.get("yield_unit_confirmed", False):
        print("NOTE: yield unit is still unconfirmed; current harvest schedule uses provisional kg/ha.")

    run_sensitivity(
        schedule_csv=project_dir / "outputs" / "daily_schedule_by_field.csv",
        output_dir=project_dir / "outputs",
        field_areas_ha={"AREA_1": 16.03, "AREA_2": 16.14},
    )
    print("Created bulking_sensitivity_daily.csv and bulking_sensitivity_summary.csv")
