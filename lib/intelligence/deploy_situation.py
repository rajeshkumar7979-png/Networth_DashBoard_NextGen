# Deploy situation pack — facts only, no product advice.
# AI consumes this; deterministic code must not invent "1y=debt" rules.
from __future__ import annotations

from typing import Any, Optional


def _f(x):
    try:
        if x is None:
            return None
        v = float(x)
        if v != v:
            return None
        return v
    except (TypeError, ValueError):
        return None


def _s(x):
    return str(x or "").strip()


def pack_deploy_situation(session: dict, *, amount: float, horizon_years: int, buffer_pct: float) -> dict:
    """Structured evidence for AI. Every field is observed or explicitly missing."""
    assets = session.get("cc_assets") or {}
    rates = session.get("cc_rates") or {}
    books = session.get("cc_books") or {}
    brief = session.get("cc_research_brief")
    news = session.get("cc_news_items") or session.get("cc_news_items_full") or []

    total = _f(assets.get("total_assets")) or _f(session.get("cc_net_worth"))
    cash = _f(session.get("cc_cash_total"))
    if cash is None:
        try:
            from lib.cash_book import build_cash_book, cash_total
            cash = cash_total(build_cash_book(session.get("cc_cash_raw")))
        except Exception:
            cash = None

    def pct(*keys):
        for k in keys:
            v = _f(session.get(k))
            if v is None:
                continue
            return v
        return None

    equity = pct("cc_equity_ex_liquid_pct", "cc_equity_pct")
    fcnr = pct("cc_fcnr_pct")
    gold_s = pct("cc_gold_pct")
    liquid = pct("cc_liquid_pct")
    inr_fd = pct("cc_inr_fd_pct")

    fd_rates = []
    fd = books.get("fd")
    if fd is not None and hasattr(fd, "iterrows") and not getattr(fd, "empty", True):
        for _, row in fd.iterrows():
            rate = _f(row.get("ROI % p.a.") or row.get("ROI %") or row.get("Rate"))
            cur = _f(row.get("Available Balance") or row.get("Principal Amount") or row.get("Current Value"))
            ccy = _s(row.get("Currency") or "INR")
            if rate is not None:
                fd_rates.append({"rate_pct": rate, "value": cur, "currency": ccy})

    mf_lines = []
    mf = books.get("mf")
    if mf is not None and hasattr(mf, "iterrows") and not getattr(mf, "empty", True):
        for _, row in mf.iterrows():
            name = _s(row.get("Fund Name"))
            if not name:
                continue
            mf_lines.append({
                "name": name[:60],
                "value": _f(row.get("Current Value")),
                "invested": _f(row.get("Invested Amount") or row.get("Invested")),
                "ret_1y": _f(row.get("1Y %") or row.get("1Y")),
                "ret_3y": _f(row.get("3Y %") or row.get("3Y")),
                "vs_1y": _f(row.get("vs Nifty50 1Y")),
                "vs_3y": _f(row.get("vs Nifty50 3Y")),
            })
    mf_lines = sorted(mf_lines, key=lambda x: -(x.get("value") or 0))[:12]

    heavy = []
    coverage = None
    try:
        from lib.intelligence.lookthrough_panel import build_lookthrough_report, heavy_underlying_names
        lt = build_lookthrough_report(session)
        heavy = sorted(heavy_underlying_names(lt, 3.0))
        coverage = lt.coverage_pct
    except Exception:
        pass

    synth = None
    risks = []
    if brief is not None:
        s = getattr(brief, "synthesis", None)
        if s is not None:
            synth = _s(getattr(s, "summary", None) or s)[:500]
        for r in list(getattr(brief, "risks", ()) or [])[:5]:
            risks.append(_s(getattr(r, "label", None) or getattr(r, "message", None) or r)[:160])

    headlines = []
    for n in (news or [])[:8]:
        if isinstance(n, dict):
            headlines.append(_s(n.get("title") or n.get("headline"))[:120])
        else:
            headlines.append(_s(getattr(n, "title", None) or n)[:120])

    missing = []
    if not rates.get("gold_10g_inr"):
        missing.append("gold_10g_inr")
    if equity is None:
        missing.append("equity_share")
    if not any(m.get("ret_1y") is not None for m in mf_lines):
        missing.append("mf_1y_returns")
    if not headlines:
        missing.append("fresh_news")
    if coverage is None:
        missing.append("holdings_coverage")

    return {
        "currency": "INR",
        "amount_inr": float(amount or 0),
        "horizon_years": int(horizon_years or 5),
        "buffer_pct": float(buffer_pct or 0),
        "portfolio": {
            "total_assets_inr": total,
            "cash_inr": cash,
            "equity_share": equity,
            "fcnr_usd_share": fcnr,
            "gold_share": gold_s,
            "liquid_share": liquid,
            "inr_fd_share": inr_fd,
        },
        "market_marks": {
            "usd_inr": rates.get("usd_inr"),
            "gold_10g_inr": rates.get("gold_10g_inr"),
            "as_of": rates.get("as_of") or rates.get("retrieved_at"),
            "usd_inr_source": rates.get("usd_inr_source"),
            "gold_source": rates.get("gold_source"),
            "equities_source": rates.get("equities_source"),
        },
        "fd_book_rates": fd_rates[:15],
        "mf_top_lines": mf_lines,
        "lookthrough_heavy": heavy[:10],
        "holdings_coverage_pct": coverage,
        "research_synthesis": synth,
        "research_risks": risks,
        "headlines": [h for h in headlines if h],
        "missing_evidence": missing,
        "hard_rules": [
            "Amount is INR — never recommend FCNR/USD deposits as destination for this cash.",
            "Do not invent NAVs, PE ratios, or rates not present in this pack.",
            "If India equity valuation / rate cycle cannot be judged from pack, say so as a gap.",
            "Prefer top-ups of existing MF lines when evidence supports; name new products only if pack justifies.",
            "Advice must change with situation (rates, gold, concentration, horizon, missing evidence) — not fixed 1y=debt 5y=equity slogans.",
        ],
    }


def situation_prompt(pack: dict) -> str:
    import json
    body = json.dumps(pack, ensure_ascii=False, indent=1, default=str)
    return (
        "You are the portfolio intelligence desk for one family book. "
        "Produce a deploy recommendation for the INR amount and horizon in the pack.\n\n"
        "Rules:\n"
        "- Ground every tilt in facts from the pack (sleeves, FD rates, gold mark, MF returns, "
        "look-through concentration, research risks, headlines). Cite which fact.\n"
        "- If evidence is missing (listed in missing_evidence), state the gap; do not invent PE/levels.\n"
        "- Never route this INR amount into FCNR.\n"
        "- Horizon matters only as risk of mark-to-market vs the *current* situation — "
        "do not emit a canned '1 year = liquid, 5 year = equity' rule unless the pack's "
        "rates/returns/concentration actually support that tilt today.\n"
        "- Prefer existing fund lines in mf_top_lines when adding equity/debt exposure.\n"
        "- Output 4–8 short bullets: (1) situation read, (2) what to do with the INR amount "
        "with rough split, (3) what not to do, (4) evidence gaps. No order, no guarantees.\n\n"
        f"SITUATION_PACK:\n{body}"
    )
