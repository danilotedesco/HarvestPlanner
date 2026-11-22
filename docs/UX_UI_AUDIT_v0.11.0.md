# Sweet Potato Harvest Planner v0.11.0: UX/UI design audit

**Date:** November 20, 2026
**Scope:**
- The six farmer-facing pages.
- The harvest-plan PDF.
- The design system:
  - `views/theme.py`, `components.py`, `nav.py`, `pages_farmer.py`, `fieldmap.py`, `interactive.py` and `charts.py`;
  - `.streamlit/config.toml` and `harvestplanner/brand.py`;
  - the PDF styling in `harvestplanner/report.py`.

**Status:** This is an audit only. No application code, CSS, colours, layout or calculations were changed. The only additions are this document, the screenshots in `docs/ux_ui_audit/screenshots/` and an example PDF in `docs/ux_ui_audit/`.

> **How to read this audit.** Everything here is a *design and heuristic assessment* by one reviewer. It covers layout, consistency, contrast, readability and likely points of confusion, based on the running application. It is **not** evidence about how growers will actually use the tool. Items marked **[needs grower testing]** can only be settled by watching real farmers or Extension staff use the app. Section E.4 lists those questions.

---

## How the audit was done

- **The app:** the actual Streamlit app (v0.11.0) was run locally with the real AREA_1 and AREA_2 field data. No synthetic records were added.
- **Screenshots:** taken with a headless Chromium browser at two viewports:
  - **1440 × 900** (standard laptop or projector);
  - **1024 × 768** (small laptop or tablet in landscape).

  For each page there is a *viewport* image (what is visible without scrolling) and a *full* image (the whole page).
- **States inspected at 1440 × 900:**
  - Area 1 and Area 2;
  - 2, 3 and 4 zones;
  - planned waits of 0, 3, 5, 7, 10 and 14 days;
  - crop conditions Not checked, Ready and Still growing;
  - workers 12 and 6;
  - boxes per person per day 120 and 60;
  - the Inspect map with and without source samples;
  - the map hover tooltip;
  - keyboard focus.

  I hovered the calendar but did not catch its tooltip in a screenshot. Its content is described from `charts.plan_calendar_chart`.
- **PDF:** generated from the app (Area 1, 3 zones, waits 5 and 10 days, Zone A Ready, Zones B and C Still growing) and rendered page by page at 150 dpi.
- **Colours:** measured, not judged by eye:
  - WCAG contrast ratios;
  - colour distance as OKLab ΔE ×100, where below about 10 means hard to tell apart and below 15 means not clearly distinct;
  - the categorical-palette validator (adjacent-pair separation under deuteranopia, protanopia and tritanopia).
- **Code:** inspected for token use, inline styles, duplicated CSS and differences between the app and the PDF.
- **Not tested:**
  - real devices such as an iPad, a projector or Windows high-contrast mode;
  - screen readers;
  - users.

---

## A. Executive summary

At a 1440-pixel laptop width, v0.11.0 already looks like a calm, credible research tool. It has:
- one restrained accent colour;
- a sensible six-step workflow;
- interactive maps that keep their true proportions;
- consistent zone colours between the map, the calendar and the tables;
- careful wording that keeps estimates, assumptions and illustrative values apart.

The PDF reads like a professional report. None of the problems below touch the science or the numbers.

The weaknesses are mostly **consistency and robustness**, not style.

1. **The layout breaks on smaller screens** (the most serious issue).
   - At 1024 × 768 the harvest-schedule grid on *Harvest plan* collapses: numbers overlap and the totals row wraps letter by letter.
   - On *Harvest outlook*, the "Still growing" option of the crop-condition control is cut off, so it cannot be chosen.
   - Three tables (yield classes, zone summary, inspection points) are clipped on the right.

   The root cause is the same everywhere. The 300-pixel sidebar plus the page padding leave only about 550 pixels of content width, and Streamlit only stacks columns below 640 pixels.
2. **Some colour meanings overlap.**
   - **Zone A's blue (`#1F77B4`) is almost the same as the "High" yield blue** (ΔE 4.7). On *Define harvest zones* and *Inspect*, the zone colour squares sit next to a blue yield map, so blue means two things on one screen.
   - The **Low and Medium yield classes are hard to tell apart** (ΔE 8.0), even with normal colour vision.
   - The amber wait bar and Zone B's orange are practically the same colour for red-green colour-blind viewers (ΔE 4.4). The thinner bar and the "wait N d" label currently carry the meaning, and must stay.
   - The red accent is used for primary buttons, for the selected state of *every* segmented control (including the neutral "Not checked"), for inspection points and for focused inputs. Red therefore reads as both "act here" and "warning", even where neither is meant.
3. **Similar things are built in different ways.**
   - There are three table systems: iframe HTML tables, `st.columns` grids and ReportLab tables. Each has its own header style, alignment and sizing.
   - Map heights differ by page (560, 580, 600 and 400 px), and so do map-to-panel column ratios (5.3:5, 7:5, 6.5:5, 5:6).
   - Seventeen font sizes are used (10–22 px), although `theme.TYPE` defines seven.
4. **The page header is slightly unbalanced.**
   - The area selector floats about 165 px short of the right content edge.
   - The date chip shows *today's* date, which can be confused with the harvest start date.
5. **A few elements mislead.**
   - The *Inspect* map legend shows the zone boundary as a black swatch, but the boundary is drawn white.
   - The calendar legend lists "Planned waiting period" even when no wait exists.
   - The *Inspect* note "No test digs have been recorded yet" suggests a recording feature that the farmer edition does not have.
   - Table headers are upper-cased, which turns the units **t/ha** and **t** into "T/HA" and "(T)".

**Bottom line:** the design is suitable for a guided demonstration on a laptop or projector at 1280 px or wider. Before the app is shared with colleagues who will open it themselves (often on smaller laptops or tablets), the eight items in the "Must fix" list (Section F.1) should be done. All are low or medium risk and none touches the calculations.

---

## B. UX/UI scorecard (1 = poor, 5 = excellent)

| Area | Score | Why |
|---|:-:|---|
| Visual consistency | **3** | One palette, one font, the same header and footer everywhere. But tables, map sizes, column ratios, caption styles and selected states differ from page to page. |
| Information hierarchy | **3** | Titles and key numbers are clear. However, every metric gets the same weight (for example, *Expected completion* is no more prominent than *Workers*), important notes are in light grey, and the date chip competes with the title. |
| Typography | **3** | Inter is legible and numbers use tabular figures. But 17 font sizes are in use, and upper-casing breaks the units. Caption text is 12–12.5 px in places, which is small for a projector. |
| Colour system | **3** | Restrained and print-safe, and the amber/grey/zone colours on the calendar work. But Zone A collides with the yield blues, Low and Medium are too close, and red is overloaded. |
| Layout and spacing | **3** | Good at 1440 px. But margins are generous at the top and tight between header and content on *Harvest outlook*, gaps under maps vary, and the header selector is misaligned. |
| Maps and charts | **4** | True proportions, clear zone labels, hover details and a calendar aligned to the map. Minor issues: legend/boundary mismatch, point labels colliding with zone labels, and wasted right-hand space on the calendar. |
| Tables | **3** | Clear and well aligned at 1440 px, with totals rows. But they are clipped or broken at 1024 px, built three ways, and the wait inputs make rows uneven. |
| Navigation | **4** | Six clear steps, a consistent "Next:" button and a persistent area choice. No step numbers or progress cue. The two calendar icons look alike. |
| Interaction clarity | **3** | The controls are standard. But the app gives no feedback when a setting changes the plan, the red selected state looks like an alert, and after a report is created the Download button is weaker than the Create button. |
| Responsive design | **2** | The outlook stacks correctly, but the plan schedule and condition table break at 1024 px and three tables clip. |
| Accessibility | **3** | Body text contrast is good (7.8:1). Zone identity always comes with a text label, waits carry a "wait N d" label, and keyboard focus is visible. But some colours are very faint (grey field bar 1.4:1, Low yield 2.2:1), map content is hover-only, and some captions are small. |
| Overall usability | **3** | At 1440 px it is closer to a 4. The score is held back by the small-screen failures and a few misleading cues that a demonstrator would have to explain. |

---

## C. Page-by-page findings

**Severity scale:**
- **Critical:** blocks a task or shows wrong-looking numbers.
- **High:** likely to confuse or to break on common screens.
- **Medium:** visible inconsistency or friction.
- **Low:** polish.

Screenshot names refer to `docs/ux_ui_audit/screenshots/`.

### C.0 Issues that affect every page

| ID | Screenshot | Component | Problem | Severity | Recommendation |
|---|---|---|---|---|---|
| G1 | `0*_1024x768_full.png` | Page frame (`theme.css`, `.block-container`, sidebar) | At 1024 px the 300-px sidebar plus padding leave about 550 px of content. Two-column layouts stay side by side (Streamlit stacks only below 640 px), so tables and grids are squeezed or clipped. | High | Below about 1200 px: make the sidebar collapsible by default or narrower (about 220 px), reduce side padding, and stack map/panel columns as the outlook already does (the `st-key-…` CSS pattern). |
| G2 | `0*_1440x900_viewport.png` | Header (`components.header`, columns `[3, 1.6]`) | The area selector ends about 165 px before the right content edge, so it lines up with nothing. On the outlook page it drops lower than on the other pages. | Medium | Put the selector in a header row aligned to the right edge, top-aligned with the title, at the same position on every page. |
| G3 | all pages | Date chip (`components.header`) | "Fri Nov 20, 2026" is today's date. On *Harvest plan* and *Outlook* the plan starts on another day, so a grower may read the chip as the harvest date. [needs grower testing] | Medium | Remove the chip, or label it ("Today: Fri Nov 20"). Better: on the plan pages, show the plan's own context ("Harvest start Mon Nov 23 · 3 zones"). |
| G4 | all pages | Segmented controls (area, zone count, crop condition) | The selected option is filled with a red tint and red text, the same red as primary buttons and inspection points. For "Not checked" this reads as an error or alert. | Medium | Use a neutral selected style (dark ink text, light grey fill, ink border) for *choices*. Keep red for the one primary action per page. |
| G5 | table headers | `.hp-tab th` (`text-transform:uppercase`) and the grid header CSS | Units are upper-cased: "T/HA", "(T)", "(HA)". "T" is not the tonne symbol and "HA" is not hectare. This is a scientific-notation error in the display only. | Medium | Use sentence-case headers ("Yield (t/ha)"), or keep small caps for words only and wrap units in a span with `text-transform:none`. |
| G6 | all pages | Notes and captions | Five caption styles are in use: `.hp-sec` caption 13 px, `st.caption` about 14 px, map hint 12.5 px, the data-basis note 15 px in light grey, and the legend 12.5 px. Important disclaimers ("This is not a final-yield forecast") look less important than table text. | Medium | Define two styles only: a **caption** (13 px, `text3`) for help text and a **note** (14 px, `text2`, optional left rule) for disclaimers that matter. |
| G7 | sidebar | `components.sidebar_controls` | The attribution is repeated in the sidebar at about 15 px, wrapping to three lines, which is visually heavier than the navigation. The page footer already carries it. | Low | Keep it (as requested) but at 12 px, or as one line under the version. The exact wording stays. |
| G8 | all pages | Fonts (`config.toml`, `theme.FONT_URL`) | Inter is loaded from fonts.googleapis.com. At a farm or meeting room without internet the app falls back to the system font, and widths and line breaks change. The rest of the app is fully offline. | Medium | Serve Inter from the project (Streamlit static folder) so demonstrations look identical offline. This removes the last external request. |
| G9 | top-right ⋮ menu; chart hover toolbar | Streamlit chrome | The app menu is visible, and every Vega chart shows a download/copy/fullscreen toolbar on hover. On the outlook it appears in the gap between the summary sentence and the charts (`state_calendar_hover_toolbar_1440x900.png`). | Low | Hide the chart actions (`actions=False`). Optionally hide the main menu for presentations. |
| G10 | all pages | Plan feedback | Changing workers, boxes, waits or zone count updates numbers silently. A grower may not notice what changed. [needs grower testing] | Low | Add a short confirmation line ("Plan updated: finishes Tue Dec 29, 40 calendar days"), or briefly highlight the changed result. This is presentation only, not a new feature. |

### C.1 Field overview (`pages_farmer.today`)

`01_field_overview_1440x900_full.png`, `01_field_overview_1024x768_full.png`, `state_field_overview_area2_1440x900_full.png`, `state_map_tooltip_1440x900.png`

**Working well:**
- The three headline numbers come first.
- The map and the class table sit side by side.
- The class table adds up to the total.
- The "Estimated" evidence marker is a good habit.
- The tooltip is informative.

| ID | Component | Problem | Severity | Recommendation |
|---|---|---|---|---|
| F1 | Yield-class table (`IX.table` iframe) | At 1024 px the Production and Share columns are cut off ("PR…"), with no horizontal scroll. | High | Let the table iframe scroll horizontally, or stack below the map under 1200 px (G1). |
| F2 | Map colours (`YIELD_RAMP` via `ramp_pick`) | Low `#7fb0e8` and Medium `#5a98df` differ by only ΔE 8.0, so on the map the two lighter classes merge. High and Very high are also close (ΔE 9.4). | Medium | Re-step the same blue hue so the four classes are evenly spaced in lightness. For example, lightening Low to about `#a9cbef` raises Low/Medium to ΔE 17; the darkest step could also be deepened slightly. Same hue, same meanings. |
| F3 | Metric card | The three tiles have uneven content (the area tile has no "Estimated" marker), leaving a ragged baseline and empty space. At 1024 px the grid becomes 2 + 1. | Low | Reserve the marker row on all tiles (use "Mapped" for area), or move the evidence marker into the label line. At narrow widths use one row of three compact tiles. |
| F4 | Map column | The map is drawn about 60 px shorter than its slot, so a gap appears before the legend. Area 2's taller field leaves even more space. | Low | Size the slot to the map's computed height (`IX.map_size`), as the outlook already does, and keep the legend directly under the map. |
| F5 | Data-basis note | The sentence "Estimated yield based on field inspection samples. This is not a final-yield forecast." is set larger (15 px) in light grey and floats under the table. | Low | Use the *note* style (G6) and put it directly under the headline numbers, where it qualifies them. |
| F6 | Table header icons | Each header has an ⓘ icon. Combined with upper-casing, the headers wrap to two lines ("PRODUCTION / (T)"). | Low | Keep the icons only where the meaning is not obvious (Share, Class). Sentence-case headers fit on one line. |
| F7 | Map tooltip | A blank line separates the title from the details. The tooltip can cover the table on the right. | Low | Remove the empty row; anchor the tooltip to the left inside the map. |

**Should the page be reorganised?** Very little. The suggested order is: numbers, then a qualifying note, then map (left, about 58%) beside the table (right), then the Next button. Variability (the spread between classes) could be shown in one sentence under the table ("Yield ranges from 7 to 43 t/ha; the top quarter of the area gives 37% of production"). This uses existing values, so it is not a new feature.

### C.2 Define harvest zones (`pages_farmer.zones_page`)

`02_define_harvest_zones_1440x900_full.png`, `state_zones_2_…`, `state_zones_4_…`, `state_zones_area2_4zones_…`, `02_…_1024x768_full.png`

**Working well:**
- The zone cards show yield, area, production and boxes, with a yield-class composition bar.
- The harvest-sequence line is clear.
- The zone summary table with its "Whole area" row.

| ID | Component | Problem | Severity | Recommendation |
|---|---|---|---|---|
| Z1 | Zone colours vs. yield map | The map shows yield blues with white zone boundaries. The cards and table mark zones with coloured squares that **never appear on this map**, and Zone A's square is almost the same blue as "High" yield (ΔE 4.7). The link between colour and zone is weak, and blue has two meanings. | High | Choose one of: **(a)** change Zone A to a non-blue colour so zone colours never overlap yield colours (see D.1; medium risk because colours appear in many places and in tests); or **(b)** add a small zone-colour key on the map labels (coloured chip before "Zone A") so the squares visibly connect to the map; or both. |
| Z2 | Zone summary table at 1024 px | The "Main yield classes" column is cut off. | High | Same as F1. |
| Z3 | Cards and table | The same four numbers (area, yield, production, boxes) appear in both the cards and the summary table. | Medium | Keep the cards (yield and composition, which are visual) and the table (all numbers). Remove the "5.84 ha · 179.9 t · 7,194 boxes" line from the cards, or drop the table's duplicate columns. No information is lost. |
| Z4 | Page title "Define harvest zones" | The farmer does not draw zones; they choose 2, 3 or 4 and the app proposes them. [needs grower testing] | Medium | Subtitle suggestion: "Choose how many zones to harvest separately. The app groups neighbouring parts of the field with similar estimated yield." |
| Z5 | Harvest-sequence line (4 zones) | It wraps and leaves an orphan colour square at the end of a line ("■" then "Zone D" on the next line). | Low | Keep each chip and name together (`white-space:nowrap` per chip), or show the sequence as a numbered vertical list. |
| Z6 | Zone labels on the map | Text with a dark halo looks heavy and a little blurred at small sizes. The PDF uses a white label box instead. | Low | Use the PDF style (white rounded box, dark text) in the app too, for one consistent label look. |
| Z7 | Column ratios | `[7, 5]` here, but `[5.3, 5]` on Field overview and `[6.5, 5]` on Inspect. The map width changes as you move between pages. | Low | Use one ratio (for example, 7:5) for every map + panel page. |

### C.3 Inspect (`pages_farmer.inspect`)

`03_inspect_1440x900_full.png`, `state_inspect_with_samples_1440x900_viewport.png`, `03_inspect_1024x768_full.png`

**Working well:**
- The map, the point table and the download buttons sit together.
- The points are numbered per zone (A1–C3) and colour-keyed to their zone.
- The 20-m rule is stated.
- The "New random points" button is easy to find.

| ID | Component | Problem | Severity | Recommendation |
|---|---|---|---|---|
| I1 | Legend vs. map (`area_map` legend, `fieldmap`/`interactive` zone line) | The legend shows "Zone boundary" as a **black** square, but the boundary is a **white** line with a dark edge. The legend does not match the map. | Medium | Draw the legend swatch as a short white line with a dark outline. The brief also asks for *semi-transparent* boundaries: consider a white line at about 70% opacity, so the yield colours stay readable under it. |
| I2 | Source-sample legend swatch | The "Source yield sample (○)" swatch is white on an off-white page, so it is invisible. | Medium | Draw it as a white circle with a dark ring, as on the map. |
| I3 | Point labels | Point labels collide with zone labels (B3 overlaps "Zone B"; A1 sits on "Zone A"). | Medium | Move zone labels to an empty part of the zone, or give point labels a white box with a small offset. When points are shown, zone labels could be smaller. |
| I4 | Note "No test digs have been recorded yet" | This implies the farmer can record test digs, but the farmer edition has no such page. [needs grower testing] | Medium | Rewording: "Dig at these points to check root size and readiness before harvest." Drop "recorded yet". |
| I5 | Buttons | The KML download is a red *primary* button, competing with the red "Next: plan the harvest" button. Two primary actions on one page. | Medium | Make both downloads secondary (outlined), with the KML button first. Keep primary only for Next. |
| I6 | Point table at 1024 px | The latitude and longitude columns are cut off; the "Samples" toggle label is cut to "S"; the KML button wraps to three lines. | High | G1 layout fix; let the table scroll horizontally; place the toggle on its own line above the map. |
| I7 | Header icons | Latitude has an ⓘ icon but Longitude does not. | Low | Either both or neither (one note under the table: "WGS 84 decimal degrees"). |
| I8 | Inspection points in accent red | Red points sit on a blue map with good contrast (ΔE 27). But red is also the selected/action colour. | Low | Acceptable. If G4 is applied, red becomes clearly "points / action" only. |
| I9 | Samples toggle | It sits in the map's title line, far from the legend it changes. | Low | Move it next to the legend ("Show source yield samples"). |

### C.4 Harvest plan (`pages_farmer.plan`, `schedule_grid`, `key_numbers_html`)

`04_harvest_plan_1440x900_full.png`, `04_harvest_plan_1024x768_full.png`, `state_plan_2zones_…`, `state_plan_4zones_…`, `state_plan_area2_60boxes_…`

**Working well:**
- There are clear "Plan settings / Harvest schedule / Plan results" section labels.
- The kg conversion sentence under the productivity input.
- "Starts first" in the first row.
- The "How the time is calculated" expander.

| ID | Component | Problem | Severity | Recommendation |
|---|---|---|---|---|
| P1 | Schedule grid at 1024 px (`schedule_grid`, `GRID`) | The grid collapses: zone names overlap areas ("Zone5A84"), dates overlap, and the totals row wraps into single characters ("Who/le/area", "14,/23/9"). It looks like wrong numbers. | **Critical** | Rebuild the grid so it never shrinks below its content: a minimum width with horizontal scroll, or switch to a stacked "card per zone" layout below 1200 px. |
| P2 | Settings inputs at 1024 px | Labels wrap to three lines ("Boxes per / person per / day"), the +/− buttons disappear and the date is cut ("2026-11-"). | High | Use 2 × 2 inputs below 1200 px; use shorter labels with the full wording in the help tooltip. |
| P3 | Wait inputs inside the table | The input boxes are taller than the text rows, so rows are uneven (the first row, which has no input, is clearly shorter than the rows with inputs). The input baseline sits above the row's numbers. A focused input has a red border that looks like an error. | Medium | Use a compact input (same height as text, about 32 px) aligned to the row baseline, with a "days" suffix, a light outline and a grey focus ring. |
| P4 | Settings vs. results | Settings are at the top, but the wait inputs (settings) sit inside the results table. Settings and results are interleaved. [needs grower testing] | Medium | Keep waits in the table, which is the natural place, but mark the column as editable: a header "Planned waiting period (days) ✎", a light editable-cell background and the hint "Edit the waits in this column". Give the settings block a light panel so "inputs" read differently from "results". |
| P5 | Plan results card | Five metrics in a 3-column grid leave an empty slot. All have equal weight, and *Workers* repeats the input above. | Medium | Show four results in one row (Total boxes, Active harvesting time, Total calendar duration, **Expected completion**), with completion visually first or emphasised. Move the workers/productivity summary into the subtitle ("12 workers × 120 boxes per person per day"). |
| P6 | "Whole area" label | It wraps to two lines in the totals row. | Low | Use "Total" or widen the zone column. |
| P7 | Date formats | The input shows ISO "2026-11-20", while every other date is "Fri Nov 20". | Low | Show the date input as "YYYY/MM/DD" or keep ISO but repeat the friendly date in the caption ("Harvest starts Fri Nov 20"). |
| P8 | Totals row | The bold totals row has no top rule at 1440 px, so it blends into the table. | Low | Add the same top rule and light fill as the other totals rows (`hp-tab tr.tot`). |

### C.5 Harvest outlook (`pages_farmer.outlook`, `waiting_grid`, `charts.plan_calendar_chart`)

`05_harvest_outlook_1440x900_full.png`, `state_outlook_2zones_…`, `state_outlook_4zones_…`, `state_outlook_area2_4zones_…`, `05_harvest_outlook_1024x768_full.png`

**Working well:**
- The map and the calendar share zone colours, order and labels.
- The amber "wait N d" bars are distinct from the light grey "remaining in the field" bars.
- Non-harvest days show as gaps.
- The legend now matches the calendar.
- Stacking below 1180 px works.

| ID | Component | Problem | Severity | Recommendation |
|---|---|---|---|---|
| O1 | Crop-condition control at 1024 px (`waiting_grid`) | "Still growing" is cut off and cannot be clicked. The control also covers the zone names ("Zone A" is overlapped). | **Critical** | Give the control column a minimum width, or stack the condition control under the zone name below 1200 px; allow horizontal scroll as a fallback. |
| O2 | Condition selected state | All three conditions are selected in the same red style, so the colour says nothing about the state, and red suggests alarm for "Not checked". | Medium | Use a neutral selected style (G4). Optionally add a small symbol in the label (○ Not checked, ✓ Ready, ↗ Still growing), but **not** colour coding, since the brief warns against colour-only state. |
| O3 | Calendar right margin | About 36% of the time axis is empty after the last finish date (room for range labels), which shrinks the bars. | Low | Reserve label room in pixels (`padding`/`clip=False`) rather than days. |
| O4 | Legend with no waits | "Planned waiting period" is listed even when every wait is 0, so the legend item matches nothing. | Low | Show the legend item only when at least one wait exists; otherwise say "No planned waiting periods". |
| O5 | Header spacing | The page summary sentence starts immediately under the subtitle (no gap), which is tighter than on other pages. The two-line subtitle pushes the area selector lower. | Low | Shorten the subtitle ("When each zone is harvested, and what may happen while zones wait.") and use the standard section spacing (`hp-sec` margin). |
| O6 | Map hint and legend placement | The map hint sits under the map and the legend under the calendar, at different heights. | Low | Put the map hint and the calendar legend on one shared baseline under both. |
| O7 | Calendar row height for 2 zones | Rows are spread over 400 px, which makes 2-zone bars float far apart (`state_outlook_2zones_…`). | Low | Cap the row spacing (for example, at most 90 px per row) and let the calendar be shorter than the map for 2 zones, still top-aligned. |
| O8 | Relationship between condition and plan | The condition controls change only the *possible additional root growth*, not the dates. A grower may expect "Ready" to move a zone earlier. [needs grower testing] | Medium | Add one line above the table: "Crop condition affects only the growth estimate below. It does not change the harvest order or dates." |
| O10 | Wait bar vs Zone B colour | Amber (`#D5A83C`) and Zone B orange (`#E08A1E`) differ by ΔE 4.4 under deuteranopia. Waits stay readable only through the thinner bar and the "wait N d" label. | Low | Keep both cues. Optionally add a fine diagonal hatch to wait bars (app and PDF), a third cue that also helps in greyscale print. |
| O9 | Growth footnote | The "first 21 days of waiting only" note sits under a single value and is easy to miss. | Low | Keep it, and add a footnote marker (*) as the PDF does. |

### C.6 Reports (`pages_farmer.reports`)

`06_reports_1440x900_full.png`, `06_reports_1024x768_full.png`, `pdf_page1–6_US-letter_150dpi.png`

**Working well:**
- One clear action.
- The card lists every section.
- The caption explains that the numbers are the same as on the screens.

| ID | Component | Problem | Severity | Recommendation |
|---|---|---|---|---|
| R1 | Page layout | The content fills about half the width and half the height. The page looks unfinished, and nothing shows what the PDF looks like. | Medium | Add a static preview (a thumbnail of page 1, rendered from the generated PDF) beside the card, plus "6 pages · US Letter · Area 1 · 3 zones · harvest start Mon Nov 23". |
| R2 | Buttons after creation | After creating the report, "Create…" stays a dark primary button and "Download…" is a weaker secondary button, but downloading is now the next step. | Medium | After creation, make Download the primary button and turn Create into a secondary "Create again". |
| R3 | Filename | "harvest_plan_AREA_1_3zones.pdf" shows the internal area code; it is truncated at 1024 px. | Low | Name it "Sweet-Potato-Harvest-Plan_Area-1_2026-11-23.pdf"; label the button "Download PDF". |
| R4 | Section list | The sections are a single run-on line separated by dots. | Low | Use a two-column numbered list (1–7) that matches the PDF headings. |

### C.7 PDF report (`report.build_plan_report`, `pages_farmer.plan_pdf`)

**Working well:**
- Title block, executive summary and numbered sections.
- Headers repeat on new pages; numbers are right-aligned; zebra rows and zone-colour bars.
- A running header and a footer with page x of y.
- North-up maps at their true aspect ratio.
- The map and calendar on page 5 share colours with the app.

| ID | Page | Problem | Severity | Recommendation |
|---|---|---|---|---|
| D1 | 1, 3, 4, 5, 6 | Keep-together rules leave large blank areas: about 25% of page 1, 30% of page 5 and 70% of page 6. | Medium | Allow the map caption block to follow on the same page when there is room, put the Field-overview table and Figure 1 side by side, and let the final section join page 5. Six pages would likely become five. |
| D2 | 1 | The field-overview table has an "Item / Value" header row and a redundant "Area: Area 1" row. | Low | Use a key/value list without a header; drop the Area row (it is in the title). |
| D3 | all | The app and the PDF use different heading treatments (grey uppercase eyebrow vs. red bold heading), different header fills (`#F3F3F0` vs `#ECEBE6`), and zebra rows (PDF only). Different fonts (Inter vs Helvetica) too. | Low | Document the PDF as a "print variant" of the same tokens. Use `brand.SUBTLE` for both header fills. Consider bundling Inter for the PDF (ReportLab can embed TTF) so the two match. |
| D4 | 5 | The calendar's zone labels in the figure are larger than the body text; the label "wait 5 d" uses an abbreviation. | Low | Use a figure font of 8–9 pt so it matches table text; use "5-day wait". |
| D5 | 3, 5 | Zone labels differ: "Zone A" in the zone table but "1. Zone A" in the outlook table. | Low | Use "1. Zone A" wherever order matters (schedule, outlook) and "Zone A" elsewhere. This is already almost the case; make it explicit. |

---

## D. Design-system recommendations

**Principle:** keep the current identity: off-white page, charcoal text, the single UGA-inspired red (`#B3122E`), Inter, quiet borders and the blue yield ramp. Most problems come from tokens *not being used*, not from the tokens themselves.

### D.1 Colour palette

| Role | Current | Keep / change | Why |
|---|---|---|---|
| Accent (primary action) | `#B3122E` | **Keep**, but limit it to: the one primary button per page, focus rings, links and the brand mark | It is currently overloaded (G4). |
| Selected choice | Red tint plus red text | **Change** to ink text `#1F2328` on `#ECECE8` with a 1.5-px ink border | A choice is not an alarm. |
| Yield classes (sequential blues) | `#7fb0e8 / #5a98df / #2a66ad / #1d4f80` | **Re-step** within the same hue: lighten Low to about `#a9cbef`, keep the three darker steps | Low vs Medium ΔE is 8.0 (too close). The meanings are unchanged. |
| Zones (categorical) | `#1F77B4 / #E08A1E / #7B4FA0 / #2A9D8F` | **Option A (recommended):** replace Zone A's blue with a hue far from the yield blues, keeping B/C/D. A candidate that passes the palette checker with B/C/D is an ochre-brown, `#8C6D1F`: at least ΔE 17 from every yield blue, the red accent, the amber and the other zones. A red-brown (`#8C3B2E`) was rejected because it is too close to the brand red (ΔE 8.6). **Option B:** keep the colours and add zone chips to map labels (Z1b). | Zone A vs "High" yield ΔE 4.7 (practically the same colour). The current zone palette otherwise passes colour-vision checks. Zone B orange has 2.6:1 contrast, which is acceptable only because every zone has a text label. |
| Planned wait | `#D5A83C` amber, thin bar plus label | **Keep, and keep the secondary encoding** | ΔE 7.1 vs Zone B orange with normal vision and only **4.4 under deuteranopia**, so for red-green colour-blind viewers the colours are practically identical. The thinner bar and the "wait N d" text are what make waits readable; never remove them. Optionally add a light diagonal hatch to the wait bar (O10). |
| Remaining in field | `#D9D9D4` | **Keep**, consider a slightly darker `#CFCFC8` (= `border_strong`) | 1.4:1 on the page is very faint for projectors. |
| Text | `#1F2328` / `#4B5058` / `#6E737B` | **Keep** | 15.1 / 7.8 / 4.6:1 on the page background, all pass. |
| Legacy status colours (`ready`, `dig`, `hold`) and CSS (`.hp-hero`, `.hp-check`, `.hp-tiles`, `.hp-cmp`, `.hp-demo`) | Defined but not used on farmer pages | **Keep** for the hidden research workspace, but group them under a "research" comment so they are not reused by mistake | Reduces confusion for future edits. |

### D.2 Typography scale

`theme.TYPE` defines seven sizes, but 17 are used. The proposal is to use only these:

| Token | Size / weight | Use |
|---|---|---|
| `display` | 28 / 700 | Hero number (not currently used on farmer pages) |
| `h1` | 24 / 650 | Page title |
| `metric` | 22 / 650, tabular | Key numbers |
| `h2` | 17 / 600 | Card titles (zone cards, report card) |
| `body` | 15 / 400 | Table cells, paragraphs, inputs |
| `note` | 14 / 400, `text2` | Disclaimers that matter |
| `caption` | 13 / 400, `text3` | Help, map hints, legends |
| `label` | 12 / 600, uppercase, letter-spacing .07em (**words only, never units**) | Section eyebrows, table headers |

Nothing should be smaller than 12 px; the 10–11.5 px sizes go. Upper-case is never applied to units.

### D.3 Spacing scale

Use the existing `SPACE = [0, 4, 8, 12, 16, 24, 32, 48, 64]` everywhere and remove the 34 distinct ad-hoc margin values found in `views/`:

| Gap | Size |
|---|---|
| Header to first section | 24 |
| Between sections | 32 |
| Section label to content | 8 |
| Content to its legend | 8 |
| Legend to caption | 4 |
| Last section to Next button | 32 |
| Next button to footer | 48 |

### D.4 Borders and radius

Keep `RADIUS sm 6 / md 10 / lg 14`:

| Element | Border | Radius |
|---|---|---|
| Cards | 1 px `border` | `lg` |
| Inputs and buttons | none (Streamlit default) | `md` |
| Chips | none | pill |

Use **one container style per content type**: a white card for metrics, no card for tables (a top rule only), and no card around maps. The plan and outlook tables currently sit in bordered cards while the field and zone tables do not.

### D.5 Cards and metrics

One metric component with the same structure everywhere:
1. label (12 px uppercase);
2. value (22 px);
3. sub-text (13 px);
4. optional evidence marker, with the row reserved on every tile.

Grids hold 3 or 4 tiles per row, never leaving an empty slot. The single most important result on a page may be emphasised with a 3-px top rule in ink, not red.

### D.6 Tables

One visual specification for all three implementations (iframe, grid and PDF):

| Element | Rule |
|---|---|
| Header | 12 px semibold, sentence case or word-only caps, `text3`, bottom rule 1.5 px `border_strong` |
| Cells | 15 px body; numbers right-aligned and tabular; text left-aligned |
| Totals row | `subtle` fill, top rule 1.5 px, bold |
| Zone identity | Colour square plus name |
| Narrow screens | Minimum width plus horizontal scroll, never compression |
| Zebra rows | PDF only (print aid); not needed on screen |
| Editable cells | Light outline input at row height, with a "days" suffix |

### D.7 Buttons

| Role | Style | Where |
|---|---|---|
| Primary | Red fill | **One per page**: the "Next:" step, or "Download PDF" after the report exists |
| Secondary | Outline | Downloads (KML, Shapefile), "New random points", "Create again" |
| Tertiary | Text/link | Expanders |

Icons stay as they are (arrow for Next, download, refresh).

### D.8 Map presentation

| Element | Rule |
|---|---|
| Size | One height token (for example, 520 px at 1440 px width), sized to the map's computed height so there is no empty band |
| Layout | Map column 7 : panel 5 on every map page |
| Legend | Directly under the map, swatches drawn as they appear (line for boundary, ring for sample) |
| Zone boundary | White line at about 70% opacity with a 1-px dark edge, identical on every page and in the PDF |
| Labels | White rounded box with ink text (same as the PDF), placed in empty interior space; points get smaller boxed labels with an offset |
| Map hint | One line, 13 px, under the legend |
| Chart toolbar | Hidden |

### D.9 Charts (calendar)

| Element | Rule |
|---|---|
| Axis | Ends shortly after the last label; label room reserved in pixels |
| Row spacing | Capped |
| Legend items | Only for series that appear |
| Grid colour | Taken from `COLOR["grid"]` (now hard-coded `#ECECE8` in `altair_config`) |
| PDF figure | Same font sizes as the PDF body text |

### D.10 Page headers and footers

**Header (same on all six pages):**
- Row 1: page title (24 px) left; area selector right-aligned to the content edge, top-aligned.
- Row 2: one-sentence question (15 px, `text2`).
- Row 3: optional context chips that are *about the plan* ("Harvest start Mon Nov 23 · 3 zones") instead of today's date.
- Optionally, a quiet step indicator "Step 4 of 6".

**Footer:** unchanged wording, "Developed by Tedesco · Research prototype · Not an official UGA product", with the version (`v0.11.0`) shown separately on the right. In the sidebar the same line is set at 12 px.

---

## E. Recommended redesign direction

### E.1 What it should feel like

A quiet, paper-like field notebook, not a dashboard:
- off-white page, charcoal text, a lot of alignment and few boxes;
- colour reserved for data (yield blues, zone colours, amber waits) plus one red action per page;
- every page follows the same template, so after the first page the grower knows where to look.

### E.2 Page template, described in words

1. **Header row:** title and question on the left; Area 1 / Area 2 selector on the right edge, top-aligned. A small "Step 2 of 6" label above the title replaces the date chip.
2. **Summary strip:** 3–4 key numbers in one white card, all the same height. For pages without key numbers (Inspect, Reports), one short instruction line instead.
3. **Main body:**
   - Left (about 58%): the map, sized to the field, with the legend and hint directly under it.
   - Right (about 42%): the panel, either a table or cards with a short heading.
   - Below 1200 px the two stack.
4. **Detail section:** a full-width table, for example the zone summary, schedule or conditions.
5. **Explanations:** one or two expanders ("How the time is calculated").
6. **Next step:** a single red button on the left; secondary actions (downloads) above it as outlined buttons.
7. **Footer:** a thin rule, the attribution and the version.

### E.3 Concrete per-page layout

| Page | Layout |
|---|---|
| **Field overview** | Strip: area · average yield · total production. Directly under it, the note "Estimated yield at the field-inspection date. Not a final-yield forecast." Body: yield map on the left, class table on the right, plus one variability sentence. |
| **Define harvest zones** | Under the header, a zone-count choice (2 / 3 / 4) with the neutral selected style. Body: map with zone labels in white boxes carrying a zone-colour chip, and zone cards (yield, composition bar, harvest order number) on the right. Full-width zone summary table below. |
| **Inspect** | Instruction line: "Dig about 3 m of row at each point and grade the roots." Body: map with points on the left; point table and outlined download buttons on the right; samples toggle next to the legend. |
| **Harvest plan** | A light settings panel (four inputs in one row, 2 × 2 below 1200 px), with the kg sentence under it. Full-width schedule with an editable "Planned waiting period (days)" column and compact inputs. A result strip with four tiles, Expected completion emphasised. |
| **Harvest outlook** | The same map + calendar pairing as now, with a shared legend line under both. Then the condition table with the neutral selected style and the line explaining that condition affects only the growth estimate. |
| **Reports** | Left: the report card with a numbered list of seven sections and the facts (pages, area, zones, start date). Right: a thumbnail of page 1. One primary button that changes from "Create PDF" to "Download PDF". |

### E.4 What only grower testing can answer

These are hypotheses from the heuristic review. Watch 3–5 growers or Extension agents use the app without help, and note where they hesitate.

1. Do growers read the date chip as the harvest date? (G3)
2. Do they understand that "Define harvest zones" means *choose how many*? (Z4)
3. Do they look for a place to enter test-dig results after *Inspect*? (I4)
4. Do they find and understand the editable wait column? (P4)
5. Do they expect "Ready" or "Still growing" to change the harvest dates? (O8)
6. Is "Possible additional root growth" understood as illustrative, not promised?
7. Which number do they look for first on *Harvest plan*: completion date, days or boxes? This affects which metric to emphasise (P5).
8. Is 25-kg boxes the unit they think in, and is "boxes per person per day" the rate they know?
9. Is the six-step order natural, or would they go from *Field overview* straight to *Harvest plan*?

---

## F. Prioritised action plan

**Risk** means the chance of breaking something that works today:
- **Low:** CSS or wording only.
- **Medium:** component changes with tests to update.
- **High:** palette or structural changes that touch many files and the PDF.

None of these items change calculations, data or the science.

### F.1 Must fix before sharing with colleagues

| # | Item | Findings | Risk |
|---|---|---|---|
| 1 | Make the harvest-schedule grid and the crop-condition table work at 1024 px (minimum width with horizontal scroll, or stacked rows) | P1, O1 | Medium |
| 2 | Stop tables from clipping at narrow widths (horizontal scroll in table iframes; stack map/panel below 1200 px; narrower sidebar) | G1, F1, Z2, I6, P2 | Medium |
| 3 | Fix unit display in table headers (t/ha, t, ha, never upper-cased) | G5 | Low |
| 4 | Make legends match the map: white zone-boundary swatch, visible sample swatch, hide the wait legend item when there are no waits | I1, I2, O4 | Low |
| 5 | Resolve the Zone A / yield-blue collision (Option B, zone chips on map labels, is low risk; Option A, a new Zone A colour, is in F.2) | Z1 | Low (B) |
| 6 | Neutral selected style for segmented controls; red only for actions | G4, O2 | Low |
| 7 | Remove misleading cues: reword the "No test digs recorded yet" note; label or replace the date chip; add the one-line note that crop condition does not change dates | I4, G3, O8 | Low |
| 8 | Serve the Inter font locally so offline demonstrations look the same | G8 | Low |

### F.2 Recommended improvements

| # | Item | Findings | Risk |
|---|---|---|---|
| 9 | One header layout: area selector aligned to the right edge; consistent spacing; plan context chips | G2, O5 | Low |
| 10 | One caption style and one note style; move the data-basis note under the key numbers | G6, F5 | Low |
| 11 | Re-step the yield ramp so Low and Medium separate (same blue hue) | F2 | Medium (the PDF and tests use the ramp) |
| 12 | Plan results: four tiles, Expected completion emphasised; Workers moved to the subtitle | P5 | Low |
| 13 | Compact, baseline-aligned wait inputs with a "days" suffix; editable column cue; settings panel | P3, P4 | Medium |
| 14 | One primary button per page (downloads become secondary; Download becomes primary after the report exists) | I5, R2 | Low |
| 15 | Same map heights and column ratio on all map pages; legend directly under the map | F4, Z7 | Low |
| 16 | Remove duplicate numbers between zone cards and zone table | Z3 | Low |
| 17 | Reports page: page-1 thumbnail, report facts, numbered section list, friendlier filename | R1, R3, R4 | Medium |
| 18 | PDF pagination: reduce blank areas; drop the key/value table header and redundant row | D1, D2 | Medium |
| 19 | Point and zone label collision on Inspect; consistent boxed labels in app and PDF | I3, Z6 | Medium |
| 20 | Change Zone A to a non-blue colour, validated with the palette checker, applied to app, PDF and tests | Z1 (Option A) | High |

### F.3 Optional refinements for a later version

| # | Item | Findings | Risk |
|---|---|---|---|
| 21 | Step indicator ("Step 3 of 6") in the header or navigation | E.2 | Low |
| 22 | Brief "Plan updated" confirmation after settings change | G10 | Low |
| 23 | Hide chart action toolbars and the app menu during presentations | G9 | Low |
| 24 | Tighten the calendar axis and cap row spacing for 2 zones | O3, O7 | Low |
| 25 | Smaller sidebar attribution line | G7 | Low |
| 26 | Calendar labels "5-day wait" and PDF figure font sizes aligned to body text | D4 | Low |
| 27 | Consolidate the three table implementations into one specification (shared header, total and alignment rules), and the PDF into a documented print variant of the same tokens; embed Inter in the PDF | D.6, D3 | Medium |
| 28 | Consolidate the 17 font sizes and 34 margin values into the type and spacing tokens; move the remaining inline styles (27 in `pages_farmer.py`, 9 in `components.py`) into theme classes | D.2, D.3 | Medium |
| 29 | Symbols alongside crop-condition labels (○ ✓ ↗) | O2 | Low |
| 30 | Variability sentence on Field overview, built from existing class values | C.1 | Low |

---

## G. Screenshot gallery

All files are in `docs/ux_ui_audit/screenshots/`. The example PDF used for the review is `docs/ux_ui_audit/example_report_AREA_1_3zones.pdf`.

**Six pages, default state** (Area 1, 3 zones, 12 workers, 120 boxes per person per day, waits 0):

| Page | 1440 × 900 | 1024 × 768 |
|---|---|---|
| Field overview | `01_field_overview_1440x900_viewport.png`, `…_full.png` | `01_field_overview_1024x768_viewport.png`, `…_full.png` |
| Define harvest zones | `02_define_harvest_zones_1440x900_…` | `02_define_harvest_zones_1024x768_…` |
| Inspect | `03_inspect_1440x900_…` | `03_inspect_1024x768_…` |
| Harvest plan | `04_harvest_plan_1440x900_…` | `04_harvest_plan_1024x768_…` (schedule collapse, P1) |
| Harvest outlook | `05_harvest_outlook_1440x900_…` | `05_harvest_outlook_1024x768_…` (condition control clipped, O1) |
| Reports (after creating the PDF) | `06_reports_1440x900_…` | `06_reports_1024x768_…` |

**Other states (1440 × 900):**

| File | State |
|---|---|
| `state_field_overview_area2_…` | Area 2 |
| `state_zones_2_…`, `state_zones_4_…`, `state_zones_area2_4zones_…` | 2 and 4 zones, Area 2 |
| `state_inspect_with_samples_…` | source samples shown |
| `state_plan_2zones_…` | 2 zones, 14-day wait |
| `state_plan_4zones_…` | 4 zones, waits 3/7/0 |
| `state_plan_area2_60boxes_…` | Area 2, 60 boxes per person per day |
| `state_outlook_2zones_…` | 2 zones, 14-day wait |
| `state_outlook_4zones_…` | 4 zones, waits 3/7/0; conditions Not checked / Still growing / Ready / Still growing |
| `state_outlook_area2_4zones_…` | Area 2, 4 zones |
| `state_map_tooltip_1440x900.png` | map hover tooltip |
| `state_calendar_hover_toolbar_1440x900.png` | chart toolbar over the outlook text on hover (the calendar tooltip itself was not captured) |
| `state_keyboard_focus_1440x900.png` | keyboard focus visible on the area selector after tabbing |

**PDF:** `pdf_page1_US-letter_150dpi.png` … `pdf_page6_US-letter_150dpi.png`.

---

## H. Final recommendation

**The functionality and science are ready. The visual design is ready for a *guided* demonstration on a 1280-px-or-wider laptop or projector, but not yet for colleagues opening the app on their own devices.**

Complete the eight "Must fix" items (F.1) first:
- Items 1 and 2 are the only ones that actually block a task.
- The other six are low-risk changes to CSS, legends and wording that remove the cues most likely to need the demonstrator's explanation.

After that, the "Recommended" list (F.2) would make the app read as one consistent, professional system, without changing its identity, its palette meanings or any number it produces.

Before committing to the larger changes, a short session with 3–5 growers or Extension agents (E.4) is worth more than further heuristic review. This applies especially to the Zone A colour change, the restructuring of the plan settings and the Reports preview.
