# AI-first Deploy UI — situation pack in, model advice out. No hardcoded product rules.
from __future__ import annotations

from typing import Optional


def format_ai_outcome(outcome) -> str:
    status = getattr(outcome, "status", "") or ""
    if status not in ("ok",):
        reason = getattr(outcome, "reason", None) or status
        return f"AI unavailable ({status}): {reason}"
    assessment = getattr(outcome, "assessment", None)
    if assessment is None:
        return "AI returned OK but no assessment."
    parts = []
    overall = (getattr(assessment, "overall_assessment", None) or "").strip()
    if overall:
        parts.append(overall)
    findings = list(getattr(assessment, "findings", ()) or [])
    grounded = [f for f in findings if getattr(f, "grounded", True)]
    for f in (grounded or findings)[:8]:
        text = (getattr(f, "text", None) or "").strip()
        if not text:
            continue
        tag = "" if getattr(f, "grounded", True) else " (needs more evidence)"
        parts.append(f"• {text}{tag}")
    conf = getattr(assessment, "confidence", None)
    if conf is not None:
        parts.append(f"_Confidence {conf:.0%} (model self-report)._")
    lim = list(getattr(assessment, "limitations", ()) or [])[:3]
    for L in lim:
        if L:
            parts.append(f"Limit: {L}")
    return "\n\n".join(parts) if parts else "AI produced no readable summary."


def run_deploy_ai(session, pack: dict) -> str:
    try:
        brief = session.get("cc_research_brief")
        if brief is None:
            return (
                "AI needs a Command Center research brief this session. "
                "Open **Command Center** once, then re-run."
            )
        from lib.intelligence.ai.pipeline import run_ai_research
        from lib.intelligence.deploy_situation import situation_prompt
        outcome = run_ai_research(brief=brief, question=situation_prompt(pack))
        return format_ai_outcome(outcome)
    except Exception as exp:
        return f"AI fail-soft: {type(exp).__name__}: {exp}"


def render_deploy_analyzer(st) -> None:
    from lib.intelligence.deploy_situation import pack_deploy_situation

    st.caption(
        "INR amount + horizon. Advice is **AI over a live situation pack** "
        "(sleeves, FD rates, gold/FX marks, MF lines, look-through, research) — "
        "not hardcoded 1y=debt / 5y=equity rules. Not an order."
    )
    c1, c2, c3, c4 = st.columns([1.3, 0.9, 1.0, 1.1])
    with c1:
        amount = st.number_input("Amount (₹ INR)", min_value=0.0, value=0.0, step=50_000.0, key="deploy_amount_input")
    with c2:
        horizon = st.selectbox("Horizon (y)", [1, 2, 3, 5, 7, 10, 15], index=3, key="deploy_horizon_input")
    with c3:
        buffer_pct = st.slider("Cash buffer %", 0.0, 0.40, 0.20, 0.05, key="deploy_buffer_pct")
    with c4:
        run = st.button("Ask AI to rank deploy", type="primary", use_container_width=True, key="deploy_run_btn")

    if not run and "deploy_ai_last" not in st.session_state:
        st.info("Open **Command Center** once so rates, gold, sleeves, and research load — then run.")
        return

    if run:
        pack = pack_deploy_situation(
            st.session_state,
            amount=float(amount),
            horizon_years=int(horizon),
            buffer_pct=float(buffer_pct),
        )
        text = run_deploy_ai(st.session_state, pack)
        st.session_state["deploy_ai_last"] = {"pack": pack, "text": text}
    else:
        last = st.session_state.get("deploy_ai_last")
        if not last:
            return
        pack, text = last["pack"], last["text"]

    p = pack.get("portfolio") or {}
    m = pack.get("market_marks") or {}
    st.markdown(
        f"**₹{pack.get('amount_inr', 0):,.0f} INR** · **{pack.get('horizon_years')}y** · "
        f"buffer {float(pack.get('buffer_pct') or 0):.0%} · "
        f"equity {p.get('equity_share') if p.get('equity_share') is not None else 'n/a'} · "
        f"FCNR(context) {p.get('fcnr_usd_share') if p.get('fcnr_usd_share') is not None else 'n/a'}"
    )

    with st.expander("Situation pack (what AI saw)", expanded=True):
        marks = []
        if m.get("gold_10g_inr") is not None:
            marks.append(f"Gold ₹{float(m['gold_10g_inr']):,.0f}/10g")
        if m.get("usd_inr") is not None:
            marks.append(f"USD/INR {float(m['usd_inr']):.2f}")
        if m.get("as_of"):
            marks.append(f"as-of {m['as_of']}")
        if marks:
            st.caption("Marks: " + " · ".join(marks))
        if pack.get("fd_book_rates"):
            rates = sorted({float(x["rate_pct"]) for x in pack["fd_book_rates"] if x.get("rate_pct") is not None})
            st.caption("FD book rates observed: " + ", ".join(f"{r:.2f}%" for r in rates[:8]))
        if pack.get("lookthrough_heavy"):
            st.caption("Look-through heavy: " + ", ".join(pack["lookthrough_heavy"][:8]))
        if pack.get("missing_evidence"):
            st.caption("Missing for deeper judgment: " + ", ".join(pack["missing_evidence"]))
        if pack.get("research_synthesis"):
            st.caption("Research: " + str(pack["research_synthesis"])[:280])

    st.markdown("##### AI deploy read")
    st.write(text)

    st.caption(
        "AI is decision-support only. Hard filter: INR amount never routes to FCNR. "
        "If marks or valuations are missing, the model should say so — not invent them."
    )
