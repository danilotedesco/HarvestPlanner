"""Farmer/Extension PDF report (reportlab + matplotlib), one field per report.

Every number is tagged with its evidence class, assumptions are printed on the first
page, and the yield-unit status is shown prominently while it is unconfirmed.
"""
from __future__ import annotations

import io
from datetime import date
from typing import Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.enums import TA_LEFT  # noqa: E402
from reportlab.lib.pagesizes import letter  # noqa: E402
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import inch  # noqa: E402
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer,  # noqa: E402
                                Table, TableStyle)

from . import __version__  # noqa: E402
from . import brand  # noqa: E402
from .engine import STRATEGY_LABELS, strategy_comparison  # noqa: E402
from .maps import (CLASS_COLORS, INK, INK2, NEUTRAL, ORANGE_RAMP, BLUE_RAMP, day_colors, hex_to_rgb,  # noqa: E402
                   sequential_colors, static_map)
from .scenario import ScenarioResults  # noqa: E402
from .testdig import STATE_ACTIONS, STATE_COLORS  # noqa: E402
from .units import DisplayUnits  # noqa: E402

ACCENT = colors.HexColor(brand.ACCENT)
RULE = colors.HexColor(brand.RULE)


def _grower_words(text: str) -> str:
    """Engine state names -> the grower words used in the app (Ready, Dig to check, Hold, Not yet)."""
    import re as _re
    out = _re.sub(r" \(tier \d of 4\)", "", str(text))
    for state, word in brand.GROWER.items():
        out = out.replace(state, word)
    return out


def _styles():
    ss = getSampleStyleSheet()
    base = ParagraphStyle("base", parent=ss["Normal"], fontName="Helvetica", fontSize=9.5, leading=13,
                          textColor=colors.HexColor(INK))
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=10.5, textColor=colors.HexColor(INK2)),
        "h1": ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=18, leading=22, spaceAfter=4),
        "h2": ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=12.5, leading=16,
                             spaceBefore=10, spaceAfter=4, textColor=ACCENT),
        "kicker": ParagraphStyle("kicker", parent=base, fontName="Helvetica-Bold", fontSize=8, leading=10,
                                 textColor=ACCENT, alignment=TA_LEFT),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.2, leading=10.2),
    }


def _table(data, widths, header=True, zebra=True, align_right_from=1):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    st = [("FONT", (0, 0), (-1, -1), "Helvetica", 8.2),
          ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor(INK)),
          ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.HexColor(INK2)),
          ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
          ("ALIGN", (align_right_from, 1), (-1, -1), "RIGHT")]
    if header:
        st.append(("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.2))
    if zebra:
        for r in range(1, len(data)):
            if r % 2 == 0:
                st.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor("#f6f5f2")))
    t.setStyle(TableStyle(st))
    return t


def _fig_to_image(fig, width_in: float, max_height_in: Optional[float] = None) -> Image:
    """Matplotlib figure -> ReportLab image with its TRUE proportions.

    v0.10.0 fix: the figure is saved with ``bbox_inches="tight"``, which crops it, so the saved PNG
    no longer has the figure's width/height ratio. Earlier versions sized the image from the
    uncropped figure, which stretched maps. The size now comes from the saved PNG's own pixels;
    ``max_height_in`` shrinks (never stretches) tall images."""
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=200, bbox_inches="tight", pad_inches=0.04, facecolor="white")
    plt.close(fig)
    w_px, h_px = png_size(buf.getvalue())
    buf.seek(0)
    width, height = width_in, width_in * h_px / w_px
    if max_height_in and height > max_height_in:
        width, height = width * max_height_in / height, max_height_in
    img = Image(buf, width=width * inch, height=height * inch)
    img.hAlign = "CENTER"
    return img


def png_size(data: bytes) -> tuple:
    """(width, height) in pixels from a PNG header."""
    import struct
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    return struct.unpack(">II", data[16:24])


def _maps_figure(res: ScenarioResults, field: str):
    g = res.fields[field]
    fr = res.results[field]
    yf, cv = fr.cells["yield_first"], fr.cells["conventional_sweep_proxy"]
    n_days = int(max(1, pd.concat([yf["last_harvest_day"], cv["last_harvest_day"]]).max(skipna=True) or 1))
    fig, axes = plt.subplots(1, 3, figsize=(11, 5.0))
    static_map(axes[0], g.cells, sequential_colors(g.cells["yield_kg_ha"].to_numpy()), g.cell_w, g.cell_h,
               "Estimated yield (interpolated)")
    for ax, c, title in ((axes[1], yf, "Progressive plan"), (axes[2], cv, "Conventional sweep (proxy)")):
        days = c["first_harvest_day"].astype("Float64").to_numpy(dtype=float, na_value=np.nan)
        cols = day_colors(days, n_days)
        static_map(ax, c, cols, g.cell_w, g.cell_h, title, scalebar=False)
    from matplotlib.patches import Patch
    handles = [Patch(color=np.array(day_colors(np.array([d]), n_days)[0]) / 255, label=f"Day {d}")
               for d in range(1, min(n_days, 8) + 1)]
    handles.append(Patch(color=np.array(hex_to_rgb(NEUTRAL)) / 255, label="Not harvested in window"))
    fig.legend(handles=handles, loc="lower center", ncol=min(len(handles), 9), frameon=False, fontsize=7.5)
    lo, hi = np.nanpercentile(g.cells["yield_kg_ha"], [2, 98])
    fig.text(0.04, 0.12, f"Yield colour: light {lo / 1000:.0f} t/ha  ->  dark {hi / 1000:.0f} t/ha "
                         f"({'unit unconfirmed' if not res.config.yield_unit_confirmed else res.config.yield_unit})",
             fontsize=7, color=INK2)
    fig.subplots_adjust(bottom=0.2, wspace=0.05)
    return fig


def _evidence_box(st):
    rows = [["Evidence class", "What it means here"],
            ["Observed", "Yield sample points; test digs; weather records."],
            ["Interpolated", "Kriged 10 m estimated-yield map built from the field inspection sample points."],
            ["Assumed", "Crew size, productivity, yield unit, row direction, planning window."],
            ["Simulated", "Harvest order, daily footprint and capacity accounting."],
            ["Literature sensitivity", "Bulking what-if from published rates; never added to the map."],
            ["Calibrated estimate", "Latest test dig plus growth fitted to repeated local digs, with uncertainty."]]
    return _table([[Paragraph(a, st["cell"]), Paragraph(b, st["cell"])] for a, b in rows],
                  [1.5 * inch, 5.4 * inch], align_right_from=9)


def build_field_report(res: ScenarioResults, field: str, units: DisplayUnits = DisplayUnits("metric"),
                       readiness: Optional[pd.DataFrame] = None, readiness_synthetic: bool = False,
                       farm_name: str = "", prepared_by: str = "", notes: str = "") -> bytes:
    st = _styles()
    cfg = res.config
    g = res.fields[field]
    fr = res.results[field]
    s = fr.summary.set_index("strategy")
    comp = strategy_comparison(fr)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.7 * inch, rightMargin=0.7 * inch,
                            topMargin=0.65 * inch, bottomMargin=0.65 * inch,
                            title=f"Progressive harvest report - {field}", author=prepared_by or "harvestplanner")
    story = []
    story.append(Paragraph("LEVEL 1 · RETROSPECTIVE SPATIAL DEMONSTRATION · APPLIED RESEARCH PROTOTYPE", st["kicker"]))
    story.append(Paragraph(f"Field report: {field}", st["h1"]))
    meta = f"{farm_name + ' · ' if farm_name else ''}Generated {date.today():%B %d, %Y}" \
           f"{' · Prepared by ' + prepared_by if prepared_by else ''} · software v{__version__}"
    story.append(Paragraph(meta, st["small"]))
    story.append(Spacer(1, 8))

    unit_txt = (f"Yield unit <b>{cfg.yield_unit}</b> is <b>{'confirmed' if cfg.yield_unit_confirmed else 'NOT YET CONFIRMED'}</b>."
                + ("" if cfg.yield_unit_confirmed else " The magnitude rules out t/ha, g/m2 and bu/acre but cannot "
                   "separate kg/ha from lb/acre (12% apart). All production, area and labour figures depend on it."))
    box = Table([[Paragraph(unit_txt, st["base"])]], colWidths=[7.0 * inch])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fff4dc" if not cfg.yield_unit_confirmed else "#eaf5ea")),
                             ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#c98500" if not cfg.yield_unit_confirmed else "#0ca30c")),
                             ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(box)
    story.append(Spacer(1, 6))

    story.append(Paragraph("What this report shows", st["h2"]))
    story.append(Paragraph(
        "A <b>retrospective spatial demonstration</b>: the map is the field's <b>estimated</b> yield from inspection samples, so it "
        "already contains all root growth up to harvest. It is used to show how a crew's daily capacity would be "
        "spent if the highest-yielding connected zones were harvested first, compared with a simple row-by-row "
        "sweep. High mapped yield is <b>not</b> evidence that a zone is ready; readiness comes from test digs.",
        st["base"]))

    story.append(Paragraph("Key numbers", st["h2"]))
    win = "whole field" if cfg.run_to_completion else f"{cfg.working_days}-day window"
    kpi = [["Item", "Value", "Evidence"],
           ["Mapped field area", units.fmt_area(g.area_ha), "Interpolated grid"],
           ["Estimated production", units.fmt_mass(g.production_kg), "Interpolated × assumed unit"],
           ["Mean mapped yield", units.fmt_yield(g.mean_yield_kg_ha), "Interpolated × assumed unit"],
           ["Crew", f"{cfg.workers} people × {cfg.productivity_kg_per_person_day:,.0f} kg/person/day", "Assumed"],
           ["Digging limit", units.fmt_area(cfg.dig_capacity_ha_per_day) + "/day" if cfg.dig_capacity_ha_per_day else "none", "Assumed"],
           [f"Harvested in {win} – progressive", f"{units.fmt_mass(comp['yield_first_kg'])} on {units.fmt_area(comp['yield_first_area_ha'], 3)}", "Simulated"],
           [f"Harvested in {win} – conventional proxy", f"{units.fmt_mass(comp['conventional_kg'])} on {units.fmt_area(comp['conventional_area_ha'], 3)}", "Simulated"],
           ["Days for this crew to finish the field", f"{s.loc['yield_first', 'estimated_days_to_harvest_entire_field_at_this_crew_capacity']:.0f} working days", "Simulated"]]
    story.append(_table([[Paragraph(str(c), st["cell"]) for c in r] for r in kpi], [2.6 * inch, 2.9 * inch, 1.5 * inch], align_right_from=9))
    story.append(Spacer(1, 4))
    if comp["kg_difference"] == 0 or abs(comp["kg_difference"]) < 1e-6:
        msg = ("Both plans harvest the <b>same mass</b> because capacity is set in kg/person/day. The progressive plan "
               f"reaches it on {abs(comp['area_reduction_pct']):.0f}% {'less' if comp['area_difference_ha'] > 0 else 'more'} area. "
               "That is a footprint difference, <b>not a demonstrated labour saving</b>.")
    else:
        msg = (f"With the digging-area limit, the progressive plan harvests {units.fmt_mass(abs(comp['kg_difference']))} "
               f"{'more' if comp['kg_difference'] > 0 else 'less'} in the window. This follows mechanically from "
               "harvesting higher-yield ground first under an area limit; it must be verified against real operations.")
    story.append(Paragraph(msg, st["small"]))

    story.append(Paragraph("Evidence classes", st["h2"]))
    story.append(_evidence_box(st))
    story.append(PageBreak())

    story.append(Paragraph("Maps", st["h2"]))
    story.append(_fig_to_image(_maps_figure(res, field), 7.0))
    story.append(Paragraph("Cells are 10 m × 10 m. Harvest colours show the day each cell is first dug. The conventional "
                           "sweep follows an assumed row direction; replace it with the grower's actual sequence.", st["small"]))

    story.append(Paragraph("Daily plan – progressive (simulated)", st["h2"]))
    d = fr.daily["yield_first"]
    d = d[d["harvested_kg"] > 0].head(30)
    rows = [["Day", "Harvested", "Area", "Worker-days", "Limited by", "Cumulative"]]
    for _, r in d.iterrows():
        rows.append([int(r["day"]), units.fmt_mass(r["harvested_kg"]), units.fmt_area(r["harvested_area_ha"], 3),
                     f"{r['equivalent_workers_used']:.1f}", r["binding_constraint"], units.fmt_mass(r["cumulative_harvested_kg"])])
    story.append(_table(rows, [0.5 * inch, 1.2 * inch, 1.1 * inch, 1.0 * inch, 1.4 * inch, 1.3 * inch]))

    story.append(Paragraph("Priority zones (connected cells of the same within-field yield class)", st["h2"]))
    z = fr.subareas.sort_values("subarea_priority").head(10)
    rows = [["Priority", "Zone", "Class", "Area", "Mean yield", "Production", "Crew-days"]]
    for _, r in z.iterrows():
        rows.append([int(r["subarea_priority"]), r["subarea_id"].replace(field + "_", ""), r["yield_class_label"],
                     units.fmt_area(r["area_ha"]), units.fmt_yield(r["mean_yield_kg_ha"]),
                     units.fmt_mass(r["potential_production_kg"]), f"{r['days_for_current_crew_to_harvest_full_subarea']:.1f}"])
    story.append(_table(rows, [0.6 * inch, 0.8 * inch, 1.0 * inch, 0.9 * inch, 1.1 * inch, 1.1 * inch, 0.9 * inch]))
    story.append(Paragraph("Yield classes are within-field quartiles; a 'Highest' zone in one field is not comparable "
                           "with a 'Highest' zone in another.", st["small"]))

    if readiness is not None and not readiness.empty:
        story.append(PageBreak())
        story.append(Paragraph("Harvest readiness from test digs" + (" — SYNTHETIC DEMO DATA" if readiness_synthetic else ""), st["h2"]))
        if readiness_synthetic:
            story.append(Paragraph("<font color='#d03b3b'><b>The test-dig records used here are synthetic examples "
                                   "for demonstrating the workflow. They are not measurements from this field.</b></font>", st["base"]))
        rr = readiness[readiness["field"] == field] if "field" in readiness else readiness
        rows = [["Block", "Action", "U.S. No. 1", "Confidence", "Why"]]
        for _, r in rr.iterrows():
            share = "" if pd.isna(r.get("us1_share")) else f"{r['us1_share']:.0%}"
            rows.append([Paragraph(str(r["block"]), st["cell"]), Paragraph(f"<b>{r['state']}</b>", st["cell"]),
                         share, Paragraph(str(r["confidence"]), st["cell"]), Paragraph(str(r["reasons"]), st["cell"])])
        t = _table(rows, [0.8 * inch, 1.2 * inch, 0.8 * inch, 1.0 * inch, 3.2 * inch], align_right_from=2)
        for i, (_, r) in enumerate(rr.iterrows(), start=1):
            t.setStyle(TableStyle([("LINEBEFORE", (0, i), (0, i), 4, colors.HexColor(STATE_COLORS[r["state"]]))]))
        story.append(t)
        story.append(Spacer(1, 4))
        story.append(Paragraph(" · ".join(f"<b>{k}</b>: {v}" for k, v in STATE_ACTIONS.items()), st["small"]))

    story.append(Paragraph("Bulking during the harvest window — literature sensitivity only", st["h2"]))
    b = res.bulking[field]["yield_first"]
    rows = [["Scenario", "g/plant/week", "plants/acre", "kg/ha/day", "Potential bulking on standing crop"]]
    for _, r in b.iterrows():
        rows.append([r["scenario"], f"{r['g_per_plant_week']:.0f}", f"{r['plants_per_acre']:,.0f}",
                     f"{r['rate_kg_ha_day']:.0f}", units.fmt_mass(r["theoretical_bulking_kg"])])
    story.append(_table(rows, [1.7 * inch, 0.9 * inch, 0.9 * inch, 0.9 * inch, 2.6 * inch]))
    story.append(Paragraph(
        f"Basis: {b['basis'].iat[0]}. Standing exposure {b['standing_ha_days'].iat[0]:.1f} ha-days. These are "
        "<b>not</b> gains for this field and are <b>not</b> added to the final-yield map (which already includes all "
        "growth). Published rates (Lowe & Wilson 1974, via Wilson 1982) may be dry-matter values; population from UGA "
        "Bulletin 1489. A calibrated estimate needs repeated local test digs.", st["small"]))

    story.append(Paragraph("Limitations and next data needed", st["h2"]))
    lim = [
        "Confirm the yield unit and whether the map is total or marketable roots.",
        "Record planting date, cultivar and plant population per block.",
        "Collect repeated, georeferenced test digs (≥ 4 dates, ≥ 3 samples per block per date) with weights by grade.",
        "Replace the conventional-sweep proxy with the grower's actual row direction and harvest sequence.",
        "Record actual harvest dates, area, weight, grades, crew hours and delays to evaluate the plan.",
    ]
    for l in lim:
        story.append(Paragraph("• " + l, st["base"]))
    if notes:
        story.append(Paragraph("Notes", st["h2"]))
        story.append(Paragraph(notes, st["base"]))

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor(INK2))
        canvas.drawString(0.7 * inch, 0.4 * inch, f"{field} · advisory decision support; grower judgment and test digging remain essential")
        canvas.drawRightString(letter[0] - 0.7 * inch, 0.4 * inch, f"Page {doc_.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# =========================================================================== Level 2 decision report
def _action_map_figure(cells_blocks, table):
    from .maps import static_map
    names = list(cells_blocks)
    fig, axes = plt.subplots(1, len(names), figsize=(5.5 * len(names), 4.6))
    axes = np.atleast_1d(axes)
    for ax, f in zip(axes, names):
        c = cells_blocks[f]
        sub = table[table["field"] == f]
        act = dict(zip(sub["block"], sub["final_action"]))
        cols = np.array([hex_to_rgb(STATE_COLORS.get(act.get(b, ""), NEUTRAL)) for b in c["block"]])
        static_map(ax, c, cols, float(np.sqrt(c["area_m2"].iloc[0])), float(np.sqrt(c["area_m2"].iloc[0])), f)
        for b, g in c.groupby("block", sort=False):
            ax.text(g["cx"].mean(), g["cy"].mean(), f"{b}\n{brand.GROWER.get(act.get(b, ''), act.get(b, ''))}", ha="center", va="center", fontsize=7.5,
                    color=INK, bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.85))
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(color=c, label=brand.GROWER[a]) for a, c in STATE_COLORS.items()], loc="lower center",
               ncol=4, frameon=False, fontsize=8)
    fig.subplots_adjust(bottom=0.12, wspace=0.05)
    return fig


def build_decision_report(table: pd.DataFrame, calendar: pd.DataFrame, block_plan: pd.DataFrame,
                          constraints: pd.DataFrame, answers: dict, ops, rules, as_of,
                          units: DisplayUnits = DisplayUnits("metric"), cells_blocks=None,
                          digs_synthetic: bool = False, comparison: Optional[pd.DataFrame] = None,
                          actual_synthetic: bool = False, farm_name: str = "", prepared_by: str = "",
                          notes: str = "") -> bytes:
    """Grower-facing Level 2 report answering the six practical questions."""
    st = _styles()
    U = units
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.7 * inch, rightMargin=0.7 * inch,
                            topMargin=0.65 * inch, bottomMargin=0.65 * inch, title="Harvest decision report",
                            author=prepared_by or "harvestplanner")
    S = []
    S.append(Paragraph("LEVEL 2 · HARVEST DECISION SUPPORT · APPLIED RESEARCH PROTOTYPE", st["kicker"]))
    S.append(Paragraph("Harvest decision report", st["h1"]))
    S.append(Paragraph(f"{farm_name + ' · ' if farm_name else ''}Situation as of {pd.Timestamp(as_of):%B %d, %Y} · generated "
                       f"{date.today():%B %d, %Y}{' · prepared by ' + prepared_by if prepared_by else ''} · v{__version__}",
                       st["small"]))
    S.append(Spacer(1, 6))
    warn = []
    if digs_synthetic:
        warn.append("<b>The test-dig records behind these recommendations are SYNTHETIC demonstration data.</b> "
                    "They show how the tool works; they are not findings for these fields.")
    if actual_synthetic:
        warn.append("<b>The actual-harvest records are SYNTHETIC demonstration data.</b>")
    warn.append("Recommendations are advisory. Readiness comes from test digs against the grower's targets; field "
                "conditions and the grower's judgment decide. Results from demonstration fields are not validation for "
                "other regions.")
    box = Table([[Paragraph("<br/>".join(warn), st["base"])]], colWidths=[7.0 * inch])
    box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fdecea" if digs_synthetic else "#f6f5f2")),
                             ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#d03b3b" if digs_synthetic else "#c3c2b7")),
                             ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    S.append(box)

    # ---- the six questions
    S.append(Paragraph("Answers", st["h2"]))
    nx = answers.get("harvest_next_row")
    q = []
    if nx is not None:
        rng = ""
        if np.isfinite(nx["est_production_lo_kg"]):
            rng = f" (range {U.fmt_mass(nx['est_production_lo_kg'])}–{U.fmt_mass(nx['est_production_hi_kg'])})"
        q.append(["1. Which area should be harvested next?",
                  f"<b>{answers['harvest_next']}</b>. {_grower_words(nx['rank_basis'])}. About {U.fmt_mass(nx['est_production_kg'])}{rng} "
                  f"on {U.fmt_area(nx['area_ha'])}; source: {nx['estimate_source']}."])
    else:
        q.append(["1. Which area should be harvested next?",
                  "No block currently meets the target with adequate confidence and workable conditions."])
    dig = table[table["final_action"] == "Test-dig"]
    q.append(["2. Which area needs another test dig?",
              "; ".join(f"<b>{r['field']} · {r['block']}</b> – {r['reasons']}" for _, r in dig.iterrows()) or "None."])
    q.append(["3. How much area and production are involved?",
              f"{U.fmt_area(answers['harvest_area_ha'])} and about {U.fmt_mass(answers['harvest_kg'])} in blocks with a "
              "harvest decision."])
    h = table[table["final_action"] == "Harvest candidate"]
    per = "; ".join(f"{r['field']} · {r['block']}: {r['worker_days_needed']:,.0f} worker-days, "
                    f"{r['workers_to_finish_in_target_days']} workers to finish in {ops.target_finish_days} days"
                    for _, r in h.iterrows() if np.isfinite(r["worker_days_needed"]))
    q.append(["4. How many workers and days are needed?",
              f"{answers['worker_days']:,.0f} worker-days in total; with {ops.workers} workers at "
              f"{ops.kg_per_worker_day:,.0f} kg/person/day the calendar uses {answers['calendar_days']} harvest day(s) "
              f"within the {ops.horizon_days}-day horizon. " + (per + ". " if per else "")
              + ("Not finished within the horizon: " + ", ".join(answers.get("unfinished", [])) + "."
                 if answers.get("unfinished") else "")])
    lim = ", ".join(f"{r['limited_by']} on {r['days']} day(s)" for _, r in constraints.iterrows()) if not constraints.empty else "none"
    blocked = "; ".join(answers["blocked"]) or "no field-access blockers recorded"
    caps = [f"crew {ops.picking_kg_day:,.0f} kg/day"]
    if ops.dig_ha_day:
        caps.append(f"digging {U.fmt_area(ops.dig_ha_day)}/day")
    if ops.haul_kg_per_day:
        caps.append(f"hauling {ops.haul_kg_per_day:,.0f} kg/day")
    if ops.curing_intake_kg_per_day:
        caps.append(f"curing intake {ops.curing_intake_kg_per_day:,.0f} kg/day")
    if ops.storage_remaining_kg:
        caps.append(f"storage space {U.fmt_mass(ops.storage_remaining_kg)}")
    q.append(["5. What operational constraints should be considered?",
              f"Daily limit reached by: {lim}. Capacities: {', '.join(caps)}. Blockers: {blocked}."])
    if comparison is not None and not comparison.empty:
        parts = []
        for _, r in comparison.iterrows():
            seg = [f"<b>{r['field']} · {r['block']}</b>"]
            if pd.notna(r.get("start_vs_plan_days")):
                seg.append(f"start {r['start_vs_plan_days']:+.0f} d vs plan")
            if pd.notna(r.get("estimate_error_pct")):
                seg.append(f"yield estimate {r['estimate_error_pct']:+.0f}% vs actual")
            if pd.notna(r.get("labour_vs_plan_pct")):
                seg.append(f"labour {r['labour_vs_plan_pct']:+.0f}% vs plan")
            if pd.notna(r.get("kg_per_worker_hour")):
                seg.append(f"{r['kg_per_worker_hour']:,.0f} kg/worker-hour")
            parts.append(", ".join(seg))
        q.append(["6. What happened compared with the recommendation?",
                  "; ".join(parts) + ". These are measured differences, not evidence of a labour or economic benefit."])
    else:
        q.append(["6. What happened compared with the recommendation?",
                  "No actual harvest records were loaded for comparison."])
    S.append(_table([[Paragraph(a, st["cell"]), Paragraph(b, st["cell"])] for a, b in q],
                    [2.0 * inch, 5.0 * inch], header=False, align_right_from=9))

    if cells_blocks:
        S.append(Paragraph("Block actions on the map", st["h2"]))
        S.append(_fig_to_image(_action_map_figure(cells_blocks, table), 7.0))
    S.append(PageBreak())

    S.append(Paragraph("Ranked blocks", st["h2"]))
    rows = [["#", "Block", "Action", "U.S. No. 1", f"Mkt {U.yield_label}", "Production", "Worker-days", "Basis"]]
    for _, r in table.iterrows():
        rows.append([int(r["final_priority"]), Paragraph(f"{r['field']} · {r['block']}", st["cell"]),
                     Paragraph(f"<b>{brand.GROWER.get(r['final_action'], r['final_action'])}</b>" + (" (grower)" if r["decided_by"] == "grower" else ""), st["cell"]),
                     "" if pd.isna(r["us1_share"]) else f"{r['us1_share']:.0%}",
                     "" if not np.isfinite(r["est_marketable_kg_ha"]) else f"{U.yld(r['est_marketable_kg_ha']):,.1f}",
                     "" if not np.isfinite(r["est_production_kg"]) else U.fmt_mass(r["est_production_kg"]),
                     "" if not np.isfinite(r["worker_days_needed"]) else f"{r['worker_days_needed']:,.0f}",
                     Paragraph(str(r["estimate_source"]).split(" (")[0], st["cell"])])
    t = _table(rows, [0.3 * inch, 1.1 * inch, 1.2 * inch, 0.7 * inch, 0.9 * inch, 0.9 * inch, 0.8 * inch, 1.1 * inch],
               align_right_from=3)
    for i, (_, r) in enumerate(table.iterrows(), start=1):
        t.setStyle(TableStyle([("LINEBEFORE", (0, i), (0, i), 4, colors.HexColor(STATE_COLORS.get(r["final_action"], NEUTRAL)))]))
    S.append(t)
    S.append(Paragraph(f"Ranking: action tier, then oversizing risk, then U.S. No. 1 above the {rules.target_us1_share:.0%} "
                       "target, then expected target date, then confidence. The estimated yield map is not used.",
                       st["small"]))

    if not block_plan.empty:
        S.append(Paragraph("Harvest calendar (simulated)", st["h2"]))
        rows = [["Block", "Start", "End", "Planned", "Area", "Note"]]
        for _, r in block_plan.iterrows():
            rows.append([f"{r['field']} · {r['block']}",
                         "" if pd.isna(r["planned_start"]) else f"{pd.Timestamp(r['planned_start']):%a %b %d}",
                         "" if pd.isna(r["planned_end"]) else f"{pd.Timestamp(r['planned_end']):%a %b %d}",
                         U.fmt_mass(r["planned_kg"]), U.fmt_area(r["planned_area_ha"]), r["note"]])
        S.append(_table(rows, [1.4 * inch, 1.0 * inch, 1.0 * inch, 1.0 * inch, 0.9 * inch, 1.7 * inch], align_right_from=3))

    S.append(Paragraph("How the numbers were made", st["h2"]))
    for line in [
        "<b>Readiness</b> (observed): test-dig weights by grade per sampled row length × bed width, averaged per block "
        "and date with 90% intervals; compared with the grower's U.S. No. 1, jumbo and cull targets.",
        "<b>Production</b> (calibrated estimate): latest observed marketable yield plus the growth increment fitted to "
        "repeated digs on crop age (days after planting or degree days); observed value only when growth cannot be "
        "fitted; the estimated yield map is used only where no dig exists, and is labelled retrospective.",
        "<b>Calendar</b> (simulated): blocks in priority order, each day limited by the tightest of picking, digging, "
        "hauling and curing intake, with storage space, days off and no-harvest dates respected.",
        "<b>Not included</b>: literature bulking rates (exploratory only), costs and prices, root damage and losses.",
    ]:
        S.append(Paragraph("• " + line, st["base"]))
    if notes:
        S.append(Paragraph("Notes", st["h2"]))
        S.append(Paragraph(notes, st["base"]))

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor(INK2))
        canvas.drawString(0.7 * inch, 0.4 * inch, "Advisory decision support; test digging and grower judgment remain essential"
                          + (" · SYNTHETIC DEMO DATA" if digs_synthetic else ""))
        canvas.drawRightString(letter[0] - 0.7 * inch, 0.4 * inch, f"Page {doc_.page}")
        canvas.restoreState()

    doc.build(S, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# --------------------------------------------------------------------------- simple farmer documents (v0.5.0)
def build_simple_report(title: str, kicker: str, subtitle: str, items: list, footer_text: str = "",
                        banner: str = "") -> bytes:
    """A short, plain report assembled from content items.

    ``items``: ("h", text) heading · ("p", html) paragraph · ("small", html) · ("note", html) shaded box ·
    ("nums", [(label, value, sub), ...]) key numbers · ("table", rows, widths_in) · ("fig", matplotlib figure,
    width_in). ``banner`` (e.g. a synthetic-data warning) is printed in a red box under the title.
    """
    st = _styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.7 * inch, rightMargin=0.7 * inch,
                            topMargin=0.6 * inch, bottomMargin=0.65 * inch, title=title)
    S = [Paragraph(kicker.upper(), st["kicker"]), Paragraph(title, st["h1"]), Paragraph(subtitle, st["small"]),
         Spacer(1, 6)]
    if banner:
        box = Table([[Paragraph(banner, st["base"])]], colWidths=[7.1 * inch])
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fdecea")),
                                 ("BOX", (0, 0), (-1, -1), 0.6, ACCENT), ("LEFTPADDING", (0, 0), (-1, -1), 8),
                                 ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
        S += [box, Spacer(1, 6)]
    held = None                         # a heading waiting for its content (kept on the same page)
    for it in items:
        kind = it[0]
        if held is not None and kind == "figrow":
            imgs = [_fig_to_image(f_, w_, h_) for f_, w_, h_ in it[1]]
            t = Table([imgs], colWidths=[im.drawWidth + 6 for im in imgs])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
            S.append(KeepTogether([held, t, Spacer(1, 4)]))
            held = None
            continue
        if held is not None and kind == "fig":
            S.append(KeepTogether([held, _fig_to_image(it[1], it[2], it[3] if len(it) > 3 else None),
                                   Spacer(1, 4)]))
            held = None
            continue
        if held is not None:
            S.append(held)
            held = None
        if kind == "h":
            held = Paragraph(it[1], st["h2"])
        elif kind == "p":
            S.append(Paragraph(it[1], st["base"]))
            S.append(Spacer(1, 3))
        elif kind == "small":
            S.append(Paragraph(it[1], st["small"]))
        elif kind == "note":
            box = Table([[Paragraph(it[1], st["small"])]], colWidths=[7.1 * inch])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(brand.SUBTLE)),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5),
                                     ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
            S += [box, Spacer(1, 4)]
        elif kind == "nums":
            cells = [[Paragraph(f"<font size=7.5 color='{INK2}'>{lab.upper()}</font><br/>"
                                f"<font size=15><b>{val}</b></font><br/><font size=7.5 color='{INK2}'>{sub}</font>",
                                st["base"]) for lab, val, sub in it[1]]]
            t = Table(cells, colWidths=[7.1 * inch / len(it[1])] * len(it[1]))
            t.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.HexColor(brand.RULE)),
                                   ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 6)]))
            S += [t, Spacer(1, 6)]
        elif kind == "table":
            rows = [[Paragraph(str(x), st["cell"]) if isinstance(x, str) and len(x) > 28 else x for x in r]
                    for r in it[1]]
            S += [_table(rows, [w * inch for w in it[2]], align_right_from=1), Spacer(1, 4)]
        elif kind == "fig":
            S += [_fig_to_image(it[1], it[2], it[3] if len(it) > 3 else None), Spacer(1, 4)]
        elif kind == "figrow":                      # figures side by side, each with true proportions
            imgs = [_fig_to_image(f_, w_, h_) for f_, w_, h_ in it[1]]
            t = Table([imgs], colWidths=[im.drawWidth + 6 for im in imgs])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
            S += [t, Spacer(1, 4)]
    if held is not None:
        S.append(held)

    def footer(canvas, doc_):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor(INK2))
        canvas.drawString(0.7 * inch, 0.4 * inch, footer_text or
                          f"Sweet Potato Harvest Planner v{__version__} · advisory; test digging and grower judgment decide")
        canvas.drawRightString(letter[0] - 0.7 * inch, 0.4 * inch, f"Page {doc_.page}")
        canvas.restoreState()

    doc.build(S, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


# --------------------------------------------------------------------------- harvest plan report (v0.11.0)
ATTRIBUTION = "Developed by Tedesco · Research prototype · Not an official UGA product"
PAGE_W, PAGE_H = letter
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 0.75 * inch, 0.9 * inch, 0.85 * inch
FRAME_W = PAGE_W - 2 * MARGIN_X                                   # 7.0 in on US Letter
HEAD_BG, ZEBRA = "#ECEBE6", "#F7F7F4"


def _pro_styles():
    st = _styles()
    base = st["base"]
    st.update({
        "title": ParagraphStyle("title", parent=base, fontName="Helvetica-Bold", fontSize=22, leading=26,
                                spaceAfter=2),
        "area": ParagraphStyle("area", parent=base, fontName="Helvetica", fontSize=13, leading=17,
                               textColor=colors.HexColor(INK2)),
        "meta": ParagraphStyle("meta", parent=base, fontSize=8.5, leading=12, textColor=colors.HexColor(INK2)),
        "sec": ParagraphStyle("sec", parent=base, fontName="Helvetica-Bold", fontSize=13, leading=17,
                              spaceBefore=14, spaceAfter=5, textColor=ACCENT),
        "sub": ParagraphStyle("sub", parent=base, fontName="Helvetica-Bold", fontSize=9.8, leading=13,
                              spaceBefore=6, spaceAfter=3),
        "body": ParagraphStyle("body", parent=base, fontSize=9.3, leading=13.2, spaceAfter=4),
        "caption": ParagraphStyle("caption", parent=base, fontName="Helvetica-Oblique", fontSize=7.8, leading=10.2,
                                  textColor=colors.HexColor(INK2), spaceBefore=2, spaceAfter=6),
        "th": ParagraphStyle("th", parent=base, fontName="Helvetica-Bold", fontSize=7.9, leading=9.6,
                             textColor=colors.HexColor(INK)),
        "thr": ParagraphStyle("thr", parent=base, fontName="Helvetica-Bold", fontSize=7.9, leading=9.6,
                              textColor=colors.HexColor(INK), alignment=2),
        "td": ParagraphStyle("td", parent=base, fontSize=8.4, leading=10.6),
        "tdr": ParagraphStyle("tdr", parent=base, fontSize=8.4, leading=10.6, alignment=2),
        "bullet": ParagraphStyle("bullet", parent=base, fontSize=9, leading=12.6, leftIndent=11, bulletIndent=0,
                                 spaceAfter=2.5),
    })
    return st


def pro_table(head, rows, widths_in, align, total=None, zone_colors=None, st=None) -> Table:
    """A report table: shaded header (repeated on every page), numbers right-aligned, subtle alternating rows,
    optional bold total row and a thin zone-colour bar before each row (``zone_colors``: one hex or None per row).
    ``align``: one of "l" / "r" per column."""
    st = st or _pro_styles()

    def P(x, a, hd=False):
        style = (st["thr"] if a == "r" else st["th"]) if hd else (st["tdr"] if a == "r" else st["td"])
        return Paragraph(str(x), style)

    data = [[P(h, a, True) for h, a in zip(head, align)]] if head else []
    data += [[P(x, a) for x, a in zip(r, align)] for r in rows]
    if total is not None:
        data.append([P(f"<b>{x}</b>" if str(x) else "", a) for x, a in zip(total, align)])
    first = 1 if head else 0                       # head=None: a key / value list without a header row
    t = Table(data, colWidths=[w * inch for w in widths_in], repeatRows=first, hAlign="LEFT")
    sty = [("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
           ("TOPPADDING", (0, 0), (-1, -1), 4.2), ("BOTTOMPADDING", (0, 0), (-1, -1), 4.2),
           ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
           ("LINEBELOW", (0, -1), (-1, -1), 0.6, RULE)]
    if head:
        sty += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(HEAD_BG)),
                ("LINEBELOW", (0, 0), (-1, 0), 0.9, colors.HexColor(INK2))]
    else:
        sty += [("LINEABOVE", (0, 0), (-1, 0), 0.9, colors.HexColor(INK2))]
    for r in range(first, len(rows) + first):
        if (r - first) % 2 == 1:
            sty.append(("BACKGROUND", (0, r), (-1, r), colors.HexColor(ZEBRA)))
    if total is not None:
        sty += [("LINEABOVE", (0, -1), (-1, -1), 0.9, colors.HexColor(INK2)),
                ("BACKGROUND", (0, -1), (-1, -1), colors.white)]
    for i, c in enumerate(zone_colors or [], start=first):
        if c:
            sty.append(("LINEBEFORE", (0, i), (0, i), 4, colors.HexColor(c)))
    t.setStyle(TableStyle(sty))
    return t


def _summary_grid(items, st) -> Table:
    """Executive summary: label / value / note tiles, three per row."""
    cells, row = [], []
    for lab, val, sub in items:
        head_, unit = (lab.split("(", 1) + [""])[:2]          # capitals for words, never for units
        cap = head_.upper() + (f"({unit}" if unit else "")
        row.append(Paragraph(f"<font size=7.2 color='{INK2}'>{cap}</font><br/>"
                             f"<font size=13.5><b>{val}</b></font><br/><font size=7.6 color='{INK2}'>{sub}</font>",
                             ParagraphStyle("tile", parent=st["base"], leading=15)))
        if len(row) == 3:
            cells.append(row)
            row = []
    if row:
        cells.append(row + [""] * (3 - len(row)))
    w = FRAME_W / 3
    t = Table(cells, colWidths=[w] * 3, hAlign="LEFT")
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(SUBTLE_BG)),
                           ("LINEBELOW", (0, 0), (-1, -2), 0.6, colors.white),
                           ("LINEAFTER", (0, 0), (-2, -1), 0.6, colors.white),
                           ("LINEBELOW", (0, 0), (-1, -2), 4, colors.white),
                           ("LINEAFTER", (0, 0), (-2, -1), 4, colors.white),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                           ("LEFTPADDING", (0, 0), (-1, -1), 9), ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
    return t


SUBTLE_BG = "#F3F3F0"


def build_plan_report(meta: dict, summary: list, items: list) -> bytes:
    """The farmer harvest-plan report (US Letter, as many pages as needed).

    ``meta``: title, area, generated (date), version, start (text).
    ``summary``: [(label, value, note), ...] executive-summary tiles.
    ``items``: ("sec", title) numbered section heading · ("sub", text) · ("p", html) · ("bullets", [html]) ·
    ("note", html) shaded box · ("fig", figure, width_in, max_height_in, caption) ·
    ("figrow", [(figure, width_in, max_height_in), ...], caption) · ("table", pro_table kwargs, caption).
    A heading is always kept on the same page as the content that follows it; tables of up to 18 rows
    are never split, longer ones repeat their header row on every page."""
    from reportlab.platypus import CondPageBreak
    st = _pro_styles()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=MARGIN_X, rightMargin=MARGIN_X, topMargin=MARGIN_TOP,
                            bottomMargin=MARGIN_BOTTOM, title=f"{meta['title']} — {meta['area']}",
                            author="Tedesco (research prototype)", subject=meta.get("subject", "Harvest plan"))
    S = [Paragraph(meta["title"], st["title"]), Paragraph(meta["area"], st["area"]), Spacer(1, 5),
         Paragraph(f"Generated {meta['generated']:%B %d, %Y} &nbsp;·&nbsp; App version v{meta['version']}"
                   + (f" &nbsp;·&nbsp; {meta['start']}" if meta.get("start") else ""), st["meta"]),
         Paragraph(ATTRIBUTION, st["meta"]), Spacer(1, 10),
         Paragraph("Executive summary", ParagraphStyle("es", parent=st["sec"], spaceBefore=2)),
         _summary_grid(summary, st)]
    if meta.get("summary_note"):
        S.append(Paragraph(meta["summary_note"], st["caption"]))

    def flow(it):
        k = it[0]
        if k == "sub":
            return [Paragraph(it[1], st["sub"])]
        if k == "p":
            return [Paragraph(it[1], st["body"])]
        if k == "bullets":
            return [Paragraph(x, st["bullet"], bulletText="•") for x in it[1]]
        if k == "note":
            box = Table([[Paragraph(it[1], st["small"])]], colWidths=[FRAME_W])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(SUBTLE_BG)),
                                     ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                                     ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
            return [box, Spacer(1, 4)]
        if k == "fig":
            img = _fig_to_image(it[1], it[2], it[3])
            out = [img]
            if len(it) > 4 and it[4]:
                out.append(Paragraph(it[4], ParagraphStyle("capc", parent=st["caption"], alignment=1)))
            return out
        if k == "figrow":
            imgs = [_fig_to_image(f_, w_, h_) for f_, w_, h_ in it[1]]
            gap = 0.15 * inch
            t = Table([imgs], colWidths=[im.drawWidth + gap for im in imgs], hAlign="CENTER")
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                   ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
            out = [t]
            if len(it) > 2 and it[2]:
                out.append(Paragraph(it[2], ParagraphStyle("capc", parent=st["caption"], alignment=1)))
            return out
        if k == "tablefig":                                  # key / value table left, figure right
            kw, fig_, fw, fh = it[1], it[2], it[3], it[4]
            tbl = pro_table(st=st, **kw)
            img = _fig_to_image(fig_, fw, fh)
            tw = sum(kw["widths_in"]) * inch + 0.2 * inch
            row = Table([[tbl, img]], colWidths=[tw, FRAME_W - tw], hAlign="LEFT")
            row.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                     ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
            out = [row]
            if len(it) > 5 and it[5]:
                out.append(Paragraph(it[5], st["caption"]))
            return out
        if k == "table":
            t = pro_table(st=st, **it[1])
            out = [t]
            if len(it) > 2 and it[2]:
                out.append(Paragraph(it[2], st["caption"]))
            return out
        raise ValueError(k)

    def block(it):
        """One content item as a single unit: kept on one page unless it is a long table."""
        fl = flow(it)
        if it[0] == "table" and len(it[1]["rows"]) > 18:
            return fl
        if it[0] == "bullets":
            return fl
        return [KeepTogether(fl)] if len(fl) > 1 else fl

    n_sec, i = 0, 0
    while i < len(items):
        it = items[i]
        nxt = items[i + 1] if i + 1 < len(items) and items[i + 1][0] not in ("sec", "sub") else None
        if it[0] in ("sec", "sub"):
            if it[0] == "sec":
                n_sec += 1
                S.append(CondPageBreak(1.8 * inch))
                head = Paragraph(f"{n_sec}. {it[1]}", st["sec"])
            else:
                head = Paragraph(it[1], st["sub"])
            if nxt is None:
                S.append(head)
                i += 1
                continue
            fl = flow(nxt)
            if nxt[0] == "table" and len(nxt[1]["rows"]) > 18:
                S.append(head)
                S += fl
            elif nxt[0] == "bullets":                         # short lists stay whole with their heading
                S.append(KeepTogether([head] + fl))
            else:
                S.append(KeepTogether([head] + fl))
            i += 2
            continue
        S += block(it)
        i += 1

    from reportlab.pdfgen import canvas as _cv

    class NumberedCanvas(_cv.Canvas):
        """Two-pass canvas so every page can say 'Page x of y'."""

        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._saved = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            n = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                self._decorate(n)
                super().showPage()
            super().save()

        def _decorate(self, n):
            self.saveState()
            self.setStrokeColor(RULE)
            self.setLineWidth(0.6)
            y = MARGIN_BOTTOM - 0.38 * inch
            self.line(MARGIN_X, y + 11, PAGE_W - MARGIN_X, y + 11)
            self.setFont("Helvetica", 7.4)
            self.setFillColor(colors.HexColor(INK2))
            self.drawString(MARGIN_X, y, ATTRIBUTION)
            self.drawRightString(PAGE_W - MARGIN_X, y, f"v{meta['version']}  ·  Page {self._pageNumber} of {n}")
            if self._pageNumber > 1:                              # running header
                yh = PAGE_H - MARGIN_TOP + 0.38 * inch
                self.setFont("Helvetica-Bold", 7.6)
                self.setFillColor(colors.HexColor(INK))
                self.drawString(MARGIN_X, yh, f"{meta['title']}  ·  {meta['area']}")
                self.setFont("Helvetica", 7.4)
                self.setFillColor(colors.HexColor(INK2))
                self.drawRightString(PAGE_W - MARGIN_X, yh, f"Generated {meta['generated']:%B %d, %Y}")
                self.line(MARGIN_X, yh - 5, PAGE_W - MARGIN_X, yh - 5)
            self.restoreState()

    doc.build(S, canvasmaker=NumberedCanvas)
    return buf.getvalue()
