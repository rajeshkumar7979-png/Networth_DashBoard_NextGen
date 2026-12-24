# Thin restore + horizon hooks for deploy_capital.
from __future__ import annotations
import urllib.request

_URL = (
    "https://raw.githubusercontent.com/rajeshkumar7979-png/"
    "Networth_DashBoard_NextGen/"
    "1374a7945560d00d02ebdcd5b32b9bec287a7615/"
    "lib/intelligence/deploy_capital.py"
)
_code = urllib.request.urlopen(_URL, timeout=60).read().decode("utf-8")
if "def analyze_deploy" not in _code or len(_code) < 5000:
    raise RuntimeError("deploy_capital bootstrap failed integrity check")
_g = globals()
exec(compile(_code, "deploy_capital_canonical.py", "exec"), _g)

_orig_build = _g["_build_scorecards"]
_orig_analyze = _g["analyze_deploy"]


def _build_scorecards(mf, horizon_years: int = 5):
    cards = _orig_build(mf)
    try:
        from lib.intelligence.deploy_horizon import apply_horizon_category_score
        for c in cards:
            cat = c.category
            if cat in ("flexi", "next50", "large_cap", "index", "value"):
                c.score -= 12
            elif cat == "mid_cap":
                c.score -= 6
            elif cat == "small_cap":
                c.score += 8
            elif cat == "liquid":
                c.score += 15
            elif cat == "thematic":
                c.score += 5
            elif cat == "gold":
                c.score += 2
            reasons = list(c.score_reasons or [])
            flags = list(c.flags or [])
            c.score = apply_horizon_category_score(cat, horizon_years, c.score, reasons, flags)
            c.score_reasons = reasons
            c.flags = flags
            c.score = round(float(c.score), 1)
        cards.sort(key=lambda x: -x.score)
    except Exception:
        pass
    return cards


def analyze_deploy(session, *, amount, horizon_years, buffer_pct=0.25, use_ai=False):
    def _sc(mf, horizon_years=horizon_years):
        return _build_scorecards(mf, horizon_years)

    _g["_build_scorecards"] = _sc
    try:
        plan = _orig_analyze(
            session, amount=amount, horizon_years=horizon_years, buffer_pct=buffer_pct, use_ai=False
        )
    finally:
        _g["_build_scorecards"] = _orig_build

    try:
        from lib.intelligence.deploy_horizon import inr_fcnr_gap, select_core_for_horizon
        gaps = [g for g in list(plan.sleeve_gaps or []) if "FCNR" not in g and "USD deposit" not in g]
        fg = inr_fcnr_gap(plan.fcnr_share_pct)
        if fg:
            gaps.append(fg)
        plan.sleeve_gaps = gaps
        cards = _build_scorecards(_g["_mf_frame"](session), horizon_years)
        core = select_core_for_horizon(cards, horizon_years)
        actions = [a for a in plan.ranked_actions if a.get("kind") == "buffer"]
        deployable = float(plan.deployable or 0)
        if deployable > 0 and core:
            ssum = sum(max(c.score, 1) for c in core) or 1
            for c in core:
                share = deployable * (max(c.score, 1) / ssum)
                actions.append({
                    "kind": "top_up",
                    "title": f"Top up: {c.name}",
                    "amount": round(share, 2),
                    "fund": c.name,
                    "owner": c.owner,
                    "category": c.category,
                    "score": c.score,
                    "detail": "; ".join((c.score_reasons or [])[:3]),
                    "evidence": list(c.score_reasons or []),
                })
        avoids = [a for a in plan.ranked_actions if a.get("kind") == "avoid"]
        plan.ranked_actions = actions + avoids
        plan.scorecards = cards[:15]
    except Exception:
        pass
    return plan


_g["_build_scorecards"] = _build_scorecards
_g["analyze_deploy"] = analyze_deploy
