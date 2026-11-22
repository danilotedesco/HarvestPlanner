# Sweet Potato Progressive Harvest — Scenario Engine (MVP)

This package contains a reproducible Python engine and a small Streamlit interface for the supplied AREA_1 and AREA_2 sweet-potato yield grids.

## What it does

- Reads the two original kriging polygon-grid shapefiles.
- Removes the duplicated `-9999` NoData time records.
- Calculates grid-cell area and estimated production.
- Classifies cells into four within-field yield quartiles (Q1 lowest to Q4 highest).
- Groups adjacent cells within each class into contiguous subareas (8-neighbour connectivity by default).
- Produces a yield-first sequence: highest yield class first, then connected subareas by mean yield, then cells by yield within each subarea.
- Allocates the specified daily labor capacity to cells and permits a partial final cell.
- Compares the yield-first sequence with an illustrative serpentine spatial sweep baseline.
- Also calculates a shared-crew scenario in which one crew is allocated across both fields by global yield rank.
- Exports CSV tables, maps, and GeoPackage layers.

It does **not** predict crop growth, root-size distribution, or physiological harvest readiness. Test-dig and commercial grading observations are needed for those later project modules.

## Critical data-unit qualification

The source yield fields are named `yield` (AREA_1) and `krig_YA2` (AREA_2). The supplied shapefiles and accompanying variogram notes do not state the yield unit. The example scenario is therefore run with a **provisional `kg/ha` assumption**. Confirm this from original field records or a data dictionary before operational use. If the source is in `t/ha`, change `yield_unit="t/ha"` in `run_scenario.py`; the engine converts it to kg/ha before calculating production.

## Inputs included

- `data/AREA_1/yieldkrig_a1.shp` and sidecars
- `data/AREA_2/krig2_A2.shp` and sidecars

Both source layers use EPSG:32722 and have 10 × 10 m grid cells. The original kriging shapefiles have two temporal records per `ObjectId`: a valid record and a `-9999` NoData record. The loader filters invalid values and retains one valid cell record.

## Run the analysis on macOS

Open Terminal and enter this project folder:

```bash
cd sweetpotato_harvest_engine
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python run_scenario.py
```

Outputs are written to `outputs/`.

## Run the interactive prototype

```bash
streamlit run app.py
```

The interface allows the user to change workers, productivity, planning days, yield units, grid connectivity, and the conventional sweep direction.

## Current planning assumptions used for the supplied worked example

- Workers: 12
- Individual productivity: 400 kg/person/day
- Working days: 5
- Daily crew capacity: 4,800 kg/day
- Five-day crew capacity: 24,000 kg
- Yield priority: Q4 (highest) to Q1 (lowest)
- Connected zones: 8-neighbour adjacency
- Conventional baseline: east-west serpentine strips, north-to-south progression; this is only a proxy because row bearings were not provided.

## Important interpretation of the labor scenario

Because the user-specified productivity is fixed in kg/person/day, the crew can harvest at most 4,800 kg/day regardless of the yield map. Under these assumptions, both harvesting strategies therefore harvest 24,000 kg over five fully utilized days. Yield-first changes **which cells** are harvested and the hectares needed to obtain that quantity. It does not by itself demonstrate a reduction in labor, an increase in kg harvested per worker-day, or a causal economic benefit.

To test labor-allocation benefits in the Georgia research, record actual labor hours, workers, harvested area, harvested weight, equipment, and delays by block/operation. Consider productivity expressed both as kg/person/day and ha/person/day. Operational bottlenecks (digging, transport, curing, storage, packing) can be added as constraints after field protocols are agreed with growers and UGA specialists.

## Files generated

- `field_strategy_comparison.csv`: yield-first vs conventional sweep for each field.
- `daily_schedule_by_field.csv`: daily area and production for each field and strategy.
- `daily_subarea_schedule.csv`: connected subarea allocations by day under yield-first priority.
- `yield_class_summary.csv`: area, yield range, production, and five-day allocation by quartile.
- `yield_subarea_summary.csv`: connected subarea statistics, worker-days, and people needed for a one-day or five-day subarea target.
- `cell_results_both_strategies.csv`: cell-level schedule output without geometry.
- `cell_day_allocations_by_field.csv`: detailed cell-by-day allocation records.
- `shared_crew_daily_schedule.csv`: one 12-person crew shared across both fields.
- `shared_crew_allocation_by_field.csv`: shared-crew allocation totals by field.
- `harvest_scenario_results.gpkg`: geospatial layers for both strategies and both fields.
- `area_1_yield_first_5day_map.png`, `area_2_yield_first_5day_map.png` and `five_day_strategy_comparison.png`.

## Scientific boundaries

- The yield classes are relative to each field when classifying the two separate fields. Do not compare Q4 across fields as an absolute common cutoff; use raw yields in a confirmed common unit for cross-field comparisons.
- The shared-crew scenario does rank raw yields globally and therefore requires compatible yield units/definitions.
- The conventional sweep is not actual grower practice until row orientation and field operation sequence are confirmed.
- A partial cell assumes uniform yield within that 100 m² cell.
- A high-yield cell is not automatically harvest-ready. The full research version needs crop-stage information and repeated test-dig/root-grade observations.

## Bulking sensitivity calculation (uncalibrated)

A separate `bulking_sensitivity.py` module calculates a literature-based sensitivity range for theoretical root-mass accumulation over the five-day yield-first schedule. It uses UGA plant-population ranges and historical per-plant bulking rates. Because the uploaded yield maps are final-harvest maps, this result **must not be added to mapped final yield**. It is a standalone sensitivity estimate only. See `outputs/bulking_model_notes.md` and the two `bulking_sensitivity_*.csv` files for assumptions, results, and field-data requirements.

Run it after generating the existing daily schedule:

```bash
python run_scenario.py
python bulking_sensitivity.py
```

The field-calibrated growth model requires repeated, georeferenced test-dig measurements with dates and weights; one final-yield map cannot identify a crop growth curve.


## Claude / collaborator handoff

See `../CLAUDE_HANDOFF.md` for the complete research and software handoff and `../CLAUDE_START_HERE.txt` for the prompt to paste into Claude. Supporting original field data and the UGA Overleaf proposal source are in `../supporting_materials/`.
