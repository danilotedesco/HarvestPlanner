# Sweet Potato Harvest Planner — v0.9.0 technical notes

Continues the v0.8.0 notes. Delivered 19 Nov 2026 as sweetpotato_progressive_harvest_v0.9.0.zip (208 tests passing).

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


## Open points for the next version
* Review by colleagues pending.
* Not yet checked on the user's Mac: maps and tables in Safari/Chrome; KML in Google Earth and Shapefile in QGIS.
* Optional: remove the small harvest calendar chart if not wanted; double-click zoom is not available with the Vega-Lite maps (scroll zooms).
