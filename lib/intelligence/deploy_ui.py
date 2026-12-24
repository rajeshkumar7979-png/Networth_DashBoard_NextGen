# Lean deploy — plain-text AI, short result, no wall of text.
from __future__ import annotations


def _pct(v) -> str:
    if v is None:
        return "—"
    try:
        x = float(v)
    except (TypeError, ValueError):
        return "—"
    if x <= 1.5:
        x *= 100.0
    return f"{x:.1f}%"


def run_lean_deploy_ai(pack: dict) -> tuple[str, str]:
    from lib.intelligence.deploy_situation import SYSTEM_DEPLOY, compact_prompt, facts_read_without_ai
    # Enable plain-text completions (provider rejects free text under json_object).
    try:
        from lib.intelligence.ai import text_mode  # noqa: F401
        text_mode.ensure_text_mode_support()
    except Exception:
        pass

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
            max_tokens=450,
            temperature=0.2,
            json_schema=None,
            json_mode="off",
        )
        resp = client.complete(req, api_key=getattr(config, "api_key", "") or "")
        text = (getattr(resp, "text", None) or "").strip()
        if not text:
            return "failed", facts_read_without_ai(pack)
        return "ok", text
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if "rate limit" in low or "tpm" in low or "429" in low or "tokens per minute" in low:
            return "rate_limited", facts_read_without_ai(pack)
        return "failed", facts_read_without_ai(pack) + f"\n\n`{type(exc).__name__}: {msg[:120]}`"


def render_deploy_analyzer(st) -> None:
    from lib.intelligence.deploy_situation import pack_deploy_situation

    c1, c2, c3, c4 = st.columns([1.4, 0.8, 0.9, 1.0])
    with c1:
        amount = st.number_input("₹ amount", min_value=0.0, value=150_000.0, step=50_000.0, key="deploy_amount_input")
    with c2:
        horizon = st.selectbox("Years", [1, 2, 3, 5, 7, 10], index=3, key="deploy_horizon_input")
    with c3:
        buffer_pct = st.slider("Cash buffer", 0.0, 0.40, 0.10, 0.05, key="deploy_buffer_pct")
    with c4:
        st.write("")
        run = st.button("Rank", type="primary", use_container_width=True, key="deploy_run_btn")

    if not run and "deploy_ai_last" not in st.session_state:
        st.caption("Open Command Center once, then Rank.")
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
        last = st.session_state["deploy_ai_last"]
        pack, text, status = last["pack"], last["text"], last.get("status", "ok")

    tag = {
        "ok": "AI",
        "rate_limited": "rate-limit · facts",
        "offline": "offline · facts",
        "failed": "error · facts",
    }.get(status, status)
    st.markdown(
        f"**₹{pack['amount']:,.0f}** · {pack['horizon_y']}y · "
        f"equity {_pct(pack.get('equity'))} · gold {_pct(pack.get('gold'))} · "
        f"liquid {_pct(pack.get('liquid'))} · FD {_pct(pack.get('inr_fd'))} · *{tag}*"
    )
    st.markdown(text)
