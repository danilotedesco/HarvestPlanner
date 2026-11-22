# v0.17.0 audit — findings and what was corrected

Audit of v0.16.0 (2026-11-21/22), before any change. It covered:
- all 11 pages and both areas, at 1440 × 900, 1024 × 768 and phone width (Chromium emulation);
- realistic interaction sequences, the full test suite, numbers against the bundled data, contrast and package
  hygiene.

The author approved the plan with decisions 1–5 (decision 2 modified) and a strict minimal-change rule. The status
column gives the v0.17.0 result; test evidence is in `docs/TEST_RESULTS_v0.17.0.txt`.

## Critical

| # | Finding (v0.16.0) | Where | Fix in v0.17.0 | Status |
| --- | --- | --- | --- | --- |
| C1 | After the Harvest Plan PDF was created, switching the yield source left the old PDF marked current and downloadable; file names were identical | Reports | The report signature also covers the yield source and fingerprints of the zones, cell yields and inspection points. File name gets `_NDVI` with the NDVI map. Tested for every setting that changes the PDF | Fixed |
| C2 | On phones the sidebar opened over the page on every load (about 60% of a 390 px screen) | All pages | `initial_sidebar_state="auto"`: closed at 375 / 390 / 430 px, open at 820, 1024 and 1440 px | Fixed (emulation) |
| C3 | The same kriging map was described as "dug at harvest" (Yield maps) and as an "estimate at the date of field inspection" (planning pages and PDF) | Yield maps → Field overview, Inspect, PDF | Author's wording: historical maps from root samples collected at harvest in 2018, used to demonstrate a hypothetical harvest-planning workflow; real seasons need yield estimates and pre-harvest inspections. Inspect points are proposed scouting locations, not the 2018 sampling points | Fixed |

## Important

| # | Finding | Fix | Status |
| --- | --- | --- | --- |
| I1 | Vegetation reset to Continuous and the default image after leaving the page | Choices restored for the session | Fixed |
| I2 | After switching area, Reports said "the settings have changed" | "This report was made for Area 1. Create it again for Area 2." | Fixed |
| I3 | Inspect said the points were "listed on the right" (they are below at 1024 px and on phones) | "listed in the table" | Fixed |
| I4 | The same colours mean fixed t/ha classes on Yield maps and quarter-of-the-field classes on the planning pages | Already explained on Field overview ("Four classes, each a quarter of this area's map cells") and in the class table; left unchanged under the minimal-change rule | Documented, not changed |
| I5 | Map hints spoke of hover, drag and scroll on touch screens | Touch screens show "Tap the map for details" (CSS only) | Fixed |
| I6 | Phone tables were cut at the right edge with no hint | "Swipe sideways to see every column", shown only when a table is cut | Fixed |
| I7 | At 1024 px, sidebar names were cut ("Define harvest z…") | Names wrap below 1,200 px | Fixed |
| I8 | Light grey caption text 4.3:1 on the sidebar and table-header background (AA 4.5:1) | Not changed (minimal-change rule; affects every page's grey) | Documented |
| I9 | Only minimum versions in `requirements.txt`; only Python 3.13 + Streamlit 1.67 tested | `requirements-tested.txt` with the exact tested versions | Fixed |
| I10 | Yield-map tile "Mar 09 · 356 GDD" broke mid-value on phones | Date and GDD kept together | Fixed |
| I11 | Crop growth was long (summary cards repeated the table) | Graph + Dx / M / Dy cards side by side; page about 25% shorter at 1440 × 900 | Fixed |
| I12 | No way to restore the original settings between audiences | Reset demonstration (sidebar, with confirmation) | Fixed |

Found during the v0.17.0 regression and phone checks (and fixed):
- Tables inside closed sections ("About the weather data", Crop growth "Technical details", Yield maps "Detailed
  comparison") did not show the swipe hint after being opened on a phone; the hint is now re-checked when the
  section opens.
- The new Report 1 button label was cut at 375 and 390 px ("Create the growing season report (PD…"); it now reads
  "Create the growing season PDF".

## Optional (not changed)

- Map pages send 350–780 KB of chart data: fine on Wi-Fi, slower on mobile data.
- Sorting by clicking a table header needs a mouse.
- At 1024 × 768 the Vegetation map pushes the image slider just below the fold.
- No public holidays in the harvest calendar.
- Old folders `legacy/` and `outputs/demo_run/` still ship (never shown by the app).
- Test-run warnings: unclosed files in an old test and a NumPy divide warning.

## Scientific review (no change needed unless stated)

- Displayed numbers agree with the bundled data:
    - field areas;
    - dates;
    - published GDD;
    - NDVI statistics;
    - Gompertz critical points and days after planting;
    - map averages (22.2 / 22.1 and 36.3 / 37.0 t/ha);
    - production (356.0 / 353.6 and 585.6 / 596.9 t);
    - map-B MAE against the baseline (7.51 vs 9.57; 8.04 vs 7.41 t/ha).
- Area 2 planting date: Jun 15, 2018 (author's correction); the article's Jul 15 is kept in the data notes, the
  Growing season PDF and the data README.
- NASA POWER stays labelled as an external gridded estimate; the published GDD are never replaced.
- Published AutoML results stay separate from the reconstructed Random Forest (both shown, labelled, in the new PDF).
- Illustrations corrected against MSU Extension P2809 (adventitious roots from the buried nodes; root set visible
  about 30 days after transplanting) and the UNESP description of Canadense (pink skin, cream flesh). The NDVI phases
  remain canopy phases; the drawings carry no dates.

## Package and security

- No passwords, keys, tokens or credential files.
- The Earth Engine project ID was replaced by `YOUR_EARTH_ENGINE_PROJECT_ID` in both notebooks (with setup
  instructions) and withheld from the data notes.
- The app runs offline from the bundled data and fonts; it needs no Earth Engine and no internet.
