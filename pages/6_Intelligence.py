# ==================================================
# INTELLIGENCE — read-only synthesis desk (SPEC §4, R-3300+).
#
# Renders, network-free, the intelligence the Command Center already computed
# on its run. Nothing here is an order. AI never runs on page load.
# Deploy capital advisor: import from lib.intelligence.deploy_capital after CC runs.
# ==================================================
import streamlit as st
import html as _html

from lib import theme
from lib.drivers import LIFETIME_PNL_CAPTION, PERIOD_DELTA_CAPTION, driver_sub_for, split_change_rows
from lib.run_context import header_valued_at, page_opened_ist, page_opened_label
from lib.formatters import format_inr_compact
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
    meta=[header_valued_at(st.session_state), "READ-ONLY SYNTHESIS", "NO NETWORK THIS RUN"],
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

# Deploy new capital (deterministic)
st.markdown(ui_section("Deploy new capital", "cash → buffer → top-ups · not orders"), unsafe_allow_html=True)
try:
    from lib.intelligence.deploy_capital import build_deploy_plan, render_deploy_plan
    render_deploy_plan(st, build_deploy_plan(st.session_state, horizon_years=5))
except Exception as _exc:
    st.caption(f"Deploy advisor unavailable: {type(_exc).__name__}: {_exc}")

st.markdown(ui_section("Posture", "evidence & signals"), unsafe_allow_html=True)
_all_sigs = list(getattr(_briefing, "signals", ()) or ()) if _briefing is not None else []
_sig_raised = [s for s in _all_sigs if getattr(s, "level", "info") in ("critical", "warn", "watch")]
_posture = []
_coverage_pct = (_snapshot or {}).get("coverage_pct")
_posture.append({"label": "Holdings disclosure", "value": f"{_coverage_pct:.0f}%" if _coverage_pct is not None else "n/a", "sub": "look-through coverage of MF book"})
_posture.append({"label": "Signals raised", "value": f"{len(_sig_raised)}", "sub": "critical / warn / watch"})
_cc_assets = st.session_state.get("cc_assets") or {}
if _cc_assets.get("total_assets"):
    _posture.append({"label": "Total assets", "value": format_inr_compact(_cc_assets.get("total_assets")), "sub": "session"})
if _posture:
    _posture_grid = "".join(
        f'<div class="t-kpi"><div class="t-kpi-label">{_p["label"]}</div><div class="t-kpi-value">{_p["value"]}</div><div class="t-kpi-sub">{_p.get("sub", "")}</div></div>'
        for _p in _posture)
    st.markdown(f'<div class="t-kpi-grid t-kpi-grid-4">{_posture_grid}</div>', unsafe_allow_html=True)

st.markdown(ui_section("What matters now", "raised signals only"), unsafe_allow_html=True)
if _sig_raised:
    _watch = []
    for _s in _sig_raised:
        _lv = {"critical": "critical", "warn": "warning", "watch": "warning"}.get(getattr(_s, "level", "info"), "warning")
        _watch.append({"level": _lv, "title": _s.label, "body": _s.message, "what": f"Still in force until: {getattr(_s, 'invalidation', '') or 'the rule no longer fires'}"})
    st.markdown(ui_watch(_watch), unsafe_allow_html=True)
else:
    st.markdown(ui_empty("No signals raised this run.", "Info-level notes are demoted."), unsafe_allow_html=True)

if _research is not None and _research.changes:
    _pnl_cs, _period_cs, _ = split_change_rows(_research.changes)
    if _pnl_cs:
        st.markdown(ui_section("Where today's P&L comes from", "lifetime, this mark"), unsafe_allow_html=True)
        st.caption(LIFETIME_PNL_CAPTION)

st.markdown(ui_section("Research synthesis", "from Command Center run"), unsafe_allow_html=True)
_synth = getattr(_research, "synthesis", None) if _research is not None else None
if _synth is not None:
    st.markdown(f'<div class="t-card t-card-summary">{_html.escape(str(_synth.summary))}</div>', unsafe_allow_html=True)
else:
    st.markdown(ui_unavailable("Synthesis not computed", "Open Command Center once this session."), unsafe_allow_html=True)

st.caption("Decision-support only. Deploy advisor never places an order.")
