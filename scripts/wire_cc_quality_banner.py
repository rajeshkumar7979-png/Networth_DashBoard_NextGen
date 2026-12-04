#!/usr/bin/env python3
"""Idempotent: inject private-book probe + quality banner into Command Center loader."""
from pathlib import Path

p = Path("pages/1_Command_Center.py")
src = p.read_text(encoding="utf-8")
if "render_quality_banner" in src and "materialize_private_book" in src:
    print("CC quality banner already wired")
    raise SystemExit(0)

marker = "try:\n    _code = _load_local_body()\n"
if marker not in src:
    raise SystemExit("CC loader marker missing — abort (no change)")

inject = '''# Additive: durable book probe + quality banner (never blocks load)
try:
    from lib.private_book import materialize_private_book

    _priv_path, _priv_src = materialize_private_book()
    if _priv_path is not None:
        st.session_state["book_private_status"] = (
            f"durable ({_priv_src}) · {_priv_path}"
        )
        if not st.session_state.get("book_mode"):
            st.session_state["book_mode"] = (
                "committed" if _priv_src in ("committed", "sidecar") else f"private:{_priv_src}"
            )
            st.session_state["book_path_display"] = f"{_priv_path} ({_priv_src})"
except Exception:
    pass

try:
    from lib.desk_quality import render_quality_banner

    render_quality_banner(st, st.session_state)
except Exception:
    pass

try:
    _code = _load_local_body()
'''

out = src.replace(marker, inject, 1)
assert "exec(compile" in out
assert "render_quality_banner" in out
p.write_text(out, encoding="utf-8")
print("CC quality banner wired", len(out), "bytes")
