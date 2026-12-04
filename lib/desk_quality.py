"""Desk quality banner — read-only signals from history + audit + session.

Additive only. Never raises into the page; never mutates books or marks.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _read_history_tail() -> dict[str, Any]:
    out: dict[str, Any] = {}
    path = _repo_root() / "data" / "portfolio_history.csv"
    if not path.exists():
        return out
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
        if len(lines) < 2:
            return out
        headers = [h.strip() for h in lines[0].split(",")]
        vals = lines[-1].split(",")
        row = {}
        for i, h in enumerate(headers):
            row[h] = vals[i] if i < len(vals) else ""
        out["date"] = row.get("date") or ""
        out["book_mode"] = row.get("book_mode") or ""
        out["data_quality"] = row.get("data_quality") or ""
        out["stocks_mark"] = row.get("stocks_mark") or ""
        note = row.get("note") or ""
        out["note"] = note
        if "live LTP" in note:
            try:
                frag = note.split("live LTP", 1)[1].split(")", 1)[0].strip()
                out["ltp_frag"] = frag
            except Exception:
                pass
        return out
    except Exception:
        return out


def _read_holdings_asof() -> list[str]:
    import json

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
                "Public sample workbook is active — totals are demo/sample, not the private family book. "
                "For production: commit a full xlsx (>20KB) to data/Networth_Raw_Data.xlsx or set [book].path in Secrets."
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
    if ltp and "upstox" in mark:
        signals.append({
            "level": "ok",
            "code": "UPSTOX_LTP",
            "message": f"Last history equity marks: Upstox live LTP {ltp} (date {hist.get('date') or '?'}).",
        })
    elif mark:
        signals.append({
            "level": "info",
            "code": "STOCKS_MARK",
            "message": f"Last history stocks_mark={mark} (date {hist.get('date') or '?'}).",
        })

    asofs = _read_holdings_asof()
    if asofs:
        signals.append({
            "level": "info",
            "code": "MF_HOLDINGS_ASOF",
            "message": (
                "MF portfolio weights as_of " + ", ".join(asofs)
                + " (AMC monthly filings; NAV is daily and separate)."
            ),
        })
    return signals


def render_quality_banner(st_module, session: Any | None = None) -> None:
    """Streamlit banner. Safe no-op on any error."""
    try:
        signals = collect_quality_signals(session)
        if not signals:
            return
        warns = [s for s in signals if s["level"] == "warn"]
        oks = [s for s in signals if s["level"] == "ok"]
        infos = [s for s in signals if s["level"] == "info"]
        if warns:
            st_module.warning(" · ".join(s["message"] for s in warns))
        if oks:
            st_module.caption(" · ".join(s["message"] for s in oks))
        if infos:
            st_module.caption(" · ".join(s["message"] for s in infos))
    except Exception:
        return
