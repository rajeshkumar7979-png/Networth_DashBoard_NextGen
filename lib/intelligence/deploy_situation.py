# Deploy situation — compact facts for a lean AI call (no product rules).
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
            if rate is not None:
                fd_rates.append(rate)
    fd_rates = sorted(set(round(r, 2) for r in fd_rates))[:8]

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
                name[:40],
                _f(row.get("1Y %") or row.get("1Y")),
                _f(row.get("3Y %") or row.get("3Y")),
            ))
        rows.sort(key=lambda x: -x[0])
        for val, name, r1, r3 in rows[:6]:
            bit = f"{name} ₹{val/1e5:.1f}L"
            if r1 is not None:
                bit += f" 1Y={r1:.1f}%"
            if r3 is not None:
                bit += f" 3Y={r3:.1f}%"
            mf_bits.append(bit)

    heavy = []
    try:
        from lib.intelligence.lookthrough_panel import build_lookthrough_report, heavy_underlying_names
        lt = build_lookthrough_report(session)
        heavy = [n for n in sorted(heavy_underlying_names(lt, 3.0)) if "cash" not in n.lower()][:6]
    except Exception:
        pass

    return {
        "amount": float(amount or 0),
        "horizon_y": int(horizon_years or 5),
        "buffer_pct": float(buffer_pct or 0),
        "total": total,
        "cash": cash,
        "equity": equity,
        "fcnr": fcnr,
        "gold": gold_s,
        "liquid": liquid,
        "inr_fd": inr_fd,
        "gold_10g": rates.get("gold_10g_inr"),
        "usd_inr": rates.get("usd_inr"),
        "marks_as_of": rates.get("retrieved_at") or rates.get("as_of"),
        "fd_rates": fd_rates,
        "mf_bits": mf_bits,
        "heavy": heavy,
    }


def _money(v):
    if v is None:
        return "n/a"
    try:
        return f"₹{float(v):,.0f}"
    except (TypeError, ValueError):
        return "n/a"


def compact_prompt(pack: dict) -> str:
    lines = [
        f"INR deploy request: ₹{pack['amount']:,.0f}, horizon {pack['horizon_y']} years, "
        f"cash buffer {pack['buffer_pct']:.0%} of this amount.",
        f"Book: total≈{_money(pack.get('total'))}, cash≈{_money(pack.get('cash'))}, "
        f"equity {_pct_label(pack.get('equity'))}, gold {_pct_label(pack.get('gold'))}, "
        f"liquid {_pct_label(pack.get('liquid'))}, INR-FD {_pct_label(pack.get('inr_fd'))}.",
        f"Note: FCNR/USD is already {_pct_label(pack.get('fcnr'))} of the book — "
        "this rupee amount cannot buy FCNR; ignore FCNR as a destination.",
    ]
    if pack.get("gold_10g") is not None or pack.get("usd_inr") is not None:
        g = f"gold ₹{float(pack['gold_10g']):,.0f}/10g" if pack.get("gold_10g") is not None else ""
        u = f"USD/INR {float(pack['usd_inr']):.2f}" if pack.get("usd_inr") is not None else ""
        lines.append("Marks: " + " · ".join(x for x in (g, u, pack.get("marks_as_of") or "") if x))
    if pack.get("fd_rates"):
        lines.append("INR FD rates in book: " + ", ".join(f"{r}%" for r in pack["fd_rates"]))
    if pack.get("mf_bits"):
        lines.append("Largest MF lines: " + " | ".join(pack["mf_bits"][:5]))
    if pack.get("heavy"):
        lines.append("Look-through heavy names: " + ", ".join(pack["heavy"]))
    lines.append(
        "Task: Recommend how to place this INR amount. Ground every point in the numbers above. "
        "Do not invent PE, policy rates, or NAVs. Prefer existing MF lines when adding equity. "
        "If evidence is thin, say what is missing. 5-7 short bullets. No order."
    )
    return "\n".join(lines)


SYSTEM_DEPLOY = (
    "You are a portfolio desk analyst for one family INR book. "
    "Respond only from the facts in the user message. "
    "Never suggest FCNR/USD for an INR deploy. "
    "Never invent market levels not provided. "
    "Do not recite generic 1y=debt / 5y=equity rules unless the given numbers support that tilt today."
)


def facts_read_without_ai(pack: dict) -> str:
    bits = []
    bits.append(
        f"**Situation (facts only — AI offline or rate-limited):** "
        f"₹{pack['amount']:,.0f} INR over {pack['horizon_y']}y, buffer {pack['buffer_pct']:.0%}."
    )
    bits.append(
        f"• Book mix: equity {_pct_label(pack.get('equity'))}, gold {_pct_label(pack.get('gold'))}, "
        f"liquid {_pct_label(pack.get('liquid'))}, INR-FD {_pct_label(pack.get('inr_fd'))}, "
        f"total {_money(pack.get('total'))}."
    )
    bits.append(
        f"• FCNR/USD is {_pct_label(pack.get('fcnr'))} of assets — **context only**; "
        "this rupee amount cannot be placed into FCNR."
    )
    if pack.get("fd_rates"):
        bits.append(f"• Your INR FD book shows rates: {', '.join(f'{r}%' for r in pack['fd_rates'])}.")
    if pack.get("gold_10g") is not None:
        bits.append(f"• Gold mark ₹{float(pack['gold_10g']):,.0f} / 10g.")
    if pack.get("mf_bits"):
        bits.append("• Largest MF lines: " + "; ".join(pack["mf_bits"][:4]))
    if pack.get("heavy"):
        bits.append("• Look-through concentration: " + ", ".join(pack["heavy"][:5]))
    bits.append(
        "• **No AI ranking this run** (provider limit or missing key). "
        "Retry in ~30s, or open Command Center then retry. "
        "We do not invent a product split without the model when the API is unavailable."
    )
    return "\n\n".join(bits)
