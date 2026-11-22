"""Reusable interface components (all styling comes from views/theme.py)."""
from __future__ import annotations

import html
from datetime import date
from typing import Iterable, List, Optional, Sequence

import numpy as np
import pandas as pd
import streamlit as st

from . import theme as T
from .state import Ctx, S


def esc(x) -> str:
    return html.escape(str(x))


def md(s: str) -> None:
    st.markdown(s, unsafe_allow_html=True)


# --------------------------------------------------------------------------- page frame
def wordmark() -> None:
    """Wordmark in the sidebar logo slot (above the navigation)."""
    from pathlib import Path
    path = Path(__file__).resolve().parent.parent / "assets" / "wordmark.svg"
    svg = T.wordmark_svg()
    try:
        if not path.exists() or path.read_text() != svg:
            path.parent.mkdir(exist_ok=True)
            path.write_text(svg)
        st.logo(str(path), size="large")
    except OSError:
        st.sidebar.markdown(f"<div class='hp-wordmark'>{T.ICON_SVG}<div class='n'>Sweet Potato<br>Harvest Planner</div></div>",
                            unsafe_allow_html=True)


def sidebar_controls(ctx_ok: bool = True) -> None:
    """Demonstration edition: the sidebar holds the navigation, Reset demonstration (v0.17.0) and this note."""
    from harvestplanner.report import ATTRIBUTION
    with st.sidebar.popover("Reset demonstration", icon=":material/restart_alt:", type="tertiary"):
        st.markdown("<div style='font-size:14px;line-height:1.5'>Return to the original demonstration settings: "
                    "Area 1, field samples, 3 zones, 12 workers, 120 boxes per person per day, 6 days a week, today's "
                    "start date, no waits, no crop condition, the first inspection points, and no saved reports. "
                    "The research data are not changed.</div>", unsafe_allow_html=True)
        if st.button("Reset now", key="reset_demo", type="secondary", icon=":material/restart_alt:"):
            from .state import reset_demo
            reset_demo()
            st.session_state["_goto"] = "location"
            st.rerun()
    st.sidebar.caption(ATTRIBUTION)


def page_footer() -> None:
    """Attribution under every page; the version is shown separately."""
    from harvestplanner import __version__
    from harvestplanner.report import ATTRIBUTION
    st.markdown(f"<div class='hp-footer'><span>{esc(ATTRIBUTION)}</span><span>v{__version__}</span></div>",
                unsafe_allow_html=True)


def area_name(f: str) -> str:
    """AREA_1 -> Area 1 (display only; data keeps the original names)."""
    return f.replace("_", " ").title() if f.upper().startswith("AREA_") else f


def area_selector(ctx: Ctx, key: str = "s_area") -> str:
    """The persistent area selector shown at the top of every screen (right-aligned in the header)."""
    names = ctx.field_names
    if len(names) > 1:
        with st.container(key="hp_area"):
            st.segmented_control("Area", names, key=key, format_func=area_name, label_visibility="collapsed")
    return S("s_area") or names[0]


RESEARCH_STEPS = ["Field", "Weather", "Vegetation", "Crop growth", "Yield maps"]
FARMER_STEPS = RESEARCH_STEPS + ["Field overview", "Define harvest zones", "Inspect", "Harvest plan", "Harvest outlook",
                                 "Reports"]


def header(ctx: Ctx, title: str, question: str, eyebrow: str = "") -> None:
    """Same header on every page: step label, title and question on the left; area selector on the right edge.

    v0.12.0: the farmer header shows the step ("Step 4 of 6") and, on the planning pages, the plan's own
    harvest start date - never today's date, which could be mistaken for the harvest date."""
    farmer = not S("s_research")
    left, right = st.columns([3, 1.6], vertical_alignment="top")
    with right:
        area_selector(ctx)
        if not farmer:
            st.date_input("Situation as of", key="s_asof", format="YYYY-MM-DD",
                          help="All recommendations are made for this day. Harvest records before it count as done.")
    with left:
        if farmer:
            step = (f"<span class='hp-step'>Step {FARMER_STEPS.index(title) + 1} of {len(FARMER_STEPS)}</span>"
                    if title in FARMER_STEPS else "")
            ctxline = step
            if title in FARMER_STEPS[len(RESEARCH_STEPS):] and S("s_ysrc") == "ndvi_rf":
                ctxline += ("<span class='hp-chip' title='Chosen on the Yield maps page. Zones, production, "
                            "boxes, schedule and report all use this map.'>Yield map: NDVI-based estimate</span>")
            if title in ("Harvest plan", "Harvest outlook", "Reports") and S("s_asof"):
                ctxline += (f"<span class='hp-chip' title='Set on the Harvest plan page'>Harvest start "
                            f"{pd.Timestamp(S('s_asof')):%a %b %d, %Y}</span>")
            chips = [ctxline] if ctxline else []
        else:
            chips = [f"<span class='hp-chip'>{esc(S('s_farm') or 'Farm')}</span>", f"<span class='hp-chip'>{ctx.as_of:%b %d, %Y}</span>"]
        if ctx.demo and not farmer:
            chips.append("<span class='hp-demo' title='Synthetic demonstration records are loaded'>DEMO DATA</span>")
        if not farmer:
            chips.append("<span class='hp-chip'>Research workspace</span>")
        md(f"<div class='hp-ctx' style='gap:10px'>{''.join(chips)}</div>"
           f"{f'<div class=hp-eyebrow style=margin-top:10px>{esc(eyebrow)}</div>' if eyebrow else ''}"
           f"<div class='hp-title'>{esc(title)}</div><div class='hp-q'>{esc(question)}</div>")


def section(title: str, caption: str = "") -> None:
    md(f"<div class='hp-sec'>{esc(title)}</div>" + (f"<div class='hp-cap' style='margin-top:-2px'>{caption}</div>"
                                                     if caption else ""))


def caption(text: str) -> None:
    """The one caption style (13 px, muted) for help text, map hints and table notes."""
    md(f"<div class='hp-cap'>{text}</div>")


def split(name: str, spec=None, gap: str = "large"):
    """Map + panel columns with the shared proportion; stacked below ``theme.NARROW_PX`` (CSS)."""
    box = st.container(key=f"split_{name}")
    return box.columns(spec or T.MAP_SPLIT, gap=gap, vertical_alignment="top")


def note(text: str, kind: str = "info") -> None:
    md(f"<div class='hp-note {kind}'>{text}</div>")


def demo_note(ctx: Ctx, what: str = "test digs and harvest records") -> None:
    if ctx.demo:
        note(f"<b>Demo data.</b> The {what} shown here are synthetic examples used to demonstrate the workflow. "
             "They are not measurements from these fields, and the demonstration fields (Brazil) are not validation "
             "for Georgia.", "demo")


# --------------------------------------------------------------------------- status and evidence
def grower(state: str) -> str:
    return T.GROWER.get(state, state)


def badge(status: str) -> str:
    col = T.STATUS_COLOR.get(status, T.COLOR["notyet"])
    txt = T.STATUS_TEXT.get(status, T.COLOR["text2"])
    hatch = " hatch" if status in ("Hold", "Harvested") else ""
    return (f"<span class='hp-badge{hatch}' style='background:{col}1f;color:{txt}' title='{esc(T.GROWER_HELP.get(status, ''))}'>"
            f"<i style='background:{col}'></i>{esc(status)}</span>")


def evidence(key: str, research: bool = False) -> str:
    g, r = T.EVIDENCE.get(key, (key, key))
    return f"<span class='hp-ev'><i class='ev-{key}'></i>{esc(r if research else g)}</span>"


def evidence_bar(keys: Sequence[str] = ("observed", "predicted", "simulated", "interpolated", "literature")) -> None:
    md("<div class='hp-legend' style='margin-top:14px'>" + "".join(evidence(k) for k in keys) + "</div>")


def legend(items: List[tuple], note_text: str = "", tight: bool = False) -> None:
    """items: (label, color or 'ramp:<css>', hatch? | 'thin' | 'line' | 'ring' | 'dot').

    The swatch is drawn like the map symbol: 'line' = white zone boundary with a dark edge, 'ring' = white
    circle with a dark ring (source sample), 'dot' = filled circle (inspection point), 'thin' = thin bar."""
    parts = []
    for it in items:
        label, col = it[0], it[1]
        hatch = len(it) > 2 and it[2] is True
        kind = it[2] if len(it) > 2 and isinstance(it[2], str) else ""       # thin | line | ring | dot
        if str(col).startswith("ramp:"):
            parts.append(f"<span>{esc(label.split('|')[0])}<span class='ramp' style='background:{col[5:]}'></span>{esc(label.split('|')[1])}</span>")
        else:
            parts.append(f"<span><span class='sw{' hatch' if hatch else ''}{(' ' + kind) if kind else ''}' style='background-color:{col}'></span>{esc(label)}</span>")
    if note_text:
        parts.append(f"<span style='color:var(--text3)'>{note_text}</span>")
    style = " style='margin-top:-14px'" if tight else ""             # tight: sits closer to the chart above it
    md(f"<div class='hp-legend'{style}>" + "".join(parts) + "</div>")


def ramp_css(cols) -> str:
    return "linear-gradient(90deg," + ",".join(cols) + ")"


def keynums(items: List[tuple]) -> str:
    """items: (label, value, sub, evidence_key)"""
    out = []
    for lab, val, sub, ev in items:
        out.append(f"<div class='hp-num'><div class='k'>{esc(lab)}</div><div class='v'>{val}</div>"
                   f"<div class='s'>{sub}</div>{evidence(ev) if ev else ''}</div>")
    return "<div class='hp-nums'>" + "".join(out) + "</div>"


def tiles(items: List[tuple]) -> None:
    """items: (label, value, sub, active)"""
    md("<div class='hp-tiles'>" + "".join(
        f"<div class='hp-tile{' on' if on else ''}'><div class='k'>{esc(k)}</div><div class='v'>{v}</div><div class='s'>{s}</div></div>"
        for k, v, s, on in items) + "</div>")


def readiness_rows(rows: Iterable[dict]) -> None:
    """Compact list: dot, title + meta, right text."""
    out = []
    for r in rows:
        col = T.STATUS_COLOR.get(r["status"], T.COLOR["notyet"])
        out.append(f"<div class='hp-row'><span class='dot' style='background:{col}'></span>"
                   f"<div><b>{esc(r['title'])}</b><div class='m'>{r.get('meta', '')}</div></div>"
                   f"<div class='m'>{r.get('right', '')}</div></div>")
    md("".join(out) or "<div class='hp-row'><span></span><div class='m'>Nothing here.</div><span></span></div>")


def table(df: pd.DataFrame, column_config: Optional[dict] = None, height=None, key=None) -> None:
    st.dataframe(df, hide_index=True, width="stretch", column_config=column_config or {},
                 height=height or "auto", key=key)


def chart(c) -> None:
    st.altair_chart(T.altair_config(c), width="stretch", theme=None)


def block_label(f: str, b: str, n_fields: int) -> str:
    return f"{b} block" if n_fields == 1 else f"{f} · {b}"
