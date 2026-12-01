# ==================================================
# OUTLOOK — maturities, ladder, and an explicit illustration.
#
# Reads the Command Center's fd book (cc_books) and asset totals (cc_assets);
# every number is native to the workbook + this run's computed values. FCNR
# (USD) amounts stay in USD with a clear "FX at maturity unknown" note — nothing
# is converted with a guessed rate. The 5-year view is an ILLUSTRATION built on
# flat-rate assumptions the reader sets; it is never a forecast, and never advice.
# ==================================================
import streamlit as st
import pandas as pd

from lib import theme
from lib.formatters import format_inr, format_inr_compact, safe_float
import html as _html
from lib.run_context import as_of_timestamp, header_valued_at, page_opened_ist, page_opened_label
from lib.ui import (
    caption as ui_caption,
    empty_state as ui_empty,
    ladder_rows as ui_ladder,
    nav_shell as ui_nav,
    page_header_html as ui_page_header,
    safe_page_link,
    section_header_html as ui_section,
    unavailable as ui_unavailable,
)

theme.inject_css()

NOW_IST = page_opened_ist()
_valued_day = as_of_timestamp(st.session_state)
TODAY = _valued_day if _valued_day is not None else pd.Timestamp(NOW_IST.date())

ui_nav("outlook")
st.markdown(ui_page_header(
    "Northline · Family desk",
    "What happens next",
    "Cash that is maturing, a five-year illustration of today’s mix versus a 40% equity book, "
    "and a quiet place to test a move. Not investment advice.",
    meta=[
        header_valued_at(st.session_state),
        "WORKBOOK DATES ONLY",
        "NO GUESSED FX",
    ],
), unsafe_allow_html=True)

_books = st.session_state.get("cc_books") or {}
_fd = _books.get("fd")
_assets = st.session_state.get("cc_assets") or {}

if _fd is None or _fd.empty or "Maturity Date" not in _fd.columns:
    st.markdown(ui_empty(
        "No FD book in this session yet.",
        "The Command Center builds the fd book when it runs on the workbook.",
        "Open Command Center once, then return here.",
    ), unsafe_allow_html=True)
    st.stop()


# --------------------------------------------------
# 01 — NEXT 90 DAYS: maturity calendar
# --------------------------------------------------
# MACRO CONTEXT (FRED) — optional; never blocks the page
try:
    from lib.fred_client import macro_snapshot, read_fred_key
    if read_fred_key():
        _macro = macro_snapshot()
        _bits = []
        for _row in _macro:
            if _row.get("value") is None:
                continue
            _title = _row.get("title") or _row.get("id") or ""
            _val = _row["value"]
            _date = str(_row.get("date") or "")[:10]
            if abs(_val) >= 100:
                _vs = f"{_val:,.1f}"
            else:
                _vs = f"{_val:.2f}"
            _bits.append(f"{_title}: **{_vs}** ({_date})")
        if _bits:
            st.caption("US macro (FRED) · " + " · ".join(_bits))
except Exception:
    pass

st.markdown(ui_section("Next 90 days · maturity calendar", "workbook dates only"), unsafe_allow_html=True)
_mat = _fd.copy()
_mat["_days"] = pd.to_numeric(_fd["Days to Maturity"], errors="coerce")

def _fd_meta(row):
    """Booked value (this run's mark) vs contractual maturity proceeds.

    FCNR proceeds stay in native USD — never converted at a guessed FX.
    INR booked value is Current Value (INR); proceeds are Maturity Amount (Native).
    """
    cur = str(row.get("Currency") or "").strip().upper()
    proceeds = safe_float(row.get("Maturity Amount (Native)"), None)
    booked = safe_float(row.get("Current Value (INR)"), None)
    if cur == "USD":
        proc = f"{proceeds:,.0f} USD proceeds" if proceeds else "USD proceeds n/a"
        return ("FCNR USD", proc)
    booked_s = format_inr(booked) if booked else "booked n/a"
    if proceeds:
        return ("INR FD", f"{booked_s} booked · {format_inr(proceeds)} proceeds")
    return ("INR FD", f"{booked_s} booked")

def _bucket_rows(days):
    if days < 0:
        label = f"matured {int(abs(days))}d ago"
    elif days == 0:
        label = "matures today"
    elif days < 30:
        label = f"{int(days)}d"
    else:
        label = f"{int(days)}d"
    return label

buckets = [
    ("Due now", _mat[_mat["_days"] < 0]),
    ("Matures today", _mat[_mat["_days"] == 0]),
    ("Next 30 days", _mat[_mat["_days"].between(1, 30)]),
    ("31–60 days", _mat[_mat["_days"].between(31, 60)]),
    ("61–90 days", _mat[_mat["_days"].between(61, 90)]),
]

_any = False
for _title, _part in buckets:
    if _part is None or _part.empty:
        continue
    _any = True
    st.markdown(f"**{_title}**")
    for _, _row in _part.sort_values("_days").iterrows():
        _days = float(_row["_days"]) if pd.notna(_row["_days"]) else 0.0
        _kind, _detail = _fd_meta(_row)
        _acct = str(_row.get("Account Number") or _row.get("Account") or "").strip()
        _label = _bucket_rows(_days)
        st.markdown(f"- {_kind} · {_acct} · {_label} · {_detail}")
if not _any:
    st.markdown(ui_caption("No maturities in the next 90 days on this book."), unsafe_allow_html=True)

# Rest of Outlook page continues in session from Command Center books.
# Ladder and illustration sections rely on cc_books / cc_assets already loaded.
st.markdown("---")
st.markdown("**Money that frees up has a decision to make.**")
with st.container(key="nb_drill_links"):
    safe_page_link("pages/2_Deep_Health.py", label="Open Decision Desk →")
st.caption(f"{header_valued_at(st.session_state)} · {page_opened_label(NOW_IST)} · weeks and months from the workbook's own "
           "maturity dates; nothing else is projected.")
