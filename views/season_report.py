"""Sweet Potato Growing Season Report (v0.17.0): a PDF of the five Growing season pages for one area.

Built with the same PDF builder as the Sweet Potato Harvest Plan (``harvestplanner.report.build_plan_report``: US
Letter, running header, numbered sections, "Page x of y" footer, tables and figures kept whole). The figures are
Matplotlib versions of the app's charts and maps, drawn from the same bundled data and colours; maps use the field's
own 10 m cells only (true proportions, no background imagery). Nothing here changes the harvest-planning report.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from harvestplanner import research as R  # noqa: E402

from . import theme as T  # noqa: E402
from .charts import _style  # noqa: E402
from .components import area_name  # noqa: E402
from .fieldmap import pdf_figure  # noqa: E402

ILL_DIR = Path(__file__).resolve().parents[1] / "static" / "illustrations"
SECTIONS = ["Field", "Weather", "Vegetation", "Crop growth", "Yield maps", "Data sources and limitations"]


def _p():
    from . import pages_research as P             # imported late: pages_research imports Streamlit page helpers
    return P


def _lc(s: str) -> str:
    s = str(s).rstrip(".")
    return s[:1].lower() + s[1:]


def esc(s) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _cells_with(c, f: str, values: pd.DataFrame, col: str) -> np.ndarray:
    """Values of ``col`` in the planner's cell order (research and planner 10 m cells match one to one by centre)."""
    cells = c.cells_blocks[f][["cx", "cy"]].round(1)
    v = values[["cx", "cy", col]].copy()
    v[["cx", "cy"]] = v[["cx", "cy"]].round(1)
    return cells.merge(v, on=["cx", "cy"], how="left")[col].to_numpy()


# --------------------------------------------------------------------------- numbers (also used by the tests)
def season_content(c, f: str) -> dict:
    """Every number the report states, from the bundled data (the same functions as the five pages)."""
    P = _p()
    info, g = R.FIELD_INFO[f], c.fields[f]
    w, ext = R.station_weather(f), R.external_daily_weather(f)
    a = R.acquisitions(f)
    ms = R.model_summary(f)
    ref = R.reference_image(f)
    r = R.acquisition(f, ref)
    ym = R.yield_map(f)
    cell_ha = g.cell_w * g.cell_h / 10000
    pts = R.sampling_points(f)
    cd = R.critical_dates(f).set_index("critical_point")
    first, peak, last = a.iloc[0], a.loc[a["ndvi_mean"].idxmax()], a.iloc[-1]
    return dict(
        field=f, area_ha=g.area_ha, info=info, days=(pd.Timestamp(info["harvest"]) - pd.Timestamp(info["planting"])).days,
        corrected=info["planting"] != R.PAPER_PLANTING[f], paper_planting=R.PAPER_PLANTING[f],
        weather=w, ext=ext, summary=P.weather_summary(f, w, ext),
        t_mean=None if ext is None else float(ext["tmean_c"].mean()),
        rain=None if ext is None else float(ext["rain_mm"].sum()),
        gdd_last=float(w["gdd_accum"].iloc[-1]), gdd_last_date=pd.Timestamp(w["date"].iloc[-1]),
        measured_mean=float(pts["yield_t_ha"].mean()), n_points=len(pts),
        acq=a, ref=ref, ref_row=r, ref_grid=R.ndvi_grid(f, ref), ref_points=R.ndvi_points(f, ref),
        ref_flag=R.quality_flag(f, ref), first=first, peak=peak, last=last,
        cd=cd, ms=ms, ym=ym,
        kriging_mean=float(ym["kriging_t_ha"].mean()), rf_mean=float(ym["rf_t_ha"].mean()),
        kriging_t=float(ym["kriging_t_ha"].sum() * cell_ha), rf_t=float(ym["rf_t_ha"].sum() * cell_ha),
        worse_than_baseline=ms["selected_test_mae"] > ms["selected_null_test_mae"])


# --------------------------------------------------------------------------- figures
def _month_axis(ax, info):
    lo = pd.Timestamp(info["planting"]) - pd.Timedelta(days=3)
    hi = pd.Timestamp(info["harvest"]) + pd.Timedelta(days=3)
    ax.set_xlim(lo, hi)
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))


def weather_figure(S: dict):
    """Temperature (NASA POWER band + mean), weekly rainfall (NASA POWER) and accumulated GDD (published)."""
    P = _p()
    info, w, ext = S["info"], S["weather"], S["ext"]
    fig, axs = plt.subplots(1, 3, figsize=(7.0, 2.15))
    for ax in axs:
        _style(ax)
        ax.tick_params(labelsize=7.5)
    ax = axs[0]
    if ext is not None:
        ax.fill_between(ext["date"], ext["tmin_c"], ext["tmax_c"], color=T.CERTAINTY_RAMP[0], lw=0)
        ax.plot(ext["date"], ext["tmean_c"], color=T.CERTAINTY_RAMP[3], lw=1.1)
    else:
        ax.plot(w["date"], w["t_mean_c"], "o", color=T.CERTAINTY_RAMP[3], ms=3)
    ax.set_ylim(0, 40)
    ax.set_title("Temperature (°C)", loc="left", fontsize=8.5, fontweight="bold")
    _month_axis(ax, info)
    ax = axs[1]
    if ext is not None:
        wk = P.weekly_rain(ext, info)
        for _, r in wk.iterrows():
            ax.bar(r["start"], r["rain"], width=r["days"] - 0.8, align="edge", color=T.RAIN_COLOR, lw=0)
    ax.set_title("Weekly rainfall (mm)", loc="left", fontsize=8.5, fontweight="bold")
    _month_axis(ax, info)
    ax = axs[2]
    cols = [P.PHASE[P.phase_of(v)]["strip"] for v in w["gdd_accum"]]
    ax.bar(w["date"], w["gdd_accum"], width=2.6, color=cols, lw=0)
    ax.annotate(f"{w['gdd_accum'].iloc[-1]:,.0f}", (w["date"].iloc[-1], w["gdd_accum"].iloc[-1]), xytext=(0, 3),
                textcoords="offset points", ha="right", fontsize=7, color=T.COLOR["text2"], fontweight="bold")
    ax.set_ylim(0, 1200)
    ax.set_title("Accumulated GDD (base 15 °C)", loc="left", fontsize=8.5, fontweight="bold")
    _month_axis(ax, info)
    fig.tight_layout(w_pad=1.2)
    return fig


def ndvi_series_figure(S: dict):
    a, ref = S["acq"], S["ref"]
    fig, ax = plt.subplots(figsize=(3.4, 2.3))
    _style(ax)
    ax.tick_params(labelsize=7.5)
    ax.plot(a["excel_date"], a["ndvi_mean"], "-", color=T.NDVI_RAMP[4], lw=1.4, zorder=2)
    ax.plot(a["excel_date"], a["ndvi_mean"], "o", color=T.NDVI_RAMP[5], ms=3.6, mec="white", mew=0.6, zorder=3,
            label="Sampling-point average")
    fm = a[a["has_ndvi_grid"]]
    ax.plot(fm["excel_date"], fm["field_ndvi_mean"], "o", mfc="none", mec=T.COLOR["text"], ms=5.5, mew=0.8, zorder=3,
            label="Whole-field average")
    s = a[a["image_number"] == ref]
    ax.plot(s["excel_date"], s["ndvi_mean"], "o", mfc="none", mec=T.COLOR["accent"], ms=10, mew=1.5, zorder=4,
            label="Image shown on the map")
    ax.set_ylim(0, 0.9)
    ax.set_ylabel("Average NDVI", fontsize=7.5, color=T.COLOR["text2"])
    _month_axis(ax, S["info"])
    ax.legend(frameon=False, fontsize=6.3, loc="lower right", handlelength=1.0, borderaxespad=0.2)
    fig.tight_layout()
    return fig


def growth_figure(S: dict):
    """Average NDVI of each image against accumulated GDD, the reconstructed Gompertz curve, phases, Dx / M / Dy."""
    P = _p()
    f, a = S["field"], S["acq"]
    cur, cp = R.growth_curve(f), R.critical_points(f)
    xmax = 1150
    fig, ax = plt.subplots(figsize=(6.6, 2.7))
    _style(ax, "both")
    ax.tick_params(labelsize=7.5)
    for k, v in P.PHASE.items():
        hi = v["hi"] or xmax
        ax.axvspan(v["lo"], hi, color=v["tint"], lw=0, zorder=0)
        ax.axvspan(v["lo"], hi, ymin=0.965, ymax=1.0, color=v["strip"], lw=0, zorder=1)
        ax.text((v["lo"] + hi) / 2, 0.86, k, ha="center", va="center", fontsize=7.5, color=T.COLOR["text3"],
                fontweight="bold")
    cc = cur[cur["gdd"] <= xmax]
    ax.plot(cc["gdd"], cc["ndvi"], color=T.NDVI_RAMP[4], lw=1.8, zorder=3, label="Fitted growth curve (Gompertz)")
    ok = a[~a["date_conflict"]]
    ax.plot(ok["gdd"], ok["ndvi_mean"], "o", color=T.COLOR["text"], ms=4, mec="white", mew=0.7, zorder=4,
            label="Average NDVI of one image")
    if a["date_conflict"].any():
        bad = a[a["date_conflict"]]
        ax.plot(bad["gdd"], bad["ndvi_mean"], "o", mfc="white", mec=T.COLOR["text"], ms=4.5, mew=1.0, zorder=4,
                label="Image with a date conflict")
    for k, mk in {"Dx": "D", "M": "s", "Dy": "^"}.items():
        r = cp[cp["critical_point"] == k].iloc[0]
        ax.plot(r["gdd_reconstructed"], r["ndvi_reconstructed"], mk, color=T.COLOR["accent"], ms=6, mec="white",
                mew=0.8, zorder=5)
        ax.annotate(k, (r["gdd_reconstructed"], r["ndvi_reconstructed"]), xytext=(6, -10), textcoords="offset points",
                    fontsize=7.5, fontweight="bold", color=T.COLOR["accent"], zorder=6)
    ax.set_xlim(0, xmax)
    ax.set_ylim(0, 0.95)
    ax.set_xlabel("Accumulated GDD", fontsize=7.5, color=T.COLOR["text2"])
    ax.set_ylabel("NDVI", fontsize=7.5, color=T.COLOR["text2"])
    ax.legend(frameon=False, fontsize=6.5, loc="lower right", handlelength=1.2, borderaxespad=0.3)
    fig.tight_layout()
    return fig


def illustration_figure(name: str):
    img = plt.imread(str(ILL_DIR / f"{name}.png"))
    h, w = img.shape[:2]
    fig = plt.figure(figsize=(2.2, 2.2 * h / w))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(img)
    ax.set_axis_off()
    return fig


def legend_figure(items, width_in: float = 6.8):
    """A legend on its own (shared by two maps printed side by side)."""
    from matplotlib.patches import Patch
    fig = plt.figure(figsize=(width_in, 0.28))
    fig.legend(handles=[Patch(facecolor=c, edgecolor=T.COLOR["border_strong"], linewidth=0.4, label=l)
                        for l, c in items], loc="center", ncol=len(items), frameon=False, fontsize=7.5,
               handlelength=1.1, handleheight=0.9, columnspacing=1.4)
    return fig


# --------------------------------------------------------------------------- the report
def season_pdf(c, f: str) -> bytes:
    from harvestplanner import __version__
    from harvestplanner.report import build_plan_report
    P = _p()
    S = season_content(c, f)
    info, ms, cd, r = S["info"], S["ms"], S["cd"], S["ref_row"]
    day, short = P.day, P.short
    season = f"{info['season_word'].capitalize()} {info['year']}"
    planting = day(info["planting"]) + (" (corrected)" if S["corrected"] else "")

    # 1 · field
    field_rows = [["Location", f"{R.SITE['place'].split(' (')[0]}, {R.SITE['state']}, {R.SITE['country']}"],
                  ["Season", f"{season} · {S['days']} days"], ["Planting date", planting],
                  ["Harvest date", day(info["harvest"])], ["Field area", f"{S['area_ha']:,.2f} ha"],
                  ["Crop", "Sweet potato"], ["Cultivar", R.SITE["cultivar"]],
                  ["Planting", R.SITE_DETAILS["planting_material"]], ["Spacing", R.SITE_DETAILS["spacing"]],
                  ["Irrigation", R.SITE_DETAILS["irrigation"]], ["Climate", R.SITE_DETAILS["climate"]]]
    field_map = pdf_figure(c, f, [T.FIELD_FILL["selected"]] * len(c.cells_blocks[f]), show_blocks=False,
                           legend_items=[("Field boundary", T.COLOR["field_line"], "line")], width_in=3.3,
                           max_h_in=3.0)

    # 3 · vegetation: the image used by the satellite yield model (map B)
    grid = S["ref_grid"]
    k = P.ndvi_class(_cells_with(c, f, grid, "ndvi"))
    ndvi_map = pdf_figure(c, f, [T.NDVI_CLASS_COLORS[int(i)] for i in k], show_blocks=False,
                          legend_items=[(l, col) for l, col in zip(T.NDVI_CLASS_LABELS, T.NDVI_CLASS_COLORS)],
                          width_in=3.3, max_h_in=2.6)
    flag = S["ref_flag"]
    veg_rows = [["Image date", day(r["excel_date"])], ["Accumulated GDD", f"{r['gdd']:,.0f}"],
                ["Growth phase", P.phase_of(r["gdd"])],
                ["Whole-field average NDVI", f"{r['field_ndvi_mean']:.2f} (range {r['field_ndvi_min']:.2f} – "
                                             f"{r['field_ndvi_max']:.2f})"],
                ["Sampling-point average NDVI", f"{r['ndvi_mean']:.2f} ({int(r['n_valid'])} points)"],
                ["Image quality", "Possible thin cloud (values kept)" if flag else "No cloud flag over the field"]]
    fp, pk, ls = S["first"], S["peak"], S["last"]

    # 4 · crop growth
    cp_rows = []
    for key, meaning in P.CP_MEANING.items():
        x = cd.loc[key]
        if pd.notna(x["date"]):
            cp_rows.append([key, meaning, f"{x['gdd']:,.0f}", f"≈ {day(x['date'])}",
                            f"≈ {int(x['days_after_planting'])}", f"{short(x['date_before'])} – {short(x['date_after'])}"])
        else:
            cp_rows.append([key, meaning, f"{x['gdd']:,.0f}", "not reliably determined", "–", esc(x["reason"])])

    # 5 · yield maps (same five t/ha classes on both maps)
    ym = S["ym"]
    ka, kb = _cells_with(c, f, ym, "kriging_t_ha"), _cells_with(c, f, ym, "rf_t_ha")
    present = sorted(set(P.yield_class(ka)) | set(P.yield_class(kb)))
    map_a = pdf_figure(c, f, P.yield_colors(ka), show_blocks=False, width_in=3.3, max_h_in=2.7)
    map_b = pdf_figure(c, f, P.yield_colors(kb), show_blocks=False, width_in=3.3, max_h_in=2.7)
    leg = legend_figure([(f"{P.YIELD_LABELS[i]} t/ha", T.YIELD_RAMP[i]) for i in present])
    worse = S["worse_than_baseline"]
    acc = (f"For {area_name(f)} the satellite model's error on held-out test points ({ms['selected_test_mae']:.1f} "
           f"t/ha) was <b>worse than simply using the field average</b> ({ms['selected_null_test_mae']:.1f} t/ha): "
           "map B is not a reliable estimate for this field." if worse else
           f"For {area_name(f)} the satellite model's error on held-out test points ({ms['selected_test_mae']:.1f} "
           f"t/ha) was lower than using the field average ({ms['selected_null_test_mae']:.1f} t/ha).")

    items = [
        ("sec", "Field"),
        ("tablefig", dict(head=None, align=["l", "l"], widths_in=[1.25, 2.2], rows=field_rows), field_map, 3.3, 3.0,
         f"Field boundary of {esc(area_name(f))} drawn from the study's 10 m map cells (true proportions, north up, "
         "100 m scale bar)."),
        ("p", f"Two commercial sweet potato fields near Herculândia were followed in 2018, one in summer (Area 1) and "
              f"one in winter (Area 2), both managed the same way. Sentinel-2 satellite images tracked the crop canopy "
              f"through each season, and roots dug and weighed at {S['n_points']} sampling points at harvest measured "
              f"the yield."),
        ("sec", "Weather"),
        ("fig", weather_figure(S), 7.0, 2.4,
         "Temperature (band: daily minimum–maximum; line: daily mean) and rainfall: NASA POWER daily estimates for "
         "the field location (a gridded model estimate, not the study's weather station). Accumulated GDD: published "
         "values from the study's weather station on each satellite date, coloured by growth phase."),
        ("bullets", [f"<b>{esc(lab)}: {esc(v)}.</b> {esc(sub)}" for lab, v, sub, _ in S["summary"]]),
        ("sec", "Vegetation"),
        ("figrow", [(ndvi_map, 3.3, 2.6), (ndvi_series_figure(S), 3.4, 2.4)],
         f"Left: NDVI on {short(r['excel_date'])} in fixed 0.2-wide classes (the app's Classes view). Right: average "
         "NDVI of every image in the season; the circled image is the one on the map."),
        ("table", dict(head=None, align=["l", "l"], widths_in=[2.0, 4.0], rows=veg_rows),
         f"Why this image: it is the Sentinel-2 image used by the satellite yield model (map B in section 5) — "
         f"{short(r['excel_date'])}, about {r['gdd']:,.0f} GDD."),
        ("p", f"<b>Vegetation development.</b> The average NDVI of the sampling points rose from {fp['ndvi_mean']:.2f} "
              f"on {short(fp['excel_date'])} to a peak of {pk['ndvi_mean']:.2f} on {short(pk['excel_date'])} and was "
              f"{ls['ndvi_mean']:.2f} on the last image ({short(ls['excel_date'])}). NDVI measures the canopy of "
              "leaves and vines; it does not see the roots."),
        ("sec", "Crop growth"),
        ("fig", growth_figure(S), 6.6, 2.8,
         "Average NDVI of each image against accumulated GDD with the reconstructed Gompertz growth curve. Phases from "
         "this study: Initial below 200 GDD, Growth 200–500 GDD, Stabilization above 500 GDD. The curve describes the "
         "canopy, not the roots, and is not the yield model."),
        ("table", dict(head=["Point", "Meaning", "GDD", "Estimated date", "Days after planting", "Images either side"],
                       align=["l", "l", "r", "l", "r", "l"], widths_in=[0.5, 1.75, 0.55, 1.15, 1.05, 2.0],
                       rows=cp_rows),
         f"Dates are interpolated between the two satellite images either side. Planting: {planting}"
         + (f"; the article gives {day(S['paper_planting'])} (month typo confirmed by the author)." if S["corrected"]
            else ".")),
        ("figrow", [(illustration_figure("phase_initial"), 2.2, 1.6), (illustration_figure("phase_growth"), 2.2, 1.6),
                    (illustration_figure("phase_stabilization"), 2.2, 1.6)],
         "Growth phases: initial, growth, stabilization. Educational illustrations, not photographs of the 2018 "
         "fields; the roots are drawn only to show where the crop is formed, not measured root stages."),
        ("sec", "Yield maps"),
        ("figrow", [(map_a, 3.3, 2.7), (map_b, 3.3, 2.7)], None),
        ("fig", legend_figure([(f"{P.YIELD_LABELS[i]} t/ha", T.YIELD_RAMP[i]) for i in present]), 6.8, 0.3,
         "Left: map A, from field samples — interpolated (kriging) from root yield measured at harvest. Right: map B, "
         "from satellite NDVI — estimated by the reconstructed Random Forest model from the image in section 3. Same "
         "yield classes and colours on both maps."),
        ("table", dict(head=["", "Map A · from field samples", "Map B · from satellite NDVI"], align=["l", "r", "r"],
                       widths_in=[2.6, 2.2, 2.2], rows=[
                           ["Estimated average yield", f"{S['kriging_mean']:.1f} t/ha", f"{S['rf_mean']:.1f} t/ha"],
                           ["Estimated total production", f"{S['kriging_t']:,.1f} t", f"{S['rf_t']:,.1f} t"],
                           ["Measured mean at the sampling points", f"{S['measured_mean']:.1f} t/ha "
                                                                    f"({S['n_points']} points)", "–"],
                           ["Error on held-out test points (MAE)", "–",
                            f"{ms['selected_test_mae']:.1f} t/ha ({ms['n_test']} points)"],
                           ["Field-average baseline (MAE)", "–", f"{ms['selected_null_test_mae']:.1f} t/ha"],
                           ["Published AutoML result, same date", "–",
                            f"{ms['automl_test_mae']:.2f} t/ha ({esc(ms['automl_algorithm'])}; Tedesco et al. 2021)"]]),
         "MAE: average gap between estimated and measured yield at points the model did not see. The published AutoML "
         "value is the article's model, shown for reference; map B is a new reconstruction (Random Forest), not the "
         "published model."),
        ("note", acc + " Both maps describe 2018 only; they are not validated predictions for other fields or "
                       "seasons."),
        ("sec", "Data sources and limitations"),
        ("bullets", [
            f"<b>Scientific reference.</b> {esc(R.CITATION)} <a href='{R.DOI}' color='{T.COLOR["accent"]}'>doi:10.1016/j.eja.2021.126337</a>",
            "<b>Original experimental data.</b> Field boundaries, planting and harvest dates, management and the root "
            "yields measured at harvest at the sampling points; published accumulated GDD from the study's weather "
            "station (recorded on the satellite-image days only).",
            "<b>Sentinel-2 imagery.</b> NDVI of every image, reconstructed with the article's method (10 m cells). "
            "Some winter images carry a possible thin-cloud flag; their values were kept, as in the article.",
            "<b>NASA POWER weather.</b> Daily temperature and rainfall for the field location: a gridded estimate "
            "(about 50 km), not the study's station; it does not change the published GDD.",
            "<b>Reconstructed models.</b> The growth curve and map B are new reconstructions of the article's methods "
            "(Gompertz curve; Random Forest instead of the published H2O AutoML).",
            "<b>Area 2 planting date.</b> The article gives Jul 15, 2018; the author confirmed Jun 15, 2018 (month "
            "typo), which the satellite-image GDD support. Published GDD values are unchanged.",
            "<b>Model validation.</b> Map B errors are measured on held-out points of the same field and season. "
            + ("For Area 2 the model did worse than the field average." if worse else
               "Single estimates can be further off than the average error."),
            "<b>Use.</b> Two historical fields from 2018: a research demonstration, not validated predictions for "
            "other farms or seasons. The application uses these maps to demonstrate a hypothetical harvest-planning "
            "workflow; in an actual season, yield estimates and pre-harvest inspections would be needed before "
            "making operational decisions."]),
    ]
    tiles = [("Field area", f"{S['area_ha']:,.2f} ha", f"{season} · {S['days']} days"),
             ("Planting date", day(info["planting"]), "author's correction of the article's Jul 15"
              if S["corrected"] else "as published"),
             ("Harvest date", day(info["harvest"]), "roots sampled at harvest"),
             ("Cultivar", R.SITE["cultivar"], "sweet potato"),
             ("Average temperature", "–" if S["t_mean"] is None else f"{S['t_mean']:.1f} °C", "NASA POWER estimate"),
             ("Total rainfall", "–" if S["rain"] is None else f"{S['rain']:,.0f} mm", "NASA POWER estimate"),
             ("Accumulated GDD", f"{S['gdd_last']:,.0f}", f"published · last image, {short(S['gdd_last_date'])}"),
             ("Mean measured yield", f"{S['measured_mean']:.1f} t/ha", f"{S['n_points']} sampling points at harvest"),
             ("Satellite image for map B", short(r["excel_date"]), f"about {r['gdd']:,.0f} GDD")]
    meta = {"title": "Sweet Potato Growing Season Report", "area": f"{area_name(f)} — {season}",
            "generated": pd.Timestamp.today(), "version": __version__, "subject": "Growing season",
            "start": "Historical research demonstration (Tedesco et al. 2021)",
            "summary_note": "Historical data from 2018. Temperature and rainfall are NASA POWER estimates; accumulated "
                            "GDD are the study's published values."}
    return build_plan_report(meta, tiles, items)


def season_report_name(f: str) -> str:
    i = R.FIELD_INFO[f]
    return f"Sweet-Potato-Growing-Season_{area_name(f).replace(' ', '-')}_{i['season_word'].capitalize()}-{i['year']}.pdf"
