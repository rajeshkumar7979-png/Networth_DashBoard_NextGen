# Book-fact bullets for Intelligence posture / synthesis (no LLM).
from __future__ import annotations

from typing import Optional


def _f(x) -> Optional[float]:
    try:
        if x is None:
            return None
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


def _pct_label(v) -> str:
    x = _f(v)
    if x is None:
        return "n/a"
    if x <= 1.5:
        x *= 100.0
    return f"{x:.1f}%"


def lookthrough_coverage_pct(session: dict) -> Optional[float]:
    """Prefer live look-through report, then snapshot."""
    rep = session.get("cc_lookthrough_report")
    if rep is not None:
        c = getattr(rep, "coverage_pct", None)
        if c is not None:
            return float(c)
        if isinstance(rep, dict) and rep.get("coverage_pct") is not None:
            return float(rep["coverage_pct"])
    snap = session.get("cc_intel_snapshot") or {}
    if isinstance(snap, dict) and snap.get("coverage_pct") is not None:
        return float(snap["coverage_pct"])
    return None


def book_fact_bullets(session: dict, *, max_n: int = 6) -> list:
    """3–6 short evidence lines from this session's book (not AI prose)."""
    bullets = []
    assets = session.get("cc_assets") or {}
    books = session.get("cc_books") or {}
    total = _f(assets.get("total_assets")) or _f(session.get("cc_net_worth"))

    eq = _f(session.get("cc_equity_pct")) or _f(assets.get("equity_pct"))
    gold = _f(session.get("cc_gold_pct")) or _f(assets.get("gold_pct"))
    liquid = _f(session.get("cc_liquid_pct")) or _f(assets.get("liquid_pct"))
    inr_fd = _f(session.get("cc_inr_fd_pct")) or _f(assets.get("inr_fd_pct"))
    fcnr = _f(session.get("cc_fcnr_pct")) or _f(assets.get("fcnr_pct"))

    if total is not None and total > 0:
        bullets.append(f"Book marked at about ₹{total/1e7:.2f} Cr this session.")

    sleeves = []
    if eq is not None:
        sleeves.append(f"equity {_pct_label(eq)}")
    if inr_fd is not None:
        sleeves.append(f"INR FD {_pct_label(inr_fd)}")
    if liquid is not None:
        sleeves.append(f"liquid {_pct_label(liquid)}")
    if gold is not None:
        sleeves.append(f"gold {_pct_label(gold)}")
    if fcnr is not None:
        sleeves.append(f"FCNR {_pct_label(fcnr)} (FX sleeve — not for INR deploy)")
    if sleeves:
        bullets.append("Sleeves: " + " · ".join(sleeves) + ".")

    if eq is not None:
        x = eq if eq > 1.5 else eq * 100.0
        if x < 35:
            bullets.append(
                f"Equity {_pct_label(eq)} is below the desk working band 35–50%. "
                "That is a multi-cheque gap, not a reason to force one Rank into equity."
            )
        elif x > 50:
            bullets.append(f"Equity {_pct_label(eq)} sits above the 35–50% working band.")

    fd = books.get("fd")
    rates = []
    if fd is not None and hasattr(fd, "iterrows") and not getattr(fd, "empty", True):
        for _, row in fd.iterrows():
            r = _f(row.get("ROI % p.a.") or row.get("ROI %") or row.get("Rate"))
            if r is not None:
                rates.append(r)
    if rates:
        bullets.append(f"INR FD rates in book: {min(rates):.2f}%–{max(rates):.2f}%.")

    mf = books.get("mf")
    if mf is not None and hasattr(mf, "iterrows") and not getattr(mf, "empty", True):
        rows = []
        for _, row in mf.iterrows():
            name = str(row.get("Fund Name") or "").strip()
            if not name:
                continue
            val = _f(row.get("Current Value")) or 0.0
            rows.append((val, name))
        rows.sort(key=lambda t: -t[0])
        if rows:
            top = ", ".join(f"{n[:28]} ₹{v/1e5:.1f}L" for v, n in rows[:3])
            bullets.append(f"Largest MF lines: {top}.")

    cov = lookthrough_coverage_pct(session)
    if cov is not None:
        bullets.append(f"MF holdings look-through coverage: {cov:.0f}% of MF book value.")

    rep = session.get("cc_lookthrough_report")
    top = None
    if rep is not None:
        top = getattr(rep, "top_combined", None) or (
            rep.get("top_combined") if isinstance(rep, dict) else None
        )
    if top:
        names = []
        for item in list(top)[:3]:
            if isinstance(item, dict):
                names.append(str(item.get("name") or item.get("key") or "")[:24])
            else:
                names.append(str(getattr(item, "name", item))[:24])
        names = [n for n in names if n]
        if names:
            bullets.append("Look-through concentration leans: " + ", ".join(names) + ".")

    return bullets[:max_n]


def desk_watch_items(session: dict) -> list:
    """Extra What-matters rows from book facts (always evidence, not orders)."""
    items = []
    assets = session.get("cc_assets") or {}
    eq = _f(session.get("cc_equity_pct")) or _f(assets.get("equity_pct"))
    fcnr = _f(session.get("cc_fcnr_pct")) or _f(assets.get("fcnr_pct"))
    gold = _f(session.get("cc_gold_pct")) or _f(assets.get("gold_pct"))
    cov = lookthrough_coverage_pct(session)

    if eq is not None:
        x = eq if eq > 1.5 else eq * 100.0
        if x < 35:
            items.append({
                "level": "warning",
                "title": "Equity below working band",
                "body": (
                    f"Equity is {_pct_label(eq)} vs desk band 35–50%. "
                    "Close only over time; Rank will not force one cheque into equity."
                ),
                "what": "Invalidates if equity sleeve moves into 35–50%.",
            })
    if fcnr is not None:
        x = fcnr if fcnr > 1.5 else fcnr * 100.0
        if x >= 40:
            items.append({
                "level": "warning",
                "title": "Large FCNR / USD sleeve",
                "body": (
                    f"FCNR is {_pct_label(fcnr)} of the book. "
                    "INR deploy cannot go into FCNR — treat FX as separate context."
                ),
                "what": "Invalidates if FCNR share falls under ~40%.",
            })
    if gold is not None:
        x = gold if gold > 1.5 else gold * 100.0
        if x >= 5:
            items.append({
                "level": "info",
                "title": "Gold sleeve already meaningful",
                "body": (
                    f"Gold is {_pct_label(gold)} of the book. "
                    "Rank skips gold top-ups while this holds."
                ),
                "what": "Invalidates if gold share falls under ~5%.",
            })
    if cov is not None and cov < 50:
        items.append({
            "level": "warning",
            "title": "Look-through coverage thin",
            "body": (
                f"Only {cov:.0f}% of MF book has holdings disclosure — "
                "concentration may be understated."
            ),
            "what": "Invalidates when coverage ≥50%.",
        })
    elif cov is not None and cov >= 90:
        items.append({
            "level": "info",
            "title": "Look-through coverage strong",
            "body": f"{cov:.0f}% of MF book value has holdings disclosure this session.",
            "what": "Informational.",
        })
    return items
