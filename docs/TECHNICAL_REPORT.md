# Technical report — audit (v0.2.0) to farmer demonstration (v0.7.0)

Sweet Potato Progressive Harvest Planner · updated 18 November 2026

Sections 1–7 are the v0.2.0 audit, unchanged. Sections 8–12 document v0.3.0 to v0.7.0. Note (v0.7.0): earlier sections call AREA_1/AREA_2 "final-harvest" maps; the project team has since clarified that they are an estimated root yield at the date of field inspection (section 12).

## 1. What was audited

| Item | Source | Notes |
|---|---|---|
| `harvest_engine.py`, `run_scenario.py`, `app.py` | MVP zip and handoff zip | Engine and runner identical in both; handoff `app.py` and README newer |
| `bulking_sensitivity.py`, `bulking_model_notes.md` | handoff zip | Literature sensitivity |
| `outputs/*.csv`, `*.gpkg`, `*.png`, report | both zips | Produced by the original code on the user's Mac |
| `original_AREA_1_AREA_2_source_data.zip` | handoff zip | Kriged grids **plus** sample points, a blank grid, and variogram notes |
| Overleaf proposal | handoff zip | Objectives, four-action cycle, sampling protocol |
| `.venv/` (589 MB, macOS binaries) | MVP zip | Not portable; excluded from the new package |

## 2. Verification against the two real fields

The original outputs were reproduced **exactly** with an independent loader (pure-Python
shapefile reader, no GeoPandas) and the refactored engine. Tests compare field summaries,
the 20 daily rows, subarea summaries, all 6,434 cell × strategy rows (cell id ↔ ObjectId,
class, zone, rank, kg, first day), the shared-crew schedule and the bulking tables to
≤1e-9 relative error. The new allocator was also run against the *untouched* legacy
`allocate_harvest_capacity` with random orders and other crew settings: identical.

| Check | AREA_1 | AREA_2 |
|---|---:|---:|
| Input records / valid cells | 3,206 / 1,603 | 3,228 / 1,614 |
| NoData (−9999) records | 1,603 | 1,614 |
| Valid records per ObjectId | exactly 1 | exactly 1 |
| Cell size / CRS | 10 × 10 m, EPSG:32722 | 10 × 10 m, EPSG:32722 |
| Mapped production (if kg/ha) | 355,970 kg | 585,597 kg |
| Yield-first area for 24 t | 0.644 ha | 0.492 ha |
| Sweep-proxy area for 24 t | 0.866 ha | 0.623 ha |

**No arithmetic bug was found** in yield conversion, cell area, production, quartile
classification, connectivity, partial-cell allocation, capacity accounting, or the bulking
rate conversion (26/33/47 g/plant/week × 10,670/17,420 plants/acre → 97.9 / 124.3 / 202.9 /
289.0 kg/ha/day).

## 3. Findings, ranked

### Scientific / interpretation (most important)

1. **Yield unit.** Still unconfirmed. Magnitudes exclude t/ha, g/m², cwt/acre and bu/acre
   (implied means of thousands of t/ha). They do **not** distinguish kg/ha from lb/acre
   (12 % apart; both plausible). The grids are in UTM 22S at ≈22.02 °S, 50.43 °W
   (São Paulo state, Brazil), where metric units are standard — strong circumstantial
   support for kg/ha, but not confirmation. Also unknown: total vs marketable roots.
2. **The "yield map" is an interpolation.** It is ordinary kriging of 123 (AREA_1) and 100
   (AREA_2) observed sample points (~7.7 and 6.2 per ha, ~35–40 m apart; values look like
   means of three sub-samples). Kriging smooths: sample SD 9.7 vs grid SD 8.2 t/ha (AREA_1),
   7.8 vs 6.0 t/ha (AREA_2). AREA_1's kriging standard error (from `yieldvar`, unused before)
   has median 4.3 t/ha (~20 % of the mean), comparable to class widths, so many class
   memberships are uncertain. New map layers show the SE and the probability that each cell
   belongs to its mapped class. AREA_2 has no variance field; its variogram has range 81 m
   and near-zero nugget, i.e. the surface is driven tightly by individual samples.
3. **The footprint comparison is true by construction.** With capacity fixed in kg/day,
   any highest-yield-first order must need less area for the same kg, and over a whole
   season both orders harvest the same total from a static map. The 25.6 % / 21.0 % figures
   describe *where* the first 24 t come from, not a benefit. Real differences need either
   (a) a crop that changes over time (bulking, grade shift, oversizing, losses) or
   (b) costs that scale with area or travel (digging passes). Option (b) is now available
   as a digging-area limit; option (a) needs repeated test digs.
4. **Bulking rate basis.** The 26–47 g/plant/week range (Lowe & Wilson 1974 via Wilson 1982)
   could not be confirmed as fresh weight; growth analyses of that period usually report
   dry matter. If dry, fresh-equivalent rates are ~3–5× higher. Cross-check: the mapped mean
   yields over an assumed 90-day bulking period imply ~250 (AREA_1) and ~400 (AREA_2)
   kg/ha/day fresh, above most of the literature range as reported. The app now offers
   "as reported" (legacy) and "dry → fresh" bases. Exposure differs by <1 % between the two
   plans (78.5 vs 78.0 ha-days in AREA_1), so this sensitivity cannot rank strategies.
5. **Georgia populations on Brazilian fields.** UGA B1489 plant populations were applied to
   fields whose cultivar and spacing are unknown. Kept as a labelled sensitivity input.
6. **Dates in the grids are GIS placeholders.** `Start time`/`End time` (2001-01-01 …) come
   from the space-time kriging export, not from crop or harvest dates.
7. **Capacity scale.** 12 people × 400 kg/day needs 74 (AREA_1) and 122 (AREA_2) crew-days to
   finish; the 5-day window covers 4 % and 3 % of the area. The app now shows days-to-finish
   and can schedule the whole field.

### Software

8. **Shared crew** ranked single cells across both fields, unlike the zone-based per-field
   method, giving scattered 10 m cells and ignoring field moves. Kept as
   "Best single cells (original)"; added zone-based and field-sequence modes with a
   crew-move count.
9. **Silent drops.** The loader silently removed yield ≤ 0 and, if present, extra valid
   records per cell (keeping the highest). Neither occurs in the demo data; both are now
   reported, and zero yield can be kept.
10. **Within-zone order** by cell yield can give a non-contiguous daily footprint. A
    "row by row" option keeps zone totals and makes each day's area diggable.
11. **Hard-coded areas** (16.03/16.14 ha) in `bulking_sensitivity.py` — correct here but brittle;
    now computed.
12. **Architecture/testing.** No tests; GeoPandas required even for arithmetic; the bulking
    module not in the app; absolute macOS path in the MVP README; preview header used
    institutional branding that could suggest an affiliation not yet confirmed. All addressed.

## 4. What changed (v0.2.0)

* `harvestplanner/` package (engine separate from UI), `app.py` rebuilt, `run_scenario.py`
  config-driven with a run manifest, `legacy/` preserved untouched.
* Capacity: optional digging-area limit, whole-field scheduling, binding constraint per day.
* Conventional proxy: any row bearing, pass width, start edge (legacy E–W/N–S reproduced).
* Maps: interactive (pydeck, offline-capable) and static; yield, class, plans, blocks,
  kriging SE, class confidence, observed sample points.
* Test digs: template, metric/US units, kg/ha by USDA-style grade, 90 % intervals,
  readiness actions with explicit reasons, separate operational checks, oversizing flag.
* Growth: linear/logistic fits gated by number of dig dates, leave-one-date-out selection,
  prediction intervals, projection from an observed starting value.
* Weather: CSV or Open-Meteo, GDD with user base/upper threshold, 48-h rain feeding the
  operational check.
* PDF grower report with evidence labels; US-customary display option.

## 5. Validation status

* 52 automated tests pass (Python 3.13, pandas 3.0, numpy 2.5, scipy 1.18), including a
  Streamlit `AppTest` run of every tab and key widget changes.
* The app was rendered in a local Streamlit server and inspected by screenshot. In this
  build environment pyarrow was not installable, so tables and Altair charts were checked
  structurally (valid specs, column configs) rather than visually; the interactive map's
  WebGL canvas could not be screenshotted headless, but hover picking was confirmed.
  Please do a visual pass on your Mac.
* Open-Meteo calls are implemented and parsed in tests from a fixture; the live call was not
  executed here (no internet).

## 6. Data needed next (in priority order)

1. Yield unit and definition (total/marketable; fresh weight) for AREA_1/AREA_2.
2. Planting date, cultivar, row and in-row spacing (or stand counts) per block.
3. Repeated, georeferenced test digs: ≥4 dates in the late bulking period, ≥3 samples per
   block per date, sampled row length and bed width, weights (and counts) by grade.
4. Grower target grade profile per market/buyer.
5. Actual harvest records: dates, area, weight by grade, crew size and hours, equipment,
   delays (template provided) — needed before any labour or yield benefit can be claimed.
6. Actual row direction and conventional harvest sequence.

## 7. References checked

* USDA AMS, *United States Standards for Grades of Sweetpotatoes* (2005): U.S. No. 1 —
  3–9 in long, 1¾–3½ in diameter, ≤20 oz.
* UGA Extension Bulletin 1489 (plant populations; test-dig guidance; 65–75 % U.S. No. 1 benchmark,
  as quoted in the proposal notes).
* Lowe & Wilson (1974) *Annals of Botany* 38:307–317 — abstract checked; mass basis of bulking
  rates not stated in the abstract.
* Bararyenya et al. (2020) *Gates Open Research* 3:83 — genotype-specific bulking patterns.


## 8. Version 0.3.0 — integrated decision system

### 8.1 What the review found and what changed

| Review point | v0.3.0 change |
|---|---|
| Modules worked independently; no unified recommendation | New `decision.py` engine combines test digs, readiness rules, calibrated growth, weather/access and operations into one ranked action per block, with labour and a harvest calendar. It is now the first tab. |
| Growth fitted on day-of-year | Fitted on **days after planting** or **cumulative degree days** from each block-season's planting date; fits are per field × block × season. |
| Logistic allowed with 4 dates (3 points per validation fold) | Logistic needs **6 dates** (5 points per fold for 3 parameters). It is selected only if validated, ≥10 % better in leave-one-date-out error, and its inflection lies within the digs. Linear needs 3 dates to fit and 4 to be validated. |
| `prospective_projection()` unused | Used by the decision engine and the Growth tab. Projections start at the latest observed dig. The interval combines increment uncertainty with that dig's sampling error, instead of the absolute prediction band. |
| No actual-harvest evaluation | New `actuals.py` and an *Actual harvest* tab. They import records (metric or US) and report kg/ha, kg per worker-hour, grades, delays and equipment. They compare outcomes with a recorded plan: timing, yield-estimate error, labour for the area harvested, and U.S. No. 1 vs the last dig. Methods are compared only with ≥3 records each, and descriptively. |
| No spatial interaction for decisions | The map has block-action and harvest-calendar layers. Inspect panels cover blocks (readiness, estimate, area, production, labour, zones inside the block) and Level 1 zones (with the readiness of their blocks). |
| Grower could not override or record | Editable priority, action and note per block. The calendar follows the grower's decision. A decision log (`records/decision_log.csv`) links recommendations to outcomes. |
| Reports did not answer grower questions | New Level 2 decision report answers the six questions. The field report is kept as the Level 1 report. |
| Equipment, transport and post-harvest not modelled | Daily limits for picking, digging (area × block yield), hauling and curing intake. Total storage space, harvest days per week, and per-field no-harvest dates are also applied. The binding limit is reported per day. |
| Readiness used only U.S. No. 1 and jumbo | Adds a buyer cull limit and an optional minimum U.S. No. 1 yield. Share trend is now the slope over all digs, not only the last two. Projections <1 day out read "practically at the target – confirm". |

### 8.2 How the engine connects the modules

```
test digs ─ testdig.normalise_records → summarise_events (per field × block × season × date; mean, 90% CI, SE, trend)
           └ testdig.assess_block (grower rules + operational blockers) ─────────────────┐
blocks (area from map bands or table; season; planting date) ── growth.add_time_axis ──┤
                                         growth.fit_block → BlockGrowth.project ─────────┤
weather ─ GDD axis; recent rain; forecast rain days → OperationalStatus per field ───────┤
sidebar ─ Operations (crew, hours, diggers, hauling, curing, storage, days/week) ───────┤
                                                                                         ▼
          decision.evaluate_blocks → rank_blocks → apply_overrides → schedule_harvest
                                                                                         ▼
          answers() → app + report      decisions_log.snapshot → actuals.compare_with_plan
```

**Ranking.** The ranking is lexicographic and has no hidden weights:
1. action tier;
2. undug blocks after near-ready ones;
3. oversizing risk first;
4. U.S. No. 1 margin above the target;
5. expected target date;
6. confidence.

The mapped yield appears in no sort key. A test confirms that reversing the map values leaves the ranking unchanged.

**Production estimate.** Sources, in order of preference:
1. calibrated: latest dig plus the modelled increment to the assessment date;
2. observed: the latest dig, used on the dig date or when no curve can be fitted;
3. final-harvest map: used only when a block has no dig, and labelled "retrospective, Level 1 only".

### 8.3 Validation status

* 81 automated tests pass. They include:
  - the unchanged legacy reproduction tests;
  - 12 decision-engine tests: tiers, ordering, map independence, estimate sources, blockers, labour, capacity/storage/days-off, digger limit, rain days, overrides, decision log, no-dig case;
  - 9 growth and trend tests: DAP and GDD axes, gating, anchoring, season separation, trend;
  - 7 actual-harvest tests;
  - batch-run tests of every Level 2 output and all six report questions;
  - two Streamlit `AppTest` runs that click through layers, equipment limits, recording decisions and building the report.
* The app was rendered locally and inspected by screenshot. Tables and Altair charts were checked structurally only, because pyarrow is not installable in this build environment.
* **Synthetic inputs.** All Level 2 outputs in the demo come from synthetic test digs and synthetic harvest records. They validate the software, not the agronomy.

### 8.4 Still not implemented (next steps)

* Sentinel-2 / UAV time series.
* Economic layer: prices by grade, costs, losses.
* Explicit within-block routing for diggers.
* Multi-crew assignment across fields on the same day.
* Persistent multi-user storage. The decision log is a local CSV.
* A designed field comparison of progressive vs conventional harvest. This is needed before any benefit can be claimed.

## 9. Version 0.4.0 — grower interface, "What if I wait?", harvested areas

**Scope.** Interface redesign around the grower's decisions. The scientific methods,
the Level 1 reproduction and the data formats are unchanged; three engine additions
are described below, each with tests.

**Information architecture.** Pages grouped as *Decide* (Today, Inspect, Harvest plan,
What if I wait?, Results, Reports), *Analysis* (Yield maps & zones, Growth from test
digs, Textbook bulking range, Data checks & methods) and *Farm setup*. All data loading
and calculation runs once per script run in `views/state.build()`, so every page and
report shows the same numbers. Settings persist across pages.

**Biological readiness vs operational feasibility.** Engine states are shown in grower
words — Ready (Harvest candidate), Dig to check (Test-dig), Hold (Revisit/defer),
Not yet (Monitor). Every recommendation shows two separate checks: *Crop* (test digs vs
target) and *Field & crew* (access, rain, crew, no-harvest days), plus the capacity that
limits the day. A block without digs is never Ready, whatever its mapped yield.

**Engine additions.**
1. `decision.schedule_harvest(..., not_before=)` – a block can be held until a date.
   A latent bug was fixed at the same time: removing a finished block from the queue
   could fail when an earlier block in the queue was skipped that day (no-harvest date);
   rows are now removed by identity.
2. `decision.postpone_scenario()` – for delays of 0, 2, 3, 5, 7, 10, 14 days: block
   yield at the delayed start from the calibrated projection (latest dig + fitted
   increment, 90% range) or, when the digs cannot support a fit, the literature
   low/central/high rate added to the latest measured dig (labelled "textbook range");
   no estimate without digs (the map is never used). U.S. No. 1 and jumbo shares are
   straight-line trends of the digs, clipped to 0–100%. The whole calendar is re-run
   with the block held back, giving finishing dates, harvest days and worker-days.
   Losses, weather damage, prices and storage quality are not modelled.
3. `harvested.py` – harvest records dated before the situation date are treated as done.
   Progress per block (Harvested ≥ 99% of area, Partly harvested, Not started); fully
   harvested blocks leave the plan; part-harvested blocks are planned on the remaining
   area. On maps the harvested area is laid out row by row (serpentine order) in date
   order and labelled *position approximate*, because records give area, not location.
   Results use the same records, so Today, the maps and Results agree.

**Design system.** `views/theme.py` holds all tokens (colours, type, spacing, radii,
status and evidence vocabulary, CSS, Altair theme); `harvestplanner/brand.py` holds the
core colours and status words shared with the PDF reports; `.streamlit/config.toml`
mirrors the base colours (a test checks the sync, and another that no view hard-codes a
colour). Status colours were checked for colour-vision deficiency on the map surface;
yellow (Dig to check) has low contrast on light backgrounds and is therefore always
paired with its word and a dark outline; Hold and Harvested also carry a hatch.
Basemap: plain offline style by default; streets and Esri World Imagery satellite are
optional online layers; a static map is available for printing and projectors.

**Tests.** 113 (from 81): postpone scenarios (calibrated, literature, none; map
independence; schedule shift), start-not-before, harvested progress and cell layout,
pipeline exclusion of harvested area, outline placement, near-target percentage text,
token sync, and AppTest runs of all 15 pages plus persistence, plan recording and the
no-records case.

**Known limits.** Harvested positions are approximate unless records carry geometry.
The decision PDF does not yet hatch harvested areas on its map. Visual checks in the
build environment used the static map because headless browsers render WebGL maps black.

## 10. Version 0.5.0 — Farmer Presentation Edition

**Scope.** Simplified presentation interface for first grower demonstrations. The
analytical engine, growth models, decision rules and data structures are unchanged; the
v0.4.0 interface is preserved as the Research workspace.

**Page architecture review.** Of the 15 v0.4.0 pages, seven grower questions were kept as
farmer screens (Today, Area & yield map, Inspect, Harvest plan, What if I wait?, Results &
comparison, Reports). These are new, thin views (`views/pages_farmer.py`) over the same
pipeline and helpers; the original pages were not copied or deleted. Growth models,
textbook bulking, data checks, methods, uploads, test-dig configuration, weather, equipment
and advanced settings are reached through the Research workspace switch.

**Modes and shared state.** Farmer mode is the default. Navigation is rebuilt per mode;
the shared keys (today, inspect, plan, wait, results, reports) resolve to the active
mode's page. The area selector (`s_area`) is at the top of every screen in both modes and
is kept across screens and modes; per-page field selectors were replaced by it.

**Retrospective data and readiness.** Before any test dig the engine cannot rank blocks
(all are *Dig to check*). The farmer screens then order blocks by the **simulated
harvesting priority** — the first simulated day on which the yield-first plan reaches
each block — and say so. This is a sampling order, not a readiness ranking: "Ready" still
requires test digs meeting the grower's targets. New map layers show the simulated
priority and the conventional order from the original Level 1 engine.

**Synthetic data.** Synthetic test digs and harvest records load only when *Demonstration
data* is switched on (`state.effective_source`); the as-of date then moves to the demo
date. Anything derived from synthetic digs carries the "Demo data" evidence label instead
of "Measured" or "Estimate from your digs".

**One set of presentation assumptions.** 12 people, 400 kg/person/day, 5 working days —
the original demonstration values — now drive the harvest simulator, Today and Harvest
plan from the same session keys. v0.4.0 had moved the app's crew default to 40 people;
this is reverted. The batch configuration `demo_scenario.json` uses the same values; the
former 40 × 800 kg set-up is kept as `research_scenario_large_crew.json`, labelled as a
research scenario.

**Results & comparison.** Progressive vs conventional is shown side by side as a
simulation, with the explicit statement that the area difference is not a measured labour,
time or money saving. Planned vs actual is shown only against a plan saved before the
harvest (farmer *Save this plan* or Research *Record this plan*), never against a
recommendation made afterwards.

**Reports.** `report.build_simple_report` assembles plain one- or two-page PDFs: the
farmer report (next action, map, numbers, the next working days, a status key) and the
season summary (progress by block, what the records show, maps with harvested areas).

**Tests.** 142 (from 113): every farmer screen with and without demonstration data, the
default mode and demo state, area persistence across all seven screens, shared
presentation assumptions in the simulator and the plan, priority arrows, the simulated
order before digs, synthetic-result labelling, no savings claim, PDF building, plan
saving, and unit tests for the configuration, demo gating, class names, wordmark asset and
the simple report. All Research workspace pages are tested as before.

## 11. Version 0.6.0 — farmer demonstration

**Scope.** Changes requested in the grower review of v0.5.0 (review document and author's
notes, 19 November 2026). The calculation engine, growth models and data structures are
unchanged; two small modules were added.

**Navigation and fixed settings.** Five screens: Today (area overview), Inspect, Harvest plan
(with the waiting blocks), Results & comparison, Reports. The research workspace and the
synthetic demonstration-data switch are removed from the interface; synthetic records can no
longer be loaded in the demonstration. Large text and static maps are always on. The research
pages remain in the code, tested, behind a developer environment switch.

**Units.** The yield unit of AREA_1/AREA_2 was confirmed as kg/ha for this demonstration; values
are shown in t/ha and tonnes.

**Today.** Four quantile yield classes per area with t/ha range, production (tonnes, summed from
cells; reconciles with the area total) and share. Block division of 2, 3 or 4 equal-area bands
(names for 4: North, North middle, South middle, South), used on every screen and in every export.
Simulated harvesting priority = blocks by mean mapped yield, high first (with equal-area blocks
this equals ranking by production). Crop status comes only from test digs; with none, every block
is Dig to check.

**Inspect (`harvestplanner/inspection.py`).** For each block needing inspection, three distinct
mapped cells are drawn at random and one point is placed uniformly inside each (5 % edge margin),
so every point lies inside its block. Seeds are deterministic (area, block division, regeneration
count), so points stay fixed until regenerated. Export: KML and a point Shapefile (.shp, .shx,
.dbf, .prj, .cpg in a ZIP), both in WGS 84 (EPSG:4326), with point ID, block, lon/lat, UTM x/y
and the UTM EPSG code as attributes. The Shapefile writer is built in (no extra dependency) and
is verified by reading the files back.

**Harvest plan (`harvestplanner/sequence.py`).** Boxes = mapped production / 25 kg; daily
capacity = workers × boxes per person per day; block duration = boxes / daily capacity; people
for a target duration = ceil(boxes / (boxes per person per day × days)). Default 16 boxes per
person per day = the original 400 kg assumption (not a measured farm rate). One crew works one
block at a time; inside a block the rows are swept in serpentine order. Working days map to dates
with the chosen harvest days per week.

**Waiting blocks.** Each cell's waiting time is the calendar time from the start date to the
middle of its harvest. The presenter sets a labelled scenario per block: *Still growing* blocks
gain rate × area × min(waiting days, growth limit) with the textbook rates 98 / 124 / 289
kg/ha/day (low, central, high; Lowe & Wilson 1974 × Georgia populations); *Ready* blocks gain
nothing and their area-weighted days in the ground are reported as a risk. Extra growth is not
added to harvest time. Setting a block Ready moves it to the front of the progressive order
(Ready first, then by mean yield); the arrows still allow any order.

**Results & comparison.** A: whole blocks in the plan's order. B: the farm's conventional practice
as stated by the grower — row by row across the whole area — from the north or south edge, reported
per block. Same map, blocks, crew, box rate, calendar and scenario. Both need the same work and
finish on the same day; differences come only from which blocks wait longer. With equal-area
blocks and the same textbook rate everywhere, the order changes total growth very little — the
difference appears when some blocks are ready and others still growing, which is the premise of
progressive harvesting. Planned-vs-actual is shown only when real harvest records exist.

**Reports.** The farmer report contains the overview map and classes, the inspection points, the
block-by-block plan and the comparison. The season summary states that no actual harvest has been
recorded.

**Tests.** 143. New: box arithmetic (including the review's North-block example: 5.34 ha,
159.1 t, 6,364 boxes; 22 days with 18 people at 16 boxes; 80 people to finish in 5 days), working
dates, progressive order, equal work in both strategies, growth and ready-risk accounting, growth
limit, conventional start edge, points inside blocks and reproducible, KML and Shapefile round
trips, class reconciliation, all five screens, block division shared across screens and exports,
area persistence, point stability and regeneration, crew settings propagating, arrows and scenario
driving Results, locked settings, PDF building. Research pages are still tested.

## 12. Version 0.7.0 — blocks from the yield, constrained inspection points, harvest comparison

### 12.1 Data interpretation (corrects earlier sections)
* **What the maps are.** The project team clarified that AREA_1/AREA_2 are an *estimated
  root-yield surface at the date of field inspection*. They are ordinary-kriging interpolations of
  the inspection samples (`Prod`; values with .33/.67 decimals, consistent with means of three
  sub-samples). They are not a record of a past final harvest and not a validated forecast. All
  farmer-facing text, the report, the README and the engine docstrings now say "estimated".
* **Unit.** `Prod` has no unit in the GIS files (shapefile attributes, .prj, .qpj and the variogram
  notes were checked). The project team states kg/ha, and the values are plausible as kg/ha
  (5.6–58.6 t/ha). The app shows t/ha and labels the unit as stated by the team, not as
  documented in the source.
* **Dates.** The `Start time`/`End time` fields (2001-01-01 / 2001-12-31 / 2002-01-01) are
  space-time-kriging placeholders. They are not read as planting, inspection or harvest dates.
* **Inspection-date estimate vs production at harvest.** Boxes, person-days and working days use
  the inspection-date estimate. Roots may keep growing while a block waits, so possible extra
  growth is a separate sensitivity. It is never added to the operational quantities, so nothing is
  counted twice (tested).

### 12.2 Harvest blocks (`harvestplanner/zones.py`)
Seeded region growing with an area cap, refined like k-means (a spatially constrained
regionalisation):

* **Attributes.** Each cell has its standardised estimated yield plus standardised x, y
  (spatial weight 1.6).
* **Growth.** There are k seeds (k-means++, fixed random seed). All blocks grow at the same time
  through 4-neighbour adjacency. Each cell joins the block whose attribute mean is nearest. A block
  stops at 1.25 × an equal share of the area; the cap relaxes by 5 % steps only if cells would
  otherwise stay unassigned.
* **Refinement.** Means are recomputed and the growth repeated (up to 8 iterations, 10 restarts).
  The division kept is the most homogeneous one in which every block has at least 0.75 × an equal
  share.
* **Boundary smoothing.** It removes one-cell teeth and only moves a cell if both blocks stay
  connected and within the area limits.

Properties verified by tests on both areas for k = 2, 3, 4: every cell assigned once; every block
4-connected; areas within the limits; area and production reconcile with the field totals;
deterministic. In Area 1 (strong yield pattern) the 3 blocks explain more than 50 % of the yield
variance. Area 2 is nearly uniform, so its blocks are mainly compact parts; the Blocks page says
so. Blocks are named A–D by estimated average yield. The suggested order (A first) is a simulated
priority, not a readiness assessment.

### 12.3 Inspection points (`harvestplanner/inspection.py`)
The block polygon is the union of its 10 m cells. Its boundary segments include both the external
field edge and the internal edges with neighbouring blocks.

* **Sampling.** Candidate points are uniform over the block (random cell, uniform position in the
  cell).
* **Acceptance.** A point is accepted only if its exact Euclidean distance (projected metres, UTM)
  to every boundary segment is ≥ 20 m and its distance to the already accepted points is ≥ 20 m.
  Up to 6,000 draws are made per block.
* **Infeasible blocks.** Blocks that cannot hold three valid points are reported by name, with the
  number placed; no invalid point is produced (tested with a 40 m strip).
* **Seeds.** Seeds are deterministic (area, number of blocks, regeneration count).
* **Exports.** KML and Shapefile are in WGS 84 (EPSG:4326) with UTM x/y and the EPSG code as
  attributes. Their coordinates and CRS are verified by reading the files back.

### 12.4 Labour and timing (`harvestplanner/sequence.py`)
* **Arithmetic.** Boxes = estimated kg / 25. Person-days = boxes / boxes per person per day.
  Working days = person-days / workers. Dates follow the harvest days per week.
* **Strategies.** Progressive harvests whole blocks in the chosen order, sweeping rows inside each
  block. Conventional sweeps rows across the whole field from the chosen edge, regardless of
  blocks.
* **Same work.** Both use the same crew and estimate, so they have the same work and finish date
  (tested). They differ only in when each cell is dug.
* **Waiting time.** Each block reports the days before digging starts, the area-weighted average
  days in the field (to the middle of each cell's harvest) and the days with digging.
* **Charts.** They are built from the same per-cell schedule (tested to agree).
* **Scenario.** Each block is set *Ready* or *Still growing*. Still-growing blocks get
  rate × area × min(days waiting, growth limit) for the low, central and high textbook rates.
  Ready blocks gain nothing; their days in the field are reported as a risk with no numerical
  loss. Marking a block Ready moves it to the front of the progressive order.
* **What the comparison shows.** When every block is still growing, the order changes the total
  little; the comparison then mainly shows timing. The intended effect of progressive harvesting
  appears when ready and still-growing blocks coexist.

### 12.5 Interface and report
* **Charts and tables.** Farmer-page charts are matplotlib figures and tables are HTML. They
  render offline and identically in the PDF, and could be inspected visually during development
  (pyarrow is not installable in the build environment).
* **Removed controls.** Research-mode, demonstration-data, display and map-background switches are
  gone, as is the planned-vs-actual section. The research pages remain in the code, tested, behind
  a developer environment variable.
* **Report.** The farmer report is assembled by `report_content()` with the same functions as the
  screens.

### 12.6 Validation status
* **Tests.** The full automated suite was run (results in the delivery notes).
* **Visual check.** Every farmer page was run in a local Streamlit server and inspected by
  screenshot: both areas, 3 and 4 blocks, and a scenario with one block Ready. The PDF was
  rendered and inspected.
* **Not verified here:** opening the Shapefile in QGIS/ArcGIS and the KML in Google Earth (both
  were checked by reading the files back in code).

## 13. Version 0.8.0 — data-guided harvest planning, harvest scenarios, interactive views

**Purpose.** The farmer interface now answers "Given the information available about my field,
how should I organize my harvest?" rather than comparing conventional with progressive harvesting.
The conventional row-by-row simulation (`sequence.compare`) is kept for research code and tests but
is no longer shown to farmers or printed in farmer reports.

**One calculation per plan.** `sequence.plan(cells, crew, order, status, growth_cap_days, ...)`
runs one harvest scenario: zones are harvested one after another in `order`, rows swept inside
each zone, with one crew of `workers × boxes per person per day × 25 kg`. It is the same calculation
as v0.7's progressive schedule (a test checks equality) plus the area-weighted mean days in the
field for the whole area. Every scenario, the Harvest plan page and both PDF reports call it with
the same crew, calendar and growth limit; only the order and the Ready / Still growing assumptions
differ. Consequences, checked by tests:
- boxes, person-days, working days and the finish date are identical for every order (all 2-, 3-
  and 4-zone permutations are tested);
- the order changes *when* each zone is harvested and therefore how long zones stay in the field
  and the possible growth while they wait.

**Two time measures (not interchangeable).**
- *Days until harvesting starts* = calendar days from the plan start to the first working day in
  the zone.
- *Average days in the field before harvest* = area-weighted mean, over the zone's cells, of the
  calendar days from the plan start to the middle of each cell's harvest. A zone harvested first
  therefore has 0 days until start but a positive average time in the field.

**Possible extra growth.** Unchanged arithmetic: rate × cell area × min(days in field, limit) for
zones assumed *Still growing*; zero for *Ready*. Rates 97.9 / 124.3 / 289.0 kg/ha/day from 26 / 33 /
47 g per plant per week (Lowe & Wilson 1974, via Wilson 1982) × 10,670–17,420 plants per acre (UGA
Bulletin 1489). The control is renamed "Maximum waiting period included in growth estimate (days)"
because it limits the calculation, not biology. The interface states that the dry vs fresh mass
basis of the published rates is uncertain and that cultivar, plant population, crop age and field
conditions are not known for these fields, so the values are illustrative and not guaranteed
fresh-weight production. They are never added to production, boxes, person-days or days.

**Scenarios.** Up to four per area and zone count, stored in the session: the default
"Highest estimated yield first"; *New scenario* proposes an order not yet used (swap of the first
two zones, lowest yield first, reverse, rotations). Differences are described in plain words from
the computed numbers only (which zone is first and why, when the last zone starts, how long Ready
zones wait, which scenario keeps still-growing zones longest). When scenarios use different Ready /
Still growing assumptions this is stated, because part of the difference then comes from the
assumptions, not the order. No ranking and no economic claim: prices, packout, labour costs,
market timing, transport and losses are not in the model.

**Interactive views.**
- Maps: pydeck PolygonLayer of the 10 m cells (lon/lat from the UTM grid), PathLayers for zone
  boundaries (white casing + dark line) and the field outline, ScatterplotLayers for inspection
  points and, optionally, the source yield samples, TextLayers for labels. Streamlit's no-basemap
  setting (`map_style="__MAP_STYLE__"`, `map_provider=None`) keeps it offline; verified in the
  running app (no request to a tile server).
- Charts: Altair → Vega-Lite with the data moved into the chart layers, so Streamlit does not need
  pyarrow to serialise them.
- Tables: a self-contained HTML table in an iframe (sort, resize, header explanations).
- The PDFs keep static matplotlib maps and charts with the same colours and encodings.

**Inspection map.** Three layers in this order: yield classes (Today's colours) → zone
boundaries → new inspection points (red, white ring, ID label). Source samples are hollow white
circles with the tooltip "Yield sample used to build the map — not a new inspection point".


## 14. Version 0.9.0 — one harvest plan with farmer-defined waits

**Scope.** The farmer interface keeps one harvest plan (five pages). Scenario saving and comparison
are removed from the interface; the conventional simulation stays in the code for research tests.

**Calendar rule (`sequence.zone_calendar`).** The zone order is fixed by estimated average yield
(highest first); crop condition never reorders it. Zone 1 starts on the start date or the next
harvest day. A zone with W working days of work (W = boxes ÷ (workers × boxes per person per day))
occupies ceil(W) consecutive harvest days. For each later zone the farmer gives a wait w (full
calendar days): earliest start = previous finish day + w + 1 day; the zone starts on the first
harvest day on or after it (w = 0 → next harvest day). One crew; no overlap. Cells inside a zone
are dug in serpentine row order; their positions on the global list of harvest days give each
cell's calendar time in the field, from which days until start, area-weighted days in the field and
the growth estimate follow. Without waits (`wait_after_previous=None`) the v0.8 continuous schedule
is unchanged (tested).

**Two times.** Active harvesting time = person-days ÷ workers (unchanged by waits). Total plan
duration = calendar days from the first zone's start to the last zone's finish, including waits and
non-harvest days. Because each zone starts on a new day, the harvest days occupied
(sum of ceil(W)) can exceed the active time by less than one day per zone.

**Growth.** One central illustrative rate (124 kg/ha/day). Only zones the farmer marks *Still
growing* get an estimate; *Ready* gives none; *Not checked* (default) shows none rather than an
assumed value. Never added to production, boxes or time. Limitations unchanged (dry/fresh basis
uncertain; cultivar, population, crop age, conditions not established).


## 15. Version 0.10.0 — Harvest outlook, optional satellite map, growth horizon, PDF proportions

* **Pages.** Harvest plan keeps planning inputs and results; the new Harvest outlook shows the
  sequence map and calendar (both read from the same `plan()` result: `cells.attrs["calendar"]`)
  and the zones that remain in the field with the crop-condition buttons.
* **Satellite background (optional).** Google Maps JavaScript API, satellite map type, north-up,
  tilt 0; our layers as a WGS 84 GeoJSON Data Layer converted from UTM for display only. Key from
  Streamlit secrets or `GOOGLE_MAPS_API_KEY`; absent/invalid key or no internet → message and the
  plain map. Not used in the PDF; imagery is not downloaded or stored. Real imagery was not tested in
  the build environment (no key, no internet); the data layer, key handling and fallbacks are tested.
* **Growth horizon.** See `GROWTH_ESTIMATE_DECISION.md`: 124 kg/ha/day × cell area × min(days in
  field, 21). The 21 days is a fixed project-selected calculation horizon (`GROWTH_HORIZON_DAYS`)
  with no published basis; it is labelled as such; zones partly waiting longer are marked.
* **PDF proportions.** `_fig_to_image` now sizes images from the saved PNG (the tight crop had
  changed the aspect ratio and stretched the maps). PDF maps are drawn at printed size, north-up,
  with legend, 100 m scale bar and north arrow.


## 16. Version 0.11.0 — offline maps only, 120-box default, outlook colours, professional PDF

* **Google satellite removed.** All maps are offline Vega-Lite maps from the project's own data; no
  basemap, tiles, API key or external imagery anywhere (app or PDF). Tests assert no `googleapis`,
  no key, no `url` data in map specs.
* **Productivity default 120 boxes/person/day** (= 3,000 kg at 25 kg per box): an operational
  planning assumption for the demonstration, not a validated rate. Engine arithmetic unchanged
  (person-days = boxes ÷ boxes per person per day; active time = person-days ÷ workers). Legacy
  reproduction keeps its historical rate.
* **Outlook.** Wait = amber, thinner, labelled; field time = light grey; heights shared with the
  map; even rows. No change to wait calculations.
* **PDF.** `harvestplanner.report.build_plan_report` with `pro_table` (repeatRows=1). Values come
  from `report_content`/`plan()` — the same call as the screens.


## 17. Version 0.12.0 — UX/UI refinements (from docs/UX_UI_AUDIT_v0.11.0.md)

* Presentation layer only (`views/`, `harvestplanner/report.py` layout, `.streamlit/config.toml`,
  `static/fonts`). The engine (`harvestplanner/sequence.py`, zones, inspection, geo, bulking) is untouched;
  `tests/test_v0120.py::test_presentation_changes_do_not_change_results` pins the default plan.
* Responsive rules live in `theme.css()`: `split_*` containers stack below `theme.NARROW_PX` (1,200 px);
  `wide_*` containers keep a minimum width and scroll sideways. Streamlit hides number-input − / + below
  7.5 rem, so the wait column is sized to at least 125 px of the 860 px schedule minimum (tested).
* Map labels: `interactive.map_spec(label_colors=...)` draws a zone-colour square before each label;
  `interactive.label_xy` places labels clear of inspection points and their labels (projected metres
  converted with the map's metres-per-pixel).
* Inter is bundled as WOFF (SIL OFL 1.1) and declared with `[[theme.fontFaces]]`.
* PDF: `pro_table(head=None)` for key/value lists; `("tablefig", ...)` item puts a table beside a figure;
  legend handles drawn as the map symbols.
