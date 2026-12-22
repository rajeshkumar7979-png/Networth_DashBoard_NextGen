# -------------------------------------------------
# Deploy capital — deterministic new-money advisor.
# Uses Command Center session books + sleeve weights only.
# Never invents expected returns or "best fund of the year".
# Output is decision-support: ranked actions with portfolio evidence.
# -------------------------------------------------
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


EQUITY_GROWTH_TARGET = 0.40
CASH_BUFFER_FLOOR = 100_000.0
CASH_BUFFER_PCT = 0.30


@dataclass
class DeployAction:
    priority: int
    kind: str
    title: str
    amount_hint: str
    rationale: str
    evidence: list[str] = field(default_factory=list)
    horizon: str = "3–7y"


@dataclass
class DeployPlan:
    cash_available: float
    deployable: float
    buffer: float
    equity_weight: Optional[float]
    fcnr_weight: Optional[float]
    actions: list[DeployAction]
    summary: str
    limitations: list[str]


def _f(x) -> Optional[float]:
    try:
        if x is None:
            return None
        v = float(x)
        if v != v:
            return None
        return v
    except (TypeError, ValueError):
        return None


def _cash_from_session(session: dict) -> float:
    total = 0.0
    for key in ("cc_cash_book", "cc_cash_rows"):
        rows = session.get(key)
        if isinstance(rows, list):
            for r in rows:
                if isinstance(r, dict):
                    v = _f(r.get("Current Value") or r.get("Amount"))
                    if v and v > 0:
                        total += v
            if total > 0:
                return total
    raw = session.get("cc_cash_raw")
    try:
        if raw is not None and hasattr(raw, "iterrows") and not getattr(raw, "empty", True):
            for _, row in raw.iterrows():
                v = _f(row.get("Amount") or row.get("Balance") or row.get("Available Balance"))
                if v and v > 0:
                    total += v
    except Exception:
        pass
    assets = session.get("cc_assets") or {}
    if total <= 0:
        v = _f(assets.get("Cash") or assets.get("cash"))
        if v and v > 0:
            total = v
    return float(total)


def _mf_names_from_session(session: dict) -> list[dict[str, Any]]:
    out = []
    books = session.get("cc_books") or {}
    mf = books.get("mf")
    try:
        if mf is not None and hasattr(mf, "iterrows") and not getattr(mf, "empty", True):
            for _, row in mf.iterrows():
                name = str(row.get("Fund Name") or "").strip()
                if not name:
                    continue
                inv = _f(row.get("Current Value") or row.get("Invested") or row.get("Invested Amount")) or 0.0
                owner = str(row.get("Owner") or "").strip()
                out.append({"name": name, "value": inv, "owner": owner})
    except Exception:
        pass
    return out


def _pick_top_up_candidates(mf_rows: list[dict]) -> list[dict]:
    scored = []
    for r in mf_rows:
        n = r["name"].lower()
        score = 0
        tag = "other"
        if "liquid" in n or "overnight" in n or "arbitrage" in n:
            score, tag = -10, "liquid"
        elif "small cap" in n or "smallcap" in n:
            score, tag = 1, "small_cap"
        elif "mid cap" in n or "midcap" in n:
            score, tag = 3, "mid_cap"
        elif "next 50" in n or "nifty next" in n:
            score, tag = 8, "next50"
        elif "flexi" in n or "parag parikh" in n:
            score, tag = 9, "flexi"
        elif "large cap" in n or "bluechip" in n:
            score, tag = 7, "large"
        elif "value" in n or "contra" in n:
            score, tag = 6, "value"
        elif "index" in n and "nifty" in n:
            score, tag = 7, "index"
        elif "infrastructure" in n or "infra" in n:
            score, tag = 2, "thematic"
        elif "gold" in n:
            score, tag = 0, "gold"
        else:
            score, tag = 4, "other"
        scored.append({**r, "score": score, "tag": tag})
    scored.sort(key=lambda x: (-x["score"], -x["value"]))
    return scored


def build_deploy_plan(session: dict, *, horizon_years: int = 5) -> DeployPlan:
    cash = _cash_from_session(session)
    assets = session.get("cc_assets") or {}

    equity_w = _f(session.get("cc_equity_pct"))
    if equity_w is not None and equity_w > 1.5:
        equity_w = equity_w / 100.0
    fcnr_w = _f(session.get("cc_fcnr_pct"))
    if fcnr_w is not None and fcnr_w > 1.5:
        fcnr_w = fcnr_w / 100.0
    liquid_w = _f(session.get("cc_liquid_mf_pct"))
    if liquid_w is not None and liquid_w > 1.5:
        liquid_w = liquid_w / 100.0
    if equity_w is None:
        equity_w = _f(session.get("cc_equity_ex_liquid_pct"))
        if equity_w is not None and equity_w > 1.5:
            equity_w = equity_w / 100.0

    buffer = 0.0
    deployable = 0.0
    if cash > 0:
        buffer = min(cash, max(CASH_BUFFER_FLOOR, cash * CASH_BUFFER_PCT))
        deployable = max(0.0, cash - buffer)

    mf_rows = _mf_names_from_session(session)
    ranked = _pick_top_up_candidates(mf_rows)
    core = [r for r in ranked if r["score"] >= 6][:4]
    avoid = [r for r in ranked if r["tag"] in ("small_cap", "thematic", "liquid")][:4]

    actions: list[DeployAction] = []
    limitations = [
        "Decision-support only — not investment advice or an order.",
        "Uses this session's books and sleeve marks; live NAVs may differ.",
        "Does not optimise tax lot, exit load, or folio-level eligibility.",
    ]

    if cash <= 0:
        return DeployPlan(
            cash_available=0.0,
            deployable=0.0,
            buffer=0.0,
            equity_weight=equity_w,
            fcnr_weight=fcnr_w,
            actions=[
                DeployAction(
                    priority=1,
                    kind="note",
                    title="No cash sleeve detected in this session",
                    amount_hint="—",
                    rationale=(
                        "Cash in Hand was empty or not published into the session. "
                        "Confirm the workbook has a Cash in Hand sheet and that Command Center "
                        "reloaded after the durable book update."
                    ),
                    evidence=["cc_cash_raw / cc_assets.Cash missing or zero"],
                )
            ],
            summary="Cannot rank deploy actions without a cash figure in this session.",
            limitations=limitations,
        )

    actions.append(
        DeployAction(
            priority=1,
            kind="buffer",
            title="Keep an operating cash buffer",
            amount_hint=f"≈ ₹{buffer:,.0f}",
            rationale=(
                "Near-term FD maturity decisions and household liquidity should not depend on "
                "selling equity the same week you deploy."
            ),
            evidence=[
                f"Cash in hand (session) ≈ ₹{cash:,.0f}",
                f"Buffer rule: max(₹{CASH_BUFFER_FLOOR:,.0f}, {CASH_BUFFER_PCT:.0%} of cash)",
            ],
            horizon="0–12m",
        )
    )

    equity_gap = (EQUITY_GROWTH_TARGET - equity_w) if equity_w is not None else None

    if deployable > 0 and equity_gap is not None and equity_gap > 0.02:
        names = ", ".join(r["name"][:40] for r in core[:2]) if core else "existing core equity funds"
        actions.append(
            DeployAction(
                priority=2,
                kind="top_up",
                title="Top up existing core equity (not a new category)",
                amount_hint=f"≈ ₹{deployable:,.0f}",
                rationale=(
                    f"Equity ex-liquid is about {equity_w:.0%} of assets vs the desk's "
                    f"{EQUITY_GROWTH_TARGET:.0%} growth-mix reference. For a {horizon_years}-year "
                    f"horizon, closing part of that gap via funds you already hold is cleaner than "
                    f"opening a new sleeve. Preferred cores already in the book: {names}."
                ),
                evidence=[
                    f"Equity weight (session) ≈ {equity_w:.1%}",
                    f"Gap vs {EQUITY_GROWTH_TARGET:.0%} reference ≈ {equity_gap:.1%}",
                    f"Deployable after buffer ≈ ₹{deployable:,.0f}",
                ]
                + [
                    f"Candidate: {r['name']} ({r['tag']}, book value ≈ ₹{r['value']:,.0f})"
                    for r in core[:3]
                ],
                horizon=f"{horizon_years}y",
            )
        )
    elif deployable > 0:
        actions.append(
            DeployAction(
                priority=2,
                kind="note",
                title="Equity mix not clearly underweight in session marks",
                amount_hint=f"≈ ₹{deployable:,.0f} still deployable",
                rationale=(
                    "Session equity weight is missing or already near the 40% reference. "
                    "Confirm sleeve chips on Command Center, then top up only against a named goal."
                ),
                evidence=[f"equity_weight={equity_w}", f"deployable≈₹{deployable:,.0f}"],
            )
        )

    if fcnr_w is not None and fcnr_w >= 0.40:
        actions.append(
            DeployAction(
                priority=3,
                kind="avoid",
                title="Do not add FCNR / USD deposit with this cash",
                amount_hint="₹0 from this pool",
                rationale=(
                    f"FCNR is already about {fcnr_w:.0%} of assets — the largest sleeve. "
                    "More USD deposits deepen single-sleeve dependence rather than fixing the equity gap."
                ),
                evidence=[f"FCNR weight (session) ≈ {fcnr_w:.1%}"],
            )
        )

    small = [r for r in avoid if r["tag"] == "small_cap"]
    if small:
        actions.append(
            DeployAction(
                priority=4,
                kind="avoid",
                title="Avoid adding more small-cap with this cash",
                amount_hint="₹0 from this pool",
                rationale=(
                    "Small-cap is already present in the family MF book. Extra lumps raise "
                    "concentration and drawdown risk without fixing the core equity underweight."
                ),
                evidence=[f"Already held: {r['name'][:50]}" for r in small[:3]],
            )
        )

    if liquid_w is not None and liquid_w >= 0.03 and deployable > 0:
        actions.append(
            DeployAction(
                priority=5,
                kind="avoid",
                title="Skip extra liquid MF for the deployable slice",
                amount_hint="Keep liquid only inside the buffer",
                rationale=(
                    "Liquid MF is already a measured sleeve. Parking the investable surplus there "
                    "only recreates cash at slightly better yield and does not address the 3–7y goal."
                ),
                evidence=[f"Liquid MF weight (session) ≈ {liquid_w:.1%}"],
            )
        )

    if deployable > 0 and equity_gap is not None and equity_gap > 0.02 and core:
        summary = (
            f"From ≈ ₹{cash:,.0f} cash, keep ≈ ₹{buffer:,.0f} buffer and aim ≈ ₹{deployable:,.0f} "
            f"at existing core equity ({core[0]['name'][:32]}…). "
            f"Equity ≈ {equity_w:.0%} vs {EQUITY_GROWTH_TARGET:.0%} reference."
        )
    elif cash > 0:
        summary = (
            f"Cash ≈ ₹{cash:,.0f} visible. Buffer ≈ ₹{buffer:,.0f}; deployable ≈ ₹{deployable:,.0f}. "
            "Confirm equity sleeve on Command Center before sizing top-ups."
        )
    else:
        summary = "No cash to deploy in this session."

    actions.sort(key=lambda a: a.priority)
    return DeployPlan(
        cash_available=cash,
        deployable=deployable,
        buffer=buffer,
        equity_weight=equity_w,
        fcnr_weight=fcnr_w,
        actions=actions,
        summary=summary,
        limitations=limitations,
    )


def render_deploy_plan(st, plan: DeployPlan) -> None:
    st.markdown(
        f"**Session cash** ≈ ₹{plan.cash_available:,.0f} · "
        f"**Buffer** ≈ ₹{plan.buffer:,.0f} · "
        f"**Deployable** ≈ ₹{plan.deployable:,.0f}"
    )
    if plan.equity_weight is not None:
        st.caption(
            f"Equity weight (session) ≈ {plan.equity_weight:.1%}"
            + (f" · FCNR ≈ {plan.fcnr_weight:.1%}" if plan.fcnr_weight is not None else "")
        )
    st.info(plan.summary)
    for a in plan.actions:
        icon = {"buffer": "🛡️", "top_up": "✅", "avoid": "⛔", "note": "ℹ️"}.get(a.kind, "•")
        with st.expander(f"{icon} {a.title} · {a.amount_hint}", expanded=(a.priority <= 2)):
            st.write(a.rationale)
            st.caption(f"Horizon: {a.horizon}")
            if a.evidence:
                st.markdown("**Evidence (from this book / session)**")
                for e in a.evidence:
                    st.markdown(f"- {e}")
    with st.expander("Limits"):
        for L in plan.limitations:
            st.markdown(f"- {L}")
