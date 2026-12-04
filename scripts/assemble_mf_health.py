#!/usr/bin/env python3
"""Restore pages/5_MF_Health.py from known-good git commit + AMC caption."""
from __future__ import annotations

import subprocess
from pathlib import Path

GOOD = "a1593425545f1de2fb4056554c2f0e1bcfd7fe2c"
out = Path("pages/5_MF_Health.py")

raw = subprocess.check_output(
    ["git", "show", f"{GOOD}:pages/5_MF_Health.py"],
    text=True,
)
assert "pairwise_matrix" in raw and "PLACEHOLDER" not in raw
assert len(raw) > 8000

marker = 'st.caption(_period.get("reason") or "Holdings meta unavailable")'
if "AMC filing month" not in raw and marker in raw:
    raw = raw.replace(
        marker,
        marker
        + "\n\n# Explicit freshness rule (does not change scores or holdings math)\n"
        + "st.caption(\n"
        + '    "Holdings weights follow the latest AMC filing month (monthly). "\n'
        + '    "Scheme NAVs are separate and update on AMFI business days."\n'
        + ")\n",
        1,
    )

out.write_text(raw, encoding="utf-8")
print("restored MF_Health", len(raw), "bytes")
