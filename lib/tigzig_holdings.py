"""TIGZIG free portfolio-holdings CSV — optional M1 candidate source.

https://api.tigzig.com/downloads/mf_portfolio_holdings.csv

- Covers ~24 large equity funds only (not the full industry).
- Month-end disclosures only (not live trades).
- Used as a *candidate* in newest-as_of selection; never the sole authority
  for schemes that do not match cleanly.
"""
from __future__ import annotations

import csv
import io
import re
import urllib.request
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

TIGZIG_URL = "https://api.tigzig.com/downloads/mf_portfolio_holdings.csv"
USER_AGENT = "NorthlineDesk/1.0 (+tigzig-m1)"

_CACHE: Optional[Dict[str, Any]] = None


def _norm(name: str) -> str:
    s = (name or "").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    for token in ("direct", "plan", "growth", "option", "regular", "fund", "the"):
        s = re.sub(rf"\b{token}\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _tokens(name: str) -> set[str]:
    return {t for t in _norm(name).split() if len(t) > 2}


def _score(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    jacc = inter / union if union else 0.0
    na, nb = _norm(a), _norm(b)
    if na and nb and (na in nb or nb in na):
        jacc = max(jacc, 0.75)
    return jacc


def _fetch_csv() -> str:
    req = urllib.request.Request(TIGZIG_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read().decode("utf-8", errors="replace")


def load_tigzig_index(*, force: bool = False) -> Dict[str, Any]:
    """Load CSV once per process. Structure:
    {
      "funds": { fund_name: {"months": {month_end: [holding, ...]}, "fund_code": str} },
      "loaded_at": iso,
    }
    """
    global _CACHE
    if _CACHE is not None and not force:
        return _CACHE
    raw = _fetch_csv()
    reader = csv.DictReader(io.StringIO(raw))
    funds: Dict[str, Any] = {}
    for row in reader:
        fname = (row.get("fund_name") or "").strip()
        month = (row.get("month_end") or "").strip()[:10]
        if not fname or not month:
            continue
        slot = funds.setdefault(
            fname,
            {"fund_code": (row.get("fund_code") or "").strip(), "months": {}},
        )
        holding = {
            "isin": (row.get("isin") or "").strip() or None,
            "name": (row.get("security_name") or "").strip(),
            "symbol": (row.get("nse_symbol") or "").strip() or None,
            "weight_pct": _to_float(row.get("pct_of_fund")),
            "quantity": _to_float(row.get("quantity")),
            "asset_group": (row.get("asset_group") or "").strip() or None,
        }
        if not holding["name"] and not holding["isin"]:
            continue
        if holding["weight_pct"] is None:
            continue
        slot["months"].setdefault(month, []).append(holding)
    _CACHE = {
        "funds": funds,
        "loaded_at": datetime.now(timezone.utc).isoformat(),
        "fund_count": len(funds),
        "source_url": TIGZIG_URL,
    }
    return _CACHE


def _to_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def lookup_by_fund_name(
    fund_name: str,
    *,
    min_score: float = 0.72,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Return (holdings, meta) for best name match at its latest month_end.

    meta includes as_of, source=tigzig, match_score, tigzig_name.
    Empty holdings if no confident match.
    """
    if not (fund_name or "").strip():
        return [], {"source": "tigzig", "error": "empty_fund_name"}
    try:
        idx = load_tigzig_index()
    except Exception as exc:
        return [], {"source": "tigzig", "error": f"load_failed:{type(exc).__name__}:{exc}"}

    funds = idx.get("funds") or {}
    best_name = None
    best_sc = 0.0
    for tname in funds:
        sc = _score(fund_name, tname)
        if sc > best_sc:
            best_sc = sc
            best_name = tname
    if best_name is None or best_sc < min_score:
        return [], {
            "source": "tigzig",
            "error": "no_confident_match",
            "match_score": round(best_sc, 3),
            "tigzig_name": best_name,
        }

    months: Dict[str, list] = funds[best_name].get("months") or {}
    if not months:
        return [], {"source": "tigzig", "error": "no_months", "tigzig_name": best_name}
    latest = max(months.keys())
    holdings = months[latest]
    # drop null weights already filtered; ensure weight_pct key present
    clean = []
    for h in holdings:
        row = dict(h)
        if row.get("weight_pct") is None:
            continue
        clean.append(row)
    meta = {
        "source": "tigzig",
        "as_of": latest,
        "portfolio_date": latest,
        "tigzig_name": best_name,
        "tigzig_fund_code": funds[best_name].get("fund_code"),
        "match_score": round(best_sc, 3),
        "holding_count": len(clean),
        "source_url": TIGZIG_URL,
    }
    return clean, meta


def as_of_key(value: Any) -> str:
    s = str(value or "").strip()[:10]
    return s if len(s) >= 7 else ""
