# Sweet Potato Harvest Planner — v0.8.0 technical notes

Continues the technical report (sections 1–12).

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

### 13.1 Validation status
* 199 automated tests pass (also from the unzipped package).
* Every page was run in a local Streamlit server and inspected by screenshot, including hover tooltips and three scenarios; both PDF reports were rendered and inspected.
* Not verified here: the sortable tables and maps on macOS Safari/Chrome; the Shapefile in QGIS/ArcGIS and the KML in Google Earth.
