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
    try:
        t = yf.Ticker(f"{symbol}.NS")
        hist = t.history(period="2d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:
        pass
    return None'''

    new_stock = '''@st.cache_data(ttl=300)
def get_stock_price(symbol: str):
    # L1_UPSTOX_MARKS: Upstox-first then Yahoo (same cascade as history / mark_equity)
    if not symbol:
        return None
    try:
        from lib.market_marks import ltp_one
        price, _src = ltp_one(symbol)
        if price is not None and float(price) > 0:
            return float(price)
    except Exception:
        pass
    # last-resort Groww (if Upstox/Yahoo both miss)
    price = get_groww_ltp(symbol)
    if price is not None:
        return price
    return None'''

    if old_stock in code:
        code = code.replace(old_stock, new_stock, 1)
    elif "def get_stock_price(symbol: str):" in code and "L1_UPSTOX_MARKS" not in code:
        # softer: inject import-based override after get_groww_ltp
        code = code.replace(
            "def get_stock_price(symbol: str):\n    if not symbol:\n        return None\n    # Prefer Groww live LTP; fall back to Yahoo last close\n    price = get_groww_ltp(symbol)\n",
            "def get_stock_price(symbol: str):\n    # L1_UPSTOX_MARKS\n    if not symbol:\n        return None\n    try:\n        from lib.market_marks import ltp_one\n        price, _src = ltp_one(symbol)\n        if price is not None and float(price) > 0:\n            return float(price)\n    except Exception:\n        pass\n    price = get_groww_ltp(symbol)\n",
            1,
        )

    old_sgb = '''@st.cache_data(ttl=300, show_spinner=False)
def get_sgb_price(raw_ticker: str):
    # Strip data-entry "-GB" suffix; Yahoo lacks most SGB series — Groww has live NSE LTP
    nse_symbol = re.sub(r"-GB$", "", raw_ticker.strip(), flags=re.IGNORECASE)
    price = get_groww_ltp(nse_symbol)
    if price is not None:
        return price
    try:
        t = yf.Ticker(f"{nse_symbol}.NS")
        hist = t.history(period="5d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:
        pass
    return None'''

    new_sgb = '''@st.cache_data(ttl=300, show_spinner=False)
def get_sgb_price(raw_ticker: str):
    # L1_UPSTOX_MARKS: Upstox-first (SGB -GB stripped in market_marks._norm_symbol)
    nse_symbol = re.sub(r"-GB$", "", raw_ticker.strip(), flags=re.IGNORECASE)
    try:
        from lib.market_marks import ltp_one
        price, _src = ltp_one(raw_ticker)
        if price is None:
            price, _src = ltp_one(nse_symbol)
        if price is not None and float(price) > 0:
            return float(price)
    except Exception:
        pass
    price = get_groww_ltp(nse_symbol)
    if price is not None:
        return price
    try:
        t = yf.Ticker(f"{nse_symbol}.NS")
        hist = t.history(period="5d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:
        pass
    return None'''

    if old_sgb in code:
        code = code.replace(old_sgb, new_sgb, 1)
    elif "def get_sgb_price(raw_ticker: str):" in code and "L1_UPSTOX_MARKS" not in code:
        code = code.replace(
            "# Strip data-entry \"-GB\" suffix; Yahoo lacks most SGB series — Groww has live NSE LTP\n"
            "    nse_symbol = re.sub(r\"-GB$\", \"\", raw_ticker.strip(), flags=re.IGNORECASE)\n"
            "    price = get_groww_ltp(nse_symbol)\n",
            "# L1_UPSTOX_MARKS\n"
            "    nse_symbol = re.sub(r\"-GB$\", \"\", raw_ticker.strip(), flags=re.IGNORECASE)\n"
            "    try:\n"
            "        from lib.market_marks import ltp_one\n"
            "        price, _src = ltp_one(raw_ticker)\n"
            "        if price is None:\n"
            "            price, _src = ltp_one(nse_symbol)\n"
            "        if price is not None and float(price) > 0:\n"
            "            return float(price)\n"
            "    except Exception:\n"
            "        pass\n"
            "    price = get_groww_ltp(nse_symbol)\n",
            1,
        )

    if '"equities_source": "Groww LTP + Yahoo close"' in code:
        code = code.replace(
            '"equities_source": "Groww LTP + Yahoo close"',
            '"equities_source": "Upstox LTP (token) → Yahoo → Groww"',
            1,
        )
    # caption strings that mention Groww+Yahoo for stocks
    code = code.replace(
        "Stocks/Gold ETF: Groww+Yahoo",
        "Stocks/Gold ETF: Upstox→Yahoo→Groww",
    )
    return code


def _apply_cash_patches(code: str) -> str:
    """Bake cash into totals, pcts, allocation bar, recon, and briefing sleeves."""

    if "from lib.cash_book import" not in code:
        code = code.replace(
            "from lib.portfolio import load_excel as load_data\n",
            "from lib.portfolio import load_excel as load_data\n"
            "from lib.cash_book import build_cash_book, cash_total\n",
            1,
        )

    # 1) total_cash + total_networth includes cash
    old = (
        'total_fd = fd_valid["Current Value (INR)"].sum() if not fd_valid.empty else 0\n'
        "total_networth = total_mf + total_stocks + total_gold + total_fd\n"
    )
    new = (
        'total_fd = fd_valid["Current Value (INR)"].sum() if not fd_valid.empty else 0\n'
        'cash_valid = build_cash_book(st.session_state.get("cc_cash_raw"))\n'
        "total_cash = float(cash_total(cash_valid) or 0)\n"
        "total_networth = total_mf + total_stocks + total_gold + total_fd + total_cash\n"
    )
    if old in code:
        code = code.replace(old, new, 1)
    elif "total_cash =" not in code:
        anchor = 'total_fd = fd_valid["Current Value (INR)"].sum() if not fd_valid.empty else 0\n'
        if anchor in code:
            code = code.replace(
                anchor,
                anchor
                + 'cash_valid = build_cash_book(st.session_state.get("cc_cash_raw"))\n'
                + "total_cash = float(cash_total(cash_valid) or 0)\n",
                1,
            )
        if "total_networth = total_mf + total_stocks + total_gold + total_fd\n" in code:
            code = code.replace(
                "total_networth = total_mf + total_stocks + total_gold + total_fd\n",
                "total_networth = total_mf + total_stocks + total_gold + total_fd + total_cash\n",
                1,
            )

    # 2) ALWAYS define cash_pct next to gold_pct (both styles)
    if "cash_pct =" not in code:
        if "gold_pct = _pct(total_gold)\n" in code:
            code = code.replace(
                "gold_pct = _pct(total_gold)\n",
                "gold_pct = _pct(total_gold)\n"
                "cash_pct = _pct(float(total_cash) if \"total_cash\" in dir() else 0.0)\n",
                1,
            )
        elif "gold_pct = (total_gold / total_networth * 100) if total_networth else 0" in code:
            code = code.replace(
                "gold_pct = (total_gold / total_networth * 100) if total_networth else 0",
                "gold_pct = (total_gold / total_networth * 100) if total_networth else 0\n"
                "cash_pct = (total_cash / total_networth * 100) if total_networth else 0",
                1,
            )
        else:
            if "def _pct(part):\n" in code and "cash_pct =" not in code:
                code = code.replace(
                    "gold_pct = _pct(total_gold)\n",
                    "gold_pct = _pct(total_gold)\ncash_pct = 0.0\n",
                    1,
                )

    # 3) session state
    if 'st.session_state["cc_gold_pct"] = float(gold_pct)' in code and "cc_cash_pct" not in code:
        code = code.replace(
            'st.session_state["cc_gold_pct"] = float(gold_pct)',
            'st.session_state["cc_gold_pct"] = float(gold_pct)\n'
            'st.session_state["cc_cash_pct"] = float(cash_pct if "cash_pct" in dir() else 0)\n'
            'st.session_state["cc_total_cash"] = float(total_cash if "total_cash" in dir() else 0)',
            1,
        )

    # 4) alloc_sum includes cash
    if "alloc_sum = equity_pct + liquid_mf_pct + inr_fd_pct + fcnr_pct + gold_pct" in code:
        if "+ cash_pct" not in code:
            code = code.replace(
                "alloc_sum = equity_pct + liquid_mf_pct + inr_fd_pct + fcnr_pct + gold_pct",
                "alloc_sum = equity_pct + liquid_mf_pct + inr_fd_pct + fcnr_pct + gold_pct + cash_pct",
                1,
            )

    # 5) briefing sleeves tuple
    if '("Gold", gold_pct)),' in code and '("Cash", cash_pct)' not in code:
        code = code.replace(
            '("Gold", gold_pct)),',
            '("Gold", gold_pct), ("Cash", cash_pct)),',
            1,
        )
    if '(("FCNR", fcnr_pct), ("Equity", equity_pct), ("INR FD", inr_fd_pct),\n     ("Liquid MF", liquid_mf_pct), ("Gold", gold_pct)),' in code:
        code = code.replace(
            '(("FCNR", fcnr_pct), ("Equity", equity_pct), ("INR FD", inr_fd_pct),\n     ("Liquid MF", liquid_mf_pct), ("Gold", gold_pct)),',
            '(("FCNR", fcnr_pct), ("Equity", equity_pct), ("INR FD", inr_fd_pct),\n     ("Liquid MF", liquid_mf_pct), ("Gold", gold_pct), ("Cash", cash_pct)),',
            1,
        )

    # 6) visual allocation bar
    if '{"label": "Gold", "value": total_gold},' in code and '{"label": "Cash"' not in code:
        code = code.replace(
            '{"label": "Gold", "value": total_gold},\n], total=total_networth)',
            '{"label": "Gold", "value": total_gold},\n'
            '    {"label": "Cash", "value": float(total_cash) if "total_cash" in dir() else 0},\n'
            '], total=total_networth)',
            1,
        )

    # 7) recon identity
    if 'MF + Stocks + Gold + FD"' in code and 'FD + Cash"' not in code:
        code = code.replace(
            '"Portfolio total = MF + Stocks + Gold + FD", abs((total_mf + total_stocks + total_gold + total_fd) - total_networth) < 1, "by construction"',
            '"Portfolio total = MF + Stocks + Gold + FD + Cash", abs((total_mf + total_stocks + total_gold + total_fd + float(total_cash if "total_cash" in dir() else 0)) - total_networth) < 1, "by construction"',
            1,
        )

    # 8) Safety net: if any remaining cash_pct reference without definition
    if "cash_pct" in code and "cash_pct =" not in code:
        code = code.replace(
            "def _pct(part):\n",
            'total_cash = float(total_cash) if "total_cash" in dir() else 0.0\n'
            "cash_pct = 0.0\n"
            "def _pct(part):\n",
            1,
        )

    return code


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
