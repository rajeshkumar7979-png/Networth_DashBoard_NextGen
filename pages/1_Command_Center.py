"""Command Center loader.

Loads pinned body from GitHub; optional session book upload; soft cash + L1 patches.
After body runs, folds Cash in Hand into cc_assets / net worth.
"""
from __future__ import annotations

import urllib.request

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


def _load_github_body() -> str:
    with urllib.request.urlopen(_GOOD, timeout=60) as resp:
        data = resp.read()
    if b"\x00" in data:
        data = data.replace(b"\x00", b"")
    return data.decode("utf-8", errors="strict")


def _apply_soft_patches(code: str) -> str:
    if "from lib.portfolio import load_excel as load_data" not in code:
        code = "from lib.portfolio import load_excel as load_data\n" + code
    if "from lib.cash_book import" not in code and "from lib.portfolio import load_excel as load_data" in code:
        code = code.replace(
            "from lib.portfolio import load_excel as load_data\n",
            "from lib.portfolio import load_excel as load_data\n"
            "from lib.cash_book import build_cash_book, cash_total\n",
            1,
        )
    if "L1_UPSTOX_MARKS" not in code and "def get_stock_price(symbol: str):" in code:
        needle = (
            "def get_stock_price(symbol: str):\n"
            "    if not symbol:\n"
            "        return None\n"
            "    # Prefer Groww live LTP; fall back to Yahoo last close\n"
            "    price = get_groww_ltp(symbol)\n"
        )
        repl = (
            "def get_stock_price(symbol: str):\n"
            "    # L1_UPSTOX_MARKS\n"
            "    if not symbol:\n"
            "        return None\n"
            "    try:\n"
            "        from lib.market_marks import ltp_one\n"
            "        price, _src = ltp_one(symbol)\n"
            "        if price is not None and float(price) > 0:\n"
            "            return float(price)\n"
            "    except Exception:\n"
            "        pass\n"
            "    price = get_groww_ltp(symbol)\n"
        )
        if needle in code:
            code = code.replace(needle, repl, 1)
    return code


def _apply_cash_to_session() -> None:
    """Post-body: fold Cash in Hand into cc_assets / net worth.

    Prefers session raw from load_excel; if empty, re-reads durable book once.
    """
    try:
        from lib.cash_book import build_cash_book, cash_total
    except Exception:
        return
    raw = st.session_state.get("cc_cash_raw")
    try:
        empty = raw is None or getattr(raw, "empty", True)
    except Exception:
        empty = True
    if empty:
        try:
            from lib.portfolio import load_excel as _load_book
            _load_book(None)
            raw = st.session_state.get("cc_cash_raw")
        except Exception:
            return
    try:
        cash_df = build_cash_book(raw)
        total = float(cash_total(cash_df) or 0.0)
    except Exception:
        return
    if total <= 0:
        st.session_state["cc_cash_total"] = 0.0
        return
    st.session_state["cc_cash_df"] = cash_df
    st.session_state["cc_cash_total"] = total
    assets = dict(st.session_state.get("cc_assets") or {})
    prev_cash = float(assets.get("Cash") or assets.get("cash") or 0)
    assets["Cash"] = total
    ta = float(assets.get("total_assets") or 0)
    if ta > 0:
        if prev_cash <= 0:
            assets["total_assets"] = ta + total
        else:
            gap = max(0.0, total - prev_cash)
            if gap > 1:
                assets["total_assets"] = ta + gap
    else:
        assets["total_assets"] = total
    st.session_state["cc_assets"] = assets
    nw = st.session_state.get("cc_net_worth")
    try:
        nw_f = float(nw) if nw is not None else None
    except (TypeError, ValueError):
        nw_f = None
    if nw_f is not None and prev_cash <= 0:
        st.session_state["cc_net_worth"] = nw_f + total
    ta2 = float(assets.get("total_assets") or 0)
    if ta2 > 0:
        st.session_state["cc_cash_pct"] = total / ta2


try:
    _up = st.sidebar.file_uploader(
        "Replace book (.xlsx)",
        type=["xlsx", "xls"],
        key="cc_book_file_uploader",
        help="New buys/sells, renewed FDs. Session only until you push or set secrets.",
    )
    if _up is not None:
        _data = _up.getvalue()
        if _data and len(_data) > 500:
            st.session_state["cc_uploaded_file"] = _up
            st.session_state["cc_uploaded_bytes"] = _data
            st.session_state["cc_uploaded_name"] = getattr(_up, "name", "upload.xlsx")
            st.session_state["book_mode"] = "upload"
            st.session_state["book_path_display"] = "upload · " + st.session_state["cc_uploaded_name"]
            for _k in ("cc_books", "mf_holdings_for_health", "cc_assets", "cc_book_note"):
                st.session_state.pop(_k, None)
            st.sidebar.success(
                "Loaded %s (%s bytes) for this session." % (_up.name, f"{len(_data):,}")
            )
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
    if st.session_state.get("cc_uploaded_name"):
        st.sidebar.caption("Active upload: " + str(st.session_state.get("cc_uploaded_name")))
except Exception:
    pass

try:
    from lib.private_book import materialize_private_book

    _priv_path, _priv_src = materialize_private_book()
    if _priv_path is not None:
        st.session_state["book_private_status"] = f"durable ({_priv_src}) · {_priv_path}"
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
    _code = _clean(_apply_soft_patches(_load_github_body()))
    if _code is None:
        raise RuntimeError("Command Center body invalid (null bytes or too small)")
    if "cash_pct" in _code and "cash_pct =" not in _code:
        _code = "cash_pct = 0.0\ntotal_cash = 0.0\n" + _code
    exec(compile(_code, "Command_Center_loaded.py", "exec"), globals())
    _apply_cash_to_session()
except Exception as _exc:
    st.error("Command Center failed to load.")
    st.exception(_exc)
    st.info("Reboot the app. Loader falls back to the pinned GitHub body.")
