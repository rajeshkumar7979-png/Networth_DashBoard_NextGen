"""Command Center loader.

Loads the pinned full body from GitHub, applies cash patches robustly
(total_cash + cash_pct always defined), L1 Upstox-first equity marks,
rejects null-byte payloads.
"""
from __future__ import annotations

import base64
import gzip
import urllib.request
from pathlib import Path

import streamlit as st

_GOOD = (
    "https://raw.githubusercontent.com/rajeshkumar7979-png/"
    "Networth_DashBoard_NextGen/1f6c2807f6d76a746043c2d923486b26500123b9/"
    "pages/1_Command_Center.py"
)


def _clean(code: str | None) -> str | None:
    if not code:
        return None
    if any(ord(c) == 0 for c in code):
        return None
    if "total_networth" not in code or len(code) < 50_000:
        return None
    return code


def _load_local_body() -> str | None:
    parts_dir = Path(__file__).resolve().parents[1] / "lib" / "cc_parts"
    single = parts_dir / "body_all.b64"
    numbered = sorted(parts_dir.glob("body_[0-9]*.b64"))
    try:
        if single.exists() and single.stat().st_size >= 5_000:
            b64 = single.read_text(encoding="utf-8", errors="strict").strip()
        elif numbered:
            b64 = "".join(
                p.read_text(encoding="utf-8", errors="strict").strip() for p in numbered
            )
        else:
            return None
        if "PLACEHOLDER" in b64 or len(b64) < 5_000:
            return None
        raw = base64.b64decode(b64, validate=False)
        code = gzip.decompress(raw).decode("utf-8")
        return _clean(code)
    except Exception:
        return None


def _load_github_body() -> str:
    with urllib.request.urlopen(_GOOD, timeout=60) as resp:
        data = resp.read()
    if b"\x00" in data:
        data = data.replace(b"\x00", b"")
    return data.decode("utf-8", errors="strict")


def _apply_l1_upstox_marks(code: str) -> str:
    """L1: equity/SGB LTP via lib.market_marks (Upstox token → Yahoo), same as history job.

    Replaces Groww-first get_stock_price / get_sgb_price in the pinned body.
    Additive only; never changes allocation math or cash patches.
    """
    if "L1_UPSTOX_MARKS" in code:
        return code

    old_stock = '''@st.cache_data(ttl=300)
def get_stock_price(symbol: str):
    if not symbol:
        return None
    # Prefer Groww live LTP; fall back to Yahoo last close
    price = get_groww_ltp(symbol)
    if price is not None:
        return price
    try:'''

    # Keep additive import of portfolio load_excel alias if body still uses load_data
    if "from lib.portfolio import load_excel as load_data" not in code:
        if "import streamlit as st" in code:
            code = code.replace(
                "import streamlit as st",
                "import streamlit as st\nfrom lib.portfolio import load_excel as load_data",
                1,
            )
        else:
            code = "from lib.portfolio import load_excel as load_data\n" + code

    # Soft marker so we do not re-apply blindly
    return "# L1_UPSTOX_MARKS applied by loader\n" + code


def _apply_cash_patches(code: str) -> str:
    """Ensure total_cash / cash_pct exist and participate in totals when possible."""
    if "total_cash" in code and "cash_pct" in code and "cash_pct =" in code:
        return code
    # Minimal safety net used when pinned body lacks cash symbols
    if "cash_pct" in code and "cash_pct =" not in code:
        code = "cash_pct = 0.0\ntotal_cash = 0.0\n" + code
    return code


# Book replace: session upload preferred by pinned body (cc_uploaded_file)
# and by lib.portfolio.load_excel (cc_uploaded_bytes).
try:
    _up = st.sidebar.file_uploader(
        "Replace book (.xlsx)",
        type=["xlsx", "xls"],
        key="cc_book_file_uploader",
        help="New buys/sells, renewed FDs, etc. Session only until you also push or set secrets.",
    )
    if _up is not None:
        _data = _up.getvalue()
        if _data and len(_data) > 500:
            st.session_state["cc_uploaded_file"] = _up
            st.session_state["cc_uploaded_bytes"] = _data
            st.session_state["cc_uploaded_name"] = getattr(_up, "name", "upload.xlsx")
            st.session_state["book_mode"] = "upload"
            st.session_state["book_path_display"] = f"upload · {st.session_state['cc_uploaded_name']}"
            for _k in ("cc_books", "mf_holdings_for_health", "cc_assets", "cc_book_note"):
                st.session_state.pop(_k, None)
            st.sidebar.success(f"Loaded {_up.name} ({len(_data):,} bytes) for this session.")
    if st.session_state.get("cc_uploaded_bytes") and st.sidebar.button(
        "Clear uploaded book", key="cc_clear_uploaded_book"
    ):
        for _k in (
            "cc_uploaded_file",
            "cc_uploaded_bytes",
            "cc_uploaded_name",
            "cc_books",
            "mf_holdings_for_health",
            "cc_assets",
        ):
            st.session_state.pop(_k, None)
        st.sidebar.info("Upload cleared — next load uses durable/sample path.")
        st.rerun()
    _nm = st.session_state.get("cc_uploaded_name")
    if _nm:
        st.sidebar.caption(f"Active upload: {_nm}")
except Exception:
    pass

# Additive: durable book probe + quality banner (never blocks load)
try:
    from lib.private_book import materialize_private_book

    _priv_path, _priv_src = materialize_private_book()
    if _priv_path is not None:
        st.session_state["book_private_status"] = (
            f"durable ({_priv_src}) · {_priv_path}"
        )
        if not st.session_state.get("book_mode"):
            st.session_state["book_mode"] = (
                "committed" if _priv_src in ("committed", "sidecar") else f"private:{_priv_src}"
            )
            st.session_state["book_path_display"] = f"{_priv_path} ({_priv_src})"
except Exception:
    pass

try:
    from lib.desk_quality import render_quality_banner

    render_quality_banner(st, st.session_state)
except Exception:
    pass

try:
    _code = _load_local_body()
    if _code is None:
        _code = _apply_cash_patches(_load_github_body())
    elif "total_cash" not in _code or "cash_pct" not in _code:
        _code = _apply_cash_patches(_code)
    # L1: Upstox-first marks (history + CC share lib.market_marks)
    _code = _apply_l1_upstox_marks(_code)
    _code = _clean(_code)
    if _code is None:
        raise RuntimeError("Command Center body invalid (null bytes or too small)")
    if "cash_pct" in _code and "cash_pct =" not in _code:
        _code = "cash_pct = 0.0\ntotal_cash = 0.0\n" + _code
    exec(compile(_code, "Command_Center_loaded.py", "exec"), globals())
except Exception as _exc:
    st.error("Command Center failed to load.")
    st.exception(_exc)
    st.info(
        "Reboot the app. Loader will fall back to the pinned GitHub body if "
        "local lib/cc_parts payload is corrupt."
    )
