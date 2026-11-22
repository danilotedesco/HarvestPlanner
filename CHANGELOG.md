# Changelog

## v0.17.0 — Stable demonstration candidate (2026-11-22)

A stabilisation release built on v0.16.0 after a full audit (`docs/AUDIT_v0.17.0.md`), with the author's decisions.
Unchanged:
- the design, colours, fonts, maps, charts and page organisation;
- the red Next-button navigation;
- every harvest-planning calculation;
- the Harvest Plan PDF layout.

The Harvest Plan PDF text is identical to v0.16.0 except the approved wording on the 2018 samples.

**Critical corrections**
- *Harvest Plan PDF out of date.* The PDF is now marked out of date after any change that affects it. The report
  signature now also covers the yield source and fingerprints of the zones, cell yields and inspection points (it
  already covered area, zones, workers, boxes, days per week, start date, waits and crop condition). Its file name
  ends in `_NDVI` when the NDVI map is used. Switching area says "This report was made for Area 1. Create it again
  for Area 2."
- *Phones.* The sidebar starts closed on phones (`initial_sidebar_state="auto"`); desktops and tablets still open with
  it visible.
- *Historical samples vs hypothetical plan.* Field overview, zone help, map tooltips, Inspect, the Yield maps caption
  and the Harvest Plan PDF now say the 2018 yield maps come from root samples collected at harvest and are used to
  demonstrate a hypothetical harvest-planning workflow. "Inspection date" and "field-inspection samples" wording was
  removed. Inspect calls its points proposed scouting locations, not the 2018 sampling points; the toggle reads "Show
  the 2018 yield-sampling points".

**Approved improvements**
- *Crop growth.* The graph and three Dx / M / Dy cards sit side by side, top-aligned, and stack below 1,200 px. The
  cards hold the meaning, GDD, estimated date, days after planting and the images either side; the separate summary
  cards and table are gone. The page is about 25% shorter at 1440 × 900.
- *Illustrations redrawn.*
    - Leaves on long petioles along trailing vines, with a low, closed canopy.
    - Adventitious roots from the buried nodes of the vine cutting.
    - Storage roots as thickened adventitious roots, joined to a node by a thin neck and continuing as a tail.
    - Uneven sizes in phase 3.
    - Canadense pink skin and cream flesh, with one root shown cut.
    - PNG copies for the PDF.
- *Sweet Potato Growing Season Report* (new PDF, `views/season_report.py`, 5 pages, US Letter). It uses the same PDF
  builder as the Harvest Plan (header, numbered sections, Page x of y). Contents: summary tiles; field (table and
  boundary map); three weather charts with the season summary; vegetation (the image used by the satellite yield
  model, Area 1 Mar 09 / Area 2 Sep 05, with its statistics, map and NDVI series); crop growth (curve, critical-point
  table, phase drawings); both yield maps with production, held-out MAE, the field-average baseline and the published
  AutoML value; data sources and limitations. For Area 2 it states that the NDVI model did worse than the field
  average.
- *Reports page.* Report 1 (Growing season) and Report 2 (Harvest plan), each with its own Create, preview, Download
  and saved PDF, so creating one never replaces the other.
- *Reset demonstration* (sidebar, with confirmation) restores the original settings and clears saved reports; data
  are untouched.

**Small fixes**
- Vegetation keeps its Continuous / Classes view and image when you return to the page.
- Inspect says points are "listed in the table" (they are below the map at 1024 px and on phones).
- Touch screens show "Tap the map for details".
- Tables that are cut on a phone show "Swipe sideways to see every column", also inside sections opened later
  (Weather, Crop growth and Yield maps details).
- The Report 1 button reads "Create the growing season PDF", so its label is not cut at 375 and 390 px.
- Sidebar names wrap instead of being cut at 1024 px.
- On Yield maps, the image date and GDD stay on one line.

**Release materials**
- `docs/DEMO_SCRIPT.md`: the standard demonstration, with expected values tied to Monday, Nov 30, 2026, checked by
  tests.
- `docs/DEPLOYMENT.md`: running on a Mac, opening from an iPhone on the same network, and hosting options with their
  security considerations. Nothing was published.
- `docs/FEEDBACK_QUESTIONNAIRE.md`.
- `requirements-tested.txt`.
- The Earth Engine project ID in the notebooks and data notes is replaced by a placeholder, with setup instructions.
- Tests: `tests/test_v0170.py`.

## v0.16.0 — Simpler, farmer-facing Growing season pages (2026-11-21)

Follows the v0.16.0 brief: presentation, wording and simplicity of the first five pages, built on
v0.15.0. The six harvest-planning pages are unchanged (same code; PDF numbers identical to v0.15.0).
The red "Next:" buttons, the area selector kept across pages, theme, Inter fonts and colours are
unchanged. No data, model or calculation changed.

**Field.** Crop ("Sweet potato") and cultivar ("Canadense") are separate rows; the yield-sample row
is gone from the table (sampling stays in the data and in "About the experiment"). Planting method
split into planting material and spacing. Shorter "About the experiment" (management as a small
table) and "Notes on the data" (three bullet notes, the article's 15 July date kept there).

**Weather.** Three small charts side by side — Temperature (daily min–max band and mean, °C),
Rainfall (weekly totals from planting, mm; a last stub shorter than 4 days joins the week before) and
Accumulated GDD (published values, base 15 °C, phase-coloured columns, no satellite-image labels).
Same height, same axis style, one y-axis each; they stack below 1,200 px. The station dots and the
right-hand rain axis are gone. Below: a three-part season summary computed from the data (average
temperature and warmer/cooler trend between the first and last 30 days; total rain, rainy days, the
wettest and driest two-month spells, and that the fields were irrigated; accumulated GDD and the
average per day). No drought, stress or yield claims. NASA POWER is labelled as an external estimate
under the charts; sources, the NASA–station comparison and the station table are in "About the
weather data". Published GDD are never replaced by NASA values.

**Vegetation** (renamed from "Vegetation monitoring" in the sidebar, page title, step names and the
"Next: vegetation" button). The legend now sits directly under the map, then the image slider;
classes legend reads from low to high; season chart with monthly ticks; expander "About NDVI and
image quality". Map, Continuous / Classes, dates, statistics and cloud warnings unchanged.

**Crop growth.** "Show the curve published in the article" removed (published parameters stay in
the data and the technical expander). New whole-plant cross-section illustrations: canopy above the
soil surface, buried stem, fibrous roots and — in the later phases — storage roots below; same
style and proportions for the three phases (320 × 210, original SVG, offline). The caption states
that the phases come from canopy NDVI and the roots are not measured root stages.

**Yield maps.** Clearer map subtitles, legend from low to high with "Yield in t/ha", shorter
planning-source text, expander "Methods: how map B was made". Maps, statistics, accuracy note and
the planning-source selector unchanged.

## v0.15.0 — Sweet potato yield colours, cleaner Growing season pages (2026-11-21)

Follows the v0.15.0 brief. Harvest-planning pages changed only in their yield colours and legends;
calculations, zones, inspection points, crew, schedule, waiting periods, outlook and the PDF layout
are unchanged (Area 1, 3 zones: 14,239 boxes; PDF numbers identical to v0.14.0).

**Yield colours.** One "sweet potato" scale everywhere yield is shown (Yield maps, Field overview,
zones, Inspect, legends, PDF): cream and orange flesh (lower yield) to rose, purple and deep purple
skin (higher yield), chosen by the author from four tested options (traffic light, sweet potato,
purple, yellow-green-blue). Lightness falls steadily from low to high; validated for colour-vision
deficiency (adjacent ΔE ≥ 13.6); class labels always shown. Zone colours unchanged.

**Field.** Only the selected field. Description table extended from the article (planting method,
climate, yield samples). "About the experiment" moved into an expander (with soil preparation,
fertilization and irrigation schedule).

**Area 2 planting date corrected to 15 June 2018** (author's confirmation; the article's 15 July is
a month typo). Evidence: four images from 27 June already carry GDD; back-extrapolation gives a
mid-June start (and reproduces the summer date); NASA POWER GDD counted from 15 June gives 78 GDD by
27 June against 74.5 published. The published date is kept for reference; no GDD value changed.

**Weather.** Daily NASA POWER weather (minimum, maximum, mean temperature, rainfall, humidity) for
both fields, downloaded with the new section C8 of the reconstruction notebook (v4, in
`docs/notebook/`) and bundled offline. One combined daily chart (temperature band + mean + station
dots; rain bars on a right axis) and accumulated GDD as phase-coloured columns, both chosen by the
author from mockups. Labelled as an external gridded estimate; published GDD unchanged; independent
NASA GDD shown only in the expander comparison.

**Vegetation monitoring.** Image slider directly below the map; new "NDVI display: Continuous /
Classes" (fixed 0.2-wide classes, same for all dates and fields, from the same pixels); shorter text.

**Crop growth.** "Days after planting (approx.)" column (summer 20 / 32 / 43, winter 28 / 44 / 66);
all winter dates now determined. Three original growth-phase illustrations
(`static/illustrations/`, `tools/make_phase_illustrations.py`), labelled as illustrations.

**Yield maps.** Sampling-point toggle and overlay removed (samples stay in the data). Map-model
error and the Area 2 warning unchanged; shorter text.

**Removed.** `tools/fetch_weather_nasa_power.py` (replaced by notebook section C8).

**Tests.** `tests/test_v0150.py`; v0.14.0 page tests updated where wording or design changed on
purpose. 336 tests pass.

## v0.14.0 — Growing season pages redesigned (2026-11-21)

Follows Comments.pdf and the independent technical review. Only the first five pages changed; the six
harvest-planning pages, their calculations, interactions and the PDF are unchanged (screenshots are
pixel-identical to v0.13.0 at 1440 × 900 and 1024 × 768 apart from the version number; PDF text
identical). The one exception is a page name: with the NDVI map chosen for planning, one sentence on
the planning pages and in the PDF now says "Chosen on the Yield maps page" (was "Yield estimation").

**Names.** Sidebar section *Growing season* (was *Research and crop monitoring*); pages *Field*,
*Weather*, *Vegetation monitoring*, *Crop growth*, *Yield maps*. Next buttons: "Next: weather",
"Next: vegetation monitoring", "Next: crop growth", "Next: yield maps", "Next: continue to harvest
planning", then the original chain.

**Field.** Brazil map and sampling-point toggle removed. Two-field map (selected field highlighted)
beside a description card (location, season, planting, harvest, area, cultivar Canadense,
centre-pivot irrigation) and a plain-English description of the experiment; data notes in an expander.

**Weather (rebuilt).** No satellite table and no crop stages. The weather data were re-checked: the
article's workbook (`datagrrow.xlsx`) has the station's values only on the 27 satellite-image days,
and its TEMP_MAX/TEMP_MIN are sums of hourly values (their means are not daily highs and lows). The
page therefore shows the station's daily mean temperature on those days, the published accumulated
GDD as columns, three summary figures and the GDD explanation; no daily minimum–maximum band is drawn
from these data. NASA POWER and Open-Meteo could not be reached from the build environment;
`tools/fetch_weather_nasa_power.py` (run once with internet) adds a daily series that the page shows
as a separate band labelled as an external gridded estimate.

**Vegetation monitoring.** Date selector directly above the map. **All 27 dates now have a full-field
map**: section C7 added to the reconstruction notebook (v3, in `docs/notebook/`) sampled every image
of both areas with the notebook's own function; the 13 missing Area 1 maps were added after checks
(complete grids, earlier grids identical, point NDVI equal to its grid cell on every date, rerun of
the notebook reproduced every other result exactly). Whole-field and sampling-point averages shown
separately; fixed NDVI colour scale (0.10–0.85). Winter images 3, 4 and 6 (QA60 cirrus, but
s2cloudless finds little cloud over the field) carry a "Possible thin cloud" marker with the evidence
in an expander; values kept as in the article.

**Crop growth.** Phases coloured as in the article's Fig. 4 (muted strip and tints); table of Dx, M,
Dy with meaning, GDD and an estimated calendar date (linear interpolation between the two images
either side; "Not reliably determined" when the images are > 20 days apart, one has a date conflict
or the date falls before the reported planting — winter Dx, ≈ Jul 13). Summer ≈ Feb 22 / Mar 06 /
Mar 17; winter M ≈ Jul 29, Dy ≈ Aug 20. States that the curve describes the canopy, not roots.

**Yield maps.** "A · From field samples" (kriging) and "B · From satellite NDVI" (reconstructed
Random Forest) side by side on the same five classes, with average and total under each title.
**Accuracy corrected:** the headline is now the map model's own held-out MAE next to the field-average
baseline on the same test split, recomputed from the saved splits — Area 1 7.51 vs 9.57 t/ha;
Area 2 8.04 vs 7.41 t/ha (worse than the baseline, stated plainly). MAE explained in plain words and
not as a range. Typical error over 20 splits, class shares, R²/RMSE and published AutoML values are in
expanders, clearly separated. The planning choice is a separate card, **Use for harvest planning**,
with the active source shown; viewing the maps never changes it (kriging stays the default).
**Yield classes:** the article's methods list five classes (<15, 15–25, 25–35, 35–45, >45 t/ha) while
its results text says "six"; the six 5 t/ha classes belong to its error map. The app keeps the five
and says so (the v0.13.0 wording "classes of the article" was removed). A one-line note says the data
are from 2018 and the plan is an illustrative scenario.

**Data.** `data/research/` rebuilt from the notebook v3 results and the workbook:
`weather_station_days.csv`, `ndvi_grid_qc.csv` (Table C7), `cloud_sensitivity.csv`,
`value_diagnostic.csv`; whole-field NDVI and cloud evidence added to `acquisitions.csv`; the Brazil
outline removed.

**Tests.** `tests/test_v0140.py` (names, Next chain, every page in both areas, Field, station weather,
external-series labelling, vegetation averages and cloud marker, critical dates, recomputed map-model
accuracy, viewing vs planning source, all 27 maps). Superseded v0.13.0 page-text tests removed; data,
accuracy and planning tests kept. 312 tests pass.

## v0.13.0 — Research and crop-monitoring pages (2026-11-20)

Integrates the published research of Tedesco et al. (2021), *European Journal of Agronomy* 129,
126337 (doi:10.1016/j.eja.2021.126337), as reconstructed in the supplied notebook, as five pages
before the harvest-planning workflow. The six v0.12.0 planning pages, their calculations and the PDF
are unchanged when the default (interpolated) yield map is used; a test checks that the default plan
still gives 14,239 boxes for Area 1 with 3 zones, and screenshots match v0.12.0 apart from the step
counter.

**New pages (Research and crop monitoring, steps 1–5).**
1. *Field location:* both fields from the 10 m grid in true proportions, area (grid and article),
   season, planting and harvest dates, cultivar and irrigation, optional yield sampling points,
   offline location inset (Natural Earth outline), citation and a note on the site-coordinate
   discrepancy in the article text.
2. *Weather and GDD:* accumulated GDD (base 15 °C) at every satellite image, as a chart and a table
   with crop stage. No daily weather was supplied, so no empty weather charts. The winter image-12 date
   conflict and the four winter images before the article's planting date are stated.
3. *NDVI monitoring:* date slider, one NDVI colour scale for every date and both fields, mean/min/max,
   date and GDD, season chart. Full-field maps where saved (summer image 4; winter images 1–13);
   otherwise the NDVI at the sampling points, with "A full-field NDVI map is not available for this
   date" (no interpolation). Cloud flags are reported; no pixels are missing in the saved grids.
4. *Crop growth:* mean NDVI vs GDD, fitted Gompertz curve, Dx/M/Dy, stage band and three stage cards,
   optional published curve, parameters and critical points (with SE) in an expander, winter
   sensitivity without image 12. States that the curve is not the yield model.
5. *Yield estimation:* NDVI-based estimated yield map (reconstructed Random Forest, NDVI only) with a
   switch to the interpolated map, the article's yield classes for both, share-of-area comparison,
   accuracy table (typical test error, map model, field-average baseline, published AutoML as a
   reference), uncertainty note ("Use with caution" for winter, where NDVI improves little on the
   field average), methodology expander (RF vs AutoML, GNDVI note for winter).

**Yield source for planning.** The Yield estimation page has a clearly labelled choice:
*Interpolated from measured samples (default)* or *NDVI-based estimate*. The NDVI choice replaces
the planner's cell yields with the Random Forest map, matched cell by cell (an error is raised if any
cell has no estimate, so the two surfaces are never mixed). Zones, production, boxes, crew time,
schedule, outlook and the PDF then all use it; planning headers show "Yield map: NDVI-based
estimate", the evidence tags read "NDVI-based estimate (research)", and the PDF data-basis paragraph
and limitations describe the model.

**Navigation.** Two sidebar sections, *Research and crop monitoring* and *Harvest planning*; steps
read "Step N of 11"; the app opens on Field location. The v0.12.0 "Next:" button (same component,
placement, style and icon) ends every research page: Field location → Weather and GDD → NDVI
monitoring → Crop growth → Yield estimation → *Next: continue to harvest planning* → Field overview,
then the original chain. v0.12.0 had no Previous/Back buttons, so none were added. Long sidebar
section names wrap instead of being cut.

**Data.** `data/research/` (about 3 MB of CSV) built by `tools/build_research_data.py` from the
saved results; provenance in `data/research/README.md`. The accuracy values shown were checked
against all 20 saved train/test splits (`rf_all_repeats.csv`): Area 1 typical test MAE 5.85 t/ha
(middle half 5.61–6.12) vs 8.81 for the field average; Area 2 5.94 (5.31–6.88) vs 6.40.

**Not included (by design).** No uploads, no Earth Engine processing, no model training or
selection in the app, no daily weather, no interpolation of missing NDVI maps.

**Tests.** `tests/test_v0130.py` (data, alignment, verified accuracy, Gompertz, navigation, every
research page for both areas, yield-source switch for both areas through the PDF). Five existing
tests were updated for the deliberate navigation change (start page, page list, "Step N of 11").
291 tests pass.

## v0.12.0 — UX/UI refinements from the v0.11.0 audit (2026-11-20)

Presentation only: no change to yield data, zones, inspection points, coordinates, harvest order,
waiting-period logic, crop-condition logic, growth estimate, workforce calculation, the 120-box
default or the 25-kg box. A test checks that the default plan gives the same results as before.

**Must-fix items (audit F.1, all eight).**
1. *Harvest-plan schedule at 1024 × 768:* rebuilt as a grid that keeps a minimum width
   (860 px) and scrolls sideways inside its box. Columns and the totals row never overlap or
   collapse; every row is the same height as the inputs, so text and steppers line up.
2. *Narrow screens:*
   - Below 1,200 px, maps and panels stack, the sidebar narrows and side padding shrinks.
   - Table cells are never truncated; tables scroll sideways if they cannot fit.
   - The crop-condition grid keeps the full "Not checked / Ready / Still growing" control.
   - A short hint appears on narrow windows.
3. *Units:* table headers are no longer upper-cased: t/ha, t, ha, kg and 25 kg stay lowercase. PDF
   summary labels keep capitals for words only ("TOTAL BOXES (25 kg)").
4. *Legends match the map:*
   - Zone boundary is drawn as a white line with a dark edge (app and PDF).
   - Source sample is a white circle with a dark ring; inspection point is a red dot.
   - "Planned waiting period" is listed only when a wait exists; otherwise "No planned waiting
     periods in this plan".
5. *Zone A vs High-yield blue:*
   - Zone labels on the zone and Inspect maps carry a square in the zone colour (white edge), so the
     zone colours used in cards and tables are visible on the map.
   - The legend says "Coloured square = zone colour".
   - The palette is unchanged.
6. *Neutral selection:* the selected option of every segmented control (area, number of zones,
   crop condition) is charcoal on light grey; red is reserved for primary actions.
7. *Wording:*
   - Inspect: "Dig at these points to check root size and readiness before harvest" (no suggestion
     of a dig-recording feature).
   - The header shows "Step N of 6" and, on the planning pages, "Harvest start …" instead of today's
     date.
   - Outlook: "Crop condition affects only the growth estimate in this table. It does not change the
     harvest order or the dates."
8. *Offline font:* Inter (Regular, Medium, SemiBold, Bold; WOFF, SIL OFL 1.1) is served from
   `static/fonts` (`server.enableStaticServing`). No request to Google Fonts.

**Planned waiting-period steppers.**
- Every zone after the first has the same − / + stepper as the other numeric settings (one day per
  click), can still be typed in, and stops at 0 (the − button is disabled at 0).
- The first zone keeps "Starts first".
- The wait column is wide enough (≥ 150 px) for Streamlit to show the buttons, including at
  1024 × 768.
- Each change updates the schedule, dates, calendar, outlook, growth estimate and PDF immediately.

**Selected F.2 improvements.**
- Header with the area selector right-aligned and top-aligned on every page.
- One caption style (13 px muted) and one note style.
- Harvest plan:
  - Settings sit in a light panel, with the harvest start date repeated in plain words.
  - Results show four tiles led by the **expected completion** date (larger, with an ink rule).
  - Workers and productivity are summarised above the results.
- One primary (red) button per page: downloads on Inspect are secondary; on Reports, Download
  becomes primary after the report is created.
- Shared map height (520 px) and map : panel proportion (6 : 5) on every map page.
- Inspect: zone labels are placed away from inspection points and their labels; the sample toggle
  sits under the legend; lat/long note as a caption.
- Zone cards no longer repeat area, production and boxes (they stay in the zone summary table).
- Field overview: a one-line summary of the spread of estimated yield, built from the existing class
  values.
- Reports:
  - The card lists the report facts (area, zones, start, US Letter, pages) and the seven sections.
  - "Create the harvest plan report (PDF)", then "Download PDF" plus "Create again".
  - A preview of page 1 (needs `pypdfium2`; the page works without it).
  - A warning when settings changed after creation.
  - File name `Sweet-Potato-Harvest-Plan_Area-1_3-zones_YYYY-MM-DD.pdf`.
- PDF pagination: the field-overview facts sit beside Figure 1 (no header row, no redundant "Area"
  row), so the example report is 5 pages instead of 6 with the same content. Totals rows say
  "Total" in the app and the PDF.
- Calendar: fewer date ticks on long plans.

**Tests.** 257 passed. New `tests/test_v0120.py` covers:
- steppers for 2, 3 and 4 zones;
- + and − flowing to the plan, outlook, growth and PDF;
- no negative waits and a wide enough wait column;
- narrow-screen rules and lowercase units;
- legend symbols and the conditional wait legend;
- zone chips and label placement;
- neutral selected style, header step and start date, wording, local font;
- one primary button per page;
- the Reports sequence and stale warning;
- PDF page count;
- unchanged results.

## v0.11.0 — Offline maps only, 120-box default, clearer outlook, professional PDF (2026-11-19)

**Maps.** The optional Google satellite background is removed completely: no selector, no API-key
messages, no `views/gmap.py`, no README set-up section. Every map is the offline Vega-Lite map
(four estimated-yield classes, zone boundaries and labels, inspection points, source samples, hover,
pan/zoom, true proportions from the UTM grid). No basemap, API or map service is used anywhere.

**Productivity.** Default **120 boxes per person per day** (25-kg boxes = 3,000 kg per person per
day), an operational planning assumption for this demonstration, not a validated rate. Still
editable (1–400); the caption under the settings shows the kg equivalent. `Crew` default updated.
The legacy Level 1 engine and its fixtures keep their historical rates.

**Harvest outlook.** Planned waiting period = **amber `#D5A83C`**, drawn as a thinner bar with a
"wait N d" label (so it never depends on colour alone, and is distinct from Zone B orange); time
remaining in the field = light grey; harvest days keep the zone colours. The legend matches the chart
(thin amber swatch). Map and calendar sit side by side, aligned at the top with a shared height;
calendar rows share that height evenly for 2, 3 or 4 zones; the date axis leaves room for the last
label. Below 1,180 px the two stack. Both are read from the same plan result. Same colours in the PDF.

**PDF report** (new `build_plan_report`): title "Sweet Potato Harvest Plan", area, generation date,
app version, attribution; nine-tile executive summary; seven numbered sections (field overview,
estimated yield distribution, harvest-zone characteristics, inspection points and locations,
harvest plan and operational assumptions, harvest outlook and waiting periods, assumptions and
limitations). Tables: shaded header repeated on every page, numbers right-aligned, consistent
precision, subtle alternating rows, bold total row, thin zone-colour bar per row; the zone summary
(area, yield, production, boxes) and the harvest schedule (order, zone, duration, wait, start,
finish) are separate. Headings and short lists are never left alone at a page end. Maps north-up,
true aspect ratio, moderate size, numbered captions. Running header, footer with attribution,
version and "Page x of y". US Letter.

**Text and design.** Footer on every page and in the PDF: "Developed by Tedesco · Research
prototype · Not an official UGA product", version shown separately (v0.11.0). Terms aligned:
Total calendar duration, Planned waiting period, Average time in the field, Possible additional
root growth, Boxes (25 kg), Harvest duration. Schedule headers no longer break mid-word; dates stay
on one line. "Whole area" growth shows "–" when no zone is marked Still growing. Reports page
describes the new report; button "Create the harvest plan report (PDF)".

**Tests.** 237 passed. New `tests/test_v0110.py` (productivity default and flow-through to plan,
metrics, dates and PDF; amber vs grey; outlook alignment for 2/3/4 zones; legend; PDF sections,
footer on every page, values, repeated headers, widths within margins; attribution on all six
pages; wording). Google tests replaced by offline-map tests.

## v0.10.0 — Harvest outlook, optional satellite map, clearer growth estimate, better PDF (2026-11-19)

**Pages.** Six pages: Field overview → Define harvest zones → Inspect → Harvest plan → **Harvest
outlook** (new) → Reports. Harvest plan now holds only the planning inputs and results (settings,
schedule with editable waits, key numbers, "How the time is calculated") and ends with *Next: view
harvest outlook*. Harvest outlook shows (A) the harvest-sequence map (zone colours, order labels)
and the harvest calendar side by side from the same plan result — harvest days in zone colours with
gaps on non-harvest days, the planned waits in darker grey, the time still in the field in light
grey; (B) the zones that remain in the field with the crop-condition buttons; *Next: make my report*.

**Optional Google satellite background** (`views/gmap.py`). "Plain map" (offline, default) or
"Google satellite" above every map, kept across pages. Uses the Maps JavaScript API (satellite map
type, north-up, no tilt) with our cells, zone boundaries, labels, points and tooltips added as a WGS 84
GeoJSON layer — display only; all calculations stay in UTM metres. Key from `.streamlit/secrets.toml`
or `GOOGLE_MAPS_API_KEY`; never in the code or ZIP. No key, rejected key or no internet → clear
message and the plain map. Never used in the PDF. README: key creation, restriction, manual test.

**Growth estimate.** Reviewed (see `docs/GROWTH_ESTIMATE_DECISION.md`): 124 kg/ha/day = 33 g/plant/
week × 10,670 plants/acre; counted per cell for at most 21 days of waiting. The 21 days has no
published basis; it is now a fixed `GROWTH_HORIZON_DAYS` documented as a project-selected calculation
horizon, not a biological limit. Slider removed. Zones partly waiting longer are marked. New
"How this estimate is calculated" section with the rate, plant population, conversion, horizon and
uncertainties.

**PDF.** Fixed the distortion: `_fig_to_image` sized images from the *uncropped* figure although they
were saved with `bbox_inches="tight"`, which stretched maps; it now uses the saved PNG's pixel size and
only shrinks (never stretches) to a maximum height. New compact north-up maps (`pdf_figure`) drawn at
printed size with legends, a 100 m scale bar and a north arrow; outlook map and calendar side by side;
crop conditions and growth match Harvest outlook.

**Tests.** 224 (new `tests/test_v0100.py` and updated page tests): six pages and order, plan page
without calendar/map/waiting table, outlook map and calendar share the plan's order and dates, waits
and conditions update and persist, growth rate conversion and horizon window, explanation matches the
code, satellite only when chosen and configured (mocked key), GeoJSON alignment, no key in the
project, PDF image proportions and compact north-up maps, PDF without Google.

## v0.9.0 — one data-guided harvest plan (2026-11-19)

**Direction.** One active harvest plan. The farmer starts with the zone of highest estimated
average yield and decides how many full calendar days to wait after each zone is finished before
the next one starts. The Harvest scenarios page, scenario saving/duplication/comparison and the
scenario-comparison report are removed from the farmer interface.

**Pages.** Field overview (was Today) → Define harvest zones (was Harvest zones) → Inspect →
Harvest plan → Reports. "Demo farm" pill and demo badges removed from the header; only today's
date is shown. Shorter texts everywhere; details moved to (?) tooltips and expandable sections.

**Engine (`harvestplanner/sequence.py`).**
- `plan(..., wait_after_previous={zone: days})` and `zone_calendar()`: the first zone starts on the
  start date or the next harvest day; each zone occupies whole harvest days; the next zone may start
  after `wait` full calendar days have passed after the previous zone's finishing day, on the next
  harvest day (wait 0 = next harvest day). One crew, no overlap. The cell-level schedule, zone
  dates, days until start, average days in the field, growth estimate, totals, calendar chart and
  PDF all come from this one calculation.
- New totals: `plan_days` (first start → last finish, including waits), `first_start`,
  `harvest_days`, `wait_total`; `working_days` is the active crew time (person-days ÷ workers).
- Crop condition: *Not checked* (default), *Ready*, *Still growing*. Only Still-growing zones get a
  possible additional root mass (central rate). Condition never reorders zones.
- Without `wait_after_previous` the v0.8 continuous schedule is unchanged (tested).

**Harvest plan page.** Four settings (workers, boxes per person per day — labelled an assumption —
harvest days per week, start date); "Target days to finish each zone" removed. Editable schedule
table with *Wait after previous zone (days)* ("Start immediately" for the first zone). Key numbers:
total boxes, workers, active harvesting time, total plan duration, expected completion.
Person-days moved to "How the time is calculated". Harvest calendar, map with the order, and a
"Zones that remain in the field" table with one central estimate of possible additional root
mass. Growth limit, sources and limitations in an expandable section.

**Reports.** One report: My harvest plan.

**Tests.** New `tests/test_v090.py` (calendar rules, waits, accumulation, non-working days, start
on a non-harvest day, no overlap, constant boxes and active time, waits in days-in-field, growth by
condition, order by yield). Farmer AppTests rewritten for the five pages, wait persistence and the
PDF matching the plan.

## v0.8.1 — maps that display everywhere (2026-11-19)

**Problem.** In v0.8.0 the maps on Today, Harvest zones, Inspect and Harvest plan did not appear on
some computers. They used Streamlit's deck.gl map widget, which depends on WebGL and on how each
Streamlit version handles "no background map".

**Fix.** The maps are now drawn with Vega-Lite — the same engine as the charts, bundled with
Streamlit, no WebGL, no background map, no internet. Same layers (yield classes → zone boundaries →
inspection points, optional source samples, zone labels) and the same hover details. The map keeps
true proportions (1 m east = 1 m north). Drag to move, hold Shift and scroll to zoom, double-click
to reset. PDF maps are unchanged.

## v0.8.0 — data-guided harvest planning (2026-11-19)

**Direction.** The farmer interface no longer compares conventional with progressive harvesting.
It is a harvest-planning tool: zones, inspection, a plan, and alternative plans (scenarios) built
from the same field data and the same crew assumptions. The conventional row-by-row simulation
stays in `harvestplanner/sequence.compare` for the research code and tests only.

**Structure.** Today → Harvest zones → Inspect → Harvest plan → Harvest scenarios → Reports.
"Blocks" is renamed **Harvest zones** and "Harvest comparison" **Harvest scenarios**. The farmer
interface and reports say *Zone A–D*; the data column keeps its internal name `block`.

**Interactive maps, charts and tables (new `views/interactive.py`).**
- Maps: pydeck with local vector cells, zone boundaries, labels and hover tooltips, no basemap and
  no internet (Streamlit's no-basemap setting is used so it never loads map tiles). Scroll does not
  zoom the map, so the page scrolls normally.
- Charts: Vega-Lite (Altair) with hover values. Chart data is placed inside the chart layers, so
  charts render with or without pyarrow.
- Tables: a small self-contained table: click a header to sort, drag a header edge to resize,
  hover ⓘ for an explanation of terms such as person-days and average days in the field.
- PDFs keep static matplotlib maps and charts with the same colours.

**Today.** Better proportions (map and class table side by side), interactive yield-class map,
class table with a share bar in the table, consistent number formats.

**Harvest zones.** Interactive map of the yield classes with zone boundaries; zone cards with
yield-class mix; sortable zone summary with area, share, yield, production, boxes and main classes;
"why the zones differ"; the suggested sequence is labelled a planning suggestion based on estimated
yield, not crop readiness.

**Inspect.** Three-layer map: yield classes (same colours as Today) → zone boundaries → numbered
inspection points. Hover a cell for zone, class, yield, cell production and area; hover a point for
its ID, zone, latitude / longitude and UTM. Optional source yield samples (hollow circles, labelled
"not a new inspection point"). Point table with the yield class under each point. Point rules,
regeneration and KML / Shapefile exports are unchanged.

**Harvest plan.** The waiting timeline figure is removed. The table of what happens to the other
zones is kept and improved: crop condition (assumed), *days until harvesting starts*, planned
dates, *average days in the field before harvest* (area-weighted; a different measure), and
possible extra roots low / central / high, with a whole-area row. The growth control is renamed
**Maximum waiting period included in growth estimate (days)** with the explanation that it is a
calculation limit, not a biological one. The literature range is explained in plain words, with
sources and limitations (dry vs fresh mass uncertainty; cultivar, plant population, crop age and
field conditions unknown) in an expandable note.

**Harvest scenarios (new).** Start from "Highest estimated yield first"; create, duplicate,
rename, reorder, set Ready / Still growing per zone, remove (up to four), copy a scenario to Harvest
plan, or save the Harvest plan as a scenario. Common assumptions are shown once and shared. A ·
side-by-side summary, B · timeline of every zone in every scenario, C · average days in the field
by zone, D · possible extra roots by zone (central with low–high), E · main differences and
trade-offs in plain words (flags scenarios that use different Ready / Still growing assumptions).
No scenario is ranked; no profit claims.

**Reports.** A · Selected harvest plan (Harvest plan or any saved scenario) and B · Harvest
scenario comparison. No conventional-vs-progressive content.

**Engine.** `sequence.plan()` runs one scenario (the same calculation as v0.7's progressive plan,
plus the area-weighted mean days in the field). `inspection.point_label` accepts zone names.

**Tests.** New `tests/test_v080.py`; the farmer AppTests are rewritten for the six new screens,
scenarios, three-layer map, tooltips, no-basemap setting and both reports.

## v0.7.0 — farmer demonstration, second revision (2026-11-19)

**Structure.** Six screens telling one story: Today → Blocks → Inspect → Harvest plan →
Harvest comparison → Reports. Each screen ends with a button to the next one. The selected area is
kept on every screen. "Results & comparison" is renamed **Harvest comparison**.

**Today.** Area overview only: total area, estimated average yield, estimated total production,
a large map in four estimated yield classes, and a class table (t/ha range, production, share,
area) whose total row equals the area total. Block lines, priority and crop status are moved off
this page.

**Blocks (new page).** Harvest blocks are no longer north–south bands. They are drawn from the
estimated yield by seeded region growing with an area cap (`harvestplanner/zones.py`). Every cell
belongs to exactly one block, every block is one connected piece, the blocks are compact, and block
areas stay within ±25 % of an equal share. The result is deterministic. The page offers 2, 3 or 4
blocks (default 3), named Block A–D by estimated average yield. For each block it shows area,
yield, production, boxes and yield-class mix, and it suggests a (simulated) harvest order. The
block division is shared by every later page, the exports and the report.

**Inspect.** Three random points per block that needs checking. Each point is at least 20 m from
the block boundary (and therefore from the field edge and the neighbouring blocks) and at least
20 m from the other points, using exact distances in projected metres. A block that is too small
for three points is named on screen and never gets an invalid point. Points stay fixed until
regenerated. KML and Shapefile exports are unchanged in format (WGS 84 plus UTM attributes).
Point IDs are A1…D3.

**Harvest plan.**
- Clear table labels and a "whole area" total row.
- Labour is explained: total labour in person-days (boxes ÷ boxes per person per day) is shown
  separately from the time with the crew (person-days ÷ workers), with the actual numbers.
- A timeline shows which block is dug first and how long the others wait.
- A waiting table shows the days before digging starts, the dates, the average days in the field
  and the possible extra roots.

**Harvest comparison.**
- A · conventional (whole field, row by row, chosen start edge) vs B · progressive (one block at
  a time).
- Four sections: a timeline of both strategies, waiting days by block, possible extra roots by
  block, and a whole-area table. A plain explanation follows ("same work, different timing").
  The maps are moved into a supporting section.
- "Planned vs actual" is removed (no actual-harvest workflow in the demonstration).

**Reports.** The farmer report follows the new structure and includes maps, tables and the
comparison charts. It is built from the same functions as the screens. The empty season summary is
removed.

**Terminology and data basis.** "Last season" and "final harvest" are replaced throughout the
interface, report, README and engine documentation. The yield is now described as an estimated
root yield at the inspection date, interpolated from field inspection samples. Its source unit is
kg/ha (as stated by the project team; the GIS files do not record it), shown in t/ha. The GIS
placeholder dates are documented as unused.

**Growth.** Possible extra growth while blocks wait is a separate textbook sensitivity
(low / central / high, up to a growth limit). It is never added to boxes, person-days or working
days. A test guards this.

**Interface.** Charts are static (matplotlib) and tables are plain HTML, so they render the same on
screen, offline and in the PDF. The block palette was checked for colour-vision deficiency. There
are no switches for research mode, demonstration data, large text, static maps or map background.

**Tests.** 180 automated tests (all pass, none skipped). New: block partition, connectivity, balance, reconciliation and
compactness; the 20 m point rules on both areas for 2–4 blocks and several seeds; reporting
infeasible blocks; KML and Shapefile coordinates and CRS; person-day and working-day arithmetic
(including the reviewer's example: 14,239 boxes ÷ 50 = 285 person-days ÷ 12 = 23.7 days); calendar
days per week; equal work in both strategies; chart data matching the schedule; growth never in
boxes or time; all six pages, the next-buttons, block count propagating to every page and the PDF,
area persistence, point stability, crew settings, scenario and order driving the comparison, and
no inactive controls or synthetic records.

## v0.6.0
Five-screen farmer demonstration: boxes per person per day, inspection points with KML and
Shapefile export, a block-by-block plan with waiting blocks, and a progressive vs conventional
comparison.

## v0.5.0
Farmer presentation mode and the research workspace.

## v0.4.0
Grower interface and design system: the "What if I wait?" page and harvested areas on maps.

## v0.3.0
Integrated decision engine, growth on crop age, actual-harvest evaluation and the decision log.

## v0.2.0
Audit, exact reproduction of the original outputs, package refactor and tests.
