# Sweet Potato Harvest Planner · v0.17.0 (stable demonstration candidate) — from the growing season to one data-guided harvest plan

A Streamlit planning tool that helps a sweet potato grower organize **one practical harvest plan**
from spatial yield information.

Developed by Tedesco · Research prototype · Not an official UGA product. The red accent colour is
UGA-inspired and provisional; there is no UGA logo and no endorsement is implied.

**Eleven pages, one guided workflow.** The sidebar has two sections: *Growing season* (steps 1–5)
and *Harvest planning* (steps 6–11). Each page shows its step ("Step 4 of 11"); the area selector
(Area 1 / Area 2) sits on the right of every header and is kept from page to page; every page ends
with one red "Next:" button to the following step. The app opens on Field. The story is
**Field → Weather → Vegetation → Crop growth → Yield maps → Harvest planning.**

**v0.17.0 — stable demonstration candidate.** A stabilisation release after a full audit
(`docs/AUDIT_v0.17.0.md`):
- the Harvest Plan PDF is marked out of date after any change that affects it, including the yield source;
- phones open with the sidebar closed;
- consistent wording: the 2018 yield samples were dug at harvest, and the planning pages demonstrate a hypothetical
  harvest plan with those historical maps;
- Crop growth shows the graph and the Dx / M / Dy cards side by side, with botanically corrected drawings;
- a second PDF, the **Sweet Potato Growing Season Report**;
- a **Reset demonstration** button;
- a demonstration script, deployment notes and a feedback questionnaire in `docs/`.

Harvest-planning calculations are unchanged.

### Growing season (v0.14.0, refined in v0.15.0, v0.16.0 and v0.17.0)

What happened in the two 2018 research fields of Tedesco et al. (2021), *Use of remote sensing to
characterize the phenological development and to predict sweet potato yield in two growing
seasons*, European Journal of Agronomy 129, 126337,
[doi:10.1016/j.eja.2021.126337](https://doi.org/10.1016/j.eja.2021.126337), as reconstructed in the
supplied notebook (`docs/notebook/`). The pages are written for farmers: short plain text on the
page, and the methods, equations, sources and data notes in expanders. They only display saved
results: nothing is uploaded, downloaded, fitted, trained or interpolated in the app, and no Earth
Engine access is needed. The fields are historical (2018); they are not being monitored today.

1. **Field** — only the selected field (true proportions) beside a *Field information* table:
   location, season, planting and harvest dates, field area, **crop** (sweet potato) and **cultivar**
   (Canadense) as separate rows, planting material, spacing, centre-pivot irrigation and climate
   (Köppen Aw), all from the article. "About the experiment" (soil preparation, fertilizer,
   irrigation schedule, yield sampling) and "Notes on the data" are expanders. **Area 2 planting
   date: 15 June 2018**, corrected by the author; the article's 15 July 2018 is a month typo (four
   images from 27 June already carry accumulated GDD, which back-extrapolates to a start in
   mid-June; the same check reproduces the summer date, 2 Feb). Published GDD values are unchanged.
2. **Weather** — three small charts in one row (they stack below 1,200 px): **Temperature** (daily
   minimum–maximum band and mean line, °C), **Rainfall** (weekly totals from planting, mm) and
   **Accumulated GDD** (base 15 °C; the published values on each satellite date, columns coloured
   by growth phase). Below them a three-part **season summary** (average temperature and whether it
   got warmer or cooler towards harvest; total rain, when it fell, and that the fields were
   irrigated; accumulated GDD). Temperature and rainfall are **NASA POWER** (bundled from section C8
   of notebook v4): a gridded estimate for each field, labelled as such, never used to change the
   published GDD; on the recorded days it follows the station (r = 0.97 summer, 0.83 winter) but
   runs about 1.6 °C cooler. Sources and the station table are in "About the weather data".
3. **Vegetation** — "NDVI display: Continuous / Classes" above the map, the legend and the image
   slider directly **below** the map, the selected image's date, GDD, whole-field and
   sampling-point averages on the right. Classes are fixed 0.2-wide NDVI intervals (below 0.2 … 0.8
   and above), the same for every date and both fields, computed from the same pixels; they
   describe canopy density only. All 27 dates have full-field maps (13 Area 1 maps from notebook
   section C7). Cloud-flagged winter images (3, 4, 6) show "Possible thin cloud"; values kept,
   evidence in the expander.
4. **Crop growth** — average NDVI against GDD with the fitted Gompertz curve, phases coloured as in
   the article's Fig. 4, and **beside it** (v0.17.0; stacked below 1,200 px) three cards for Dx, M and
   Dy: meaning, GDD, **estimated calendar date**, **days after planting** (summer 20 / 32 / 43,
   winter 28 / 44 / 66) and the images either side. Below: three phase cards with original
   **whole-plant cross-sections**. The plant above the soil has heart-shaped leaves on long petioles
   along trailing vines. Below the soil are adventitious roots from the buried nodes of the cutting,
   and storage roots (thickened adventitious roots; Canadense: pink skin, cream flesh) in the later
   phases. The drawings are in `static/illustrations/`, generated by `tools/make_phase_illustrations.py`.
   The phases come from canopy NDVI; the roots are drawn for teaching only and are not measured root
   stages.
5. **Yield maps** — map A *From field samples* and map B *From satellite NDVI* side by side on the
   same five classes; map B's own held-out error next to the field-average baseline (Area 1: 7.51 vs
   9.57 t/ha; Area 2: 8.04 vs 7.41 t/ha, worse than the baseline, stated plainly); **Use for harvest
   planning** card (default: from field samples). No sampling-point overlay (the samples stay in the
   data). The 2018 maps are historical (samples dug at harvest); the planning pages use the chosen map
   to demonstrate a hypothetical harvest plan.

**Yield colours (v0.15.0).** Every yield map, legend and the PDF use one "sweet potato" scale, from
cream and orange flesh (lower yield) to rose, purple and deep purple skin (higher yield): five
classes on the Yield maps page; the planning pages' four classes take cream, orange, purple and
deep purple. Lightness falls steadily from low to high, so it reads in grey and for colour-vision
deficiency (checked with a palette validator); class labels are always shown. Harvest-zone colours
(A, B, C, D) are unchanged.

### Harvest planning (calculations unchanged since v0.12.0)

6. **Field overview** — total area, estimated average yield (t/ha), estimated total production, an
   interactive map in four estimated-yield classes and a class table that adds up to the area total.
7. **Define harvest zones** — 2, 3 or 4 connected zones from the estimated yield (Zone A = highest
   estimated average yield); map, zone cards and a zone table with boxes (25 kg).
8. **Inspect** — three proposed scouting points per zone (not the 2018 yield-sampling points),
   ≥ 20 m inside the zone and ≥ 20 m apart (projected metres); KML and Shapefile downloads; the 2018
   yield-sampling points can be shown for comparison.
9. **Harvest plan** — workers, boxes per person per day, harvest days per week and start date; the
   yield-ranked schedule with a **planned waiting period** stepper (− / + one day, or type a number;
   never below 0) for every zone after the first ("Starts first"); results led by the expected
   completion date, then total calendar duration, active harvesting time and total boxes.
10. **Harvest outlook** — the harvest-order map and the harvest calendar side by side, aligned at the
   top with the same zone order, labels and colours. Coloured bars = harvest days (white gaps =
   non-harvest days), **amber thin bar labelled "wait N d" = planned waiting period**, **light grey =
   the zone remains in the field before its harvest**. Below: crop condition (*Not checked*,
   *Ready*, *Still growing*: affects only the growth estimate, never the order or dates), days until
   harvest starts, average time in the field and the possible additional root growth.
11. **Reports** — two independent reports, each with Create, a preview of page 1 and Download:
   - **Report 1, Sweet Potato Growing Season** (v0.17.0; US Letter, 5 pages): summary; field; weather;
     vegetation, with the image used by the satellite yield model; crop growth; both yield maps with
     accuracy; data sources and limitations.
   - **Report 2, Sweet Potato Harvest Plan** (unchanged layout): executive summary and seven sections.
     It warns when any setting that changes it (area, yield source, zones, crew, start date, waits,
     crop condition, inspection points) has changed since it was created; with the NDVI map its file
     name ends in `_NDVI`.

**Maps.** All maps are drawn offline from the project's own field data with Vega-Lite (estimated
yield classes, zone boundaries and labels, inspection points, source samples, hover details,
pan/zoom, true proportions from the UTM grid). No basemap, map service or API key is used. The PDF
uses static north-up maps drawn from the same data. Zone labels carry a small square in the zone
colour, legends draw each symbol as it appears on the map, and labels avoid inspection points.

**Works offline.** The Inter typeface is served from `static/fonts` (SIL Open Font License, see
`static/fonts/OFL.txt`), so the app looks the same without internet access.

**Screen sizes.** Designed for 1440 × 900 and usable at 1024 × 768: below 1,200 px maps and panels
stack and the sidebar narrows; the schedule and crop-condition tables keep their full width and
scroll sideways instead of squeezing.

**Phones (v0.17.0).** The same app works in a phone browser:
- the sidebar starts closed and the red Next buttons lead through the pages;
- maps fit the width, and touch screens get "Tap the map for details";
- wide tables scroll sideways with a hint;
- both PDFs can be created and downloaded.

This was checked with Chrome phone emulation (375, 390 and 430 px wide), not on a physical iPhone. See
`docs/DEPLOYMENT.md` to open it from an iPhone on the same network.

**Reset demonstration (v0.17.0).** At the bottom of the sidebar, it restores the original settings: Area 1, field
samples, 3 zones, 12 workers, 120 boxes, 6 days a week, today's date, no waits, crop condition not checked, the first
inspection points, and no saved reports. It never changes the data.

**Productivity.** The default is **120 boxes per person per day** (1 box = 25 kg, so 3,000 kg per
person per day). This is an operational planning assumption for the demonstration, not a validated
rate; change it on the Harvest plan page to match your crew. The legacy reproduction scripts keep
their own historical rates.

**Data basis.** AREA_1 and AREA_2 are Brazilian fields (UTM 22S) from Tedesco et al. (2021).
- By default their maps are **historical yield maps interpolated (kriging) from root samples collected at harvest in
  2018**. The application uses these maps to demonstrate a hypothetical harvest-planning workflow. In an actual
  growing season, yield estimates and pre-harvest inspections would be needed before making operational decisions.
- Source unit **kg/ha** as stated by the project team (not recorded in the GIS files), shown in t/ha.
- The optional NDVI-based estimate is a research reconstruction, validated only on held-out points of the same two
  fields in 2018.

**Possible additional root growth.** 33 g per plant per week (Lowe & Wilson 1974, via Wilson 1982) ×
10,670 plants per acre (UGA Bulletin 1489) = 124 kg/ha/day, counted per map cell for **at most 21
days of waiting**. The 21 days is a calculation horizon chosen for this project — not a biological
limit and not taken from a publication (see `docs/GROWTH_ESTIMATE_DECISION.md`). Only for zones
marked *Still growing*; never added to production, boxes or time.

## Run it on macOS with VS Code

See also `docs/DEPLOYMENT.md` (Mac, iPhone on the same network, hosting options) and `docs/DEMO_SCRIPT.md` (the
standard demonstration with expected results).

1. Install Python 3.11 or newer (python.org installer or `brew install python`) and VS Code with
   the *Python* extension.
2. Unzip `sweetpotato_progressive_harvest_v0.17.0.zip`, then in VS Code: *File → Open Folder…* →
   `sweetpotato_progressive_harvest`.
3. Open the terminal (*Terminal → New Terminal*) and run:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-tested.txt   # exact versions tested for v0.17.0
# (or: python -m pip install -r requirements.txt   # newer versions; optional GIS packages)
python -m pytest                              # full test suite (about 4 minutes)
python -m streamlit run app.py
```

4. VS Code: *Python: Select Interpreter* → choose `.venv` (so later runs use it). The app opens at
   http://localhost:8501. Stop it with *Ctrl+C* in the terminal.

**A ten-minute presentation** (full script with expected values: `docs/DEMO_SCRIPT.md`). Field (Area 1) → Weather →
Vegetation (move the date slider) → Crop growth (read the Dx / M / Dy cards) → Yield maps (compare A and B, read the
error) →
*Next: continue to harvest planning* → Field overview → Define harvest zones (3 zones) → Inspect →
Harvest plan (set the crew, press + to add waiting days) → Harvest outlook → Reports (create,
preview, download both PDFs). Repeat with Area 2, or choose map B under *Use for harvest planning*.
Press *Reset demonstration* before the next audience.

**Research data.** The five Growing season pages read `data/research/` (small CSV files), built
once from the supplied results and the article's workbook with `tools/build_research_data.py` (see
`data/research/README.md`). The app does not need the original results archive, the notebook or
any GIS library to run.

## Research workspace (kept in the code, not shown)

The v0.4/v0.5 research interface — growth models, textbook bulking, data checks, methods, data
uploads, test-dig settings, weather, equipment — is still in `views/pages_decide.py`,
`pages_analysis.py` and `pages_setup.py`, and is tested. It is not reachable from the
demonstration. Developers can open it with `HARVEST_PLANNER_RESEARCH=1 python -m streamlit run app.py`.

## A typical season with real data (research workspace)

1. **Farm setup → Fields & map** – load the yield grid, confirm its unit, set blocks.
2. **Farm setup → Test digs & targets** – upload test digs (template provided) and the
   blocks table (season, planting date, area); set the grade targets.
3. **Farm setup → Crew & equipment**, **Weather & field access** – crew, hours, diggers,
   hauling, curing intake, storage; rain, access and no-harvest days.
4. **Today** – read *Harvest next*; **Inspect** lists where to dig; **Harvest plan** lets
   you change the order of work and *Record this plan* (`records/decision_log.csv`).
5. **Farm setup → Harvest records** – enter what was harvested; the maps hatch those
   areas and the plan continues on what remains. **Results** compares with the recorded
   plan and can adopt the measured kg/worker-hour.
6. **Reports** – grower decision report, or the yield-map field report.

## Reproducible batch run

```bash
python run_scenario.py                                   # config/demo_scenario.json (presentation defaults)
python run_scenario.py --config config/research_scenario_large_crew.json --out outputs/large_crew
python run_scenario.py --config my_scenario.json --out outputs/my_run
```

`demo_scenario.json` reproduces the original Level 1 demonstration (12 people and its historical
productivity rate, 5 working days); it is separate from the farmer pages' 120-box default. Other crew set-ups are kept as separately labelled research scenarios
(e.g. `research_scenario_large_crew.json`: 40 people × 800 kg, one digger).

Writes Level 1 tables, maps and field reports; Level 2 decisions, calendar, decision log,
actual-vs-plan comparison and the decision report; and `run_manifest.json` (input SHA-256
hashes, configuration, versions). Files built from synthetic inputs carry
`_SYNTHETIC_DEMO` in their names.

## Project layout

| Path | Contents |
|---|---|
| `app.py` | Streamlit shell: theme, navigation, one data pipeline per run |
| `views/theme.py` | **Design tokens** (colour, type, spacing, status words, evidence labels, CSS, chart theme) |
| `views/components.py`, `fieldmap.py` | Reusable components and the single map component (layers, harvested hatch, basemaps) |
| `views/state.py` | Settings and the data pipeline every page reads (`build()`) |
| `views/pages_farmer.py` | **Farmer pages**: the six pages and the harvest-plan PDF |
| `views/pages_research.py` | **Growing season pages**: Field, Weather, Vegetation, Crop growth, Yield maps |
| `views/season_report.py` | **Sweet Potato Growing Season Report** PDF (v0.17.0; same PDF builder as the harvest plan) |
| `harvestplanner/research.py` | Read-only loader of the bundled research results; the yield-source switch for planning |
| `data/research/` | Bundled research results (CSV) and their provenance (`README.md`, `METHODS_AND_PROVENANCE.txt`) |
| `tools/build_research_data.py` | Builds `data/research/` from the reconstruction results and workbook (not needed to run the app) |
| `tools/make_phase_illustrations.py` | Draws the three growth-phase cross-section illustrations (`static/illustrations/`) |
| `tools/render_illustration_pngs.py` | PNG copies of the illustrations for the PDF (needs Playwright; not needed to run the app) |
| `docs/AUDIT_v0.17.0.md` | v0.17.0 audit: findings, priorities and what was corrected |
| `docs/DEMO_SCRIPT.md`, `docs/DEPLOYMENT.md`, `docs/FEEDBACK_QUESTIONNAIRE.md` | Demonstration script with expected results; running on a Mac and an iPhone, hosting options; farmer questionnaire |
| `requirements-tested.txt` | Exact package versions used to test v0.17.0 |
| `docs/notebook/` | Reconstruction notebook v3 (C7: all NDVI maps) and v4 (C8: NASA POWER daily weather) |
| `views/interactive.py` | Offline interactive maps and charts (Vega-Lite, data inline), sortable tables |
| `views/charts.py` | Harvest calendar (interactive + PDF versions), read from the plan result |
| `harvestplanner/zones.py` | **Yield-based harvest zones** (contiguous, compact, balanced; internal name "block") |
| `harvestplanner/sequence.py` | Boxes, crew, person-days; `plan(..., wait_after_previous=)` = the harvest plan with waits between zones |
| `harvestplanner/inspection.py` | Constrained random inspection points (20 m rules); KML and Shapefile (ZIP) export |
| `views/pages_decide.py`, `pages_analysis.py`, `pages_setup.py` | Research workspace pages |
| `views/nav.py` | Navigation for both modes |
| `assets/wordmark.svg` | Wordmark generated from the theme tokens |
| `harvestplanner/brand.py` | Core colours and grower words shared by the app and the PDF reports |
| `harvestplanner/harvested.py` | Harvest progress per block and the approximate harvested-area map |
| `harvestplanner/decision.py` | **Integrated decision engine**: readiness + growth + operations → ranked actions, labour, calendar |
| `harvestplanner/decisions_log.py` | Recorded recommendations and grower decisions |
| `harvestplanner/actuals.py` | Actual harvest import, productivity, comparison with the plan |
| `harvestplanner/testdig.py` | Test digs (metric/US), kg/ha by grade, intervals, trends, readiness rules |
| `harvestplanner/growth.py` | Growth on crop age (DAP or GDD) per block-season; anchored projections |
| `harvestplanner/weather.py` | GDD, rainfall, Open-Meteo archive/forecast |
| `harvestplanner/engine.py`, `io.py`, `blocks.py` | Level 1 engine (original methods), data loading, block bands |
| `harvestplanner/bulking.py` | Literature bulking sensitivity (exploratory; never in decisions) |
| `harvestplanner/report.py` | PDF reports: the farmer harvest-plan report (`build_plan_report`), Level 2 decision report, Level 1 field report |
| `run_scenario.py`, `config/` | Config-driven batch run |
| `tests/` | Automated tests: legacy reproduction, blocks, points, labour, every demonstration screen (AppTest) and the research pages |
| `legacy/` | Original code and outputs, unchanged |
| `data/AREA_1`, `data/AREA_2` | Raw source data (read only) |
| `data/templates/` | Blank CSV templates: test digs, blocks, weather, actual harvest |
| `data/examples/` | **Synthetic** demo test digs, blocks and actual harvest records |
| `docs/UX_UI_AUDIT_v0.11.0.md` | UX/UI audit behind v0.12.0 (findings, scorecard, action plan) |
| `static/fonts/` | Inter typeface (WOFF, SIL OFL 1.1) served locally |
| `docs/TECHNICAL_REPORT.md` | Audit (v0.2.0) and the decisions of each version up to v0.12.0 |
| `docs/TEST_RESULTS_v0.1*.txt` | Test and check results of each version, including what could not be checked |
| `CHANGELOG.md` | What changed in each version |
| `docs/design/` | Design direction proposal (v0.4.0) |

## Scientific guardrails built in

* Readiness comes only from test digs; the estimated yield map never decides readiness.
* Growth is fitted on crop age per field × block × season; logistic curves need 6 dates;
  projections start from the latest observed dig and add only the modelled increment.
* Literature bulking is a separate sensitivity, never added to the map, boxes or harvest time.
* Operational problems can defer a ready block but never make an unready block ready.
* Actual-vs-plan differences are reported as measurements; method comparisons say when
  records are insufficient, and no labour or economic benefit is claimed.
* Within-field yield classes are not compared across fields.
* *What if I wait?* never uses the yield map; textbook rates appear only when a block's
  digs cannot support a growth curve, and are labelled as a textbook range.
