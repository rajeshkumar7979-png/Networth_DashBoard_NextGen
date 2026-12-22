# -------------------------------------------------
# Deploy capital — personalized, evidence-backed new-money analysis.
# Inputs: amount (user), horizon_years (user). Evidence from session books.
# Never invents NAVs or future returns. Never places an order.
# -------------------------------------------------
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional


@dataclass
class FundScorecard:
    name: str
    owner: str
    category: str
    current_value: float
    invested: Optional[float]
    ret_1y: Optional[float]
    ret_3y: Optional[float]
    vs_bench_1y: Optional[float]
    vs_bench_3y: Optional[float]
    score: float
    score_reasons: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)


@dataclass
class DeployAnalysis:
    amount: float
    horizon_years: int
    cash_in_session: float
    buffer: float
    deployable: float
    equity_share_pct: Optional[float]
    fcnr_share_pct: Optional[float]
    concentration_cr5_pct: Optional[float]
    portfolio_summary: list[str]
    sleeve_gaps: list[str]
    overlap_notes: list[str]
    signal_notes: list[str]
    scorecards: list[FundScorecard]
    ranked_actions: list[dict[str, Any]]
    evidence_gaps: list[str]
    ai_synthesis: Optional[str]
    as_of: str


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
    raw = session.get("cc_cash_raw")
    try:
        if raw is not None and hasattr(raw, "iterrows") and not getattr(raw, "empty", True):
            for _, row in raw.iterrows():
                v = _f(row.get("Amount") or row.get("Balance") or row.get("Available Balance"))
                if v and v > 0:
                    total += v
    except Exception:
        pass
    if total <= 0:
        assets = session.get("cc_assets") or {}
        total = _f(assets.get("Cash") or assets.get("cash")) or 0.0
    return float(total or 0.0)


def _categorize(name: str) -> str:
    n = (name or "").lower()
    if any(k in n for k in ("liquid", "overnight", "arbitrage", "money market")):
        return "liquid"
    if "gold" in n:
        return "gold"
    if "small cap" in n or "smallcap" in n:
        return "small_cap"
    if "mid cap" in n or "midcap" in n:
        return "mid_cap"
    if "next 50" in n or "nifty next" in n:
        return "next50"
    if "flexi" in n:
        return "flexi"
    if "large cap" in n or "bluechip" in n:
        return "large_cap"
    if "value" in n or "contra" in n:
        return "value"
    if "index" in n:
        return "index"
    if any(k in n for k in ("infra", "infrastructure", "sector", "pharma", "bank", "tech")):
        return "thematic"
    if "hybrid" in n or "balanced" in n:
        return "hybrid"
    return "other_equity"


def _mf_frame(session: dict):
    books = session.get("cc_books") or {}
    mf = books.get("mf")
    try:
        if mf is not None and hasattr(mf, "empty") and not mf.empty:
            return mf
    except Exception:
        pass
    return None


def _build_scorecards(mf) -> list[FundScorecard]:
    if mf is None:
        return []
    cards: list[FundScorecard] = []
    for _, row in mf.iterrows():
        name = str(row.get("Fund Name") or "").strip()
        if not name:
            continue
        cat = _categorize(name)
        cur = _f(row.get("Current Value") or row.get("current")) or 0.0
        inv = _f(row.get("Invested") or row.get("Invested Amount"))
        r1 = _f(row.get("1Y %") or row.get("1Y"))
        r3 = _f(row.get("3Y %") or row.get("3Y"))
        v1 = _f(row.get("vs Nifty50 1Y") or row.get("vs_bench_1y"))
        v3 = _f(row.get("vs Nifty50 3Y") or row.get("vs_bench_3y"))
        score = 50.0
        reasons: list[str] = []
        flags: list[str] = []
        if cat in ("flexi", "next50", "large_cap", "index", "value"):
            score += 12
            reasons.append(f"category={cat} fits multi-year core sleeve")
        elif cat == "mid_cap":
            score += 6
            reasons.append("mid-cap: satellite, not core")
        elif cat == "small_cap":
            score -= 8
            reasons.append("small-cap already high-risk sleeve")
            flags.append("high_volatility_sleeve")
        elif cat == "liquid":
            score -= 15
            reasons.append("liquid recreates cash — weak for multi-year deploy")
            flags.append("cash_like")
        elif cat == "thematic":
            score -= 5
            reasons.append("thematic/sector — concentration risk")
            flags.append("thematic")
        elif cat == "gold":
            score -= 2
            reasons.append("gold is diversifier, not primary growth engine")
        if r1 is not None and v1 is not None:
            edge = r1 - v1
            if edge >= 0:
                score += min(10, 3 + edge / 2)
                reasons.append(f"1Y fund {r1:.1f}% vs bench {v1:.1f}% (edge {edge:+.1f})")
            else:
                score += max(-12, edge / 2)
                reasons.append(f"1Y under bench by {-edge:.1f}pp")
                if edge < -2:
                    flags.append("underperform_1y")
        elif r1 is not None:
            reasons.append(f"1Y return {r1:.1f}% (no bench column in this session)")
        else:
            reasons.append("1Y/bench returns not in session MF frame — gap")
            flags.append("missing_returns")
        if r3 is not None and v3 is not None:
            edge3 = r3 - v3
            if edge3 >= 0:
                score += min(8, 2 + edge3 / 2)
                reasons.append(f"3Y edge vs bench {edge3:+.1f}pp")
            else:
                score += max(-10, edge3 / 2)
                reasons.append(f"3Y under bench by {-edge3:.1f}pp")
                if edge3 < -2:
                    flags.append("underperform_3y")
        if cur >= 200_000:
            score += 4
            reasons.append(f"existing line ≈ ₹{cur:,.0f} (top-up keeps complexity low)")
        elif cur > 0:
            score += 2
            reasons.append(f"existing line ≈ ₹{cur:,.0f}")
        cards.append(FundScorecard(
            name=name, owner=str(row.get("Owner") or "").strip(), category=cat,
            current_value=cur, invested=inv, ret_1y=r1, ret_3y=r3,
            vs_bench_1y=v1, vs_bench_3y=v3, score=round(score, 1),
            score_reasons=reasons, flags=flags,
        ))
    cards.sort(key=lambda c: -c.score)
    return cards


def _exposure_context(session: dict):
    equity = fcnr = cr5 = None
    summary: list[str] = []
    overlap: list[str] = []
    books = session.get("cc_books") or {}
    try:
        from lib.register import build_asset_register
        from lib.intelligence.exposure import build_exposure_facts, load_holdings_cache, underlying_df
        reg = build_asset_register(books.get("mf"), books.get("stocks"), books.get("gold"), books.get("fd"))
        holdings = load_holdings_cache()
        facts = build_exposure_facts(
            register=reg, mf_valid=books.get("mf"), stocks_valid=books.get("stocks"),
            gold_valid=books.get("gold"), fd_valid=books.get("fd"), holdings_by_scheme=holdings,
        )
        summary.append(f"Total assets (register) ≈ ₹{facts.total_assets:,.0f} · invested ≈ ₹{facts.total_invested:,.0f} · PnL ≈ ₹{facts.total_pnl:,.0f}")
        for fact in facts.class_facts:
            label = getattr(fact, "label", "") or getattr(fact, "id", "")
            val = getattr(fact, "value", None)
            if val is None:
                continue
            lid = str(getattr(fact, "id", "") or label).lower()
            if "share" in lid or str(getattr(fact, "unit", "")).lower() == "pct":
                if "equity" in lid:
                    equity = float(val)
                if "fcnr" in lid or "usd" in lid:
                    fcnr = float(val)
                summary.append(f"{label}: {float(val):.1f}%")
        for fact in facts.concentration_facts:
            lid = str(getattr(fact, "id", "")).lower()
            val = getattr(fact, "value", None)
            if val is not None and ("cr5" in lid or "top_5" in lid or "top5" in lid):
                cr5 = float(val)
                summary.append(f"Top-5 concentration ≈ {cr5:.1f}%")
        try:
            udf = underlying_df(facts)
            if udf is not None and hasattr(udf, "empty") and not udf.empty:
                for _, r in udf.head(8).iterrows():
                    nm = str(r.get("name") or r.get("Name") or "")[:40]
                    w = r.get("weight_pct") or r.get("Weight %") or r.get("weight")
                    if nm:
                        overlap.append(f"Underlying {nm}" + (f" ≈ {float(w):.1f}%" if w is not None else ""))
        except Exception:
            pass
    except Exception as exc:
        summary.append(f"Exposure roll-up unavailable: {type(exc).__name__}")
    for key, dest in (("cc_equity_pct", "equity"), ("cc_equity_ex_liquid_pct", "equity"), ("cc_fcnr_pct", "fcnr")):
        v = _f(session.get(key))
        if v is None:
            continue
        if v > 1.5:
            v = v / 100.0
        if dest == "equity" and equity is None:
            equity = v * 100.0
        if dest == "fcnr" and fcnr is None:
            fcnr = v * 100.0
    rates = session.get("cc_rates") or {}
    if rates.get("usd_inr") is not None:
        summary.append(f"USD/INR reference this run: {rates['usd_inr']:.2f}")
    if rates.get("gold_10g_inr") is not None:
        summary.append(f"Gold ₹/10g this run: {rates['gold_10g_inr']:,.0f}")
    return equity, fcnr, cr5, summary, overlap


def _signal_notes(session: dict) -> list[str]:
    notes = []
    briefing = session.get("cc_intel_briefing")
    if briefing is not None:
        for s in list(getattr(briefing, "signals", ()) or [])[:12]:
            level = getattr(s, "level", "info")
            if level in ("critical", "warn", "watch"):
                notes.append(f"[{level}] {getattr(s, 'label', '')}: {getattr(s, 'message', '')}")
    research = session.get("cc_research_brief")
    if research is not None:
        for c in list(getattr(research, "risks", ()) or [])[:6]:
            notes.append(f"[research] {getattr(c, 'title', '')}: {str(getattr(c, 'statement', ''))[:160]}")
    return notes


def analyze_deploy(session: dict, *, amount: float, horizon_years: int, buffer_pct: float = 0.25, use_ai: bool = False) -> DeployAnalysis:
    amount = max(0.0, float(amount or 0.0))
    horizon_years = int(max(1, min(30, horizon_years or 5)))
    buffer_pct = min(0.9, max(0.0, float(buffer_pct)))
    cash = _cash_from_session(session)
    buffer = round(amount * buffer_pct, 2)
    deployable = max(0.0, amount - buffer)
    equity, fcnr, cr5, summary, overlap = _exposure_context(session)
    signals = _signal_notes(session)
    cards = _build_scorecards(_mf_frame(session))
    gaps: list[str] = []
    evidence_gaps: list[str] = []
    if equity is not None:
        ref = 40.0
        if equity < ref - 2:
            gaps.append(f"Equity share ≈ {equity:.1f}% vs CC growth-mix reference {ref:.0f}% (gap ≈ {ref - equity:.1f}pp). Horizon {horizon_years}y weights core equity top-ups higher.")
        else:
            gaps.append(f"Equity share ≈ {equity:.1f}% — near/above {ref:.0f}% reference in this session.")
    else:
        evidence_gaps.append("Equity share not available from exposure/session chips.")
    if fcnr is not None and fcnr >= 40:
        gaps.append(f"FCNR/USD deposit sleeve ≈ {fcnr:.1f}% — already dominant; more USD deposits do not diversify the book.")
    if cr5 is not None and cr5 >= 35:
        gaps.append(f"Top-5 instrument concentration ≈ {cr5:.1f}% — prefer spreading top-ups.")
    if not cards:
        evidence_gaps.append("No MF rows in session books — open Command Center once.")
    if any("missing_returns" in c.flags for c in cards):
        evidence_gaps.append("Some MF lines lack 1Y/3Y vs benchmark columns — scores rely more on category + size.")
    actions: list[dict[str, Any]] = []
    actions.append({"kind": "buffer", "title": f"Hold buffer ({buffer_pct:.0%} of this deploy)", "amount": buffer,
        "detail": f"From the ₹{amount:,.0f} you entered, keep ≈ ₹{buffer:,.0f} liquid. Session cash mark ≈ ₹{cash:,.0f}.",
        "evidence": [f"buffer_pct={buffer_pct}", f"horizon={horizon_years}y"]})
    core = [c for c in cards if c.category in ("flexi", "next50", "large_cap", "index", "value") and "underperform_1y" not in c.flags]
    if not core:
        core = [c for c in cards if c.category not in ("liquid", "gold") and "underperform_3y" not in c.flags][:5]
    core = core[:3]
    if deployable > 0 and core:
        ssum = sum(max(c.score, 1) for c in core) or 1
        for c in core:
            share = deployable * (max(c.score, 1) / ssum)
            actions.append({"kind": "top_up", "title": f"Top up: {c.name}", "amount": round(share, 2), "fund": c.name,
                "owner": c.owner, "category": c.category, "score": c.score, "detail": "; ".join(c.score_reasons[:4]),
                "evidence": c.score_reasons + [f"flags={c.flags}"]})
    elif deployable > 0:
        actions.append({"kind": "note", "title": "No ranked equity top-up candidates", "amount": deployable,
            "detail": "MF book empty or all lines flagged.", "evidence": evidence_gaps})
    avoid = [c for c in cards if set(c.flags) & {"underperform_1y", "underperform_3y", "cash_like", "thematic"}]
    for c in avoid[:4]:
        actions.append({"kind": "avoid", "title": f"Avoid adding: {c.name}", "amount": 0.0,
            "detail": "; ".join(c.score_reasons[:3]), "evidence": c.score_reasons + list(c.flags)})
    ai_text = _optional_ai_synthesis(session, amount=amount, horizon_years=horizon_years, actions=actions, summary=summary, gaps=gaps, signals=signals) if use_ai else None
    return DeployAnalysis(amount=amount, horizon_years=horizon_years, cash_in_session=cash, buffer=buffer, deployable=deployable,
        equity_share_pct=equity, fcnr_share_pct=fcnr, concentration_cr5_pct=cr5, portfolio_summary=summary, sleeve_gaps=gaps,
        overlap_notes=overlap[:12], signal_notes=signals[:12], scorecards=cards[:15], ranked_actions=actions,
        evidence_gaps=evidence_gaps, ai_synthesis=ai_text, as_of=datetime.now().strftime("%Y-%m-%d %H:%M"))


def _optional_ai_synthesis(session, *, amount, horizon_years, actions, summary, gaps, signals):
    try:
        brief = session.get("cc_research_brief")
        if brief is None:
            return "AI skipped: no Command Center research brief in session. Open Command Center once, then re-run with AI."
        from lib.intelligence.ai.pipeline import run_ai_research
        question = (
            f"Owner considering deploying ₹{amount:,.0f} over {horizon_years}y. Facts: {' | '.join(summary[:8])}. "
            f"Gaps: {' | '.join(gaps[:6])}. Deterministic actions: "
            + "; ".join(f"{a.get('kind')} {a.get('title')} ≈ ₹{a.get('amount', 0):,.0f}" for a in actions[:8])
            + ". Critique using only research-brief evidence. Do not invent returns or issue an order."
        )
        outcome = run_ai_research(brief=brief, question=question)
        status = getattr(outcome, "status", "")
        if getattr(outcome, "summary", None) or status in ("ok", "success"):
            return str(getattr(outcome, "summary", None) or getattr(outcome, "text", None) or outcome)
        return f"AI did not produce a grounded reading ({status}): {getattr(outcome, 'reason', outcome)}"
    except Exception as exc:
        return f"AI fail-soft: {type(exc).__name__}: {exc}"


def render_deploy_analyzer(st) -> None:
    st.caption("Enter any amount and horizon. Ranking uses session books, disclosed returns, look-through holdings, signals. Not an order.")
    c1, c2, c3, c4 = st.columns([1.4, 1, 1, 1])
    with c1:
        amount = st.number_input("Amount to deploy (₹)", min_value=0.0, value=0.0, step=50_000.0, key="deploy_amount_input")
    with c2:
        horizon = st.selectbox("Horizon (years)", options=[1, 3, 5, 7, 10, 15], index=2, key="deploy_horizon_input")
    with c3:
        buffer_pct = st.slider("Buffer % of amount", 0.0, 0.5, 0.25, 0.05, key="deploy_buffer_pct")
    with c4:
        use_ai = st.checkbox("AI synthesis (opt-in)", value=False, key="deploy_use_ai")
        run = st.button("Analyze deploy", type="primary", key="deploy_run_btn")
    if not run and "deploy_last_analysis" not in st.session_state:
        st.info("Set amount + horizon, then Analyze deploy. Open Command Center first so books and signals load.")
        return
    if run:
        plan = analyze_deploy(st.session_state, amount=amount, horizon_years=int(horizon), buffer_pct=float(buffer_pct), use_ai=bool(use_ai))
        st.session_state["deploy_last_analysis"] = plan
    else:
        plan = st.session_state.get("deploy_last_analysis")
        if plan is None:
            return
    st.markdown(f"**Request** ₹{plan.amount:,.0f} · **{plan.horizon_years}y** · buffer ₹{plan.buffer:,.0f} · deployable ₹{plan.deployable:,.0f} · session cash ₹{plan.cash_in_session:,.0f} · {plan.as_of}")
    if plan.portfolio_summary:
        with st.expander("Portfolio facts used", expanded=True):
            for line in plan.portfolio_summary:
                st.markdown(f"- {line}")
    if plan.sleeve_gaps:
        with st.expander("Sleeve gaps / constraints", expanded=True):
            for line in plan.sleeve_gaps:
                st.markdown(f"- {line}")
    if plan.signal_notes:
        with st.expander("Signals & research risks"):
            for line in plan.signal_notes:
                st.markdown(f"- {line}")
    if plan.overlap_notes:
        with st.expander("Look-through / underlying"):
            for line in plan.overlap_notes:
                st.markdown(f"- {line}")
    st.markdown("#### Ranked actions")
    for a in plan.ranked_actions:
        kind = a.get("kind", "")
        icon = {"buffer": "🛡️", "top_up": "✅", "avoid": "⛔", "note": "ℹ️"}.get(kind, "•")
        amt = a.get("amount", 0) or 0
        label = f"{icon} {a.get('title')} · ₹{amt:,.0f}" if amt else f"{icon} {a.get('title')}"
        with st.expander(label, expanded=(kind in ("buffer", "top_up"))):
            st.write(a.get("detail") or "")
            if a.get("score") is not None:
                st.caption(f"Score {a['score']} · {a.get('category')} · {a.get('owner')}")
            for e in (a.get("evidence") or [])[:8]:
                st.markdown(f"- {e}")
    if plan.scorecards:
        with st.expander(f"Fund scorecards ({len(plan.scorecards)})"):
            try:
                import pandas as pd
                rows = [{"Fund": c.name[:48], "Cat": c.category, "Score": c.score, "1Y%": c.ret_1y, "vs1Y": c.vs_bench_1y, "3Y%": c.ret_3y, "Value": c.current_value, "Flags": ",".join(c.flags)} for c in plan.scorecards]
                st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
            except Exception:
                for c in plan.scorecards:
                    st.caption(f"{c.score:.0f} · {c.name}")
    if plan.evidence_gaps:
        with st.expander("Evidence gaps"):
            for g in plan.evidence_gaps:
                st.markdown(f"- {g}")
    if plan.ai_synthesis:
        st.markdown("#### AI synthesis (opt-in)")
        st.write(plan.ai_synthesis)
    st.caption("Decision-support only. Missing return columns reduce confidence. AI only if opted in.")


def build_deploy_plan(session, **kwargs):
    amount = float(kwargs.get("amount") or session.get("deploy_amount_input") or 0)
    return analyze_deploy(session, amount=amount, horizon_years=int(kwargs.get("horizon_years") or 5))


def render_deploy_plan(st, plan=None):
    render_deploy_analyzer(st)
