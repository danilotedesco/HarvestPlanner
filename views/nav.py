"""Navigation.

* Farmer demonstration (the only visible mode). v0.13.0: two sections -
  "Growing season" (Field, Weather, Vegetation, Crop growth, Yield maps; Tedesco et al. 2021,
  renamed in v0.14.0) then "Harvest planning" (the v0.12.0 pages: Field overview,
  Define harvest zones, Inspect, Harvest plan, Harvest outlook, Reports).
* Research workspace: the full v0.4 interface (Decide, Analysis, Farm setup). The code is kept
  but no switch exposes it in this demonstration edition.

``PAGES`` maps keys to the pages of the active mode. The shared keys (today, inspect, plan,
wait, results, reports) resolve to that mode's version, so links work in both modes.
"""
from __future__ import annotations

import streamlit as st

CTX = {"ctx": None}     # set by app.py before the selected page runs
PAGES: dict = {}


def ctx():
    return CTX["ctx"]


def research_page_defs():
    """v0.13.0: five research pages (Tedesco et al. 2021) shown before the harvest-planning workflow."""
    from . import pages_research as pr
    return [
        ("location", pr.location, "Field", ":material/location_on:", True),
        ("weather", pr.weather, "Weather", ":material/device_thermostat:", False),
        ("ndvi", pr.ndvi, "Vegetation", ":material/satellite_alt:", False),
        ("growth", pr.growth, "Crop growth", ":material/eco:", False),
        ("yield", pr.yield_estimation, "Yield maps", ":material/query_stats:", False),
    ]


SECTIONS = ("Growing season", "Harvest planning")


def farmer_defs():
    from . import pages_farmer as pf
    return [
        ("today", pf.today, "Field overview", ":material/home:", False),
        ("zones", pf.zones_page, "Define harvest zones", ":material/grid_view:", False),
        ("inspect", pf.inspect, "Inspect", ":material/search:", False),
        ("plan", pf.plan, "Harvest plan", ":material/event_note:", False),
        ("outlook", pf.outlook, "Harvest outlook", ":material/date_range:", False),
        ("reports", pf.reports, "Reports", ":material/description:", False),
    ]


def research_defs():
    from . import pages_analysis as pa
    from . import pages_decide as pd_
    from . import pages_setup as ps
    return {
        "Decide": [
            ("today", pd_.today, "Today", ":material/home:", True),
            ("inspect", pd_.inspect, "Inspect", ":material/search:", False),
            ("plan", pd_.plan, "Harvest plan", ":material/event_note:", False),
            ("wait", pd_.wait, "What if I wait?", ":material/schedule:", False),
            ("results", pd_.results, "Results", ":material/fact_check:", False),
            ("reports", pd_.reports, "Reports", ":material/description:", False),
        ],
        "Analysis": [
            ("yieldmaps", pa.yield_maps, "Yield maps & zones", ":material/grid_on:", False),
            ("growth", pa.growth_models, "Growth from test digs", ":material/trending_up:", False),
            ("textbook", pa.textbook, "Textbook bulking range", ":material/menu_book:", False),
            ("methods", pa.methods, "Data checks & methods", ":material/science:", False),
        ],
        "Farm setup": [
            ("s_fields", ps.fields_page, "Fields & map", ":material/map:", False),
            ("s_digs", ps.digs_page, "Test digs & targets", ":material/agriculture:", False),
            ("s_crew", ps.crew_page, "Crew & equipment", ":material/groups:", False),
            ("s_weather", ps.weather_page, "Weather & field access", ":material/partly_cloudy_day:", False),
            ("s_records", ps.records_page, "Harvest records", ":material/inventory_2:", False),
        ],
    }


def _page(key, fn, title, icon, default, prefix):
    p = st.Page(fn, title=title, icon=icon, url_path=f"{prefix}{key}", default=default)
    PAGES[key] = p
    return p


def build_pages(research: bool = False):
    PAGES.clear()
    if not research:
        return {SECTIONS[0]: [_page(*d, prefix="") for d in research_page_defs()],
                SECTIONS[1]: [_page(*d, prefix="") for d in farmer_defs()]}
    out = {}
    for section, items in research_defs().items():
        pre = "r_" if section == "Decide" else ""
        out[section] = [_page(*d, prefix=pre) for d in items]
    return out


def link(key: str, label: str, icon: str = None):
    p = PAGES.get(key)
    if p is not None:
        st.page_link(p, label=label, icon=icon)
