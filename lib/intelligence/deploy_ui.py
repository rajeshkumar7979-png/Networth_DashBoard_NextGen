# Lean AI deploy — short prompt, no full research brief, clean UI.
from __future__ import annotations


def _fmt_pct(v) -> str:
    if v is None:
        return "n/a"
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "n/a"
    if x <= 1.5:
        x *= 100.0
    return f"{x:.1f}%"


def run_lean_deploy_ai(pack: dict) -> tuple[str, str]:
    """Returns (status, text). status: ok | rate_limited | failed | offline."""
    from lib.intelligence.deploy_situation import SYSTEM_DEPLOY, compact_prompt, facts_read_without_ai

    user = compact_prompt(pack)
    try:
        from lib.intelligence.ai.config import load_ai_config, provider_is_configured
        from lib.intelligence.ai.client import AIRequest, build_client

        config = load_ai_config()
        if not provider_is_configured(config):
            return "offline", facts_read_without_ai(pack)

        client = build_client(config)
        req = AIRequest(
            messages=(
                {"role": "system", "content": SYSTEM_DEPLOY},
                {"role": "user", "content": user},
            ),
            max_tokens=min(600, int(getattr(config, "max_tokens", 800) or 800)),
            temperature=0.2,
            json_schema=None,
        )
        resp = client.complete(req, api_key=getattr(config, "api_key", "") or "")
        text = (getattr(resp, "text", None) or "").strip()
        if not text:
            return "failed", facts_read_without_ai(pack) + "\n\n_(Provider returned empty text.)_"
        return "ok", text
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if "rate limit" in low or "tokens per minute" in low or "tpm" in low or "429" in low:
            return "rate_limited", (
                facts_read_without_ai(pack)
                + f"\n\n_(Provider rate limit. Wait ~30s and retry. Detail: {msg[:140]})_"
            )
        return "failed", facts_read_without_ai(pack) + f"\n\n_(Error: {type(exc).__name__}: {msg[:160]})_"


def render_deploy_analyzer(st) -> None:
    from lib.intelligence.deploy_situation import pack_deploy_situation

    st.markdown("##### Deploy new INR capital")
    st.caption(
        "AI ranks from **this session’s numbers** (sleeves, FD rates, gold/FX, MF lines). "
        "Not a hardcoded product grid. Not an order."
    )

    c1, c2, c3 = st.columns([1.4, 0.9, 1.0])
    with c1:
        amount = st.number_input("Amount (₹)", min_value=0.0, value=150_000.0, step=50_000.0, key="deploy_amount_input")
    with c2:
        horizon = st.selectbox("Horizon (years)", [1, 2, 3, 5, 7, 10], index=3, key="deploy_horizon_input")
    with c3:
        buffer_pct = st.slider("Keep as cash buffer", 0.0, 0.40, 0.10, 0.05, key="deploy_buffer_pct")

    run = st.button("Rank this deploy", type="primary", key="deploy_run_btn")

    if not run and "deploy_ai_last" not in st.session_state:
        st.caption("Open **Command Center** once this session so marks and books load, then rank.")
        return

    if run:
        pack = pack_deploy_situation(
            st.session_state,
            amount=float(amount),
            horizon_years=int(horizon),
            buffer_pct=float(buffer_pct),
        )
        status, text = run_lean_deploy_ai(pack)
        st.session_state["deploy_ai_last"] = {"pack": pack, "text": text, "status": status}
    else:
        last = st.session_state.get("deploy_ai_last")
        if not last:
            return
        pack, text, status = last["pack"], last["text"], last.get("status", "ok")

    st.markdown(
        f"**₹{pack['amount']:,.0f}** · **{pack['horizon_y']}y** · buffer **{pack['buffer_pct']:.0%}** · "
        f"equity **{_fmt_pct(pack.get('equity'))}** · gold **{_fmt_pct(pack.get('gold'))}** · "
        f"liquid **{_fmt_pct(pack.get('liquid'))}**"
    )

    with st.expander("Facts sent to the model", expanded=False):
        st.code(
            "\n".join([
                f"amount={pack['amount']:,.0f} horizon={pack['horizon_y']}y",
                f"equity={_fmt_pct(pack.get('equity'))} gold={_fmt_pct(pack.get('gold'))} "
                f"liquid={_fmt_pct(pack.get('liquid'))} inr_fd={_fmt_pct(pack.get('inr_fd'))}",
                f"gold_10g={pack.get('gold_10g')} usd_inr={pack.get('usd_inr')}",
                f"fd_rates={pack.get('fd_rates')}",
                f"mf={pack.get('mf_bits')}",
                f"heavy={pack.get('heavy')}",
            ]),
            language="text",
        )

    if status == "ok":
        st.success("AI ranking")
    elif status == "rate_limited":
        st.warning("Provider rate limit — facts only below. Retry in ~30s.")
    else:
        st.info("AI unavailable — showing facts only (no invented split).")

    st.markdown(text)
    st.caption("Decision-support only. INR cash is never routed to FCNR in this desk.")
