# Always-on deploy ranker from book facts. AI is optional polish only.
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


def _f(x):
    try:
        if x is None:
            return None
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


def _pct01(v) -> Optional[float]:
    x = _f(v)
    if x is None:
        return None
    if x > 1.5:
        x = x / 100.0
    return max(0.0, min(1.0, x))


def _pct_label(v) -> str:
    p = _pct01(v)
    if p is None:
        return "n/a"
    return f"{p * 100:.1f}%"


@dataclass
class DeployLine:
    label: str
    amount: float
    why: str
    kind: str


@dataclass
class DeployRank:
    amount: float
    horizon_y: int
    lines: list = field(default_factory=list)
    avoid: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    method: str = "book-facts"


def rank_deploy(pack: dict) -> DeployRank:
    amount = float(pack.get("amount") or 0)
    horizon = int(pack.get("horizon_y") or 5)
    buffer_pct = max(0.0, min(0.5, float(pack.get("buffer_pct") or 0)))

    eq = _pct01(pack.get("equity"))
    gold = _pct01(pack.get("gold"))
    liquid = _pct01(pack.get("liquid"))
    inr_fd = _pct01(pack.get("inr_fd"))
    fcnr = _pct01(pack.get("fcnr"))
    total = _f(pack.get("total")) or 0.0

    fd_rates = list(pack.get("fd_rates") or [])
    fd_max = max(fd_rates) if fd_rates else None
    fd_min = min(fd_rates) if fd_rates else None

    eq_lo, eq_hi = 0.35, 0.50
    eq_gap = None
    if eq is not None:
        if eq < eq_lo:
            eq_gap = eq_lo - eq
        elif eq > eq_hi:
            eq_gap = eq_hi - eq

    buffer_amt = round(amount * buffer_pct, 0)
    deployable = max(0.0, amount - buffer_amt)

    lines = []
    notes = []
    avoid = []

    if buffer_amt > 0:
        lines.append(DeployLine(
            label="Cash buffer (this deploy)",
            amount=buffer_amt,
            why=f"You set buffer {buffer_pct:.0%} of ₹{amount:,.0f}.",
            kind="buffer",
        ))

    if fcnr is not None and fcnr >= 0.40:
        notes.append(
            f"FCNR/USD is {_pct_label(fcnr)} of the book — context only. "
            "This INR amount cannot go into FCNR."
        )

    mf_rows = []
    for bit in pack.get("mf_bits") or []:
        name = str(bit).split(" ₹")[0].strip()
        r1 = r3 = None
        if "1Y" in str(bit):
            try:
                r1 = float(str(bit).split("1Y")[1].split("%")[0].strip().split()[-1])
            except Exception:
                pass
        if "3Y" in str(bit):
            try:
                r3 = float(str(bit).split("3Y")[1].split("%")[0].strip().split()[-1])
            except Exception:
                pass
        low = name.lower()
        cat = "other"
        if "liquid" in low or "overnight" in low or "arbitrage" in low:
            cat = "liquid"
        elif "mid" in low:
            cat = "mid"
        elif "small" in low:
            cat = "small"
        elif "flexi" in low or "multi cap" in low or "multicap" in low:
            cat = "flexi"
        elif "index" in low or "nifty" in low or "sensex" in low:
            cat = "index"
        elif "large" in low:
            cat = "large"
        elif "gold" in low:
            cat = "gold"
        mf_rows.append({"name": name, "r1": r1, "r3": r3, "cat": cat})

    heavy = [str(h) for h in (pack.get("heavy") or []) if h]

    w_eq, w_fd, w_gold, w_liq = 0.35, 0.35, 0.10, 0.20

    if eq_gap is not None and eq_gap > 0:
        tilt = min(0.35, eq_gap * 1.2 + min(horizon, 10) * 0.015)
        w_eq += tilt
        w_fd -= tilt * 0.55
        w_liq -= tilt * 0.30
        w_gold -= tilt * 0.15
        notes.append(
            f"Equity is {_pct_label(eq)} vs desk band 35–50% "
            f"(gap ≈ {eq_gap * 100:.1f} pp of book). "
            f"This ₹{amount:,.0f} moves book equity by "
            f"≈ {(deployable / total * 100) if total > 0 else 0:.2f} pp."
        )
    elif eq_gap is not None and eq_gap < -0.02:
        tilt = min(0.25, abs(eq_gap))
        w_eq -= tilt
        w_fd += tilt * 0.6
        w_liq += tilt * 0.4
        notes.append(f"Equity is {_pct_label(eq)} above the 35–50% band — lean this INR away from more equity.")

    if fd_max is not None:
        notes.append(f"INR FD rates in book: {fd_min}%–{fd_max}%.")
        if fd_max >= 6.0 and horizon <= 3:
            w_fd += 0.08
            w_eq -= 0.05
            w_liq -= 0.03
        elif fd_max <= 4.5 and horizon >= 5 and (eq is None or eq < 0.40):
            w_eq += 0.06
            w_fd -= 0.04
            w_liq -= 0.02

    if gold is not None and gold >= 0.08:
        w_gold = max(0.0, w_gold - 0.06)
        w_eq += 0.03
        w_fd += 0.03
        notes.append(f"Gold already {_pct_label(gold)} of book — no forced gold top-up.")
    elif gold is not None and gold < 0.03 and horizon >= 3:
        w_gold = max(w_gold, 0.08)

    if horizon <= 1:
        shift = w_eq * 0.70
        w_eq -= shift
        w_liq += shift * 0.55
        w_fd += shift * 0.45
        notes.append("Horizon ≤1y: most of this INR stays in FD/liquid; equity only residual.")
    elif horizon <= 3:
        shift = w_eq * 0.35
        w_eq -= shift
        w_fd += shift * 0.5
        w_liq += shift * 0.5
        notes.append("Horizon 2–3y: balanced between locked FD rates and measured equity top-up.")
    else:
        notes.append(f"Horizon {horizon}y: room for equity top-up if band gap and MF evidence support it.")

    weights = {
        "equity": max(0.0, w_eq),
        "fd": max(0.0, w_fd),
        "gold": max(0.0, w_gold),
        "liquid": max(0.0, w_liq),
    }
    s = sum(weights.values()) or 1.0
    for k in weights:
        weights[k] /= s

    def add_amt(kind, label, share, why):
        amt = round(deployable * share, 0)
        if amt <= 0:
            return
        lines.append(DeployLine(label=label, amount=amt, why=why, kind=kind))

    eq_share = weights["equity"]
    if eq_share > 0.02 and deployable > 0:
        equity_cands = [m for m in mf_rows if m["cat"] in ("flexi", "index", "large", "mid")]

        def score(m):
            sc = 0.0
            if m["r3"] is not None:
                sc += m["r3"]
            if m["r1"] is not None:
                sc += m["r1"] * 0.25
            if m["cat"] in ("flexi", "index", "large"):
                sc += 2
            for h in heavy:
                if h.lower()[:4] in m["name"].lower():
                    sc -= 5
            return sc

        equity_cands.sort(key=score, reverse=True)
        if equity_cands:
            top = equity_cands[:2]
            each = eq_share / len(top)
            for m in top:
                why = "Existing line in book"
                if m["r3"] is not None:
                    why += f" · 3Y {m['r3']:.0f}%"
                if m["r1"] is not None:
                    why += f" · 1Y {m['r1']:.0f}%"
                if eq is not None and eq < eq_lo:
                    why += " · equity band gap"
                add_amt("equity", f"Top-up: {m['name'][:42]}", each, why)
        else:
            add_amt(
                "equity",
                "Equity sleeve (existing core MF)",
                eq_share,
                "Keep within equity funds you already hold.",
            )

    if weights["fd"] > 0.02:
        why = "Stay in INR fixed income you already use"
        if fd_max is not None:
            why += f" · book FD up to {fd_max}%"
        add_amt("fd", "INR FD / reinvest maturities", weights["fd"], why)

    if weights["liquid"] > 0.02:
        liq = next((m for m in mf_rows if m["cat"] == "liquid"), None)
        label = f"Liquid: {liq['name'][:40]}" if liq else "Liquid / overnight (existing)"
        add_amt("liquid", label, weights["liquid"], "Near-term parking inside INR book")

    if weights["gold"] > 0.02:
        add_amt(
            "gold",
            "Gold (modest)",
            weights["gold"],
            f"Current gold sleeve {_pct_label(gold)}",
        )

    for m in mf_rows:
        if m["cat"] == "liquid" and horizon >= 5 and (eq is not None and eq < eq_lo):
            avoid.append(
                f"Don't park the whole {horizon}y amount in liquid — band gap is in equity, not cash-like."
            )
            break
    for h in heavy[:4]:
        avoid.append(f"Look-through already heavy: {h}")
    if any(m["cat"] == "small" for m in mf_rows) and horizon <= 2:
        avoid.append("Avoid adding small-cap for ≤2y money (high MTM risk).")

    if total > 0 and deployable > 0:
        notes.append(
            f"This deploy is {deployable / total * 100:.2f}% of total book "
            f"(₹{deployable:,.0f} / ₹{total:,.0f})."
        )

    non_buf = [L for L in lines if L.kind != "buffer"]
    got = sum(L.amount for L in non_buf)
    if non_buf and deployable > 0 and abs(got - deployable) >= 1:
        scale = deployable / got
        for L in non_buf:
            L.amount = round(L.amount * scale, 0)
        drift = deployable - sum(L.amount for L in non_buf)
        non_buf[0].amount += drift

    return DeployRank(
        amount=amount,
        horizon_y=horizon,
        lines=lines,
        avoid=avoid[:6],
        notes=notes[:6],
        method="book-facts",
    )


def format_rank(rank: DeployRank) -> str:
    parts = ["**Suggested split (from your book facts)**"]
    for L in rank.lines:
        parts.append(f"• **₹{L.amount:,.0f}** — {L.label}  \n  _{L.why}_")
    if rank.avoid:
        parts.append("**Avoid**")
        for a in rank.avoid:
            parts.append(f"• {a}")
    if rank.notes:
        parts.append("**Context**")
        for n in rank.notes:
            parts.append(f"• {n}")
    parts.append(
        "_Method: book sleeves · FD rates · MF lines · look-through · horizon as risk budget. Not an order._"
    )
    return "\n\n".join(parts)
