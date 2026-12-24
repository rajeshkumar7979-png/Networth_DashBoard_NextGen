# Deploy rank — plain HTTP chat (no json_object), short bullets.
from __future__ import annotations

import json
import re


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


def _clean_answer(text: str) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            bullets = data.get("bullets") or data.get("points") or data.get("split")
            if isinstance(bullets, list) and bullets:
                lines = []
                for b in bullets[:6]:
                    if isinstance(b, dict):
                        bit = " · ".join(
                            str(b.get(k) or "")
                            for k in ("action", "amount", "why", "what", "title")
                            if b.get(k)
                        )
                        lines.append(f"• {bit or b}")
                    else:
                        lines.append(f"• {str(b).strip()}")
                return "\n".join(lines)
    except Exception:
        pass
    raw = re.sub(r"^```\w*\n?", "", raw)
    raw = re.sub(r"\n?```$", "", raw)
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    out = []
    for ln in lines[:8]:
        if not ln.startswith(("•", "-", "*")) and not ln[0].isdigit():
            ln = f"• {ln}"
        elif ln[0].isdigit():
            ln = "• " + re.sub(r"^\d+[.)]\s*", "", ln)
        out.append(ln)
    return "\n".join(out) if out else raw


def _direct_chat(config, system: str, user: str) -> str:
    """Plain /chat/completions with NO response_format — avoids Groq JSON validate errors."""
    import requests
    from lib.intelligence.ai.config import AI_HTTP_USER_AGENT

    key = getattr(config, "api_key", "") or ""
    url = (getattr(config, "base_url", "") or "").rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "User-Agent": AI_HTTP_USER_AGENT,
        "Accept": "application/json",
    }
    body = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
        "max_tokens": 450,
    }
    timeout = float(getattr(config, "timeout_seconds", 60) or 60)
    r = requests.post(url, json=body, headers=headers, timeout=(5.0, timeout))
    if r.status_code != 200:
        detail = r.text[:240].replace("\n", " ")
        raise RuntimeError(f"HTTP {r.status_code}: {detail}")
    data = r.json()
    content = data["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("empty model content")
    return content.strip()


def run_lean_deploy_ai(pack: dict) -> tuple[str, str]:
    from lib.intelligence.deploy_situation import compact_prompt, facts_read_without_ai

    system = (
        "You advise one family on deploying INR cash. "
        "Use only numbers in the user message. "
        "Never send INR to FCNR. Never invent PE or rates. "
        "Reply with 3 to 5 short bullet lines. No JSON. No preamble."
    )
    user = compact_prompt(pack) + "\n\nWrite 3-5 short bullets for this INR deploy."

    try:
        from lib.intelligence.ai.config import load_ai_config, provider_is_configured

        config = load_ai_config()
        if not provider_is_configured(config):
            return "offline", facts_read_without_ai(pack)

        text = _direct_chat(config, system, user)
        return "ok", _clean_answer(text)
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if "rate limit" in low or "tpm" in low or "429" in low or "tokens per minute" in low:
            return "rate_limited", facts_read_without_ai(pack)
        short = msg.replace("\n", " ")[:180]
        return "failed", facts_read_without_ai(pack) + f"\n\nError: {type(exc).__name__}: {short}"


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
        "rate_limited": "rate-limit",
        "offline": "offline",
        "failed": "error",
    }.get(status, status)
    st.markdown(
        f"**₹{pack['amount']:,.0f}** · {pack['horizon_y']}y · "
        f"equity {_pct(pack.get('equity'))} · gold {_pct(pack.get('gold'))} · "
        f"liquid {_pct(pack.get('liquid'))} · FD {_pct(pack.get('inr_fd'))} · *{tag}*"
    )
    st.markdown(text)
