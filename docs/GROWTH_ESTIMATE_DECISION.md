# Growth estimate — review and decision (v0.10.0)

## What the code calculates (verified in `harvestplanner/sequence.py`)

For every 10 m map cell of a zone the farmer marks **Still growing**:

    possible additional root mass (kg) = 124.3 kg/ha/day × cell area (ha) × min(days in field, 21)

* **124.3 kg/ha/day** = 33 g storage root per plant per week (central value of Lowe & Wilson 1974,
  as summarised by Wilson 1982) × 10,670 plants per acre (lower plant-population example in UGA
  Extension Bulletin 1489) = 33 g × 26,365 plants/ha ÷ 7 days ÷ 1,000.
* **days in field** = calendar days from the plan start until that cell is dug (the same schedule
  as the harvest plan, including the farmer's waits).
* The zone value is the sum over its cells. *Ready* zones: 0. *Not checked*: nothing shown.
* The result is never added to production, boxes, person-days or harvesting time.

## Where the 21 days came from

It was introduced in v0.6.0 as an adjustable default ("growth counted for up to"). **No published
source gives 21 days**; the project code and notes contain no justification for that number. A
literature check found that sweet potato bulking rates vary with crop age, cultivar and season
(e.g. genotype-specific bulking curves, Bararyenya et al. 2020, Gates Open Research 3:83), so a
single average rate is only a reasonable description over a short period — but no source fixes how
short.

## Decision

* The adjustable slider is **removed** from the farmer interface.
* The 21 days is **kept as a fixed, short calculation horizon** named `GROWTH_HORIZON_DAYS` and
  documented in the code as a *project-selected computational limit, not a crop-growth threshold*.
  It prevents a single linear rate from being extrapolated over long waits.
* The interface and the PDF say so plainly ("a calculation horizon chosen for this project, not a
  biological limit"), and zones where part of the area waits longer than 21 days are marked
  ("first 21 days of waiting only" / "*" in the PDF). Waiting beyond the horizon is **not estimated**.
* Possible alternative for a later version: withhold the number entirely, or replace it with a
  field-calibrated estimate once repeated test digs exist for these fields.

Other limitations (unchanged and shown in "How this estimate is calculated"): the published rate may
be dry rather than fresh mass; cultivar, planting density, crop age and growth observations for
these fields are not available. The estimate is illustrative, not a measurement or validated
prediction.
