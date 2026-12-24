# Horizon-aware INR scoring helpers for deploy_capital.
from __future__ import annotations

def apply_horizon_category_score(cat: str, horizon_years: int, score: float, reasons: list, flags: list):
    h = int(horizon_years or 5)
    if h <= 1:
        if cat == "liquid":
            score += 18
            reasons.append("1y INR: prefer liquid / short-term parking")
        elif cat == "hybrid":
            score += 8
            reasons.append("1y INR: hybrid less volatile than pure equity")
        elif cat in ("large_cap", "index", "value"):
            score += 2
            reasons.append("1y INR: large/index only if you accept mark-to-market")
        elif cat in ("flexi", "next50"):
            score -= 6
            reasons.append("1y INR: flexi/next50 usually too volatile")
        elif cat in ("mid_cap", "small_cap"):
            score -= 14
            reasons.append("1y INR: mid/small unsuitable")
            flags.append("horizon_mismatch")
        elif cat == "thematic":
            score -= 12
            reasons.append("1y INR: thematic unsuitable")
            flags.append("thematic")
        elif cat == "gold":
            score += 4
            reasons.append("1y INR: gold hedge, not primary parking")
    elif h <= 3:
        if cat in ("flexi", "next50", "large_cap", "index", "value"):
            score += 10
            reasons.append(f"2-3y INR: {cat} fits equity core")
        elif cat == "mid_cap":
            score += 2
            reasons.append("2-3y: mid-cap small satellite")
        elif cat == "liquid":
            score += 2
            reasons.append("2-3y: liquid as buffer")
            flags.append("cash_like")
        elif cat == "small_cap":
            score -= 6
            reasons.append("2-3y: small-cap aggressive")
            flags.append("high_volatility_sleeve")
        elif cat == "thematic":
            score -= 6
            flags.append("thematic")
            reasons.append("thematic concentration")
        elif cat == "gold":
            score += 1
            reasons.append("gold diversifier")
    else:
        if cat in ("flexi", "next50", "large_cap", "index", "value"):
            score += 14
            reasons.append(f"4y+ INR: {cat} multi-year core")
        elif cat == "mid_cap":
            score += 6
            reasons.append("4y+: mid-cap satellite")
        elif cat == "small_cap":
            score -= 4
            reasons.append("small-cap high risk")
            flags.append("high_volatility_sleeve")
        elif cat == "liquid":
            score -= 12
            reasons.append("liquid weak as multi-year growth")
            flags.append("cash_like")
        elif cat == "thematic":
            score -= 5
            flags.append("thematic")
            reasons.append("thematic concentration")
        elif cat == "gold":
            score -= 1
            reasons.append("gold diversifier")
    return score


def select_core_for_horizon(cards, horizon_years: int):
    h = int(horizon_years or 5)
    if h <= 1:
        core = [c for c in cards if c.category in ("liquid", "hybrid", "large_cap", "index", "gold") and "horizon_mismatch" not in getattr(c, "flags", [])]
        if not core:
            core = [c for c in cards if c.category not in ("small_cap", "thematic")]
    elif h <= 3:
        core = [c for c in cards if c.category in ("flexi", "next50", "large_cap", "index", "value", "hybrid") and "underperform_1y" not in getattr(c, "flags", [])]
        if not core:
            core = [c for c in cards if c.category not in ("liquid",)]
    else:
        core = [c for c in cards if c.category in ("flexi", "next50", "large_cap", "index", "value") and "underperform_1y" not in getattr(c, "flags", [])]
        if not core:
            core = [c for c in cards if c.category not in ("liquid", "gold") and "underperform_3y" not in getattr(c, "flags", [])]
    import re
    def stem(name):
        s = (name or "").lower()
        s = re.sub(r"[-–]\s*(direct|regular).*", "", s, flags=re.I)
        s = re.sub(r"\b(direct|regular|growth|plan|option)\b", "", s, flags=re.I)
        return re.sub(r"\s+", " ", s).strip(" -")
    seen, uniq = set(), []
    for c in core:
        st = stem(c.name)
        if st in seen:
            continue
        seen.add(st)
        uniq.append(c)
    return uniq[:3]


def inr_fcnr_gap(fcnr):
    if fcnr is None or fcnr < 40:
        return None
    return (
        f"Context only: FCNR/USD deposits are already ~{fcnr:.1f}% of the book. "
        "This deploy is INR — it cannot go into FCNR. Ranking uses only INR MF/liquid lines."
    )
