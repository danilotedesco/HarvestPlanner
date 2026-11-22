# Demonstration script — Sweet Potato Harvest Planner v0.17.0

A reproducible walk through all 11 pages for farmers, extension specialists and researchers (about 15 minutes per
area). Every expected value below was checked by `tests/test_v0170.py` (and the earlier test files) against the
bundled data.

## Before you start

1. Start the app (see `DEPLOYMENT.md`) and open it in the browser.
2. Press **Reset demonstration** at the bottom of the sidebar, then **Reset now**. This restores the original settings:
   - Area 1, yield map from field samples;
   - 3 harvest zones;
   - 12 workers, 120 boxes per person per day, 6 harvest days per week;
   - no waiting periods, crop condition "Not checked";
   - today's start date.
3. On the **Harvest plan** page, set **Harvest start date** to **Monday, November 30, 2026**.

The expected calendar dates below are tied to that demonstration date. With any other Monday, every number and duration
stays the same and only the dates move. A start on another weekday can change the calendar duration by a day (Sunday
is not a harvest day). The app's default start date is the day you run it.

## Growing season (historical 2018 data)

| Step | Page | What to show | Say (one line) | Area 1 · summer 2018 | Area 2 · winter 2018 |
| --- | --- | --- | --- | --- | --- |
| 1 | Field | Map, Field information | "Two commercial fields from our 2018 study, Canadense cultivar, centre-pivot irrigation." | 16.03 ha · planted Feb 02 · harvested May 31, 2018 · 118 days | 16.14 ha · planted Jun 15 (corrected from the article's Jul 15) · harvested Nov 02, 2018 · 140 days |
| 2 | Weather | Three charts, Season summary | "Temperature and rain from NASA POWER estimates; warmth (GDD) from the study's station." | 23.1 °C average, cooler towards harvest · 344 mm (most in Feb–Mar) · 1,089 GDD | 21.8 °C average, warmer towards harvest · 425 mm (Jun–Jul almost dry) · 967 GDD |
| 3 | Vegetation | Move the image slider; switch Continuous / Classes | "NDVI shows the canopy of leaves and vines, not the roots." | 14 images; map-B image Mar 09 (356 GDD) | 13 images; map-B image Sep 05 (544 GDD); images 3, 4 and 6 show "Possible thin cloud" |
| 4 | Crop growth | Curve and the Dx / M / Dy cards | "The canopy grew fastest at M; the phases come from NDVI, the roots in the drawings are only illustrations." | Dx 192 GDD ≈ Feb 22 (20 days) · M 323 ≈ Mar 06 (32) · Dy 454 ≈ Mar 17 (43) | Dx 187 ≈ Jul 13 (28) · M 309 ≈ Jul 29 (44) · Dy 430 ≈ Aug 20 (66) |
| 5 | Yield maps | Map A vs map B, accuracy note, **Use for harvest planning** | "Map A comes from roots dug at harvest; map B from one satellite image. We plan with map A." | A 22.2 t/ha · B 22.1 t/ha · map B error 7.5 t/ha vs 9.6 for the field average | A 36.3 t/ha · B 37.0 t/ha · map B error 8.0 vs 7.4 t/ha: **worse than the field average** |

Point out on Yield maps: the 2018 maps are historical. The next pages use them to demonstrate a hypothetical harvest
plan; a real season would need its own yield estimates and pre-harvest inspections.

## Harvest planning (hypothetical plan with the 2018 map, start Monday, November 30, 2026)

| Step | Page | What to show | Area 1 | Area 2 |
| --- | --- | --- | --- | --- |
| 6 | Field overview | Four yield classes (quarters of the field) | 16.03 ha · 22.2 t/ha · 356.0 t · ≈ 14,239 boxes | 16.14 ha · 36.3 t/ha · 585.6 t · ≈ 23,424 boxes |
| 7 | Define harvest zones | Try 2, 3 and 4 zones, return to 3 | Zone A 5.84 ha · Zone B 4.04 ha · Zone C 6.15 ha | Zone A 5.76 ha · Zone B 4.75 ha · Zone C 5.63 ha |
| 8 | Inspect | Proposed scouting points (not the 2018 sampling points); KML download | 9 points (3 per zone) | 9 points (3 per zone) |
| 9 | Harvest plan | Schedule; change workers or add a wait, then undo | Zone A Mon Nov 30 – Fri Dec 04 · Zone B Sat Dec 05 – Tue Dec 08 · Zone C Wed Dec 09 – Fri Dec 11 | Zone A Mon Nov 30 – Mon Dec 07 · Zone B Tue Dec 08 – Sat Dec 12 · Zone C Mon Dec 14 – Sat Dec 19 |
| | | Totals | 14,239 boxes · 9.9 working days · 11 harvest days · 12 calendar days · finish Fri Dec 11 | 23,424 boxes · 16.3 working days · 18 harvest days · 20 calendar days · finish Sat Dec 19 |
| 10 | Harvest outlook | Calendar; set a zone to "Still growing" to show the illustrative growth estimate | Growth is never added to production, boxes or time | same |
| 11 | Reports | Create both PDFs; show the previews; download | Growing season: 5 pages · Harvest plan: 5 pages | Growing season: 5 pages · Harvest plan: 5 pages |

With the satellite NDVI map chosen on Yield maps, the planning totals become 353.6 t (Area 1) and 596.9 t (Area 2), and
the Harvest Plan file name ends in `_NDVI`.

## After the demonstration

- Press **Reset demonstration** before the next group.
- Hand out the feedback questionnaire (`FEEDBACK_QUESTIONNAIRE.md`).
