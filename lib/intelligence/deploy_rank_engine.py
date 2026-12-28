# Always-on deploy ranker — Phase A/D: horizon caps, band gap as context, no forced gold/mid.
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


def _round_inr(x: float, step: int = 1000) -> float:
    if x <= 0:
        return 0.0
    if x < step:
        return float(int(round(x / 500.0) * 500))
    return float(int(round(x / step) * step))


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
    method: str = "book-facts-v3"


def _parse_mf(pack: dict) -> list:
    rows = []
    for bit in pack.get("mf_bits") or []:
        s = str(bit)
        name = s.split(" ₹")[0].strip()
        r1 = r3 = None
        if "1Y" in s:
            try:
                r1 = float(s.split("1Y")[1].split("%")[0].strip().split()[-1])
            except Exception:
                pass
        if "3Y" in s:
            try:
                r3 = float(s.split("3Y")[1].split("%")[0].strip().split()[-1])
            except Exception:
                pass
        low = name.lower()
        if any(k in low for k in ("liquid", "overnight", "arbitrage", "money market")):
            cat = "liquid"
        elif "gold" in low:
            cat = "gold"
        elif "small" in low:
            cat = "small"
        elif "mid" in low:
            cat = "mid"
        elif "flexi" in low or "multi cap" in low or "multicap" in low:
            cat = "flexi"
        elif "index" in low or "nifty" in low or "sensex" in low or "next 50" in low:
            cat = "index"
        elif "large" in low or "bluechip" in low:
            cat = "large"
        elif "value" in low:
            cat = "value"
        else:
            cat = "other"
        rows.append({"name": name, "r1": r1, "r3": r3, "cat": cat})
    return rows


def _equity_cap_for_horizon(horizon: int) -> float:
    if horizon <= 1:
        return 0.0
    if horizon <= 2:
        return 0.15
    if horizon <= 3:
        return 0.30
    if horizon <= 5:
        return 0.50
    return 0.65


def _allowed_equity_cats(horizon: int) -> set:
    if horizon <= 1:
        return set()
    if horizon <= 3:
        return {"flexi", "index", "large", "value"}
    if horizon <= 5:
        return {"flexi", "index", "large", "value", "mid"}
    return {"flexi", "index", "large", "value", "mid", "small"}


def rank_deploy(pack: dict) -> DeployRank:
    amount = float(pack.get("amount") or 0)
    horizon = int(pack.get("horizon_y") or 5)
    buffer_pct = max(0.0, min(0.5, float(pack.get("buffer_pct") or 0)))

    eq = _pct01(pack.get("equity"))
    gold = _pct01(pack.get("gold"))
    fcnr = _pct01(pack.get("fcnr"))
    total = _f(pack.get("total")) or 0.0

    fd_rates = list(pack.get("fd_rates") or [])
    fd_max = max(fd_rates) if fd_rates else None
    fd_min = min(fd_rates) if fd_rates else None

    eq_lo, eq_hi = 0.35, 0.50
    eq_gap = (eq_lo - eq) if eq is not None and eq < eq_lo else None
    eq_over = (eq - eq_hi) if eq is not None and eq > eq_hi else None

    buffer_amt = _round_inr(amount * buffer_pct)
    if buffer_pct > 0 and buffer_amt == 0 and amount > 0:
        buffer_amt = min(amount, 500.0)
    deployable = max(0.0, amount - buffer_amt)

    lines = []
    notes = []
    avoid = []

    if buffer_amt > 0:
        lines.append(DeployLine(
            label="Cash buffer (this deploy)",
            amount=buffer_amt,
            why=f"Buffer {buffer_pct:.0%} of ₹{amount:,.0f}.",
            kind="buffer",
        ))

    if fcnr is not None and fcnr >= 0.40:
        notes.append(
            f"FCNR/USD is {_pct_label(fcnr)} of the book — context only; "
            "this INR amount cannot go into FCNR."
        )

    if total > 0 and deployable > 0:
        notes.append(
            f"This deploy is {deployable / total * 100:.2f}% of the book "
            f"(₹{deployable:,.0f} / ₹{total:,.0f})."
        )
    if eq_gap is not None:
        notes.append(
            f"Equity sleeve {_pct_label(eq)} vs desk band 35–50% "
            f"(gap ≈ {eq_gap * 100:.1f} pp). "
            "A single cheque of this size will not close that gap — "
            "Rank does not force equity just to chase the band."
        )
    if eq_over is not None:
        notes.append(
            f"Equity sleeve {_pct_label(eq)} is above the 35–50% band — "
            "this deploy leans away from more equity."
        )
    if fd_max is not None:
        notes.append(f"INR FD rates in your book: {fd_min}%–{fd_max}%.")

    mf_rows = _parse_mf(pack)
    heavy = [str(h) for h in (pack.get("heavy") or []) if h]

    eq_cap = _equity_cap_for_horizon(horizon)
    allowed = _allowed_equity_cats(horizon)

    if horizon <= 1:
        w_eq, w_fd, w_liq, w_gold = 0.0, 0.55, 0.45, 0.0
        notes.append("Horizon ≤1y: equity share of this deploy capped at 0%. FD + liquid only.")
    elif horizon <= 2:
        w_eq, w_fd, w_liq, w_gold = 0.12, 0.50, 0.38, 0.0
        notes.append("Horizon 2y: equity ≤15% of this deploy; flexi/large/index only (no mid/small).")
    elif horizon <= 3:
        w_eq, w_fd, w_liq, w_gold = 0.25, 0.45, 0.25, 0.05
        notes.append("Horizon 3y: measured equity; core categories only.")
    elif horizon <= 5:
        w_eq, w_fd, w_liq, w_gold = 0.40, 0.35, 0.15, 0.10
        notes.append("Horizon 5y: room for core equity top-ups; mid only as satellite.")
    else:
        w_eq, w_fd, w_liq, w_gold = 0.50, 0.30, 0.10, 0.10
        notes.append(
            f"Horizon {horizon}y: equity can be a larger share of this deploy if MF evidence supports."
        )

    if eq_over is not None:
        w_eq = min(w_eq, 0.10)
        w_fd += 0.10
        w_liq += 0.05

    if eq_gap is not None and eq_gap > 0 and eq_cap > 0:
        w_eq = min(eq_cap, w_eq + min(0.10, eq_gap * 0.5))

    if gold is not None and gold >= 0.05:
        w_gold = 0.0
        notes.append(f"Gold already {_pct_label(gold)} of the book — ₹0 gold in this deploy.")
    elif gold is not None and gold < 0.03 and horizon >= 5:
        w_gold = max(w_gold, 0.05)
    else:
        w_gold = min(w_gold, 0.05)

    if fd_max is not None and fd_max >= 6.0 and horizon <= 3:
        w_fd = min(0.70, w_fd + 0.05)
        w_eq = max(0.0, w_eq - 0.03)

    if w_eq > eq_cap:
        spill = w_eq - eq_cap
        w_eq = eq_cap
        w_fd += spill * 0.6
        w_liq += spill * 0.4

    weights = {
        "equity": max(0.0, w_eq),
        "fd": max(0.0, w_fd),
        "liquid": max(0.0, w_liq),
        "gold": max(0.0, w_gold),
    }
    ssum = sum(weights.values()) or 1.0
    for k in weights:
        weights[k] /= ssum

    def add(kind, label, share, why):
        amt = _round_inr(deployable * share)
        if amt <= 0:
            return
        lines.append(DeployLine(label=label, amount=amt, why=why, kind=kind))

    if weights["equity"] > 0.02 and deployable > 0 and allowed:
        cands = [m for m in mf_rows if m["cat"] in allowed]

        def score(m):
            sc = {"flexi": 12, "index": 11, "large": 10, "value": 9, "mid": 3, "small": 0}.get(m["cat"], 1)
            if m["r3"] is not None:
                sc += min(8.0, m["r3"] * 0.25)
            if m["r1"] is not None and m["r1"] < 0:
                sc -= 3
            for h in heavy:
                if len(h) >= 4 and h.lower()[:4] in m["name"].lower():
                    sc -= 4
            return sc

        cands.sort(key=score, reverse=True)
        core = [m for m in cands if m["cat"] in ("flexi", "index", "large", "value")]
        mid = [m for m in cands if m["cat"] == "mid"]
        ordered = (core or cands)[:2]
        if horizon >= 5 and core and mid and len(ordered) < 2:
            best_mid = max(mid, key=lambda m: (m["r3"] or -99))
            if (best_mid["r3"] or 0) >= 12:
                ordered.append(best_mid)

        if ordered:
            each = weights["equity"] / len(ordered)
            for m in ordered:
                why = "Existing line in book"
                if m["r3"] is not None:
                    why += f" · 3Y {m['r3']:.0f}%"
                if m["r1"] is not None:
                    why += f" · 1Y {m['r1']:.0f}%"
                why += f" · {m['cat']}"
                add("equity", f"Top-up: {m['name'][:44]}", each, why)
        else:
            add(
                "equity",
                "Equity sleeve (use an existing core fund)",
                weights["equity"],
                "No flexi/large/index line parsed — top up a core fund you already hold.",
            )
    elif horizon <= 1:
        avoid.append("No equity in this ≤1y deploy (horizon gate).")

    if weights["fd"] > 0.02:
        why = "INR fixed income already in your book"
        if fd_max is not None:
            why += f" · FD rates up to {fd_max}%"
        add("fd", "INR FD / reinvest maturities", weights["fd"], why)

    if weights["liquid"] > 0.02:
        liq = next((m for m in mf_rows if m["cat"] == "liquid"), None)
        label = f"Liquid: {liq['name'][:42]}" if liq else "Liquid / overnight (existing)"
        add("liquid", label, weights["liquid"], "Near-term INR parking")

    if weights["gold"] > 0.02:
        add("gold", "Gold (modest)", weights["gold"], f"Gold sleeve now {_pct_label(gold)}")

    if horizon <= 1:
        avoid.append("No equity in this ≤1y deploy (horizon gate).")
    elif horizon <= 2:
        avoid.append("No mid-cap or small-cap for ≤2y money.")
    if horizon >= 5 and eq_gap is not None and eq_gap > 0:
        avoid.append(
            "Don't park the entire long-horizon amount in liquid — "
            "use core equity top-ups for the equity share of this deploy only."
        )
    for h in heavy[:4]:
        avoid.append(f"Look-through already heavy: {h}")

    # Macro marks (optional, never invent)
    macro = pack.get("macro") or {}
    bits = []
    if macro.get("usd_inr") is not None:
        bits.append(f"USD/INR {float(macro['usd_inr']):.2f}")
    if macro.get("india_10y") is not None:
        bits.append(f"India 10Y {float(macro['india_10y']):.2f}%")
    if macro.get("us_10y") is not None:
        bits.append(f"US 10Y {float(macro['us_10y']):.2f}%")
    if bits:
        notes.append("Macro marks (cache): " + " · ".join(bits) + ".")

    non_buf = [L for L in lines if L.kind != "buffer"]
    got = sum(L.amount for L in non_buf)
    if non_buf and deployable > 0 and abs(got - deployable) >= 1:
        drift = deployable - got
        non_buf_sorted = sorted(non_buf, key=lambda L: -L.amount)
        non_buf_sorted[0].amount = max(0.0, non_buf_sorted[0].amount + drift)

    lines = [L for L in lines if L.amount > 0]

    return DeployRank(
        amount=amount,
        horizon_y=horizon,
        lines=lines,
        avoid=list(dict.fromkeys(avoid))[:6],
        notes=notes[:8],
        method="book-facts-v3",
    )


def format_rank(rank: DeployRank) -> str:
    parts = ["**Suggested split (book facts · horizon-gated)**"]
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
        "_Method: horizon caps · FD rates · existing MF lines · look-through · "
        "band gap as context (not a mandate). Not an order._"
    )
    return "\n\n".join(parts)
