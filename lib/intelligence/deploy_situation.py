# Compact deploy facts for plain-text AI / book-facts ranker.
from __future__ import annotations


def _f(x):
    try:
        if x is None:
            return None
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


def _s(x):
    return str(x or "").strip()


def _pct_label(v):
    if v is None:
        return "n/a"
    x = float(v)
    if x <= 1.5:
        x *= 100.0
    return f"{x:.1f}%"


def pack_deploy_situation(session: dict, *, amount: float, horizon_years: int, buffer_pct: float) -> dict:
    assets = session.get("cc_assets") or {}
    rates = session.get("cc_rates") or {}
    books = session.get("cc_books") or {}

    total = _f(assets.get("total_assets")) or _f(session.get("cc_net_worth"))
    cash = _f(session.get("cc_cash_total"))

    def pct(*keys):
        for k in keys:
            v = _f(session.get(k))
            if v is not None:
                return v
        return None

    fd_rates = []
    fd = books.get("fd")
    if fd is not None and hasattr(fd, "iterrows") and not getattr(fd, "empty", True):
        for _, row in fd.iterrows():
            rate = _f(row.get("ROI % p.a.") or row.get("ROI %") or row.get("Rate"))
            if rate is not None:
                fd_rates.append(rate)
    fd_rates = sorted(set(round(r, 2) for r in fd_rates))[:6]

    mf_bits = []
    mf = books.get("mf")
    if mf is not None and hasattr(mf, "iterrows") and not getattr(mf, "empty", True):
        rows = []
        for _, row in mf.iterrows():
            name = _s(row.get("Fund Name"))
            if not name:
                continue
            rows.append((
                _f(row.get("Current Value")) or 0.0,
                name[:36],
                _f(row.get("1Y %") or row.get("1Y")),
                _f(row.get("3Y %") or row.get("3Y")),
            ))
        rows.sort(key=lambda x: -x[0])
        for val, name, r1, r3 in rows[:5]:
            bit = f"{name} ₹{val/1e5:.1f}L"
            if r1 is not None:
                bit += f" 1Y {r1:.0f}%"
            if r3 is not None:
                bit += f" 3Y {r3:.0f}%"
            mf_bits.append(bit)

    heavy = []
    try:
        from lib.intelligence.lookthrough_panel import build_lookthrough_report, heavy_underlying_names
        lt = build_lookthrough_report(session)
        heavy = [n for n in sorted(heavy_underlying_names(lt, 3.0)) if "cash" not in n.lower()][:5]
    except Exception:
        pass

    macro = {}
    try:
        from lib.intelligence.sources.macro_cascade import load_macro_snapshot, _series_value
        from lib.intelligence.sources.macro_cascade import US_10Y, USD_INR, INDIA_10Y
        snap = load_macro_snapshot()
        records = getattr(snap, "records", None) or []
        usd = _series_value(records, USD_INR)
        ind = _series_value(records, INDIA_10Y)
        us = _series_value(records, US_10Y)
        if usd is not None:
            macro["usd_inr"] = float(usd)
        if ind is not None:
            macro["india_10y"] = float(ind)
        if us is not None:
            macro["us_10y"] = float(us)
    except Exception:
        try:
            from lib.intelligence.sources.macro_cascade import load_macro_snapshot
            snap = load_macro_snapshot()
            for rec in getattr(snap, "records", None) or []:
                ent = (getattr(rec, "entity", None) or "").upper()
                val = (getattr(rec, "payload", None) or {}).get("value")
                if val is None:
                    continue
                if ent in ("DEXINUS", "USD_INR", "USDINR"):
                    macro["usd_inr"] = float(val)
                elif ent in ("IN10Y", "INDIA_10Y"):
                    macro["india_10y"] = float(val)
                elif ent in ("DGS10", "US_10Y"):
                    macro["us_10y"] = float(val)
        except Exception:
            macro = {}
    if rates.get("usd_inr") is not None:
        macro.setdefault("usd_inr", rates.get("usd_inr"))

    return {
        "amount": float(amount or 0),
        "horizon_y": int(horizon_years or 5),
        "buffer_pct": float(buffer_pct or 0),
        "total": total,
        "cash": cash,
        "equity": pct("cc_equity_ex_liquid_pct", "cc_equity_pct"),
        "fcnr": pct("cc_fcnr_pct"),
        "gold": pct("cc_gold_pct"),
        "liquid": pct("cc_liquid_pct"),
        "inr_fd": pct("cc_inr_fd_pct"),
        "gold_10g": rates.get("gold_10g_inr"),
        "usd_inr": rates.get("usd_inr") or macro.get("usd_inr"),
        "fd_rates": fd_rates,
        "mf_bits": mf_bits,
        "heavy": heavy,
        "macro": macro,
    }


SYSTEM_DEPLOY = (
    "Portfolio desk for one family INR book. "
    "Only use numbers from the user message. "
    "Never route INR to FCNR. "
    "Never invent PE or policy rates. "
    "Prefer existing MF lines when adding. "
    "Answer in short bullets only."
)


def compact_prompt(pack: dict) -> str:
    g = f"gold ₹{float(pack['gold_10g']):,.0f}/10g" if pack.get("gold_10g") is not None else ""
    u = f"USDINR {float(pack['usd_inr']):.2f}" if pack.get("usd_inr") is not None else ""
    marks = " ".join(x for x in (g, u) if x)
    lines = [
        f"Deploy ₹{pack['amount']:,.0f} INR, {pack['horizon_y']}y, buffer {pack['buffer_pct']:.0%}.",
        f"Mix equity {_pct_label(pack.get('equity'))} gold {_pct_label(pack.get('gold'))} "
        f"liquid {_pct_label(pack.get('liquid'))} INR-FD {_pct_label(pack.get('inr_fd'))} "
        f"total ₹{(pack.get('total') or 0)/1e7:.2f}Cr. "
        f"FCNR is {_pct_label(pack.get('fcnr'))} of book — context only, not a destination.",
    ]
    if marks:
        lines.append(marks)
    if pack.get("fd_rates"):
        lines.append("FD rates: " + ", ".join(f"{r}%" for r in pack["fd_rates"]))
    if pack.get("mf_bits"):
        lines.append("MF: " + " · ".join(pack["mf_bits"][:4]))
    if pack.get("heavy"):
        lines.append("Heavy names: " + ", ".join(pack["heavy"]))
    lines.append("Recommend how to place this INR. Mention gaps if evidence is thin.")
    return "\n".join(lines)


def facts_read_without_ai(pack: dict) -> str:
    return (
        f"**AI offline.** ₹{pack['amount']:,.0f} · {pack['horizon_y']}y · "
        f"equity {_pct_label(pack.get('equity'))} · FD rates "
        f"{', '.join(f'{r}%' for r in (pack.get('fd_rates') or [])[:5]) or 'n/a'} · "
        f"top MF: {'; '.join((pack.get('mf_bits') or [])[:2]) or 'n/a'}. "
        "Retry Rank in ~30s."
    )
