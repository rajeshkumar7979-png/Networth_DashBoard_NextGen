# Apply plain-text mode support if core client lacks json_mode=off.
from __future__ import annotations


def ensure_text_mode_support():
    try:
        from lib.intelligence.ai import client as cl
        cls = getattr(cl, "OpenAICompatClient", None)
        if cls is None:
            return
        if getattr(cls, "_nl_text_mode_patched", False):
            return
        _orig = cls.complete

        def complete(self, request, api_key: str = ""):
            mode = getattr(request, "json_mode", "auto")
            if mode == "off":
                import time
                import requests
                from lib.intelligence.ai.config import AI_HTTP_USER_AGENT, _KEYLESS_PROVIDERS
                from lib.intelligence.ai.client import (
                    AIProviderError,
                    AIProviderTimeout,
                    AIProviderUnavailable,
                    redact,
                )
                key = api_key or self._config.api_key
                if not key and self.provider not in _KEYLESS_PROVIDERS:
                    raise AIProviderError("AI API key is empty.")
                url = self._config.base_url.rstrip("/") + "/chat/completions"
                headers = {
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "User-Agent": AI_HTTP_USER_AGENT,
                    "Accept": "application/json",
                }
                body = {
                    "model": self._config.model,
                    "messages": [dict(m) for m in request.messages],
                    "temperature": request.temperature,
                    "max_tokens": request.max_tokens,
                }
                start = time.perf_counter()
                try:
                    response = requests.post(
                        url,
                        json=body,
                        headers=headers,
                        timeout=(5.0, self._config.timeout_seconds),
                    )
                except requests.exceptions.Timeout as exc:
                    raise AIProviderTimeout(
                        f"AI provider timed out ({self._config.provider}/{self._config.model})."
                    ) from exc
                except requests.exceptions.RequestException as exc:
                    raise AIProviderUnavailable(
                        redact(f"AI provider unreachable ({self._config.provider}): {exc}", key)
                    ) from exc
                latency_ms = (time.perf_counter() - start) * 1000.0
                if response.status_code != 200:
                    raise AIProviderError(
                        redact(f"AI HTTP {response.status_code}: {response.text[:300]}", key)
                    )
                return self._parse_response(response, None, latency_ms, key)
            return _orig(self, request, api_key)

        cls.complete = complete
        cls._nl_text_mode_patched = True
    except Exception:
        pass


ensure_text_mode_support()
