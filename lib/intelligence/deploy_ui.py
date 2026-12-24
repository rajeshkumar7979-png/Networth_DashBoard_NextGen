# Deploy rank — uses provider JSON mode (required by client) + short UI.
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


def _bullets_from_ai_text(text: str) -> str:
    raw = (text or "").strip()
    if not raw:
        return ""
    try:
        data = json.loads(raw)
    except Exception:
        m = re.search(r"\{[\s\S]*\}", raw)
        if not m:
            return raw
        try:
            data = json.loads(m.group(0))
        except Exception:
            return raw
    if isinstance(data, dict):
        bullets = data.get("bullets") or data.get("split") or data.get("points")
        if isinstance(bullets, list) and bullets:
            lines = []
            for b in bullets[:6]:
                if isinstance(b, dict):
                    act = b.get("action") or b.get("what") or b.get("title") or ""
                    amt = b.get("amount") or b.get("inr") or ""
                    why = b.get("why") or b.get("reason") or ""
                    bit = " · ".join(str(x) for x in (act, amt, why) if x)
                    if bit:
                        lines.append(f"• {bit}")
                else:
                    lines.append(f"• {str(b).strip()}")
            gaps = data.get("gaps") or data.get("missing")
            if isinstance(gaps, list) and gaps:
                lines.append("Gaps: " + "; ".join(str(g) for g in gaps[:3]))
            if lines:
                return "\n".join(lines)
        for k in ("summary", "advice", "text"):
            if data.get(k):
                return str(data[k]).strip()
    return raw


def run_lean_deploy_ai(pack: dict) -> tuple[str, str]:
    from lib.intelligence.deploy_situation import SYSTEM_DEPLOY, compact_prompt, facts_read_without_ai

    user = (
        compact_prompt(pack)
        + "\n\nReturn JSON only with this shape: "
        '{"bullets":["short point 1","short point 2","..."],"gaps":["optional gap"]} '
        "3 to 5 bullets. No markdown."
    )
    try:
        from lib.intelligence.ai.config import load_ai_config, provider_is_configured
        from lib.intelligence.ai.client import AIRequest, build_client

        config = load_ai_config()
        if not provider_is_configured(config):
            return "offline", facts_read_without_ai(pack)

        client = build_client(config)
        req = AIRequest(
            messages=(
                {"role": "system", "content": SYSTEM_DEPLOY + " Output JSON only."},
                {"role": "user", "content": user},
            ),
            max_tokens=500,
            temperature=0.2,
            json_schema=None,
            json_mode="auto",
        )
        resp = client.complete(req, api_key=getattr(config, "api_key", "") or "")
        text = (getattr(resp, "text", None) or "").strip()
        if not text:
            return "failed", facts_read_without_ai(pack)
        return "ok", _bullets_from_ai_text(text)
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if "rate limit" in low or "tpm" in low or "429" in low or "tokens per minute" in low:
            return "rate_limited", facts_read_without_ai(pack)
        short = msg.replace("\n", " ")[:160]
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
