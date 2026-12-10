"""Opt-in Upstox market + fundamentals tape for Asset Intelligence.

Analytics / access token only. No holdings or order APIs.
Fetches quote, key ratios, candles, income (yearly+quarterly),
balance sheet, cash flow, shareholding, corporate actions, and
instrument-key news. Missing sections stay missing — never filled with zero.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from lib.company_tape import rsi_wilder, sma

SOURCE = "Upstox Analytics token"
BASE = "https://api.upstox.com/v2"

CRITICAL_SECTIONS = ("quote", "ratios")
OPTIONAL_SECTIONS = ("candles", "statements", "shareholding", "actions", "news")


def _finite(value):
    if value is None or value == "":
        return None
    text = str(value).replace("%", "").replace(",", "").strip()
    try:
        n = float(text)
    except (TypeError, ValueError):
        return None
    if n != n or n in (float("inf"), float("-inf")):
        return None
    return n


def instrument_key(isin: str, exchange: str = "NSE") -> str:
    code = str(isin or "").strip().upper()
    if not code or len(code) < 10:
        return ""
    segment = "BSE_EQ" if str(exchange or "").upper() in {"BSE", "BOM"} else "NSE_EQ"
    return segment + "|" + code


def read_upstox_token() -> str:
    try:
        import streamlit as st

        secrets = st.secrets
        for path in (("upstox", "ACCESS_TOKEN"), ("upstox", "ANALYTICS_TOKEN"), ("UPSTOX_ACCESS_TOKEN",)):
            cur = secrets
            ok = True
            for key in path:
                if not hasattr(cur, "get"):
                    ok = False
                    break
                cur = cur.get(key)
            if ok and cur and not hasattr(cur, "get"):
                return str(cur).strip()
    except Exception:
        pass
    return str(os.environ.get("UPSTOX_ACCESS_TOKEN") or "").strip()


def resolve_isin_and_key(
    isin: str = "",
    symbol: str = "",
    exchange: str = "NSE",
) -> Tuple[str, str]:
    """Prefer book ISIN; else map trading symbol → instrument_key → ISIN.

    Self-contained fallback downloads the NSE instrument map when
    lib.market_marks is unavailable so ISIN-less lines (ALANKIT) still resolve.
    """
    code = str(isin or "").strip().upper()
    # Guard: book sometimes puts trading symbol into the ISIN column
    if code and not (code.startswith("INE") or (len(code) >= 12 and code[:2] in {"IN", "US"})):
        if not symbol:
            symbol = code
        code = ""

    if code.startswith("INE") or (len(code) >= 12 and code[:2] in {"IN", "US"}):
        key = instrument_key(code, exchange)
        if key:
            return code, key

    eq_map: Dict[str, str] = {}
    norm = None
    try:
        from lib.market_marks import _load_nse_eq_map, _norm_symbol
        norm = _norm_symbol
        eq_map = _load_nse_eq_map() or {}
    except Exception:
        eq_map = {}

    if not eq_map:
        try:
            import gzip
            import json
            import time
            from pathlib import Path as _P
            import requests as _req
            cache = _P(__file__).resolve().parents[1] / "data" / "cache" / "upstox_nse_eq_map.json"
            if cache.exists() and time.time() - cache.stat().st_mtime < 86400:
                eq_map = {str(k).upper(): str(v) for k, v in json.loads(cache.read_text(encoding="utf-8")).items()}
            else:
                r = _req.get(
                    "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz",
                    timeout=60,
                    headers={"User-Agent": "NorthlineFamilyDesk/1.0"},
                )
                r.raise_for_status()
                rows = json.loads(gzip.decompress(r.content))
                out: Dict[str, str] = {}
                for row in rows if isinstance(rows, list) else []:
                    if not isinstance(row, dict) or str(row.get("segment") or "") != "NSE_EQ":
                        continue
                    sym = str(row.get("trading_symbol") or "").strip().upper()
                    key = str(row.get("instrument_key") or "").strip()
                    if sym and key and sym not in out:
                        out[sym] = key
                    isin_v = str(row.get("isin") or "").strip().upper()
                    if isin_v and key and f"ISIN:{isin_v}" not in out:
                        out[f"ISIN:{isin_v}"] = key
                eq_map = out
                try:
                    cache.parent.mkdir(parents=True, exist_ok=True)
                    tmp = cache.with_suffix(".tmp")
                    tmp.write_text(json.dumps(out), encoding="utf-8")
                    tmp.replace(cache)
                except Exception:
                    pass
        except Exception:
            eq_map = {}

    def _norm(s: str) -> str:
        if norm is not None:
            return norm(s)
        t = str(s or "").strip().upper()
        if t.endswith("-GB"):
            t = t[:-3]
        if t.endswith(".NS") or t.endswith(".BO"):
            t = t.rsplit(".", 1)[0]
        return t

    sym = _norm(symbol)
    if sym and sym in eq_map:
        key = str(eq_map[sym]).strip()
        if key and "|" in key:
            resolved = key.split("|", 1)[1].strip().upper()
            if resolved:
                return resolved, key
    if code and f"ISIN:{code}" in eq_map:
        return code, str(eq_map[f"ISIN:{code}"])
    if code and len(code) >= 10:
        return code, instrument_key(code, exchange)
    return "", ""


def _latest(history):
    if not history or not isinstance(history[0], dict):
        return None, None
    return history[0].get("value"), history[0].get("period")


def _payload_status(payload) -> str:
    if payload is None:
        return "error"
    if not isinstance(payload, dict):
        return "error"
    if payload.get("_http_error") or payload.get("status") in {"error", "failure"}:
        return "error"
    data = payload.get("data")
    if data in (None, {}, [], ""):
        return "empty"
    return "ok"


def _detail_map(item: dict) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for d in item.get("event_details") or []:
        if isinstance(d, dict) and d.get("name"):
            out[str(d["name"]).strip().lower()] = str(d.get("value") or "").strip()
    return out


def _parse_actions(actions) -> List[dict]:
    action_body = (actions or {}).get("data") if isinstance(actions, dict) else None
    action_list = (
        action_body
        if isinstance(action_body, list)
        else (action_body or {}).get("corporate_actions")
        if isinstance(action_body, dict)
        else []
    )
    rows = []
    for item in action_list or []:
        if not isinstance(item, dict):
            continue
        details = _detail_map(item)
        name = str(item.get("name") or item.get("type") or "").strip()
        ex = (
            item.get("expiry_date")
            or item.get("ex_date")
            or item.get("date")
            or details.get("ex dividend date")
            or details.get("ex-date")
            or details.get("record date")
            or ""
        )
        amount = item.get("amount")
        ratio = item.get("ratio")
        detail_bits = []
        if amount not in (None, ""):
            detail_bits.append(str(amount))
        if ratio not in (None, ""):
            detail_bits.append(f"ratio {ratio}")
        for k in ("dividend type", "details", "announcement date"):
            if details.get(k):
                detail_bits.append(f"{k}: {details[k]}")
        if not name and not ex:
            continue
        rows.append(
            {
                "Action": name,
                "Ex date": str(ex),
                "Detail": "; ".join(detail_bits)[:200],
            }
        )
    return rows[:12]


def _parse_news(news) -> List[dict]:
    news_body = (news or {}).get("data") if isinstance(news, dict) else None
    items: List[Any] = []
    if isinstance(news_body, list):
        items = news_body
    elif isinstance(news_body, dict):
        for value in news_body.values():
            if isinstance(value, list):
                items.extend(value)
            elif isinstance(value, dict) and (value.get("title") or value.get("headline")):
                items.append(value)
    rows = []
    for item in items[:8]:
        if not isinstance(item, dict):
            continue
        title = item.get("title") or item.get("headline") or ""
        if not title:
            continue
        published = item.get("published_at") or item.get("publishedAt") or item.get("timestamp") or ""
        if isinstance(published, (int, float)) and published > 1e11:
            try:
                published = datetime.fromtimestamp(published / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
            except Exception:
                published = str(published)
        rows.append(
            {
                "Headline": title,
                "Published": str(published),
                "Link": item.get("url") or item.get("link") or item.get("article_url") or "",
            }
        )
    return rows


def _parse_statements(*payloads) -> List[dict]:
    statements = []
    for payload, key, title in payloads:
        body = (payload or {}).get("data") if isinstance(payload, dict) else None
        if not isinstance(body, dict):
            continue
        for block in body.get(key) or []:
            if not isinstance(block, dict):
                continue
            value, period = _latest(block.get("history") or [])
            if value is None:
                continue
            statements.append(
                {
                    "Statement": title,
                    "Line": str(block.get("category") or "").replace("_", " ").title(),
                    "Latest": value,
                    "Period": period or "",
                    "Unit": body.get("units_in") or "crore",
                }
            )
    return statements


def tape_from_payloads(
    isin,
    quote=None,
    ratios=None,
    candles=None,
    retrieved_at=None,
    income=None,
    income_q=None,
    cash_flow=None,
    balance=None,
    holdings=None,
    actions=None,
    news=None,
    symbol="",
):
    quote_rows = []
    ratio_rows = []
    tech_rows = []

    def add(bucket, label, value, sub=""):
        if value is None or value == "":
            return
        bucket.append({"label": label, "value": value, "sub": sub})

    data = (quote or {}).get("data") if isinstance(quote, dict) else {}
    node = next(iter(data.values()), {}) if isinstance(data, dict) and data else {}
    last = _finite(node.get("last_price"))
    ohlc = node.get("ohlc") or {}
    add(quote_rows, "Last price", last, "Upstox")
    add(quote_rows, "Day open", _finite(ohlc.get("open")), "Upstox")
    add(quote_rows, "Day high", _finite(ohlc.get("high")), "Upstox")
    add(quote_rows, "Day low", _finite(ohlc.get("low")), "Upstox")
    prev = _finite(ohlc.get("close"))
    add(quote_rows, "Previous close", prev, "Upstox")
    if last is not None and prev:
        add(quote_rows, "Day change", (last / prev - 1.0) * 100.0, "%")

    labels = {
        "P/E": "Trailing P/E",
        "P/B": "Price / Book",
        "ROA": "ROA",
        "ROE": "ROE",
        "ROCE": "ROCE",
        "EV/EBITDA": "EV / EBITDA",
    }
    for item in (ratios or {}).get("data") or []:
        if not isinstance(item, dict):
            continue
        label = labels.get(str(item.get("name") or "").strip())
        if not label:
            continue
        add(ratio_rows, label, _finite(item.get("company_value")), "Upstox")
        sector = _finite(item.get("sector_value"))
        if sector is not None:
            add(ratio_rows, label + " sector", sector, "Upstox sector benchmark")

    history = []
    raw = (((candles or {}).get("data") or {}).get("candles")) or []
    closes = [_finite(bar[4]) for bar in raw if isinstance(bar, (list, tuple)) and len(bar) >= 5]
    closes = [c for c in closes if c is not None]
    if closes:
        history = list(reversed(closes))
        series = pd.Series(history)
        add(tech_rows, "SMA 20", sma(series, 20), "Upstox daily")
        add(tech_rows, "SMA 50", sma(series, 50), "Upstox daily")
        add(tech_rows, "SMA 200", sma(series, 200), "Upstox daily")
        add(tech_rows, "RSI-14", rsi_wilder(series), "Wilder, Upstox daily")
        add(tech_rows, "52-week high", _finite(series.iloc[-252:].max()))
        add(tech_rows, "52-week low", _finite(series.iloc[-252:].min()))

    statements = _parse_statements(
        (income, "income_statement", "Income (Y)"),
        (income_q, "income_statement", "Income (Q)"),
        (cash_flow, "cash_flow", "Cash flow"),
        (balance, "balance_sheet", "Balance sheet"),
    )

    shareholding = []
    hold_body = (holdings or {}).get("data") if isinstance(holdings, dict) else None
    hold_rows = (
        hold_body
        if isinstance(hold_body, list)
        else (hold_body or {}).get("share_holdings")
        if isinstance(hold_body, dict)
        else []
    )
    for item in hold_rows or []:
        if not isinstance(item, dict):
            continue
        value, period = _latest(item.get("history") or [])
        shareholding.append(
            {
                "Holder": str(item.get("category") or item.get("name") or "").replace("_", " ").title(),
                "Percent": value if value is not None else item.get("percentage"),
                "Period": period or "",
            }
        )

    action_rows = _parse_actions(actions)
    news_rows = _parse_news(news)

    section_status = {
        "quote": "ok" if quote_rows else _payload_status(quote),
        "ratios": "ok" if ratio_rows else _payload_status(ratios),
        "candles": "ok" if tech_rows else _payload_status(candles),
        "statements": "ok" if statements else _payload_status(income or income_q or cash_flow or balance),
        "shareholding": "ok" if shareholding else _payload_status(holdings),
        "actions": "ok" if action_rows else _payload_status(actions),
        "news": "ok" if news_rows else _payload_status(news),
    }
    for key, has_rows in (
        ("quote", bool(quote_rows)),
        ("ratios", bool(ratio_rows)),
        ("candles", bool(tech_rows)),
        ("statements", bool(statements)),
        ("shareholding", bool(shareholding)),
        ("actions", bool(action_rows)),
        ("news", bool(news_rows)),
    ):
        if has_rows:
            section_status[key] = "ok"
        elif section_status[key] == "ok":
            section_status[key] = "empty"

    loaded = [k for k, v in section_status.items() if v == "ok"]
    missing = [k for k, v in section_status.items() if v != "ok"]
    critical_ok = all(section_status[k] == "ok" for k in CRITICAL_SECTIONS)
    any_ok = bool(loaded)
    if critical_ok and not missing:
        completeness = "complete"
    elif any_ok:
        completeness = "partial"
    else:
        completeness = "empty"

    funda_rows = quote_rows + ratio_rows
    tech_all = ([{"label": "Last price", "value": last, "sub": "Upstox"}] + tech_rows) if last is not None else tech_rows

    error = None
    if completeness == "empty":
        error = "Upstox returned no usable fields for this instrument (ISIN/symbol)."
    elif completeness == "partial":
        error = (
            "Upstox partial load — present: "
            + ", ".join(loaded)
            + "; missing/failed: "
            + ", ".join(missing)
            + ". Missing is not zero."
        )

    return {
        "ok": completeness != "empty",
        "completeness": completeness,
        "sections": {k: (v == "ok") for k, v in section_status.items()},
        "section_status": section_status,
        "sections_loaded": loaded,
        "sections_missing": missing,
        "source": SOURCE,
        "ticker": isin or symbol,
        "isin": isin,
        "name": str(node.get("symbol") or symbol or ""),
        "retrieved_at": retrieved_at,
        "history": history,
        "fundamentals": {"rows": funda_rows, "source": SOURCE},
        "technicals": {"rows": tech_all, "source": SOURCE},
        "statements": statements,
        "shareholding": [r for r in shareholding if r.get("Holder")],
        "actions": [r for r in action_rows if r.get("Action")],
        "news": news_rows,
        "error": error,
    }


def fetch_upstox_equity(
    isin: str = "",
    exchange: str = "NSE",
    symbol: str = "",
) -> dict:
    token = read_upstox_token()
    retrieved = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    if not token:
        return {
            "ok": False,
            "completeness": "empty",
            "source": SOURCE,
            "error": "Upstox token is not in Streamlit secrets (UPSTOX_ACCESS_TOKEN / upstox.ACCESS_TOKEN).",
            "retrieved_at": retrieved,
            "sections": {},
            "section_status": {},
        }
    code, key = resolve_isin_and_key(isin=isin, symbol=symbol, exchange=exchange)
    if not key:
        return {
            "ok": False,
            "completeness": "empty",
            "source": SOURCE,
            "error": (
                "Could not resolve an Upstox instrument key. "
                "Need a valid ISIN on the book line or a known NSE trading symbol."
            ),
            "retrieved_at": retrieved,
            "sections": {},
            "section_status": {},
        }
    import requests

    headers = {
        "Accept": "application/json",
        "Authorization": "Bearer " + token,
        "User-Agent": "NorthlineFamilyDesk/1.0",
    }
    to_date = datetime.now(timezone.utc).date()
    from_date = to_date - timedelta(days=400)

    def get(url, params=None):
        try:
            response = requests.get(url, headers=headers, params=params, timeout=25)
            if response.status_code != 200:
                return {"data": None, "_http_error": response.status_code}
            body = response.json()
            if not isinstance(body, dict):
                return {"data": None, "_http_error": "bad_json"}
            return body
        except Exception as exc:
            return {"data": None, "_http_error": str(exc)}

    root = BASE + "/fundamentals/" + code
    return tape_from_payloads(
        code,
        quote=get(BASE + "/market-quote/quotes", {"instrument_key": key}),
        ratios=get(root + "/key-ratios"),
        candles=get(
            BASE
            + "/historical-candle/"
            + key
            + "/day/"
            + to_date.isoformat()
            + "/"
            + from_date.isoformat()
        ),
        income=get(root + "/income-statement", {"type": "consolidated", "time_period": "yearly"}),
        income_q=get(root + "/income-statement", {"type": "consolidated", "time_period": "quarterly"}),
        cash_flow=get(root + "/cash-flow", {"type": "consolidated"}),
        balance=get(root + "/balance-sheet", {"type": "consolidated"}),
        holdings=get(root + "/share-holdings"),
        actions=get(root + "/corporate-actions"),
        news=get(
            BASE + "/news",
            {"category": "instrument_keys", "instrument_keys": key, "page_size": 8},
        ),
        retrieved_at=retrieved,
        symbol=symbol,
    )
