# Deploy rank — always-on book-facts engine. AI optional, never blocks.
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


def _optional_ai_polish(pack: dict, rank_text: str) -> str:
    try:
        from lib.intelligence.ai.config import load_ai_config, provider_is_configured, AI_HTTP_USER_AGENT
        import requests

        config = load_ai_config()
        if not provider_is_configured(config):
            return ""
        key = getattr(config, "api_key", "") or ""
        url = (getattr(config, "base_url", "") or "").rstrip("/") + "/chat/completions"
        user = (
            f"Book-facts split already computed:\n{rank_text}\n\n"
            f"Situation: amount ₹{pack.get('amount')}, {pack.get('horizon_y')}y, "
            f"equity {pack.get('equity')}, FD rates {pack.get('fd_rates')}.\n"
            "In 2 short bullets, note only if something important is missing. "
            "No JSON. No full rewrite."
        )
        body = {
            "model": config.model,
            "messages": [
                {"role": "system", "content": "Brief portfolio note. 2 bullets max."},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "max_tokens": 180,
        }
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": AI_HTTP_USER_AGENT,
        }
        r = requests.post(url, json=body, headers=headers, timeout=(4.0, 20.0))
        if r.status_code != 200:
            return ""
        content = r.json()["choices"][0]["message"].get("content") or ""
        return str(content).strip()
    except Exception:
        return ""


def render_deploy_analyzer(st) -> None:
    from lib.intelligence.deploy_situation import pack_deploy_situation
    from lib.intelligence.deploy_rank_engine import rank_deploy, format_rank

    c1, c2, c3, c4 = st.columns([1.4, 0.8, 0.9, 1.0])
    with c1:
        amount = st.number_input("₹ amount", min_value=0.0, value=100_000.0, step=50_000.0, key="deploy_amount_input")
    with c2:
        horizon = st.selectbox("Years", [1, 2, 3, 5, 7, 10], index=3, key="deploy_horizon_input")
    with c3:
        buffer_pct = st.slider("Cash buffer", 0.0, 0.40, 0.10, 0.05, key="deploy_buffer_pct")
    with c4:
        st.write("")
        run = st.button("Rank", type="primary", use_container_width=True, key="deploy_run_btn")

    if not run and "deploy_ai_last" not in st.session_state:
        st.caption("Open Command Center once, then Rank — horizon-gated book facts (AI polish optional).")
        return

    if run:
        pack = pack_deploy_situation(
            st.session_state,
            amount=float(amount),
            horizon_years=int(horizon),
            buffer_pct=float(buffer_pct),
        )
        rank = rank_deploy(pack)
        text = format_rank(rank)
        polish = _optional_ai_polish(pack, text)
        if polish:
            text = text + "\n\n**AI note**\n" + polish
        st.session_state["deploy_ai_last"] = {"pack": pack, "text": text, "status": "ok"}
    else:
        last = st.session_state["deploy_ai_last"]
        pack, text = last["pack"], last["text"]

    st.markdown(
        f"**₹{pack['amount']:,.0f}** · {pack['horizon_y']}y · "
        f"equity {_pct(pack.get('equity'))} · gold {_pct(pack.get('gold'))} · "
        f"liquid {_pct(pack.get('liquid'))} · FD {_pct(pack.get('inr_fd'))} · "
        f"*book-facts-v2*"
    )
    st.markdown(text)
