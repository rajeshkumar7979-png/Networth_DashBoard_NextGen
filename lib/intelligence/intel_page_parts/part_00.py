# ==================================================
# INTELLIGENCE — read-only synthesis desk (SPEC §4, R-3300+).
#
# Renders, network-free, the intelligence the Command Center already computed
# on its run: the deterministic briefing (facts+signals), the evidence-based
# research brief (changes, risks, research needs, gaps), the portfolio-aware
# live cohort (cached news/gateway records), gateway cache status and a compact
# look-through snapshot. This page NEVER re-computes valuation and NEVER calls
# the network; if the session has no Command Center data yet it says so plainly.
#
# Nothing here is an order. AI never runs on page load.
# ==================================================
import streamlit as st
import html as _html
import pandas as pd

from lib import theme
from lib.drivers import LIFETIME_PNL_CAPTION, PERIOD_DELTA_CAPTION, driver_sub_for, split_change_rows
from lib.run_context import header_valued_at, page_opened_ist, page_opened_label
from lib.formatters import format_inr_compact
from lib.intelligence import exposure as intel_exposure
from lib.intelligence import live as intel_live
from lib.intelligence.sources import mapping as intel_mapping
from lib.ui import (
    caption as ui_caption,
    empty_state as ui_empty,
    nav_shell as ui_nav,
    page_header_html as ui_page_header,
    pill as ui_badge,
    research_grid as ui_research_grid,
    research_row as ui_research_row,
    section_header_html as ui_section,
    status_pill as ui_pill,
    unavailable as ui_unavailable,
    watchlist as ui_watch,
)
from lib.register import build_asset_register

theme.inject_css()

NOW_IST = page_opened_ist()

ui_nav("intelligence")
st.markdown(ui_page_header(
    "Northline · Family desk",
    "Intelligence",
    "What the evidence says — fixed, evidence-backed signals from this run. Read-only. Nothing here is an order.",
    meta=[
        header_valued_at(st.session_state),
        "READ-ONLY SYNTHESIS",
        "NO NETWORK THIS RUN",
    ],
), unsafe_allow_html=True)

_briefing = st.session_state.get("cc_intel_briefing")
_research = st.session_state.get("cc_research_brief")
_snapshot = st.session_state.get("cc_intel_snapshot")
_gw_rows = st.session_state.get("cc_intel_gateway_status") or []
_cohort = st.session_state.get("cc_live_cohort")
_rates = st.session_state.get("cc_rates") or {}
_live_result = st.session_state.get("cc_live_result")

if _briefing is None and _research is None and _snapshot is None:
    st.markdown(ui_empty(
        "Intelligence hasn't been computed in this session yet.",
        "The Command Center builds the briefing, research brief and evidence cohort when it runs.",
        "Open Command Center once, then return to this page — nothing here ever calls the network.",
    ), unsafe_allow_html=True)
    st.stop()
