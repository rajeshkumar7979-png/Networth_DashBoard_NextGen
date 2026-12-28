# ==================================================
# INTELLIGENCE — read-only synthesis desk (SPEC §4, R-3300+).
# Deploy capital · look-through · Monte Carlo / stress · book-fact synthesis.
# ==================================================
import streamlit as st
import html as _html

from lib import theme
from lib.drivers import LIFETIME_PNL_CAPTION, PERIOD_DELTA_CAPTION, driver_sub_for, split_change_rows
from lib.run_context import header_valued_at, page_opened_ist, page_opened_label
from lib.formatters import format_inr_compact
from lib.ui import (
    empty_state as ui_empty,
    nav_shell as ui_nav,
    page_header_html as ui_page_header,
    section_header_html as ui_section,
    unavailable as ui_unavailable,
    watchlist as ui_watch,
)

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

if _briefing is None and _research is None and _snapshot is None:
    st.markdown(ui_empty(
        "Intelligence hasn't been computed in this session yet.",
        "The Command Center builds the briefing, research brief and evidence cohort when it runs.",
        "Open Command Center once, then return to this page — nothing here ever calls the network.",
    ), unsafe_allow_html=True)
    st.stop()

st.markdown(ui_section("Deploy new capital", "your amount · your horizon · book evidence · optional AI"), unsafe_allow_html=True)
try:
    from lib.intelligence.deploy_ui import render_deploy_analyzer
    render_deploy_analyzer(st)
except Exception as _exc:
    st.caption(f"Deploy advisor unavailable: {type(_exc).__name__}: {_exc}")

st.markdown(ui_section("Look-through", "hidden overlap · holdings coverage · concentration"), unsafe_allow_html=True)
try:
    from lib.intelligence.lookthrough_panel import render_lookthrough_panel
    render_lookthrough_panel(st)
except Exception as _exc:
    st.caption(f"Look-through unavailable: {type(_exc).__name__}: {_exc}")

st.markdown(ui_section("Risk engine", "Monte Carlo paths · stress scenarios"), unsafe_allow_html=True)
try:
    from lib.intelligence.risk_engine import render_risk_panel
    render_risk_panel(st)
except Exception as _exc:
    st.caption(f"Risk engine unavailable: {type(_exc).__name__}: {_exc}")

from lib.intelligence.book_facts_synth import lookthrough_coverage_pct, book_fact_bullets, desk_watch_items

st.markdown(ui_section("Posture", "evidence & signals"), unsafe_allow_html=True)
_all_sigs = list(getattr(_briefing, "signals", ()) or ()) if _briefing is not None else []
_sig_raised = [s for s in _all_sigs if getattr(s, "level", "info") in ("critical", "warn", "watch")]
_posture = []
_coverage_pct = lookthrough_coverage_pct(st.session_state)
if _coverage_pct is None and isinstance(_snapshot, dict):
    _coverage_pct = _snapshot.get("coverage_pct")
_posture.append({
    "label": "Holdings disclosure",
    "value": f"{_coverage_pct:.0f}%" if _coverage_pct is not None else "n/a",
    "sub": "look-through coverage of MF book",
})
_posture.append({"label": "Signals raised", "value": f"{len(_sig_raised)}", "sub": "critical / warn / watch"})
_cc_assets = st.session_state.get("cc_assets") or {}
if _cc_assets.get("total_assets"):
    _posture.append({
        "label": "Total assets",
        "value": format_inr_compact(_cc_assets.get("total_assets")),
        "sub": "session",
    })
if _posture:
    _posture_grid = "".join(
        f'<div class="t-kpi"><div class="t-kpi-label">{_p["label"]}</div>'
        f'<div class="t-kpi-value">{_p["value"]}</div>'
        f'<div class="t-kpi-sub">{_p.get("sub", "")}</div></div>'
        for _p in _posture
    )
    st.markdown(f'<div class="t-kpi-grid t-kpi-grid-4">{_posture_grid}</div>', unsafe_allow_html=True)

st.markdown(ui_section("What matters now", "raised signals + book facts"), unsafe_allow_html=True)
_watch = []
for _s in _sig_raised:
    _lv = {"critical": "critical", "warn": "warning", "watch": "warning"}.get(getattr(_s, "level", "info"), "warning")
    _watch.append({
        "level": _lv,
        "title": _s.label,
        "body": _s.message,
        "what": f"Still in force until: {getattr(_s, 'invalidation', '') or 'the rule no longer fires'}",
    })
for _w in desk_watch_items(st.session_state):
    if _w.get("level") == "info" and _sig_raised and len(_watch) >= 4:
        continue
    _watch.append(_w)
_watch_ui = []
for _w in _watch:
    _lv = _w.get("level") or "warning"
    if _lv not in ("critical", "warning"):
        _lv = "warning"
    _watch_ui.append({
        "level": _lv,
        "title": _w["title"],
        "body": _w["body"],
        "what": _w.get("what") or "",
    })
if _watch_ui:
    st.markdown(ui_watch(_watch_ui), unsafe_allow_html=True)
else:
    st.markdown(ui_empty("No signals raised this run.", "Info-level notes are demoted."), unsafe_allow_html=True)

if _research is not None and getattr(_research, "changes", None):
    _pnl_cs, _period_cs, _ = split_change_rows(_research.changes)
    if _pnl_cs:
        st.markdown(ui_section("Where today's P&L comes from", "lifetime, this mark"), unsafe_allow_html=True)
        st.caption(LIFETIME_PNL_CAPTION)

st.markdown(ui_section("Research synthesis", "book facts this session"), unsafe_allow_html=True)
_bullets = book_fact_bullets(st.session_state)
if _bullets:
    _html_bits = "".join(f"<li>{_html.escape(b)}</li>" for b in _bullets)
    st.markdown(
        f'<div class="t-card t-card-summary"><ul style="margin:0.25rem 0 0.25rem 1.1rem;padding:0;">{_html_bits}</ul></div>',
        unsafe_allow_html=True,
    )
else:
    st.markdown(
        ui_unavailable("No book facts in session", "Open Command Center once this session."),
        unsafe_allow_html=True,
    )
_synth = getattr(_research, "synthesis", None) if _research is not None else None
if _synth is not None and getattr(_synth, "summary", None):
    with st.expander("Command Center synthesis (secondary)", expanded=False):
        st.markdown(
            f'<div class="t-card t-card-summary">{_html.escape(str(_synth.summary))}</div>',
            unsafe_allow_html=True,
        )

st.caption("Decision-support only. Deploy advisor never places an order.")
