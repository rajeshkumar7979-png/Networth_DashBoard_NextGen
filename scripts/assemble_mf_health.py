#!/usr/bin/env python3
"""Assemble pages/5_MF_Health.py from scripts/restore_parts/mf_health_*.b64"""
from pathlib import Path
import base64
parts_dir = Path("scripts/restore_parts")
parts = sorted(parts_dir.glob("mf_health_*.b64"))
assert parts, "no chunks"
b64 = "".join(p.read_text().strip() for p in parts)
text = base64.b64decode(b64).decode("utf-8")
assert "pairwise_matrix" in text and "PLACEHOLDER" not in text
assert len(text) > 8000
Path("pages/5_MF_Health.py").write_text(text, encoding="utf-8")
print("restored MF_Health", len(text), "bytes from", len(parts), "chunks")
