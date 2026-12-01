#!/usr/bin/env python3
"""Idempotent: add Gemini provider support to lib/intelligence/ai/config.py."""
from pathlib import Path

p = Path("lib/intelligence/ai/config.py")
src = p.read_text(encoding="utf-8")
if "GEMINI_PROVIDER" in src:
    print("Gemini already wired")
    raise SystemExit(0)

needle = 'AI_HTTP_USER_AGENT = "NorthlineFamilyDesk/1.0"'
if needle not in src:
    raise SystemExit("AI_HTTP_USER_AGENT marker missing")
src = src.replace(
    needle,
    needle
    + "\n\nGEMINI_PROVIDER = \"gemini\"\n"
    + "GEMINI_BASE_URL = \"https://generativelanguage.googleapis.com/v1beta/openai/\"\n"
    + 'GEMINI_MODEL = "gemini-2.0-flash"\n',
    1,
)

old_fb = (
    '_FALLBACK_PROVIDER: dict[str, str] = {\n'
    '    "groq": OLLAMA_LOCAL_PROVIDER,\n'
    '    "openai_compat": OLLAMA_LOCAL_PROVIDER,\n'
    '}'
)
new_fb = (
    '_FALLBACK_PROVIDER: dict[str, str] = {\n'
    '    "groq": "gemini",\n'
    '    "gemini": "groq",\n'
    '    "openai_compat": OLLAMA_LOCAL_PROVIDER,\n'
    '}'
)
if old_fb in src:
    src = src.replace(old_fb, new_fb, 1)

old_paths = (
    '            ("groq", "api_key"),\n'
    '            (ENV_AI_API_KEY,),\n'
    '            ("GROQ_API_KEY",),\n'
    '        '
)
# fixed below
