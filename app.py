"""Sweet Potato Harvest Planner - Streamlit application (v0.17.0, stable demonstration candidate).

Run from this folder:   streamlit run app.py

Eleven pages in two sections, one guided "Next:" workflow:
* Growing season (Tedesco et al. 2021, saved 2018 results only) - Field, Weather, Vegetation, Crop growth,
  Yield maps (views/pages_research.py);
* Harvest planning (as in v0.12.0) - Field overview, Define harvest zones, Inspect, Harvest plan, Harvest outlook,
  Reports (views/pages_farmer.py).
One data pipeline (``views.state.build``; pages only render). The planning yield map is the interpolated (kriging)
map unless the NDVI-based estimate is chosen on the Yield maps page. The v0.4 research interface is kept in
the code (views/pages_decide.py, pages_analysis.py, pages_setup.py) but is not exposed in this edition.
"""
from __future__ import annotations

import streamlit as st

from harvestplanner import __version__
from views import nav, state, theme
from views.components import page_footer, sidebar_controls, wordmark

st.set_page_config(page_title="Sweet Potato Harvest Planner", page_icon=":material/agriculture:", layout="wide",
                   initial_sidebar_state="auto")

state.init_defaults()
state.keep_alive()
st.markdown(theme.css(bool(state.S("s_large"))), unsafe_allow_html=True)
wordmark()

pg = st.navigation(nav.build_pages(bool(state.S("s_research"))), expanded=True)
goto = st.session_state.pop("_goto", None)      # programmatic page change (used by tests and buttons)
if goto in nav.PAGES:
    st.switch_page(nav.PAGES[goto])
try:
    nav.CTX["ctx"] = state.build()
except Exception as exc:     # keep setup pages reachable when data cannot be read
    nav.CTX["ctx"] = None
    st.error(f"The data could not be processed: {exc}")
    st.stop()

sidebar_controls()
st.sidebar.caption(f"v{__version__}")
pg.run()
page_footer()
