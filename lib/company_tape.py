# -------------------------------------------------
# Company tape for a direct equity line.
#
# Fundamentals are Yahoo-published fields (observed). Technicals are
# calculated from Yahoo daily closes (SMA, Wilder RSI-14, 52-week range).
# There is no peer-median, sector-relative PE, or "cheap/expensive" score.
# metric_tone() only maps a single observed number to a display band.
# -------------------------------------------------
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd

_TONE_NEUTRAL = "neutral"
_TONE_OK = "ok"
_TONE_WATCH = "watch"
_TONE_ELEVATED = "elevated"


def _finite(value):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if n != n:  # NaN
        return None
    return n


def yahoo_ticker(symbol: str, exchange: str = "NSE") -> str:
    sym = str(symbol or "").strip().upper()
    ex = str(exchange or "NSE").strip().upper()
    if not sym:
        return ""
    if "." in sym:
        return sym
    if ex in {"BSE", "BOM"}:
        return f"{sym}.BO"
    return f"{sym}.NS"


def format_tape_value(label: str, value, unit: str = "") -> str:
    n = _finite(value)
    if n is None:
        return "—" if value is None else str(value)
    lab = str(label or "").lower()
    if "rsi" in lab:
        return f"{n:.1f}"
    if any(x in lab for x in ("%", "margin", "growth", "yield", "roe", "roa", "range")):
        return f"{n:.2f}%"
    if any(x in lab for x in ("price", "sma", "52", "book value", "eps")):
        return f"₹{n:,.2f}"
    if unit:
        return f"{n:,.2f} {unit}"
    return f"{n:,.2f}"


def _yahoo_info_rows(info: dict) -> list:
    rows = []

    def add(label, value, sub=""):
        n = _finite(value)
        if n is None and value is not None and not isinstance(value, (int, float)):
            return
        if n is None:
            return
        rows.append({"label": label, "value": n, "sub": sub})

    add("Last price", info.get("currentPrice") or info.get("regularMarketPrice"), "Yahoo")
    add("Trailing P/E", info.get("trailingPE"), "Yahoo ratio")
    add("Forward P/E", info.get("forwardPE"), "Yahoo ratio")
    add("Price / Book", info.get("priceToBook"), "Yahoo ratio")
    add("Book value / share", info.get("bookValue"))
    add("Trailing EPS", info.get("trailingEps"))
    add("Profit margin", (info.get("profitMargins") or 0) * 100 if info.get("profitMargins") is not None else None)
    add("Operating margin", (info.get("operatingMargins") or 0) * 100 if info.get("operatingMargins") is not None else None)
    add("ROE", (info.get("returnOnEquity") or 0) * 100 if info.get("returnOnEquity") is not None else None)
    add("ROA", (info.get("returnOnAssets") or 0) * 100 if info.get("returnOnAssets") is not None else None)
    add("Revenue growth", (info.get("revenueGrowth") or 0) * 100 if info.get("revenueGrowth") is not None else None)
    add("Earnings growth", (info.get("earningsGrowth") or 0) * 100 if info.get("earningsGrowth") is not None else None)
    add("Debt / Equity", info.get("debtToEquity"))
    add("Current ratio", info.get("currentRatio"))
    add("Beta", info.get("beta"))
    add("Dividend Yield", (info.get("dividendYield") or 0) * 100 if info.get("dividendYield") is not None else None)
    return rows


def metric_tone(label: str, value) -> str:
    """Map one observed metric to a display tone. No peer comps, no PE level bands."""
    n = _finite(value)
    if n is None:
        return _TONE_NEUTRAL
    lab = str(label or "").strip().lower()
    if lab == "rsi-14":
        if n >= 70:
            return _TONE_ELEVATED
        if n <= 30:
            return _TONE_WATCH
        return _TONE_OK
    if lab in {"vs sma 50", "vs sma 200"}:
        if n >= 0:
            return _TONE_OK
        return _TONE_WATCH
    if lab in {"profit margin", "operating margin", "roe", "roa"}:
        if n < 0:
            return _TONE_ELEVATED
        if n >= 10:
            return _TONE_OK
        return _TONE_NEUTRAL
    if lab in {"revenue growth", "earnings growth"}:
        if n < 0:
            return _TONE_WATCH
        return _TONE_NEUTRAL
    if lab == "debt / equity":
        if n >= 200:
            return _TONE_ELEVATED
        if n >= 100:
            return _TONE_WATCH
        return _TONE_OK
    if lab == "current ratio":
        if n < 1:
            return _TONE_WATCH
        return _TONE_NEUTRAL
    if lab in {"trailing p/e", "forward p/e", "ev / ebitda"}:
        # Source numbers only — no absolute PE/EV bands invented here.
        # Negative multiples stay watch (unusual accounting); otherwise neutral.
        if n < 0:
            return _TONE_WATCH
        return _TONE_NEUTRAL
    if lab == "in 52-week range":
        if n >= 90:
            return _TONE_ELEVATED
        if n <= 10:
            return _TONE_WATCH
        return _TONE_NEUTRAL
    if lab == "beta":
        if n >= 1.5:
            return _TONE_WATCH
        return _TONE_NEUTRAL
    return _TONE_NEUTRAL


def tape_table_rows(rows) -> list:
    out = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        label = str(row.get("label") or "").strip()
        if not label:
            continue
        value = row.get("value")
        sub = str(row.get("sub") or "").strip()
        tone = metric_tone(label, value)
        out.append({
            "Metric": label,
            "Value": value,
            "Unit": sub,
            "Flag": tone,
        })
    return out


def _technicals_from_history(history) -> dict:
    if history is None or getattr(history, "empty", True):
        return {"rows": [], "history": []}
    closes = history["Close"].dropna()
    if closes.empty:
        return {"rows": [], "history": []}
    last = float(closes.iloc[-1])
    rows = []
    for window, lab in ((20, "SMA 20"), (50, "SMA 50"), (200, "SMA 200")):
        if len(closes) >= window:
            sma = float(closes.tail(window).mean())
            rows.append({"label": lab, "value": sma, "sub": "from closes"})
            rows.append({"label": f"vs {lab}", "value": (last / sma - 1.0) * 100.0, "sub": "%"})
    # Wilder RSI-14
    if len(closes) >= 15:
        delta = closes.diff()
        gain = delta.clip(lower=0)
        loss = (-delta).clip(lower=0)
        avg_gain = gain.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
        avg_loss = loss.ewm(alpha=1/14, min_periods=14, adjust=False).mean()
        rs = avg_gain / avg_loss.replace(0, float("nan"))
        rsi = 100 - (100 / (1 + rs))
        r = _finite(rsi.iloc[-1])
        if r is not None:
            rows.append({"label": "RSI-14", "value": r, "sub": "Wilder"})
    low_52 = float(closes.tail(252).min()) if len(closes) >= 2 else float(closes.min())
    high_52 = float(closes.tail(252).max()) if len(closes) >= 2 else float(closes.max())
    rows.append({"label": "52-week low", "value": low_52, "sub": ""})
    rows.append({"label": "52-week high", "value": high_52, "sub": ""})
    if high_52 > low_52:
        rows.append({
            "label": "In 52-week range",
            "value": (last - low_52) / (high_52 - low_52) * 100.0,
            "sub": "%",
        })
    hist = [float(x) for x in closes.tail(280).tolist()]
    return {"rows": rows, "history": hist}


def fetch_yahoo_equity(symbol: str, exchange: str = "NSE") -> dict:
    """Network seam. Callers must invoke on an explicit user action / cache."""
    ticker = yahoo_ticker(symbol, exchange)
    if not ticker:
        return {
            "ok": False,
            "error": "No symbol for Yahoo tape",
            "fundamentals": {"rows": []},
            "technicals": {"rows": []},
            "history": [],
            "source": "Yahoo",
            "completeness": "empty",
        }
    try:
        import yfinance as yf
        t = yf.Ticker(ticker)
        info = t.info or {}
        hist = t.history(period="2y", auto_adjust=True)
        funda = {"rows": _yahoo_info_rows(info)}
        tech = _technicals_from_history(hist)
        return {
            "ok": bool(funda["rows"] or tech["rows"]),
            "error": None,
            "fundamentals": funda,
            "technicals": {"rows": tech["rows"]},
            "history": tech["history"],
            "source": f"Yahoo {ticker}",
            "completeness": "complete" if funda["rows"] and tech["rows"] else ("partial" if funda["rows"] or tech["rows"] else "empty"),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "ticker": ticker,
        }
    except Exception as exc:
        return {
            "ok": False,
            "error": f"Yahoo fetch failed: {type(exc).__name__}: {exc}",
            "fundamentals": {"rows": []},
            "technicals": {"rows": []},
            "history": [],
            "source": f"Yahoo {ticker}",
            "completeness": "empty",
        }
