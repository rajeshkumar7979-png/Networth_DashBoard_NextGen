"""Desk quality signals for Command Center banners.

Never blocks load. Sample-book warning is the main production honesty signal.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _read_history_tail() -> dict[str, Any]:
    path = _repo_root() / "data" / "history.csv"
    if not path.exists():
        return {}
    try:
        import pandas as pd
        df = pd.read_csv(path)
        if df.empty:
            return {}
        row = df.iloc[-1].to_dict()
        return {str(k): row[k] for k in row}
    except Exception:
        return {}


def holdings_asof_set() -> list[str]:
    path = _repo_root() / "data" / "mf_holdings_meta.json"
    if not path.exists():
        return []
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    asofs: set[str] = set()
    if not isinstance(meta, dict):
        return []
    for v in meta.values():
        if isinstance(v, dict) and v.get("as_of"):
            asofs.add(str(v["as_of"])[:10])
    return sorted(asofs)


def read_tigzig_validation() -> dict[str, Any]:
    """Load data/audit/tigzig_validation.json if present. Never raises."""
    path = _repo_root() / "data" / "audit" / "tigzig_validation.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def collect_quality_signals(session: Any | None = None) -> list[dict[str, str]]:
    """Return list of {level, code, message}. level: info|warn|ok."""
    signals: list[dict[str, str]] = []
    hist = _read_history_tail()
    dq = str(hist.get("data_quality") or "")
    mode = str(hist.get("book_mode") or "")
    sess_mode = ""
    if session is not None:
        try:
            sess_mode = str(session.get("book_mode") or "")
        except Exception:
            sess_mode = ""

    if "SAMPLE_BOOK" in dq or mode == "sample" or sess_mode == "sample":
        signals.append({
            "level": "warn",
            "code": "SAMPLE_BOOK",
            "message": (
                "Public sample workbook is active — totals are demo, not the private family book. "
                "Production: set Streamlit secrets [book].path (or NORTHLINE_BOOK_PATH) to the private xlsx, "
                "or [book].xlsx_b64 / NORTHLINE_BOOK_B64. Do not commit the real book to the public repo."
            ),
        })
    if "NO_CASH_SHEET" in dq:
        signals.append({
            "level": "info",
            "code": "NO_CASH_SHEET",
            "message": "No Cash sheet in the active book (cash shows as zero when absent).",
        })
    if "EQUITY_COST_ONLY" in dq:
        signals.append({
            "level": "warn",
            "code": "EQUITY_COST_ONLY",
            "message": "Equity is cost-only (no live LTP on last history row).",
        })
    elif "EQUITY_PARTIAL_MARK" in dq:
        signals.append({
            "level": "warn",
            "code": "EQUITY_PARTIAL_MARK",
            "message": "Equity only partially marked on last history row.",
        })
    ltp = hist.get("ltp_frag") or ""
    mark = hist.get("stocks_mark") or ""
    if ltp and "upstox" in str(mark).lower():
        signals.append({
            "level": "ok",
            "code": "LTP_UPSTOX",
            "message": f"Equity LTP path active ({mark}).",
        })
    asofs = holdings_asof_set()
    if asofs:
        signals.append({
            "level": "info",
            "code": "HOLDINGS_ASOF",
            "message": "MF holdings cache as-of: " + ", ".join(asofs[-4:]),
        })
    return signals


def render_quality_banner(st, session) -> None:
    """Render quality signals as Streamlit callouts. Never raises."""
    try:
        signals = collect_quality_signals(session)
    except Exception:
        return
    for sig in signals:
        level = sig.get("level") or "info"
        msg = sig.get("message") or ""
        if not msg:
            continue
        if level == "warn":
            st.warning(msg)
        elif level == "ok":
            st.success(msg)
        else:
            st.info(msg)
