# restored from local Networth_DashBoard_NextGen working tree
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from lib.company_tape import metric_tone
from lib.instrument_names import extract_isin
from lib.intelligence.exposure import load_holdings_cache, _normalize_holdings
from lib.intelligence.instrument_brief import build_instrument_brief
from lib.intelligence.sources.mapping import PortfolioIndex

CONC_WATCH_PCT = 8.0
CONC_ELEVATED_PCT = 15.0
TOP_HOLDING_WATCH = 10.0

_MF_PARAM_KEYS = (
    ("Category", "Category"),
    ("AMC", "AMC"),
    ("Fund House", "Fund House"),
    ("1Y %", "1Y %"),
    ("3Y %", "3Y %"),
    ("5Y %", "5Y %"),
    ("vs Nifty50 1Y", "vs Nifty50 1Y"),
    ("vs Nifty50 3Y", "vs Nifty50 3Y"),
    ("vs Nifty50 5Y", "vs Nifty50 5Y"),
)


def _finite(value):
    if value is None or value == "":
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if n != n or n in (float("inf"), float("-inf")):
        return None
    return n


def _text(value) -> str:
    return str(value or "").strip()


@dataclass
class IntelligenceFlag:
    tone: str
    label: str
    text: str
    source: str


@dataclass
class AssetIntelligencePack:
    kind: str
    name: str
    member: str
    key: str
    isin: str
    symbol: str
    parameters: list = field(default_factory=list)
    green: list = field(default_factory=list)
    red: list = field(default_factory=list)
    watch: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    developments: list = field(default_factory=list)
    lookthrough: list = field(default_factory=list)
    family_overlap: list = field(default_factory=list)
    freshness: list = field(default_factory=list)
    brief: Any = None
    tape_ok: bool = False


def _add(bucket, tone, label, text, source):
    bucket.append(IntelligenceFlag(tone=tone, label=label, text=text, source=source))


def _tape_rows(tape):
    if not tape or not tape.get("ok"):
        return []
    rows = []
    for section in ("fundamentals", "technicals"):
        rows.extend((tape.get(section) or {}).get("rows") or [])
    return rows


def _concentration(current, total_assets):
    cur = _finite(current)
    tot = _finite(total_assets)
    if cur is None or tot is None or tot <= 0:
        return None
    return cur / tot * 100.0


def _instrument_index(kind, isin, symbol, name, scheme_code=None):
    isins = {isin.upper()} if isin else set()
    symbols = {symbol.upper()} if symbol else set()
    names = {name.upper()} if name and kind == "MF" else set()
    codes = set()
    if scheme_code is not None:
        text = str(scheme_code).strip().lstrip("0") or "0"
        codes.add(text)
        codes.add(str(scheme_code).strip())
    return PortfolioIndex(
        isins=frozenset(isins),
        symbols=frozenset(symbols),
        scheme_codes=frozenset(codes),
        fund_names=frozenset(names),
        instrument_keys=frozenset(),
    )


def _cache_node_holdings(cache, scheme):
    """Holdings cache nodes are either a list or {holdings: [...] }."""
    if scheme is None or not isinstance(cache, dict):
        return [], None
    node = None
    try:
        node = cache.get(str(int(scheme)))
    except (TypeError, ValueError):
        node = None
    if node is None:
        node = cache.get(str(scheme))
    if isinstance(node, list):
        return node, None
    if isinstance(node, dict):
        return (node.get("holdings") or []), (node.get("fund_name") or node.get("name") or None)
    return [], None


def _family_scheme_index(session_holdings, books):
    """Map scheme_code -> {Fund, Owner} for the family's own MF rows."""
    out = {}
    for holding in session_holdings or []:
        scheme = holding.get("Scheme Code")
        if scheme is None:
            continue
        try:
            key = str(int(scheme))
        except (TypeError, ValueError):
            key = str(scheme).strip()
        if not key:
            continue
        out[key] = {
            "Fund": _text(holding.get("Fund Name") or scheme),
            "Owner": holding.get("Owner") or holding.get("Member") or "",
        }
    mf = (books or {}).get("mf") if isinstance(books, dict) else None
    if mf is not None and not getattr(mf, "empty", True):
        for _, row in mf.iterrows():
            scheme = row.get("Scheme Code")
            if scheme is None or (isinstance(scheme, float) and scheme != scheme):
                continue
            try:
                key = str(int(scheme))
            except (TypeError, ValueError):
                key = str(scheme).strip()
            if not key or key in out:
                continue
            out[key] = {
                "Fund": _text(row.get("Fund Name") or row.get("Name") or scheme),
                "Owner": _text(row.get("Member") or row.get("Owner") or ""),
            }
    return out


def _resolve_stock_isin(isin, symbol, tape):
    """Prefer book ISIN; else tape-resolved ISIN; else NSE map from trading symbol."""
    code = _text(isin).upper()
    if code.startswith("INE") or (len(code) >= 12 and code[:2] in {"IN", "US"}):
        return code
    tape_isin = _text((tape or {}).get("isin")).upper()
    if tape_isin.startswith("INE") or (len(tape_isin) >= 12 and tape_isin[:2] in {"IN", "US"}):
        return tape_isin
    sym = _text(symbol)
    if not sym:
        return code
    try:
        from lib.upstox_tape import resolve_isin_and_key
        resolved, _key = resolve_isin_and_key(isin="", symbol=sym, exchange="NSE")
        if resolved:
            return _text(resolved).upper()
    except Exception:
        pass
    return code


def _scheme_code(rec, session_holdings, books=None):
    isin = _text((rec or {}).get("ISIN"))
    name = _text((rec or {}).get("Fund Name") or (rec or {}).get("Name"))
    for row in session_holdings or []:
        code = row.get("Scheme Code")
        if code is None or code == "":
            continue
        if isin and _text(row.get("ISIN")) == isin:
            return code
        if name and _text(row.get("Fund Name")) == name:
            return code
    direct = (rec or {}).get("Scheme Code")
    if direct is not None and str(direct).strip():
        return direct
    mf = (books or {}).get("mf") if isinstance(books, dict) else None
    if mf is not None and not getattr(mf, "empty", True):
        for _, row in mf.iterrows():
            code = row.get("Scheme Code")
            if code is None or (isinstance(code, float) and code != code):
                continue
            if isin and _text(row.get("ISIN")) == isin:
                return code
            if name and _text(row.get("Fund Name") or row.get("Name")) == name:
                return code
    return None


def _mf_lookthrough(scheme_code):
    if scheme_code is None:
        return [], None
    cache = load_holdings_cache()
    raw, _fund = _cache_node_holdings(cache, scheme_code)
    cleaned, _ = _normalize_holdings(raw if isinstance(raw, list) else [])
    as_of = None
    node = None
    try:
        node = cache.get(str(int(scheme_code)))
    except (TypeError, ValueError):
        node = cache.get(str(scheme_code))
    if isinstance(node, dict):
        as_of = node.get("as_of") or node.get("as_of_date")
    for item in cleaned:
        as_of = item.get("as_of") or item.get("as_of_date") or as_of
    top = sorted(cleaned, key=lambda c: -(_finite(c.get("weight")) or 0))[:10]
    rows = []
    for item in top:
        rows.append({
            "Name": item.get("name") or "-",
            "ISIN": item.get("isin") or "",
            "Weight %": _finite(item.get("weight")),
            "Sector": item.get("sector") or item.get("industry") or "",
        })
    return rows, as_of


def _family_overlap(isin, session_holdings, books=None):
    """Funds in the family book whose disclosed holdings include this equity ISIN."""
    code = _text(isin).upper()
    if not code:
        return []
    cache = load_holdings_cache()
    family = _family_scheme_index(session_holdings, books)
    if not family:
        return []
    schemes = list(family.keys())
    out = []
    seen = set()
    for scheme in schemes:
        raw, fund_name = _cache_node_holdings(cache, scheme)
        cleaned, _ = _normalize_holdings(raw if isinstance(raw, list) else [])
        hit = next((x for x in cleaned if _text(x.get("isin")).upper() == code), None)
        if not hit:
            continue
        meta = family.get(str(scheme)) or family.get(str(scheme).lstrip("0")) or {}
        fund = _text(meta.get("Fund") or fund_name or scheme)
        owner = meta.get("Owner") or ""
        key = (fund, owner)
        if key in seen:
            continue
        seen.add(key)
        out.append({
            "Fund": fund,
            "Owner": owner,
            "Weight %": _finite(hit.get("weight")),
            "Scheme Code": str(scheme),
        })
    return out


def _mapped_developments(cohort, index):
    if cohort is None:
        return []
    try:
        from lib.intelligence.live import development_rows
        return [row for row in development_rows(cohort, index, None) if row.get("Relevance") == "mapped"]
    except Exception:
        return []


def _flag_tape(rows, green, red, watch, gaps, source="upstox-tape"):
    present = {str(r.get("label") or "").strip().lower() for r in rows}
    wanted = [
        "Trailing P/E", "Price / Book", "ROE", "ROCE",
        "SMA 20", "SMA 50", "RSI-14",
    ]
    for label in wanted:
        if label.lower() not in present:
            _add(gaps, "gap", label, label + " was not returned on this tape.", source)
    for row in rows:
        label = _text(row.get("label"))
        tone = metric_tone(label, row.get("value"))
        if tone == "ok":
            _add(green, "green", label, label + " is inside the conservative observed band.", source)
        elif tone == "watch":
            _add(watch, "watch", label, label + " is on the watch band of the observed tape.", source)
        elif tone == "elevated":
            _add(red, "red", label, label + " is on the elevated band of the observed tape.", source)


def _flag_concentration(weight_pct, green, red, watch, gaps):
    if weight_pct is None:
        _add(gaps, "gap", "Concentration", "Family asset total was not published this session.", "command-center")
        return
    text = "This line is %.1f%% of published family assets." % weight_pct
    if weight_pct >= CONC_ELEVATED_PCT:
        _add(red, "red", "Concentration", text + " Elevated single-name weight.", "register")
    elif weight_pct >= CONC_WATCH_PCT:
        _add(watch, "watch", "Concentration", text + " Watch single-name weight.", "register")
    else:
        _add(green, "green", "Concentration", text + " Below the 8% watch band.", "register")


def _flag_mf_perf(rec, green, red, watch, gaps):
    y1 = _finite(rec.get("1Y %"))
    vs1 = _finite(rec.get("vs Nifty50 1Y"))
    if y1 is None:
        _add(gaps, "gap", "1Y %", "Scheme 1Y is not on the Command Center row.", "command-center")
    elif y1 < 0:
        _add(watch, "watch", "1Y %", "Scheme 1Y is %.1f%% (trailing, not XIRR)." % y1, "command-center")
    else:
        _add(green, "green", "1Y %", "Scheme 1Y is %.1f%% (trailing, not XIRR)." % y1, "command-center")
    if vs1 is None:
        _add(gaps, "gap", "vs Nifty 1Y", "Benchmark comparison is missing on this row.", "command-center")
    elif vs1 < 0:
        _add(watch, "watch", "vs Nifty 1Y", "Trailing 1Y vs Nifty50 is %.1f pp." % vs1, "command-center")
    else:
        _add(green, "green", "vs Nifty 1Y", "Trailing 1Y vs Nifty50 is %+.1f pp." % vs1, "command-center")


def build_asset_pack(
    *,
    row,
    rec=None,
    books=None,
    assets=None,
    research_brief=None,
    live_cohort=None,
    tape=None,
    session_holdings=None,
):
    rec = rec or {}
    kind = _text(row.get("Kind"))
    name = _text(row.get("Name") or rec.get("Fund Name") or rec.get("Company Name"))
    member = _text(row.get("Member"))
    key = _text(row.get("Key"))
    isin = extract_isin(rec.get("ISIN"), rec.get("Company Name"), row.get("Key"), name)
    symbol = _text(rec.get("Symbol") or (row.get("Key") if kind == "Stocks" else ""))
    current = rec.get("Current Value") if rec.get("Current Value") is not None else row.get("Current Value")
    invested = rec.get("Invested") if rec.get("Invested") is not None else row.get("Invested")
    total_assets = assets.get("total_assets") if isinstance(assets, dict) else None
    if total_assets is None and isinstance(books, dict):
        total = 0.0
        any_val = False
        for book in books.values():
            if book is None or getattr(book, "empty", True):
                continue
            if "Current Value" not in getattr(book, "columns", []):
                continue
            for v in book["Current Value"].tolist():
                n = _finite(v)
                if n is not None:
                    total += n
                    any_val = True
        if any_val and total > 0:
            total_assets = total
    weight = _concentration(current, total_assets)
    green, red, watch, gaps = [], [], [], []
    parameters = []
    freshness = []
    if isinstance(assets, dict) and assets.get("as_of"):
        freshness.append("Command Center as-of %s" % assets.get("as_of"))
    lookthrough = []
    family_overlap = []
    scheme_code = _scheme_code(rec, session_holdings, books=books) if kind == "MF" else None
    tape_ok = False
    if kind == "Stocks":
        tape_rows = _tape_rows(tape)
        tape_ok = bool(tape and tape.get("ok") and tape_rows)
        source = _text((tape or {}).get("source")) or "Upstox Analytics token"
        if tape_ok:
            freshness.append("%s %s" % (source, (tape or {}).get("retrieved_at") or "loaded"))
            for item in tape_rows:
                parameters.append({
                    "Parameter": item.get("label"),
                    "Value": item.get("value"),
                    "Unit": item.get("sub") or "",
                    "Source": source,
                })
            _flag_tape(tape_rows, green, red, watch, gaps, source=source)
        else:
            _add(
                gaps, "gap", "Company tape",
                "Upstox tape is not loaded. Click Load Upstox tape. Yahoo is only the fallback.",
                "upstox-tape",
            )
        isin = _resolve_stock_isin(isin, symbol, tape)
        family_overlap = _family_overlap(isin, session_holdings, books=books)
        if family_overlap:
            _add(watch, "watch", "MF overlap", "%d family fund-row(s) also disclose this ISIN." % len(family_overlap), "mf-holdings-cache")
        elif not isin:
            _add(gaps, "gap", "MF overlap", "No ISIN resolved for this line — cannot match MF holdings cache.", "mf-holdings-cache")
        else:
            _add(gaps, "gap", "MF overlap", "No family fund in the holdings cache discloses this ISIN.", "mf-holdings-cache")
    elif kind == "MF":
        for label, keyn in _MF_PARAM_KEYS:
            val = rec.get(keyn) or row.get(keyn)
            if val not in (None, "", "-"):
                parameters.append({"Parameter": label, "Value": val, "Unit": "", "Source": "Command Center row"})
        class_val = rec.get("Category") or row.get("Class")
        if class_val:
            parameters.append({"Parameter": "Class", "Value": class_val, "Unit": "", "Source": "Command Center row"})
        else:
            _add(gaps, "gap", "Category", "Fund category is not on this row.", "command-center")
        _flag_mf_perf(rec, green, red, watch, gaps)
        lookthrough, holdings_as_of = _mf_lookthrough(scheme_code)
        if holdings_as_of:
            freshness.append("Holdings disclosure %s" % holdings_as_of)
        if lookthrough:
            top_w = _finite(lookthrough[0].get("Weight %"))
            if top_w is not None and top_w >= TOP_HOLDING_WATCH:
                _add(watch, "watch", "Top holding", "Largest disclosed name is %s at %.1f%%." % (lookthrough[0].get("Name"), top_w), "mf-holdings-cache")
            else:
                _add(green, "green", "Look-through", "%d disclosed names available in the holdings cache." % len(lookthrough), "mf-holdings-cache")
            if not any(r.get("Sector") for r in lookthrough):
                _add(gaps, "gap", "Sector exposure", "Holdings cache rows carry no sector field this run.", "mf-holdings-cache")
        else:
            _add(gaps, "gap", "Look-through", "No disclosed holdings in the committed cache for this scheme.", "mf-holdings-cache")
        shared = 0
        for item in lookthrough[:5]:
            others = _family_overlap(item.get("ISIN"), session_holdings, books=books)
            shared += max(0, len(others) - 1)
        if shared:
            _add(watch, "watch", "Family-fund overlap", "Top disclosed names also appear in %d other family fund-row(s)." % shared, "mf-holdings-cache")
    else:
        _add(gaps, "gap", "Issuer tape", "%s has no company-tape overlay in Asset Intelligence." % (kind or "This sleeve"), "register")
    _flag_concentration(weight, green, red, watch, gaps)
    if weight is not None:
        parameters.append({"Parameter": "Weight of family assets", "Value": round(weight, 2), "Unit": "%", "Source": "Command Center totals"})
    developments = _mapped_developments(live_cohort, _instrument_index(kind, isin, symbol, name, scheme_code))
    if developments:
        freshness.append("%d mapped external development(s)" % len(developments))
        _add(watch, "watch", "Mapped evidence", "%d cohort item(s) exact-match this instrument." % len(developments), "live-cohort")
    else:
        _add(gaps, "gap", "Mapped evidence", "No portfolio-mapped external development exact-matches this instrument.", "live-cohort")
    brief = build_instrument_brief(
        parent=research_brief, kind=kind, name=name, member=member, isin=isin, symbol=symbol,
        current_value=current, invested=invested, pnl=rec.get("P&L") or row.get("P&L"),
        simple_roi=rec.get("Return %") or row.get("Return %"), lump_sum_ann=rec.get("Ann. Return %"),
        y1=rec.get("1Y %"), y3=rec.get("3Y %"), y5=rec.get("5Y %"),
        vs_n1=rec.get("vs Nifty50 1Y"), vs_n3=rec.get("vs Nifty50 3Y"), vs_n5=rec.get("vs Nifty50 5Y"),
        lookthrough=lookthrough or family_overlap, tape=tape if tape_ok else None,
    )
    return AssetIntelligencePack(
        kind=kind, name=name, member=member, key=key, isin=isin, symbol=symbol,
        parameters=parameters, green=green, red=red, watch=watch, gaps=gaps,
        developments=developments, lookthrough=lookthrough, family_overlap=family_overlap,
        freshness=freshness, brief=brief, tape_ok=tape_ok,
    )


AI_QUESTION = (
    "You are interpreting an Asset Intelligence Pack, not a holdings summary. "
    "Use ONLY the catalog, verified parameters, and deterministic flags already in this brief. "
    "Do not tell the user to load Yahoo. If the tape is missing, say click Load Upstox tape. "
    "Do not invent PE, RSI, XIRR, or buy/sell instructions. Decision-support only."
)


def pack_prompt_extras(pack):
    lines = [AI_QUESTION, "", "Deterministic flags already computed (do not invent new ones):"]
    groups = ((pack.green, "GREEN"), (pack.red, "RED"), (pack.watch, "WATCH"), (pack.gaps, "GAPS"))
    for group, title in groups:
        if not group:
            continue
        lines.append(title + ":")
        for flag in group:
            lines.append("- [%s] %s: %s" % (flag.source, flag.label, flag.text))
    if getattr(pack, "parameters", None):
        lines.append("Verified parameters (restate, do not recompute):")
        for item in list(pack.parameters)[:24]:
            lines.append("- %s: %s %s (%s)" % (
                item.get("Parameter"), item.get("Value"), item.get("Unit") or "", item.get("Source") or "observed",
            ))
    if pack.freshness:
        lines.append("Freshness: " + " | ".join(pack.freshness))
    return "\n".join(lines)
