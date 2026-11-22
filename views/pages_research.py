"""Growing season pages (v0.16.0): what happened in the two 2018 research fields of Tedesco et al. (2021).

Five pages shown before the harvest-planning workflow, built only from the v0.12.0 design system (header, cards,
field maps, legends, captions, notes, charts and the "Next:" button):

    Field -> Weather -> Vegetation -> Crop growth -> Yield maps -> (Harvest planning) Field overview

Data come from ``harvestplanner.research`` (saved outputs of the reconstruction notebook and the article's workbook);
nothing is fitted, trained or interpolated here. Vocabulary kept apart: measured root yield (samples dug at
harvest), yield interpolated from those samples (kriging), satellite NDVI (canopy), yield estimated from NDVI
(reconstructed Random Forest) and the published H2O AutoML results.
"""
from __future__ import annotations

import base64
from pathlib import Path

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from harvestplanner import research as R

from . import interactive as IX
from . import theme as T
from .components import area_name, caption, esc, header, keynums, legend, md, note, section, split, tiles
from .nav import ctx
from .pages_farmer import area, go, map_hint
from .state import S

NEXT = ":material/arrow_forward:"
YIELD_BINS = [0, 15, 25, 35, 45, np.inf]                      # t/ha; the five classes listed in the article's methods
YIELD_LABELS = ["Below 15", "15–25", "25–35", "35–45", "45 and above"]
# Growth phases: the colours of the article's Fig. 4 (pale yellow, light green, dark green), muted for the app.
PHASE = {"Initial": dict(lo=0, hi=200, rng="Below 200 GDD"), "Growth": dict(lo=200, hi=500, rng="200 – 500 GDD"),
         "Stabilization": dict(lo=500, hi=None, rng="Above 500 GDD")}
for _k, (_strip, _tint) in T.PHASE_COLORS.items():
    PHASE[_k].update(strip=_strip, tint=_tint)
WARM = T.CERTAINTY_RAMP                                       # warm sequential ramp for temperature and GDD
SOURCE_LABEL = {"kriging": "From field samples", "ndvi_rf": "From satellite NDVI"}


# --------------------------------------------------------------------------- shared helpers
def season_label(f: str) -> str:
    i = R.FIELD_INFO[f]
    return f"{area_name(f)} · {i['season_word']} {i['year']}"


def day(d) -> str:
    return f"{pd.Timestamp(d):%b %d, %Y}"


def short(d) -> str:
    return f"{pd.Timestamp(d):%b %d}"


def ndvi_color(v: float, lo: float, hi: float) -> str:
    """One NDVI colour scale (``theme.NDVI_RAMP``) for every date and both fields."""
    if v is None or not np.isfinite(v):
        return T.COLOR["border_strong"]
    t = min(max((float(v) - lo) / (hi - lo), 0.0), 1.0) * (len(T.NDVI_RAMP) - 1)
    i = min(int(t), len(T.NDVI_RAMP) - 2)
    a, b = T.hex_rgb(T.NDVI_RAMP[i], 255)[:3], T.hex_rgb(T.NDVI_RAMP[i + 1], 255)[:3]
    w = t - i
    return "#{:02x}{:02x}{:02x}".format(*[int(round(x + (y - x) * w)) for x, y in zip(a, b)])


def ndvi_legend(lo: float, hi: float) -> tuple:
    stops = ",".join(T.NDVI_RAMP)
    return (f"NDVI {lo:.2f} · sparse canopy|{hi:.2f} · dense canopy", f"ramp:linear-gradient(90deg,{stops})")


def yield_class(v) -> np.ndarray:
    return np.digitize(np.asarray(v, float), YIELD_BINS[1:-1])       # 0..4


def yield_colors(v) -> list:
    return [T.YIELD_RAMP[int(k)] for k in yield_class(v)]


def _field_map(f: str, cells: pd.DataFrame, colors: list, tips: list, zones: bool = False, labels=None,
               samples: pd.DataFrame = None, key: str = None, extra_layers: list = None, width_px: int = 560,
               height: int = None):
    """A field map in the v0.12.0 style (offline Vega-Lite, true proportions, hover, pan/zoom)."""
    g = ctx().fields[f]
    if "ix" not in cells:                                   # grid indices from one origin (boundaries need them)
        cells = cells.copy()
        cells["ix"] = np.rint((cells["cx"] - cells["cx"].min()) / g.cell_w).astype(int)
        cells["iy"] = np.rint((cells["cy"] - cells["cy"].min()) / g.cell_h).astype(int)
    spec = IX.map_spec(cells, g.cell_w, g.cell_h, colors, tips, zones=zones, labels=labels, samples=samples,
                       max_h=height or T.MAP_H, width_px=width_px)
    if extra_layers:
        X, Y = spec["layer"][0]["encoding"]["x"], spec["layer"][0]["encoding"]["y"]
        for L in extra_layers:
            L["encoding"] = {"x": X, "y": Y, **L.get("encoding", {})}
            spec["layer"].append(L)
    IX.show_vmap(spec, key=key)
    return spec


def sample_records(f: str) -> pd.DataFrame:
    """Measured-yield sampling points as map records (white circle with a dark ring, as on the Inspect page)."""
    p = R.sampling_points(f)
    return pd.DataFrame([{"x": float(r.x), "y": float(r.y), "t": f"Sampling point {int(r.sample_id)}",
                          "a": f"Measured root yield {r.yield_t_ha:,.1f} t/ha",
                          "b": "Roots dug and weighed at harvest (about 3 m²)", "c": "", "d": "", "e": ""}
                         for r in p.itertuples()])


def info_rows(rows: list) -> str:
    """A compact label | value list inside a card (divs, so no table chrome)."""
    out = []
    for n, (k, v) in enumerate(rows):
        line = "" if n == len(rows) - 1 else "border-bottom:1px solid var(--border);"
        out.append(f"<div style='display:grid;grid-template-columns:118px 1fr;gap:12px;padding:8px 0;{line}'>"
                   f"<div style='color:var(--text3);font-size:13px;padding-top:2px'>{esc(k)}</div>"
                   f"<div style='font-size:15px;color:var(--text);font-variant-numeric:tabular-nums'>{v}</div></div>")
    return "".join(out)


def phase_chip(name: str) -> str:
    p = PHASE[name]
    return (f"<span style='display:inline-flex;align-items:center;gap:6px'><i style='display:inline-block;width:12px;"
            f"height:12px;border-radius:3px;background:{p['strip']}'></i>{esc(name)}</span>")


def phase_of(gdd: float) -> str:
    return R.phase_of(gdd)


# --------------------------------------------------------------------------- 1 · Field
def planting_text(f: str) -> str:
    d = day(R.FIELD_INFO[f]["planting"])
    if R.FIELD_INFO[f]["planting"] != R.PAPER_PLANTING[f]:
        return (f"{d} <span class='hp-cap' title='The article gives {day(R.PAPER_PLANTING[f])}; corrected by the "
                f"author (month typo).'>· corrected</span>")
    return d


def location():
    c = ctx()
    f = area(c)
    info, g = R.FIELD_INFO[f], c.fields[f]
    header(c, "Field", "Which field are we looking at?")
    left, right = split("location")
    with left:
        section(season_label(f))
        cells = g.cells[["cx", "cy"]].copy()
        cells["block"] = f
        tips = [IX._tip(t=season_label(f), a=f"{g.area_ha:,.2f} ha", b=f"Planted {day(info['planting'])}",
                        c=f"Harvested {day(info['harvest'])}")] * len(cells)
        _field_map(f, cells, [T.FIELD_FILL["selected"]] * len(cells), tips, zones=True, key=f"map_field_{f}")
        legend([(season_label(f), T.FIELD_FILL["selected"]), ("Field boundary", T.COLOR["field_line"], "line")],
               tight=True)
        md(map_hint())
    with right:
        section("Field information")
        days = (pd.Timestamp(info["harvest"]) - pd.Timestamp(info["planting"])).days
        md("<div class='hp-card' style='padding:8px 20px'>" + info_rows([
            ("Location", f"{R.SITE['place'].split(' (')[0]}, {R.SITE['state']}, {R.SITE['country']}"),
            ("Season", f"{info['season_word'].capitalize()} {info['year']} · {days} days"),
            ("Planting date", planting_text(f)),
            ("Harvest date", day(info["harvest"])),
            ("Field area", f"{g.area_ha:,.2f} ha"),
            ("Crop", "Sweet potato"),
            ("Cultivar", R.SITE["cultivar"]),
            ("Planting", R.SITE_DETAILS["planting_material"]),
            ("Spacing", R.SITE_DETAILS["spacing"]),
            ("Irrigation", R.SITE_DETAILS["irrigation"]),
            ("Climate", R.SITE_DETAILS["climate"]),
        ]) + "</div>")
    with st.expander("About the experiment"):
        md("<div style='font-size:14.5px;color:var(--text2);line-height:1.6;margin-bottom:6px'>"
           "Two commercial sweet potato fields were followed in 2018, one in summer (Area 1) and one in winter "
           "(Area 2). Satellite images tracked the crop canopy through each season, and roots dug and weighed at "
           "sampling points at harvest measured the yield.</div>")
        md("<div class='hp-card' style='padding:4px 20px'>" + info_rows([
            ("Soil preparation", R.SITE_DETAILS["soil_prep"]),
            ("Fertilizer", R.SITE_DETAILS["fertilization"]),
            ("Irrigation", R.SITE_DETAILS["irrigation_schedule"]),
            ("Yield sampling", f"{info['n_points']} points, about {info['spacing_m']} m apart, dug at harvest "
                               "(about 3 m² each)"),
        ]) + "</div>")
        caption(f"Both fields were managed the same way. Source: {esc(R.CITATION)} "
                f"<a href='{R.DOI}' target='_blank'>doi:10.1016/j.eja.2021.126337</a>")
    with st.expander("Notes on the data"):
        v = R.nasa_vs_station("AREA_2")
        nasa = (f" NASA POWER weather counted from Jun 15 gives {v['first_nasa']:.0f} GDD by Jun 27, against "
                f"{v['first_published']:.0f} published." if v and "first_nasa" in v else "")
        md("<ul style='font-size:14px;color:var(--text2);line-height:1.6;margin:0;padding-left:20px'>"
           f"<li><b>Field area</b> is measured on the 10 m map grid ({c.fields['AREA_1'].area_ha:.2f} and "
           f"{c.fields['AREA_2'].area_ha:.2f} ha); the article reports {R.FIELD_INFO['AREA_1']['paper_area_ha']} and "
           f"{R.FIELD_INFO['AREA_2']['paper_area_ha']} ha. No surveyed boundary was supplied.</li>"
           f"<li><b>Area 2 planting date.</b> The article gives {day(R.PAPER_PLANTING['AREA_2'])}, but four "
           "satellite images from Jun 27 to Jul 12 already carry accumulated GDD. Working back from the first image "
           f"puts the start in mid-June (about {short(R.gdd_start_estimate('AREA_2'))}; the same check gives "
           f"{short(R.gdd_start_estimate('AREA_1'))} for Area 1, planted Feb 02).{nasa} The author confirmed "
           f"{day(R.FIELD_INFO['AREA_2']['planting'])} (month typo in the article). Published GDD values are "
           "unchanged.</li>"
           "<li><b>Location.</b> The article text gives 50°43′31″ W, 22°02′39″ S; the sampling-point coordinates and "
           "the article's Fig. 1 place the fields at about 50°26′ W, 22°01′ S (Herculândia, Tupã region). The map "
           "uses the sampling-point coordinates.</li></ul>")
    go("Next: weather", "weather", "go_location", icon=NEXT)


# --------------------------------------------------------------------------- 2 · Weather
CHART_H = 220                                                 # the three weather charts share one height


def _chart_head(title: str, sub: str) -> None:
    """Title + one-line subtitle above a small chart (same height in every column, so the charts line up)."""
    md(f"<div style='font-size:16px;font-weight:650;line-height:1.3;margin:4px 0 0'>{esc(title)}</div>"
       f"<div class='hp-cap' style='white-space:nowrap;overflow:hidden;text-overflow:ellipsis'>{sub}</div>")


def weather():
    c = ctx()
    f = area(c)
    info = R.FIELD_INFO[f]
    w = R.station_weather(f)
    ext = R.external_daily_weather(f)
    header(c, "Weather", "What was the weather like during the season?")
    cols = split("weather", [1, 1, 1], gap="medium")
    with cols[0]:
        if ext is not None:
            _chart_head("Temperature", "Daily range and mean (°C)")
            IX.vchart(temperature_chart(w, ext, info), key=f"temp_chart_{f}")
            legend([("Daily min–max", WARM[0]), ("Daily mean", WARM[3], "thin")], tight=True)
        else:
            _chart_head("Temperature", f"Daily mean on the {len(w)} recorded days (°C)")
            IX.vchart(temperature_chart(w, ext, info), key=f"temp_chart_{f}")
            legend([("Station daily mean", WARM[3], "dot")], tight=True)
    with cols[1]:
        _chart_head("Rainfall", "Weekly totals (mm)")
        if ext is not None:
            IX.vchart(rain_chart(ext, info), key=f"rain_chart_{f}")
        else:
            md(f"<div class='hp-card' style='height:{CHART_H}px;display:flex;align-items:center;justify-content:center;"
               "text-align:center;color:var(--text3);font-size:14px'>No daily rainfall data for this field.</div>")
    with cols[2]:
        _chart_head("Accumulated GDD", "Growing degree days, base 15 °C")
        IX.vchart(gdd_chart(w, info), key=f"gdd_chart_{f}")
        legend([(k, PHASE[k]["strip"]) for k in PHASE], tight=True)
    caption(("Temperature and rainfall: NASA POWER, a satellite and model-based estimate for the field location "
             "(not the study's weather station). " if ext is not None else
             f"Only {len(w)} days are recorded in the study's workbook (the satellite-image days). ")
            + "GDD: published values from the study's weather station, on each satellite date.")
    section("Season summary")
    md("<div class='hp-card'>" + keynums(weather_summary(f, w, ext)).replace("class='hp-nums'", "class='hp-nums hp-nums3'")
       + "</div>")
    with st.expander("About the weather data"):
        md("<div style='font-size:14px;color:var(--text2);line-height:1.6;margin-bottom:8px'>"
           + ("<b>Temperature and rainfall</b> come from NASA POWER (Agroclimatology, daily), a gridded estimate for "
              "the field centre (about 50 km cells), downloaded with section C8 of the reconstruction notebook. It is "
              "not the article's weather station and does not change the published GDD." + nasa_note(f) + "<br>"
              if ext is not None else
              "<b>Daily data.</b> A continuous daily series (minimum, maximum, mean, rainfall) can be added from NASA "
              "POWER, a gridded estimate for the field location, with section C8 of the reconstruction notebook.<br>")
           + "<b>Growing degree days (GDD)</b> measure the warmth available for crop development: each day adds its "
             "mean temperature minus 15 °C (a day at 25 °C adds 10 GDD). The values are those published by the "
             "study, from a weather station about 20 km from the fields. Its workbook lists the station only on the "
             "satellite-image days (table below), so the GDD between those days cannot be recomputed. The daily mean "
             "is the average of the hourly maxima and minima."
           + (f"<br><b>Area 2.</b> GDD are counted from the corrected planting date ({day(info['planting'])}; the "
              f"article gives {day(R.PAPER_PLANTING[f])}). The row dated Oct 09 is the station day of that record "
              "(the related satellite scene is from Sep 10)." if f == "AREA_2" else "")
           + "</div>")
        cols = [{"label": "Date"}, {"label": "Mean air<br>temperature (°C)"},
                {"label": "Warmth that<br>day (GDD)"}, {"label": "Accumulated<br>GDD"}]
        rows = [[IX.cell(day(r.date), r.date.value), IX.cell(f"{r.t_mean_c:.1f}", r.t_mean_c),
                 IX.cell(f"{r.gdd_day:.1f}", r.gdd_day), IX.cell(f"{r.gdd_accum:,.0f}", r.gdd_accum)]
                for r in w.itertuples()]
        IX.table(cols, rows, key=f"wx_table_{f}", row_px=34)
    go("Next: vegetation", "ndvi", "go_weather", icon=NEXT)


def _months(a: pd.Period, b: pd.Period) -> str:
    return a.strftime("%b") if a == b else f"{a.strftime('%b')}–{b.strftime('%b')}"


def weather_summary(f: str, w: pd.DataFrame, ext) -> list:
    """Three plain statements under the charts (keynums items): temperature, rainfall, accumulated GDD.
    Only what the data show: averages, totals, where the rain fell, and whether it got warmer or cooler."""
    last = w.iloc[-1]
    days = (pd.Timestamp(last["date"]) - pd.Timestamp(R.FIELD_INFO[f]["planting"])).days
    gdd = (f"{last['gdd_accum']:,.0f} GDD",
           f"Published value on {short(last['date'])}, about {last['gdd_accum'] / max(days, 1):.1f} GDD a day. "
           "A day averaging 25 °C adds 10 GDD.", "")
    if ext is None:
        return [("Temperature", f"{w['t_mean_c'].mean():.1f} °C", f"Average of the {len(w)} recorded days.", ""),
                ("Rainfall", "–", "No daily rainfall data for this field.", ""),
                _nb(("Accumulated GDD",) + gdd)]
    t0, t1 = ext["tmean_c"].iloc[:30].mean(), ext["tmean_c"].iloc[-30:].mean()
    if abs(t1 - t0) < 1.5:
        trend = "Fairly steady through the season."
    else:
        trend = (f"{'Warmer' if t1 > t0 else 'Cooler'} towards harvest: about {t0:.0f} °C in the first month and "
                 f"{t1:.0f} °C in the last.")
    temp = ("Temperature", f"{ext['tmean_c'].mean():.1f} °C",
            f"Season average (min {ext['tmin_c'].mean():.1f} / max {ext['tmax_c'].mean():.1f} °C). {trend}", "")
    m = ext.groupby(ext["date"].dt.to_period("M")).agg(rain=("rain_mm", "sum"), n=("date", "size"))
    total = float(ext["rain_mm"].sum())
    txt = f"On {int((ext['rain_mm'] >= 1).sum())} days."
    full = m[m["n"] >= 15]                                    # months with at least half their days in the season
    if len(full) >= 4:
        pairs = full["rain"].rolling(2).sum().dropna()
        pairs = pairs[[(b - 1) in full.index for b in pairs.index]]
        if len(pairs):
            wet, dry = pairs.idxmax(), pairs.idxmin()
            if pairs[wet] > total / 2:
                txt += f" Most fell in {_months(wet - 1, wet)} ({pairs[wet]:,.0f} mm)"
                if dry != wet and dry != wet - 1 and dry - 1 != wet:
                    txt += (f"; {_months(dry - 1, dry)} {'were almost dry' if pairs[dry] < 10 else 'were drier'} "
                            f"({pairs[dry]:,.0f} mm)")
                txt += "."
    txt += f" The field was also irrigated ({R.SITE_DETAILS['irrigation'].lower()})."
    return [_nb(temp), _nb(("Rainfall", f"{total:,.0f} mm", txt, "")), _nb(("Accumulated GDD",) + gdd)]


def _nb(item: tuple) -> tuple:
    """Keep a number and its unit on one line in the summary sentences (non-breaking space)."""
    k, v, sub, ev = item
    for u in (" °C", " mm", " GDD"):
        sub = sub.replace(u, "\u00a0" + u[1:])
    return k, v, sub, ev


def nasa_note(f: str) -> str:
    v = R.nasa_vs_station(f)
    if not v:
        return ""
    t = (f" On the {v['n_days']} recorded days NASA POWER's daily mean follows the station (correlation "
         f"{v['r']:.2f}) but is {abs(v['mean_diff']):.1f} °C {'cooler' if v['mean_diff'] < 0 else 'warmer'} on average.")
    if "last_nasa" in v:
        t += (f" Counted from planting, NASA POWER gives {v['last_nasa']:,.0f} GDD by the last image, against "
              f"{v['last_published']:,.0f} published; the app uses the published values.")
    return t


def _season_axis(dates: pd.Series, info: dict, pad: int = 3):
    lo = min(pd.Timestamp(info["planting"]), dates.min()) - pd.Timedelta(days=pad)
    hi = max(pd.Timestamp(info["harvest"]), dates.max()) + pd.Timedelta(days=pad)
    return alt.X("date:T", title=None, scale=alt.Scale(domain=[lo.strftime("%Y-%m-%d"), hi.strftime("%Y-%m-%d")]),
                 axis=alt.Axis(format="%b", tickCount={"interval": "month", "step": 1}, grid=False,
                               labelOverlap=True, domainColor=T.COLOR["border_strong"], tickColor=T.COLOR["border_strong"]))


def _yaxis(**kw):
    """The small charts' value axis: no title (the unit is in the subtitle), light grid, fixed label width."""
    kw.setdefault("tickCount", 4)
    kw.setdefault("title", None)
    return alt.Axis(grid=True, gridColor=T.COLOR["grid"], domain=False, ticks=False, minExtent=34,
                    labelPadding=6, **kw)


def temperature_chart(w: pd.DataFrame, ext, info: dict):
    """Daily min–max band and mean line (NASA POWER); without that series, the station's recorded days."""
    x = _season_axis(w["date"], info)
    if ext is None:
        s = w.assign(date=w["date"].dt.strftime("%Y-%m-%d"), date_s=w["date"].dt.strftime("%b %d, %Y"),
                     v=w["t_mean_c"], src="Weather station used in the article")
        stip = [alt.Tooltip("date_s:N", title="Date"),
                alt.Tooltip("t_mean_c:Q", title="Daily mean (°C)", format=".1f"), alt.Tooltip("src:N", title="Source")]
        lo = float(np.floor((w["t_mean_c"].min() - 2) / 5) * 5)
        hi = float(np.ceil((w["t_mean_c"].max() + 1) / 5) * 5)
        y = alt.Y("v:Q", scale=alt.Scale(domain=[lo, hi]), axis=_yaxis())
        line = alt.Chart(s).mark_line(color=WARM[3], strokeWidth=1.5, opacity=0.45).encode(x=x, y=y)
        dots = alt.Chart(s).mark_point(filled=True, size=60, color=WARM[3], stroke=T.COLOR["surface"],
                                       strokeWidth=1.5, opacity=1).encode(x=x, y=y, tooltip=stip)
        return alt.layer(line, dots).properties(height=CHART_H)
    ysc = alt.Scale(domain=[0, 40], nice=False)
    e = ext[["date", "tmin_c", "tmean_c", "tmax_c"]]
    e = e.assign(date=e["date"].dt.strftime("%Y-%m-%d"), date_s=e["date"].dt.strftime("%b %d, %Y"),
                 end=(e["date"] + pd.Timedelta(days=1)).dt.strftime("%Y-%m-%d"), src="NASA POWER (external estimate)")
    tip = [alt.Tooltip("date_s:N", title="Date"), alt.Tooltip("tmax_c:Q", title="Maximum (°C)", format=".1f"),
           alt.Tooltip("tmean_c:Q", title="Mean (°C)", format=".1f"),
           alt.Tooltip("tmin_c:Q", title="Minimum (°C)", format=".1f"), alt.Tooltip("src:N", title="Source")]
    yax = _yaxis(tickCount=5)
    band = alt.Chart(e).mark_area(color=WARM[0], opacity=0.9).encode(
        x=x, y=alt.Y("tmin_c:Q", scale=ysc, axis=yax), y2="tmax_c:Q")
    mean = alt.Chart(e).mark_line(color=WARM[3], strokeWidth=1.6).encode(x=x, y=alt.Y("tmean_c:Q", scale=ysc,
                                                                                        axis=yax))
    hover = alt.selection_point(name="tday", on="pointerover", clear="pointerout", fields=["date"], empty=False)
    hit = alt.Chart(e).mark_rect(color=T.COLOR["text"]).encode(
        x=x, x2="end:T", opacity=alt.condition(hover, alt.value(0.08), alt.value(0)), tooltip=tip).add_params(hover)
    return alt.layer(band, mean, hit).properties(height=CHART_H)


def weekly_rain(ext: pd.DataFrame, info: dict) -> pd.DataFrame:
    """Rain summed over 7-day weeks counted from planting; a last stub shorter than 4 days joins the week before."""
    k = (ext["date"] - pd.Timestamp(info["planting"])).dt.days // 7
    g = ext.groupby(k).agg(start=("date", "min"), end=("date", "max"), rain=("rain_mm", "sum"), days=("date", "size"),
                           wet=("rain_mm", lambda v: int((v >= 1).sum()))).reset_index(drop=True)
    if len(g) > 1 and g["days"].iloc[-1] < 4:
        a, b = g.iloc[-2].copy(), g.iloc[-1]
        a["end"], a["rain"], a["days"], a["wet"] = b["end"], a["rain"] + b["rain"], a["days"] + b["days"], a["wet"] + b["wet"]
        g = pd.concat([g.iloc[:-2], a.to_frame().T]).reset_index(drop=True)
    g = g.astype({"rain": float, "days": int, "wet": int})
    g["start"], g["end"] = pd.to_datetime(g["start"]), pd.to_datetime(g["end"])
    return g


def rain_chart(ext: pd.DataFrame, info: dict):
    """Weekly rainfall columns (NASA POWER); each column spans its week."""
    g = weekly_rain(ext, info)
    d = pd.DataFrame({"date": g["start"].dt.strftime("%Y-%m-%dT00:00:00Z"),
                      "x2": (g["end"] + pd.Timedelta(hours=5)).dt.strftime("%Y-%m-%dT%H:%M:00Z"),
                      "rain_mm": g["rain"].round(1),
                      "week": [f"{a:%b %d} – {b:%b %d}" for a, b in zip(g["start"], g["end"])],
                      "days": [f"{n} days, rain on {r}" for n, r in zip(g["days"], g["wet"])],
                      "src": "NASA POWER (external estimate)"})
    x = _season_axis(ext["date"], info)
    top = float(max(20.0, np.ceil(d["rain_mm"].max() / 20) * 20))
    y = alt.Y("rain_mm:Q", scale=alt.Scale(domain=[0, top], nice=False), axis=_yaxis())
    tip = [alt.Tooltip("week:N", title="Week"), alt.Tooltip("rain_mm:Q", title="Rainfall (mm)", format=".1f"),
           alt.Tooltip("days:N", title="Days"), alt.Tooltip("src:N", title="Source")]
    return alt.Chart(d).mark_rect(color=T.RAIN_COLOR, cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
        x=x, x2="x2:T", y=y, y2=alt.datum(0), tooltip=tip).properties(height=CHART_H)


def gdd_chart(w: pd.DataFrame, info: dict):
    """Accumulated GDD (published) on each satellite date, columns coloured by growth phase."""
    d = w.assign(date=w["date"].dt.strftime("%Y-%m-%d"), date_s=w["date"].dt.strftime("%b %d, %Y"))
    gain, gap = d["gdd_accum"].diff(), w["date"].diff().dt.days
    d["since"] = [("" if pd.isna(g) else f"+{g:,.0f} GDD in {int(n)} days") for g, n in zip(gain, gap)]
    d["phase"] = [phase_of(g) for g in d["gdd_accum"]]
    x = _season_axis(w["date"], info)
    ysc = alt.Scale(domain=[0, 1200], nice=False)
    y = alt.Y("gdd_accum:Q", scale=ysc, axis=_yaxis(values=[0, 400, 800, 1200], format=",.0f"))
    color = alt.Color("phase:N", scale=alt.Scale(domain=list(PHASE), range=[PHASE[k]["strip"] for k in PHASE]),
                      legend=None)
    tip = [alt.Tooltip("date_s:N", title="Date"), alt.Tooltip("gdd_accum:Q", title="Accumulated GDD", format=",.0f"),
           alt.Tooltip("phase:N", title="Growth phase"), alt.Tooltip("since:N", title="Since the previous record")]
    bars = alt.Chart(d).mark_bar(width=6, cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
        x=x, y=y, color=color, tooltip=tip)
    end = d.iloc[[-1]].assign(t=lambda z: z["gdd_accum"].map(lambda v: f"{v:,.0f}"))
    lab = alt.Chart(end).mark_text(dy=-9, align="right", dx=6, fontSize=12, fontWeight=600,
                                   color=T.COLOR["text2"]).encode(x=x, y=y, text="t:N")
    return alt.layer(bars, lab).properties(height=CHART_H)


# --------------------------------------------------------------------------- 3 · Vegetation
def ndvi_class(v) -> np.ndarray:
    """Fixed NDVI classes (theme.NDVI_CLASS_BREAKS): the same intervals for every date and both fields."""
    return np.digitize(np.asarray(v, float), T.NDVI_CLASS_BREAKS)


NDVI_VIEWS = ["Continuous", "Classes"]


def ndvi():
    c = ctx()
    f = area(c)
    a = R.acquisitions(f)
    lo, hi = R.ndvi_scale()
    header(c, "Vegetation", "How did the satellite see the crop canopy develop?")
    caption("NDVI rises as the canopy of leaves and vines grows denser and greener. It does not see the roots.")
    key = f"ndvi_img_{f}"
    # v0.17.0: Streamlit forgets a widget's value when its page is left; restore the last choice for this session
    if key not in st.session_state and st.session_state.get(f"_keep_{key}") in set(a["image_number"]):
        st.session_state[key] = st.session_state[f"_keep_{key}"]
    if st.session_state.get(key) not in set(a["image_number"]):
        st.session_state[key] = R.reference_image(f)
    st.session_state.setdefault("ndvi_view", st.session_state.get("_keep_ndvi_view", "Continuous"))
    n = int(st.session_state[key])                       # the slider below the map sets this before each rerun
    r = R.acquisition(f, n)
    grid = R.ndvi_grid(f, n)
    pts = R.ndvi_points(f, n)
    left, right = split("ndvi")
    with left:
        st.segmented_control("NDVI display", NDVI_VIEWS, key="ndvi_view", required=True,
                             help="Continuous: every value on one colour scale. Classes: the same values grouped "
                                  "into fixed 0.2-wide NDVI intervals.")
        classes = st.session_state.get("ndvi_view") == "Classes"
        g = c.fields[f]
        if grid is not None:
            cells = grid[["cx", "cy"]].copy()
            cells["block"] = f
            k = ndvi_class(grid["ndvi"])
            if classes:
                colors = [T.NDVI_CLASS_COLORS[int(i)] if ok else T.COLOR["border_strong"]
                          for i, ok in zip(k, grid["pixel_valid"])]
            else:
                colors = [ndvi_color(v, lo, hi) if ok else T.COLOR["border_strong"]
                          for v, ok in zip(grid["ndvi"], grid["pixel_valid"])]
            tips = [IX._tip(t=f"NDVI {v:.3f}" if ok else "No valid NDVI", a=f"Class {T.NDVI_CLASS_LABELS[int(i)]}",
                            b=f"{day(r['excel_date'])} · {r['gdd']:,.0f} GDD")
                    for v, ok, i in zip(grid["ndvi"], grid["pixel_valid"], k)]
            _field_map(f, cells, colors, tips, key=f"map_ndvi_{f}_{n}_{int(classes)}")
        else:
            cells = g.cells[["cx", "cy"]].copy()
            cells["block"] = f
            colors = [T.FIELD_FILL["other"]] * len(cells)
            tips = [IX._tip(t=season_label(f), a="No full-field map for this date")] * len(cells)
            recs = [{"x": float(p.x), "y": float(p.y),
                     "fill": T.NDVI_CLASS_COLORS[int(ndvi_class([p.ndvi])[0])] if classes else ndvi_color(p.ndvi, lo, hi),
                     "t": f"Sampling point {int(p.sample_id)}", "a": f"NDVI {p.ndvi:.3f}",
                     "b": f"{day(r['excel_date'])} · {r['gdd']:,.0f} GDD", "c": "", "d": "", "e": ""}
                    for p in pts.itertuples()]
            layer = {"data": {"values": recs},
                     "mark": {"type": "point", "shape": "circle", "filled": True, "size": 150, "opacity": 1,
                              "stroke": T.COLOR["text2"], "strokeWidth": 1},
                     "encoding": {"color": {"field": "fill", "type": "nominal", "scale": None, "legend": None},
                                  "tooltip": IX._tipenc()}}
            _field_map(f, cells, colors, tips, key=f"map_ndvi_pts_{f}_{n}_{int(classes)}", extra_layers=[layer])
        if classes:
            legend([(lab, col) for lab, col in zip(T.NDVI_CLASS_LABELS, T.NDVI_CLASS_COLORS)],
                   "NDVI · same classes for every date", tight=True)
        else:
            legend([ndvi_legend(lo, hi)], "Same scale for every date", tight=True)
        if grid is None:
            caption(f"No full-field map for this date: NDVI at the {len(pts)} sampling points only.")
        labels = {int(x.image_number): f"{short(x.excel_date)} · {x.gdd:,.0f} GDD" for x in a.itertuples()}
        st.select_slider("Satellite image", options=list(labels), format_func=labels.get, key=key,
                         help="Sentinel-2 images of this field in date order. The map and the numbers change together.")
        st.session_state[f"_keep_{key}"] = st.session_state[key]
        st.session_state["_keep_ndvi_view"] = st.session_state.get("ndvi_view", "Continuous")
    with right:
        qf = R.quality_flag(f, n)
        chip = ("<span class='hp-chip' style='margin-left:8px;border-color:" + T.COLOR["dig"] +
                "' title='The satellite quality band marks possible thin cloud on this image. See About image "
                "quality.'>Possible thin cloud</span>") if qf else ""
        md(f"<div class='hp-sec' style='margin-top:4px'>Selected image{chip}</div>")
        items = [("Image date", day(r["excel_date"]), f"{r['gdd']:,.0f} GDD · {phase_of(r['gdd']).lower()} phase", False)]
        if grid is not None:
            items.append(("Whole-field average", f"{r['field_ndvi_mean']:.2f}",
                          f"all {int(r['field_n_cells']):,} pixels · {r['field_ndvi_min']:.2f}–{r['field_ndvi_max']:.2f}",
                          False))
        items.append(("Sampling-point average", f"{pts['ndvi'].mean():.2f}",
                      f"{len(pts)} points · {pts['ndvi'].min():.2f}–{pts['ndvi'].max():.2f}", False))
        if grid is not None and classes:
            share = pd.Series(ndvi_class(grid["ndvi"])).value_counts(normalize=True)
            top = int(share.idxmax())
            items.append(("Largest NDVI class", T.NDVI_CLASS_LABELS[top], f"{share.max():.0%} of the field", False))
        tiles(items)
        section("Average NDVI through the season", "The selected image is circled in red.")
        IX.vchart(ndvi_season_chart(a, n), key=f"ndvi_season_{f}")
        legend([("Sampling-point average", T.NDVI_RAMP[5], "dot"), ("Whole-field average", T.COLOR["text"], "ring")],
               tight=True)
    with st.expander("About NDVI and image quality"):
        parts = ["<b>NDVI</b> (normalized difference vegetation index) compares the red and near-infrared light "
                 "reflected by the crop (Sentinel-2, 10 m pixels). The <b>whole-field average</b> uses every pixel of "
                 "the field map; the <b>sampling-point average</b> uses only the pixels at the yield sampling points, "
                 "as in the article; they need not be identical. <b>Classes</b> group the same values into fixed "
                 "intervals (" + ", ".join(T.NDVI_CLASS_LABELS) + "); they describe canopy density and greenness only, "
                 "not crop health, yield or growth stage."]
        if (~a["has_ndvi_grid"]).any():
            parts.append(f"<b>Missing full-field maps ({int((~a['has_ndvi_grid']).sum())} dates).</b> These dates show "
                         "the sampling points only; nothing is interpolated.")
        else:
            parts.append("<b>Maps.</b> Every date has a full-field map, sampled from the original Sentinel-2 scenes "
                         "with the reconstruction notebook (section C7: Area 1 maps added in v0.14.0).")
        if qf:
            sens = R.cloud_sensitivity(f)
            fld = (f"{qf['field_qa60']:,} of {qf['field_total']:,} pixels" if qf["field_qa60"] is not None
                   else f"{qf['points_qa60']} of {qf['points_total']} sampling points")
            parts.append(f"<b>Possible thin cloud on this image.</b> The satellite's quality band (QA60) marks {fld} as "
                         f"cirrus; {qf['scene_cloud_pct']:.0f} % of the whole scene was cloudy. An independent "
                         f"cloud-probability product found little cloud over the field (median "
                         f"{qf['median_cloud_prob']:.0f} %, no sampling point above 40 %), and the average NDVI follows "
                         "the seasonal trend. The values are kept, as in the article. Leaving out all flagged points "
                         f"moves the fastest-growth point by {sens.get('M', 0):+.0f} GDD.")
            if f == "AREA_2" and n == 3:
                vd = R.value_diagnostic().set_index("image_number")
                parts.append(f"The original winter grid's stored index layer matches this image closely "
                             f"(correlation {vd.loc[3, 'pearson_r']:.2f}).")
        if bool(r["date_conflict"]):
            parts.append(f"<b>Date conflict.</b> The scene is from {day(r['granule_date'])} (satellite identifier); "
                         f"the article's records give {day(r['excel_date'])} with {r['gdd']:,.0f} GDD. The published "
                         "value is kept.")
        md("<div style='font-size:14px;color:var(--text2);line-height:1.6'>" + "<br>".join(parts) + "</div>")
    go("Next: crop growth", "growth", "go_ndvi", icon=NEXT)


def ndvi_season_chart(a: pd.DataFrame, n: int):
    d = a.assign(date=a["excel_date"].dt.strftime("%Y-%m-%d"), date_s=a["excel_date"].dt.strftime("%b %d"),
                 sel=a["image_number"] == n)
    x = alt.X("date:T", title=None, axis=alt.Axis(format="%b", tickCount={"interval": "month", "step": 1},
                                                  grid=False, labelOverlap=True))
    ysc = alt.Scale(domain=[0, 0.9])
    y = alt.Y("ndvi_mean:Q", title="Average NDVI", scale=ysc, axis=_yaxis(tickCount=4, title="Average NDVI"))
    tip = [alt.Tooltip("date_s:N", title="Date"), alt.Tooltip("gdd:Q", title="GDD", format=",.0f"),
           alt.Tooltip("ndvi_mean:Q", title="Sampling-point average", format=".2f"),
           alt.Tooltip("field_ndvi_mean:Q", title="Whole-field average", format=".2f")]
    line = alt.Chart(d).mark_line(color=T.NDVI_RAMP[4], strokeWidth=2).encode(x=x, y=y)
    pts = alt.Chart(d).mark_point(filled=True, size=55, color=T.NDVI_RAMP[5], stroke=T.COLOR["surface"],
                                  strokeWidth=1.2, opacity=1).encode(x=x, y=y, tooltip=tip)
    layers = [line, pts]
    fm = d[d["has_ndvi_grid"]]
    if len(fm):
        layers.append(alt.Chart(fm).mark_point(shape="circle", filled=False, size=120, color=T.COLOR["text"],
                                               strokeWidth=1.5).encode(
            x=x, y=alt.Y("field_ndvi_mean:Q", scale=ysc), tooltip=tip))
    sel = d[d["sel"]]
    layers.append(alt.Chart(sel).mark_point(size=380, stroke=T.COLOR["accent"], strokeWidth=2, filled=False).encode(
        x=x, y=y))
    return alt.layer(*layers).properties(height=220)


# --------------------------------------------------------------------------- 4 · Crop growth
ILLUSTRATION = {"Initial": "phase_initial.svg", "Growth": "phase_growth.svg",
                "Stabilization": "phase_stabilization.svg"}
ILL_DIR = Path(__file__).resolve().parents[1] / "static" / "illustrations"


@st.cache_data(show_spinner=False)
def illustration_uri(name: str) -> str:
    """A bundled SVG illustration as a data URI (works offline, no static file serving needed)."""
    return "data:image/svg+xml;base64," + base64.b64encode((ILL_DIR / name).read_bytes()).decode()


def growth():
    c = ctx()
    f = area(c)
    a = R.acquisitions(f)
    header(c, "Crop growth", "When did the canopy grow fastest, and when did it level off?")
    cd = R.critical_dates(f).set_index("critical_point")
    # v0.17.0: graph and critical points side by side (stacked below 1,200 px); the Dx / M / Dy summary cards and the
    # table are merged into the right-hand cards - same values, no repetition
    left, right = split("growth", [7, 5], gap="medium")
    with left:
        section(f"Canopy development — {season_label(f)}")
        IX.vchart(growth_chart(f, a), key=f"growth_chart_{f}")
        items = [("Average NDVI of one image", T.COLOR["text"], "dot"),
                 ("Fitted growth curve", T.NDVI_RAMP[4], "thin")]
        if a["date_conflict"].any():
            items.append(("Image with a date conflict", T.COLOR["surface"], "ring"))
        items += [("Initial", PHASE["Initial"]["strip"]), ("Growth", PHASE["Growth"]["strip"]),
                  ("Stabilization", PHASE["Stabilization"]["strip"])]
        legend(items, tight=True)
        caption("The curve describes the leaf canopy seen by the satellite, not the roots. It is not the yield model.")
    with right:
        section("When did these changes happen?")
        md(critical_cards(f, cd))
        caption(f"Dates estimated from the two satellite images either side. Planting: "
                f"{day(R.FIELD_INFO[f]['planting'])}"
                + (" (corrected; see Field › Notes on the data)." if R.FIELD_INFO[f]["planting"] != R.PAPER_PLANTING[f]
                   else "."))
    section("Growth phases")
    text = {"Initial": "Plants take root and put out their first leaves; the satellite still sees mostly soil.",
            "Growth": "Vines spread and the canopy covers the beds; NDVI rises quickly.",
            "Stabilization": "The canopy is closed; NDVI levels off until harvest."}
    cols = st.columns(3)
    for col, (name, ph) in zip(cols, PHASE.items()):
        inside = a[(a["gdd"] >= ph["lo"]) & ((a["gdd"] < ph["hi"]) if ph["hi"] else True)]
        dates = (f"{short(inside['excel_date'].min())} – {short(inside['excel_date'].max())} · {len(inside)} images"
                 if len(inside) else "no images")
        col.markdown(f"<div class='hp-card' style='height:100%;border-top:4px solid {ph['strip']};padding:12px 16px'>"
                     f"<img src='{illustration_uri(ILLUSTRATION[name])}' alt='Illustration: {name.lower()} phase' "
                     f"style='width:100%;aspect-ratio:32/21;object-fit:cover;border-radius:6px;display:block;"
                     f"margin-bottom:10px'>"
                     f"<div style='font-size:15px;font-weight:650'>{name} phase "
                     f"<span style='font-weight:400;color:var(--text3);font-size:13px'>· {ph['rng']}</span></div>"
                     f"<div style='font-size:14px;color:var(--text2);margin:4px 0'>{text[name]}</div>"
                     f"<div class='hp-cap'>{dates}</div></div>", unsafe_allow_html=True)
    caption("Drawings are illustrations, not photographs of the 2018 fields. The phases were defined from the canopy "
            "(NDVI, limits 200 and 500 GDD from this study); the roots are drawn only to show where the crop is formed, "
            "not measured root stages.")
    with st.expander("Technical details: Gompertz parameters, critical points and date estimates"):
        technical_growth(f)
    go("Next: yield maps", "yield", "go_growth", icon=NEXT)


CP_MEANING = {"Dx": "Growth speeds up strongly", "M": "Fastest canopy growth", "Dy": "Growth starts to slow down"}


def critical_cards(f: str, cd: pd.DataFrame) -> str:
    """Dx, M and Dy as three compact rows: meaning, GDD, estimated date, days after planting and the images either
    side (or why no date could be given)."""
    rows = []
    for i, k in enumerate(("Dx", "M", "Dy")):
        r = cd.loc[k]
        if pd.notna(r["date"]):
            when = (f"≈ {day(r['date'])} · about {int(r['days_after_planting'])} days after planting")
            sub = f"between images of {short(r['date_before'])} and {short(r['date_after'])}"
        else:
            when, sub = "Date not reliably determined", esc(r["reason"])
        line = "" if i == 2 else "border-bottom:1px solid var(--border);"
        rows.append(
            f"<div style='display:flex;gap:12px;padding:13px 0;{line}'>"
            f"<div style='flex:0 0 36px;height:36px;border-radius:8px;background:var(--subtle);color:var(--text);"
            f"font-weight:700;font-size:14px;display:flex;align-items:center;justify-content:center'>{k}</div>"
            f"<div style='flex:1;min-width:0'><div style='display:flex;justify-content:space-between;gap:10px;"
            f"align-items:baseline;flex-wrap:wrap'><span style='font-size:15px;font-weight:650'>{CP_MEANING[k]}</span>"
            f"<span style='font-size:19px;font-weight:650;white-space:nowrap;font-variant-numeric:tabular-nums'>"
            f"{r['gdd']:,.0f} GDD</span></div>"
            f"<div style='font-size:14px;color:var(--text2);margin-top:3px'>{when}</div>"
            f"<div class='hp-cap' style='margin-top:1px'>{sub}</div></div></div>")
    return "<div class='hp-card' style='padding:2px 18px'>" + "".join(rows) + "</div>"


def growth_chart(f: str, a: pd.DataFrame):
    """Average NDVI of each image, the reconstructed Gompertz curve, phase bands and Dx / M / Dy. The curve from the
    published parameters stays in the data (gompertz_curves.csv) and the technical details, not on this chart."""
    cur = R.growth_curve(f)
    cp = R.critical_points(f)
    xmax = 1150
    xs = alt.Scale(domain=[0, xmax], nice=False)
    x = alt.X("gdd:Q", title="Accumulated GDD", scale=xs,
              axis=alt.Axis(grid=True, gridColor=T.COLOR["grid"], tickCount=12))
    ys = alt.Scale(domain=[0, 0.95], nice=False)
    y = alt.Y("ndvi:Q", title="NDVI", scale=ys, axis=alt.Axis(grid=True, gridColor=T.COLOR["grid"], tickCount=9))
    ph = pd.DataFrame([{"a": v["lo"], "b": v["hi"] or xmax, "name": k, "tint": v["tint"], "strip": v["strip"]}
                       for k, v in PHASE.items()])
    tint = alt.Chart(ph).mark_rect(opacity=1).encode(
        x=alt.X("a:Q", scale=xs), x2="b:Q", color=alt.Color("tint:N", scale=None, legend=None))
    strip = alt.Chart(ph).mark_rect(opacity=1).encode(
        x=alt.X("a:Q", scale=xs), x2="b:Q", y=alt.value(0), y2=alt.value(9),
        color=alt.Color("strip:N", scale=None, legend=None))
    ph["mid"] = (ph["a"] + ph["b"]) / 2
    names = alt.Chart(ph).mark_text(fontSize=12.5, fontWeight=600, color=T.COLOR["text3"], y=22).encode(
        x=alt.X("mid:Q", scale=xs), text="name:N")
    layers = [tint, strip, names]
    layers.append(alt.Chart(cur[cur["gdd"] <= xmax]).mark_line(color=T.NDVI_RAMP[4], strokeWidth=2.5).encode(x=x, y=y))
    obs = a.assign(ndvi=a["ndvi_mean"], date_s=a["excel_date"].dt.strftime("%b %d, %Y"),
                   note=np.where(a["date_conflict"], "Date conflict: GDD as published", ""))
    tip = [alt.Tooltip("date_s:N", title="Date"), alt.Tooltip("gdd:Q", title="Accumulated GDD", format=",.0f"),
           alt.Tooltip("ndvi:Q", title="Average NDVI", format=".3f"), alt.Tooltip("note:N", title="Note")]
    layers.append(alt.Chart(obs[~obs["date_conflict"]]).mark_point(filled=True, size=75, color=T.COLOR["text"],
                                                                   stroke=T.COLOR["surface"], strokeWidth=1.5,
                                                                   opacity=1).encode(x=x, y=y, tooltip=tip))
    if obs["date_conflict"].any():
        layers.append(alt.Chart(obs[obs["date_conflict"]]).mark_point(filled=True, size=80, color=T.COLOR["surface"],
                                                                      stroke=T.COLOR["text"], strokeWidth=2,
                                                                      opacity=1).encode(x=x, y=y, tooltip=tip))
    cd = R.critical_dates(f)
    cpd = cp.assign(gdd=cp["gdd_reconstructed"], ndvi=cp["ndvi_reconstructed"])
    cpd["when"] = [f"≈ {day(d)} (estimated)" if pd.notna(d) else "not reliably determined" for d in cd["date"]]
    cpd["what"] = cpd["critical_point"].map({"Dx": "Growth speeds up", "M": "Fastest canopy growth",
                                             "Dy": "Growth slows down"})
    for k, shp in {"Dx": "diamond", "M": "square", "Dy": "triangle-up"}.items():
        d = cpd[cpd["critical_point"] == k]
        layers.append(alt.Chart(d).mark_point(shape=shp, filled=True, size=150, color=T.COLOR["accent"],
                                              stroke=T.COLOR["surface"], strokeWidth=1.5, opacity=1).encode(
            x=x, y=y, tooltip=[alt.Tooltip("critical_point:N", title="Point"), alt.Tooltip("what:N", title="Meaning"),
                               alt.Tooltip("gdd:Q", title="GDD", format=",.0f"), alt.Tooltip("when:N", title="Date"),
                               alt.Tooltip("ndvi:Q", title="NDVI", format=".2f")]))
    layers.append(alt.Chart(cpd).mark_text(align="left", dx=9, dy=-9, fontSize=12.5, fontWeight=700,
                                           color=T.COLOR["accent"]).encode(x=x, y=y, text="critical_point:N"))
    return alt.layer(*layers).properties(height=360)


def technical_growth(f: str):
    p = R.gompertz_params(f)
    rows = []
    for k, lab, fmt in [("W0", "W0 (lower level)", "{:.4f}"), ("Wf", "Wf (increase)", "{:.4f}"),
                        ("k", "k (growth rate, 1/GDD)", "{:.5f}"), ("M", "M (inflection, GDD)", "{:.1f}")]:
        v = p[k]
        rows.append([lab, f"{fmt.format(v['reconstructed'])} ± {fmt.format(v['reconstructed_se'])}",
                     f"{fmt.format(v['paper'])} ± {fmt.format(v['paper_se'])}"])
    rows.append(["R²", f"{p['R2']['reconstructed']:.3f}", f"{p['R2']['paper']:.2f}"])
    IX.table([{"label": "Parameter"}, {"label": "Reconstruction<br>(± SE)"}, {"label": "Article<br>(± SE)"}],
             [[IX.cell(x) for x in r] for r in rows], key=f"gomp_params_{f}", row_px=36)
    cp = R.critical_points(f)
    IX.table([{"label": "Critical point"}, {"label": "Meaning", "align": "l"}, {"label": "GDD<br>(reconstruction)"},
              {"label": "NDVI"}, {"label": "GDD<br>(article parameters)"}],
             [[IX.cell(r.critical_point), IX.cell(r.meaning), IX.cell(f"{r.gdd_reconstructed:,.0f} ± "
                                                                       f"{r.gdd_se_delta_method:,.0f}"),
               IX.cell(f"{r.ndvi_reconstructed:.2f}"), IX.cell(f"{r.gdd_from_published_parameters:,.0f}")]
              for r in cp.itertuples()], key=f"gomp_cp_{f}", row_px=36)
    caption("W(g) = W0 + Wf · exp{−exp[−k (g − M)]}, fitted by nonlinear least squares to the average NDVI of each "
            "image (reconstruction: Sentinel-2 Level-1C NDVI from Earth Engine; article: SCP/QGIS). Dx and Dy are "
            "where growth acceleration is highest and lowest: M ∓ ln[(3 + √5)/2] / k. "
            f"<b>Dates</b> are estimated by straight-line interpolation of the published date and accumulated GDD of "
            f"the two images either side; no date is given when those images are more than {R.MAX_BRACKET_DAYS} days "
            "apart, when one has a date conflict, or when the estimate falls before the planting date. The "
            "GDD uncertainty (± SE) is about ±30–50 GDD, i.e. several days.")
    if f == "AREA_2":
        s = R.gompertz_params(f, "sensitivity_without_image12")
        caption(f"Winter: planting corrected to {day(R.FIELD_INFO[f]['planting'])} by the author (the article gives "
                f"{day(R.PAPER_PLANTING[f])}); the published GDD values are unchanged. Sensitivity without image 12 "
                f"(date conflict): M = {s['M']['reconstructed']:,.0f} GDD, R² {s['R2']['reconstructed']:.2f}; the "
                "main fit keeps the image as published.")


# --------------------------------------------------------------------------- 5 · Yield maps
def yield_estimation():
    c = ctx()
    f = area(c)
    m = R.yield_map(f)
    ms = R.model_summary(f)
    r = R.acquisition(f, ms["image"])
    better = R.map_model_beats_baseline(f)
    header(c, "Yield maps", "How does the satellite estimate compare with the yield from field samples?")
    md("<div class='hp-card'>" + keynums([
        ("Field area", f"{len(m) * 0.01:,.2f} ha", f"{season_label(f)}", ""),
        ("Yield samples", f"{R.FIELD_INFO[f]['n_points']} points",
         f"dug and weighed at harvest, {short(R.FIELD_INFO[f]['harvest'])}", ""),
        ("Satellite image used", f"{short(r['excel_date']).replace(' ', '&nbsp;')} · {ms['gdd']:,.0f}&nbsp;GDD",
         f"for map B · {phase_of(ms['gdd']).lower()} phase", ""),
        ("Map B error (MAE)", f"{ms['selected_test_mae']:,.1f} t/ha",
         f"on test points · field average: {ms['selected_null_test_mae']:,.1f}", ""),
    ]).replace("class='hp-nums'", "class='hp-nums hp-nums4'") + "</div>")
    cells = m[["cx", "cy"]].copy()
    cells["block"] = f
    sd = m["rf_ensemble_sd_t_ha"]
    cols = split("yield", [1, 1], gap="medium")
    with cols[0]:
        _map_head("A · From field samples", m["kriging_t_ha"],
                  "Measured at harvest and interpolated between the sampling points.")
        tips = [IX._tip(t=f"{y:,.1f} t/ha", a="Interpolated from the measured samples",
                        b=f"From satellite NDVI here: {o:,.1f} t/ha") for y, o in zip(m["kriging_t_ha"], m["rf_t_ha"])]
        _field_map(f, cells, yield_colors(m["kriging_t_ha"]), tips, width_px=520, height=440,
                   key=f"map_yield_kr_{f}")
    with cols[1]:
        _map_head("B · From satellite NDVI", m["rf_t_ha"],
                  f"Estimated from the {short(r['excel_date'])} satellite image by a model trained on the samples.")
        tips = [IX._tip(t=f"{y:,.1f} t/ha", a="Estimated from satellite NDVI", b=f"NDVI {n_:.2f}",
                        c=f"Spread of {ms['n_repeats']} models: ± {s_:,.1f} t/ha",
                        d=f"From field samples here: {o:,.1f} t/ha")
                for y, n_, s_, o in zip(m["rf_t_ha"], m["ndvi"], sd, m["kriging_t_ha"])]
        _field_map(f, cells, yield_colors(m["rf_t_ha"]), tips, width_px=520, height=440,
                   key=f"map_yield_rf_{f}")
    present = sorted(set(yield_class(m["rf_t_ha"])) | set(yield_class(m["kriging_t_ha"])))
    items = [(YIELD_LABELS[k], T.YIELD_RAMP[k]) for k in present]
    legend(items, "Yield in t/ha · same classes on both maps", tight=True)
    if better:
        acc = (f"<b>Map B error: {ms['selected_test_mae']:,.1f} t/ha</b> on {ms['n_test']} test points, against "
               f"{ms['selected_null_test_mae']:,.1f} t/ha for the field average: map B did better than the field "
               "average. ")
    else:
        acc = (f"<b>Map B was less accurate than simply using the field average</b> on its {ms['n_test']} test "
               f"points ({ms['selected_test_mae']:,.1f} vs {ms['selected_null_test_mae']:,.1f} t/ha). Use it to show "
               "the method, not as a reliable yield map for this field. ")
    acc += ("MAE (mean absolute error) is the average gap between estimated and measured yield at points the model "
            "did not see; single estimates can be further off.")
    note(acc, "info" if better else "alert")
    _planning_source(f, better)
    with st.expander("Detailed comparison and accuracy"):
        detail(f, m, ms)
    with st.expander("Methods: how map B was made"):
        md("<div style='font-size:14px;color:var(--text2);line-height:1.6'>"
           "<b>Map A</b> is the kriging surface from the measured samples (the default map for harvest planning). "
           "Where there is no sample, its values are interpolated, not measured.<br>"
           "<b>Map B</b> comes from a <b>new Random Forest reconstruction</b> of the article's method with NDVI only: "
           f"one model per image date, {ms['n_train']} training and {ms['n_test']} test points, 5-fold "
           f"cross-validation, {ms['n_repeats']} random train/test splits. The map model is the split with the lowest "
           "training error (the article's rule); its error on its own test points is the value shown above. NDVI was "
           "taken from Sentinel-2 Level-1C images in Earth Engine instead of SCP/QGIS. The samples were collected "
           "at harvest; the image is from earlier in the season, so the map estimates final yield from the canopy "
           "seen on that date, not the roots present on that date.<br>"
           "<b>Published results.</b> The article used H2O AutoML; those models cannot be recovered and are shown "
           f"only as reference values ({esc(ms['automl_algorithm'])}: training {ms['automl_train_mae']:,.2f}, "
           f"validation {ms['automl_test_mae']:,.2f} t/ha). They are not the model behind Map B."
           + ("<br><b>Winter:</b> the article's best winter map used GNDVI (440 GDD), not NDVI; this page shows the "
              "NDVI-only result." if f == "AREA_2" else "")
           + "<br><b>Yield classes.</b> The app uses the five classes listed in the article's methods (Section 2.6). "
             "The article's results text mentions six yield classes; the six 5 t/ha classes in the methods belong "
             "to its error map. Both fields and both maps use the same five classes here.</div>")
    caption("Historical data: the 2018 yield maps come from root samples dug at harvest. The next pages use the chosen "
            "map to demonstrate a hypothetical harvest plan; a real season would need its own yield estimates and "
            "pre-harvest inspections.")
    go("Next: continue to harvest planning", "today", "go_yield", icon=NEXT)


def _map_head(title: str, v: pd.Series, text: str):
    md(f"<div style='font-size:17px;font-weight:650;margin:6px 0 2px'>{esc(title)}</div>"
       f"<div class='hp-cap' style='min-height:38px'>{text}</div>"
       f"<div style='display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 4px'>"
       f"<span class='hp-chip'>Average <b>{v.mean():,.1f} t/ha</b></span>"
       f"<span class='hp-chip'>Total <b>{(v * 0.01).sum():,.1f} t</b></span></div>")


def _planning_source(f: str, better: bool):
    if st.session_state.get("s_ysrc") not in R.YIELD_SOURCES:
        st.session_state["s_ysrc"] = "kriging"
    with st.container(border=True, key="plan_source"):
        cur = S("s_ysrc")
        md("<div style='display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap'>"
           "<div style='font-size:17px;font-weight:650'>Use for harvest planning</div>"
           f"<span class='hp-chip' style='border-color:var(--text)'>Active: <b>{SOURCE_LABEL[cur]}</b>"
           f"{' (default)' if cur == 'kriging' else ''}</span></div>"
           "<div class='hp-cap' style='margin:2px 0 8px'>The harvest-planning pages (zones, production, boxes, crew "
           "time, schedule, outlook and report) use this map. Viewing the maps above does not change it.</div>")
        st.segmented_control("Yield map used for harvest planning", list(R.YIELD_SOURCES), key="s_ysrc",
                             required=True, label_visibility="collapsed",
                             format_func=lambda k: SOURCE_LABEL[k] + (" (default)" if k == "kriging" else ""))
        if S("s_ysrc") == "ndvi_rf":
            caption("Harvest planning now uses map B for both areas. "
                    + ("" if better else "In this area map B was less accurate than the field average on its test "
                                         "points. ")
                    + "You can switch back here at any time.")


def detail(f: str, m: pd.DataFrame, ms: dict):
    rows = []
    kc, rc = yield_class(m["kriging_t_ha"]), yield_class(m["rf_t_ha"])
    for k in range(len(YIELD_LABELS) - 1, -1, -1):
        a_, b_ = (kc == k).mean(), (rc == k).mean()
        if a_ or b_:
            rows.append([IX.cell(f"{YIELD_LABELS[k]} t/ha"), IX.cell(f"{a_:.0%}", a_), IX.cell(f"{b_:.0%}", b_)])
    left, right = st.columns(2, gap="large")
    with left:
        section("Share of the field in each yield class")
        IX.table([{"label": "Yield class"}, {"label": "A · From field<br>samples"},
                  {"label": "B · From satellite<br>NDVI"}], rows, key=f"yield_cmp_{f}", row_px=36)
        caption("Map A is interpolated from the same samples that trained map B, so agreement between them is not "
                "independent validation.")
    with right:
        section("Accuracy of the NDVI model (t/ha)")
        acc = [
            [IX.cell("<b>Map model</b><span class='sub'>the model behind map B</span>"),
             IX.cell(f"<b>{ms['selected_test_mae']:,.2f}</b>", ms["selected_test_mae"]),
             IX.cell(f"{ms['selected_null_test_mae']:,.2f}", ms["selected_null_test_mae"])],
            [IX.cell(f"Typical over {ms['n_repeats']} splits<span class='sub'>median; middle half "
                     f"{ms['q25_test_mae']:,.2f}–{ms['q75_test_mae']:,.2f}</span>"),
             IX.cell(f"{ms['median_test_mae']:,.2f}", ms["median_test_mae"]),
             IX.cell(f"{ms['null_test_mae']:,.2f}", ms["null_test_mae"])],
        ]
        IX.table([{"label": "NDVI model (reconstruction)"}, {"label": "MAE on<br>test points"},
                  {"label": "Field-average<br>guess"}], acc, key=f"yield_acc_{f}", row_px=50)
        caption(f"Map model on its {ms['n_test']} test points: R² {ms['selected_test_r2']:.2f}, root mean square error "
                f"{ms['selected_test_rmse']:,.2f} t/ha. The typical value shows how the method behaves over many "
                "random splits; it is not the error of map B. MAE is an average, not a range that every estimate "
                "falls within.")
