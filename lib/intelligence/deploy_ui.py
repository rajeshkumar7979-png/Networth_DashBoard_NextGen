# Clean Deploy UI + grounded AI text + look-through enrich.
from __future__ import annotations

from typing import Optional


def format_ai_outcome(outcome) -> str:
    status = getattr(outcome, "status", "") or ""
    if status not in ("ok",):
        reason = getattr(outcome, "reason", None) or status
        return f"AI unavailable ({status}): {reason}"
    assessment = getattr(outcome, "assessment", None)
    if assessment is None:
        return "AI returned OK but no assessment — use the suggested split above."
    parts = []
    overall = (getattr(assessment, "overall_assessment", None) or "").strip()
    if overall:
        parts.append(overall)
    findings = list(getattr(assessment, "findings", ()) or [])
    grounded = [f for f in findings if getattr(f, "grounded", True)]
    for f in (grounded or findings)[:4]:
        text = (getattr(f, "text", None) or "").strip()
        if not text:
            continue
        if getattr(f, "grounded", True):
            parts.append(f"• {text}")
        else:
            parts.append(f"• (needs more evidence) {text}")
    conf = getattr(assessment, "confidence", None)
    if conf is not None:
        parts.append(f"_Confidence {conf:.0%} (model self-report)._")
    if not parts:
        return "AI produced no readable summary — rely on the suggested split."
    return "\n\n".join(parts)


def run_ai_critique(session, *, amount, horizon_years, actions, summary, gaps) -> Optional[str]:
    try:
        brief = session.get("cc_research_brief")
        if brief is None:
            return (
                "AI skipped — open **Command Center** once this session so a research brief exists, "
                "then re-run with AI on."
            )
        from lib.intelligence.ai.pipeline import run_ai_research
        plan_bits = "; ".join(
            f"{a.get('kind')}: {a.get('title')} ₹{float(a.get('amount') or 0):,.0f}"
            for a in actions
            if a.get("kind") in ("buffer", "top_up")
        )
        question = (
            f"Owner may deploy ₹{amount:,.0f} INR over {horizon_years} years (not FCNR). "
            f"Facts: {' | '.join(summary[:6])}. "
            f"Constraints: {' | '.join(gaps[:4])}. "
            f"Deterministic split: {plan_bits}. "
            "Reply in 4–6 short sentences: fit to facts, main risk, missing evidence. "
            "Do not invent returns. Do not place an order. Prefer grounded findings."
        )
        outcome = run_ai_research(brief=brief, question=question)
        return format_ai_outcome(outcome)
    except Exception as exc:
        return f"AI fail-soft: {type(exc).__name__}: {exc}"


def _stem(name: str) -> str:
    import re
    s = (name or "").lower()
    s = re.sub(r"[-–]\s*(direct|regular).*", "", s, flags=re.I)
    s = re.sub(r"\b(direct|regular|growth|plan|option)\b", "", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip(" -")


def _enrich_with_lookthrough(session, plan):
    try:
        from lib.intelligence.lookthrough_panel import build_lookthrough_report, heavy_underlying_names
        lt = build_lookthrough_report(session)
        heavy = heavy_underlying_names(lt, threshold_pct_assets=3.0)
        heavy = {n for n in heavy if n and "cash" not in n and "liquid" not in n}
    except Exception:
        heavy = set()

    if heavy:
        gap = "Look-through heavy (≥3% assets): " + ", ".join(sorted(heavy)[:8])
        gaps = list(plan.sleeve_gaps or [])
        if gap not in gaps:
            plan.sleeve_gaps = gaps + [gap]

    actions = list(plan.ranked_actions or [])
    buffer_a = [a for a in actions if a.get("kind") == "buffer"]
    top = [a for a in actions if a.get("kind") == "top_up"]
    other = [a for a in actions if a.get("kind") not in ("buffer", "top_up")]
    seen = set()
    unique = []
    for a in top:
        stn = _stem(a.get("fund") or a.get("title") or "")
        if stn in seen:
            continue
        seen.add(stn)
        low = (a.get("fund") or a.get("title") or "").lower()
        hit = [h for h in heavy if any(tok in low for tok in h.split()[:2] if len(tok) > 3)]
        a = dict(a)
        if hit:
            a["detail"] = ((a.get("detail") or "") + f"; look-through stack vs {hit[0][:28]}").strip("; ")
            a["title"] = (a.get("title") or "") + " ⚠"
        unique.append(a)
    deployable = float(plan.deployable or 0)
    if unique and deployable > 0:
        each = deployable / len(unique)
        for a in unique:
            a["amount"] = round(each, 2)
    plan.ranked_actions = buffer_a + unique + other
    return plan


def render_deploy_analyzer(st) -> None:
    from lib.intelligence.deploy_capital import analyze_deploy

    st.caption(
        "**INR** amount + horizon. Ranking is **horizon-aware** (1y ≠ 5y) and uses only INR MF/liquid lines — "
        "never FCNR/USD (FCNR is a USD product). Not an order."
    )
    c1, c2, c3, c4 = st.columns([1.3, 0.9, 1.0, 1.1])
    with c1:
        amount = st.number_input("Amount (₹ INR)", min_value=0.0, value=0.0, step=50_000.0, key="deploy_amount_input")
    with c2:
        horizon = st.selectbox("Horizon (y)", [1, 2, 3, 5, 7, 10, 15], index=3, key="deploy_horizon_input")
    with c3:
        buffer_pct = st.slider("Cash buffer %", 0.0, 0.40, 0.20, 0.05, key="deploy_buffer_pct")
    with c4:
        use_ai = st.checkbox("AI critique", value=False, key="deploy_use_ai")
        run = st.button("Analyze", type="primary", use_container_width=True, key="deploy_run_btn")

    if not run and "deploy_last_analysis" not in st.session_state:
        st.info("Open **Command Center** once, enter amount, then **Analyze**.")
        return

    if run:
        plan = analyze_deploy(
            st.session_state,
            amount=float(amount),
            horizon_years=int(horizon),
            buffer_pct=float(buffer_pct),
            use_ai=False,
        )
        plan = _enrich_with_lookthrough(st.session_state, plan)
        if use_ai:
            plan.ai_synthesis = run_ai_critique(
                st.session_state,
                amount=plan.amount,
                horizon_years=plan.horizon_years,
                actions=plan.ranked_actions,
                summary=plan.portfolio_summary,
                gaps=plan.sleeve_gaps,
            )
        st.session_state["deploy_last_analysis"] = plan
    else:
        plan = st.session_state.get("deploy_last_analysis")
        if plan is None:
            return

    eq = f"{plan.equity_share_pct:.0f}%" if plan.equity_share_pct is not None else "n/a"
    st.markdown(
        f"**₹{plan.amount:,.0f} INR** · **{plan.horizon_years}y** → "
        f"buffer **₹{plan.buffer:,.0f}** · deploy **₹{plan.deployable:,.0f}** · equity sleeve {eq}"
    )

    top_ups = [a for a in plan.ranked_actions if a.get("kind") == "top_up"]
    buffers = [a for a in plan.ranked_actions if a.get("kind") == "buffer"]
    avoids = [a for a in plan.ranked_actions if a.get("kind") == "avoid"]

    st.markdown("##### Suggested INR split")
    rows = []
    for a in buffers + top_ups:
        why = (a.get("detail") or "").split(";")[0].strip()[:70]
        rows.append({"Action": (a.get("title") or "")[:44], "₹": float(a.get("amount") or 0), "Why": why})
    if rows:
        try:
            import pandas as pd
            st.dataframe(
                pd.DataFrame(rows),
                hide_index=True,
                use_container_width=True,
                column_config={
                    "Action": st.column_config.TextColumn("Action", width="large"),
                    "₹": st.column_config.NumberColumn("₹", format="₹%.0f", width="small"),
                    "Why": st.column_config.TextColumn("Why", width="medium"),
                },
            )
        except Exception:
            for r in rows:
                st.markdown(f"- **{r['Action']}** — ₹{r['₹']:,.0f}")

    if plan.sleeve_gaps:
        st.markdown("##### Constraints")
        for g in plan.sleeve_gaps[:4]:
            st.markdown(f"- {g}")

    if plan.ai_synthesis:
        st.markdown("##### AI critique")
        st.write(plan.ai_synthesis)

    with st.expander("Scorecards", expanded=False):
        if plan.scorecards:
            try:
                import pandas as pd
                sc = [{
                    "Fund": c.name[:32],
                    "Cat": c.category,
                    "Score": c.score,
                    "1Y%": None if c.ret_1y is None else round(c.ret_1y, 1),
                    "3Y%": None if c.ret_3y is None else round(c.ret_3y, 1),
                    "₹L": round(c.current_value / 1e5, 1),
                } for c in plan.scorecards[:8]]
                st.dataframe(
                    pd.DataFrame(sc),
                    hide_index=True,
                    use_container_width=True,
                    column_config={
                        "Fund": st.column_config.TextColumn("Fund", width="medium"),
                        "Cat": st.column_config.TextColumn("Cat", width="small"),
                        "Score": st.column_config.NumberColumn("Sc", width="small"),
                        "1Y%": st.column_config.NumberColumn("1Y", width="small"),
                        "3Y%": st.column_config.NumberColumn("3Y", width="small"),
                        "₹L": st.column_config.NumberColumn("₹L", width="small"),
                    },
                )
            except Exception:
                pass

    if avoids:
        with st.expander(f"Prefer not to add ({len(avoids)})", expanded=False):
            for a in avoids:
                st.markdown(f"- {a.get('title','')}: {(a.get('detail') or '')[:100]}")

    st.caption("Decision-support only. 1y favors liquid; 5y+ favors equity core. FCNR never a target for INR deploy.")
