# Bundled research data (v0.15.0; unchanged in v0.16.0)

Read by `harvestplanner/research.py` for the five *Growing season* pages. Read only.

**Source.** Saved outputs of `SweetPotato_NDVI_Reconstruction_v3.ipynb` (results package
`SweetPotato_NDVI_Results`, run 2026-11-21; v2 plus section C7), which reconstructs Tedesco, D., de Oliveira, M.F., dos Santos, A.F.,
Costa Silva, E.H., de Souza Rolim, G., Pereira da Silva, R. (2021). *Use of remote sensing to
characterize the phenological development and to predict sweet potato yield in two growing seasons.*
European Journal of Agronomy 129, 126337. https://doi.org/10.1016/j.eja.2021.126337

**Built with** `python tools/build_research_data.py <SweetPotato_NDVI_Results> --workbook original_image_dates_and_GDD.xlsx [--extra-grids SweetPotato_NDVI_grids/]`.
The script copies or reshapes saved tables only: no Earth Engine access, no model training, no
interpolation. Yield-map cell centres come from the envelopes stored in
`maps/sweetpotato_yield_maps.gpkg` (read with sqlite3). The full method, software versions and
settings are in `METHODS_AND_PROVENANCE.txt` (copied unchanged).

Labels used in the results: **REPRODUCED** (same data and method as the article), **RECONSTRUCTED**
(article method with new code and models: Sentinel-2 L1C NDVI from Earth Engine instead of SCP/QGIS,
Random Forest instead of H2O AutoML), **IMPROVED** (analyses beyond the article). The app shows the
Random Forest results as a reconstruction and the AutoML values only as published references.

| File | Contents | Origin in the results package |
|---|---|---|
| `acquisitions.csv` | 27 Sentinel-2 acquisitions (14 summer, 13 winter): recorded and granule dates, accumulated GDD (as published), date-conflict and before-planting flags, mean/SD/min/max NDVI of the sampling points, whole-field mean/min/max NDVI where a full-field grid was saved, cloud evidence (QA60 at points and pixels, s2cloudless, scene cloud %) | `tables/Table2_…`, `tables/Table4_…`, `checkpoints/grid/` |
| `ndvi_points.csv` | NDVI at the 223 sampling points (123 summer, 100 winter) for every acquisition, with measured yield (t/ha), UTM and lon/lat, cloud flags | `app_data/ndvi_point_database_tidy.csv` |
| `ndvi_grid.csv` | Full-field 10 m NDVI of all 27 dates (see below); QA60 and cloud-probability flags (kept, not masked) | `checkpoints/grid/*_img*.csv` (notebook v3, section C7) |
| `ndvi_grid_qc.csv` | Table C7: completeness, whole-field vs point means, point–cell agreement and cloud flags per map | `tables/TableC7_full_field_ndvi_maps.csv` |
| `yield_maps.csv` | Per 10 m cell: kriging yield and SD (the planner's default map), Random Forest yield of the selected model, mean and SD of the 20 RF models, NDVI of the reference date | `maps/sweetpotato_yield_maps.gpkg`, `app_data/map_ensemble_*.csv` |
| `gompertz_curves.csv`, `gompertz_params.csv`, `critical_points.csv` | Fitted Gompertz curves (reconstruction, sensitivity without winter image 12, curve from the published parameters), parameters with SE next to the article values, Dx/M/Dy | `app_data/gompertz_curves.csv`, `tables/Table5_…`, `tables/Table6_…` |
| `rf_all_repeats.csv` | Every Random Forest train/test split (20 per date): training CV, test MAE/RMSE/R², linear and field-average baselines | `app_data/rf_all_repeats.csv` |
| `rf_selected.csv`, `rf_errors.csv` | Selected model per date (lowest training CV MAE, the article's rule); median and quartiles of the test error and baselines | `app_data/rf_selected_by_image.csv`, `tables/TableC1_…` |
| `automl_original.csv` | Published H2O AutoML results (reference values) | `tables/Table7_…` |
| `final_comparison.csv`, `map_uncertainty.csv`, `yield_statistics.csv`, `field_qc.csv`, `issue_log.csv` | Comparison with the article, spread of the 20 RF maps, yield statistics, field-data checks, documented data issues | `tables/Table9_…`, `TableC5_…`, `Table1_…`, `Table0a_…`, `Table0_…` |
| `weather_station_days.csv` | The article's weather station on the 27 image days: daily mean air temperature (°C, mean of the hourly maxima and minima), the means of the hourly maxima and minima (not daily Tmax/Tmin), daily GDD (mean − 15 °C) and published accumulated GDD | workbook, sheet `GDD` (`datagrrow.xlsx` = `original_image_dates_and_GDD.xlsx`) |
| `cloud_sensitivity.csv`, `value_diagnostic.csv` | Growth-curve change when cloud-flagged points are left out; correlation of the original winter grid's `VALUE` layer with each winter NDVI image | `tables/TableC4_…`, `tables/TableC6_…` |
| `weather_nasa_power_daily.csv` (+ provenance and summary tables, when bundled) | NASA POWER daily T2M_MIN / T2M_MAX / T2M, rainfall and humidity at each field centre, a gridded estimate, not the article's station; independent GDD kept separate | notebook v4, section C8 (`SweetPotato_weather.zip`) |

**Checks made in v0.13.0** (see `tests/test_v0130.py`): research cells and the planner's 10 m cells
match one to one by cell centre (kriging values identical); the NDVI stored with each yield map equals
the full-field NDVI of its own acquisition; dates and GDD agree across files; the accuracy values shown
in the app equal the values recomputed from `rf_all_repeats.csv`.

**Full-field NDVI maps (all 27 dates).** The notebook v2 sampled the full 10 m grid only on the map
reference date (summer image 4) and, through the `VALUE` check, on all 13 winter images. Section C7 of
notebook v3 (run 2026-11-21 in the author's Earth Engine project) sampled every image of both areas with the same
function (`extract_grid_ndvi`), adding the other 13 summer maps. Checks (`ndvi_grid_qc.csv`, Table C7):
every map has all cells (1,603 / 1,614) and all valid; the 14 grids saved earlier are identical in the
new run; the NDVI of each sampling point equals that of the grid cell containing it (r = 1.00 on every
date); the summer maps have no cloud flags. The rerun reproduced every other result exactly (tables,
RF splits, Gompertz fits, yield maps: zero difference).

**Cloud flags (winter images 3, 4, 6).** QA60 marks them as cirrus (image 3: 822 of 1,614 pixels;
images 4 and 6: all pixels; 60 %, 90 % and 23 % of the scenes cloudy), but s2cloudless finds little
cloud over the field (median 2–5 %, no sampling point above 40 %) and the mean NDVI follows the
seasonal trend; leaving the flagged points out moves the winter M by −17 GDD. The original winter
`VALUE` layer correlates r = 0.97 with image 3. Decision: values kept (as in the article), marked
"Possible thin cloud" in the app.

**Area 2 planting date (corrected in v0.15.0).** The article gives 15 July 2018, but four winter images
(27 Jun – 12 Jul) already carry accumulated GDD. Working back from the first image with the station's
warmth on that day puts the start of accumulation in mid-June (about 19 June; the same check gives
about 1–2 February for summer, planted 2 February). The author confirmed **15 June 2018** (month typo in
the article). The app uses 15 June (`FIELD_INFO`) and keeps the published date (`PAPER_PLANTING`) for
reference; no published GDD value was changed.

**Known data issues (stated in the app, not corrected).** Winter image 12: recorded 9 Oct 2018 with
870 GDD, satellite scene from 10 Sep 2018; the published GDD is kept. The workbook has the weather
station only on the image days (no daily series). The article text gives the site longitude as
50°43′31″ W; the sampling-point coordinates and the article's Fig. 1 place the fields at about 50°26′ W.
