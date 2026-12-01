#!/usr/bin/env python3
"""Idempotent: add FRED macro caption to pages/7_Outlook.py.

Refuses to patch if Outlook is truncated (missing ladder/illustration).
"""
from pathlib import Path

p = Path("pages/7_Outlook.py")
if not p.exists():
    raise SystemExit("Outlook page missing")
src = p.read_text(encoding="utf-8")

# Guard: never operate on a truncated page
if "Rolling 12-month ladder" not in src or "Assumed flat annual" not in src:
    raise SystemExit(
        "Outlook page is truncated (missing ladder/illustration). "
        "Restore full pages/7_Outlook.py before wiring FRED."
    )
if len(src) < 8000:
    raise SystemExit(f"Outlook page too small ({len(src)} bytes) — refusing to patch")

if "fred_client" in src:
    print("FRED already on Outlook")
    raise SystemExit(0)

marker = 'st.markdown(ui_section("Next 90 days · maturity calendar"'
if marker not in src:
    raise SystemExit("Outlook section marker missing")

fred = '''# MACRO CONTEXT (FRED) — optional; never blocks the page
try:
    from lib.fred_client import macro_snapshot, read_fred_key
    if read_fred_key():
        _macro = macro_snapshot()
        _bits = []
        for _row in _macro:
            if _row.get("value") is None:
                continue
            _title = _row.get("title") or _row.get("id") or ""
            _val = _row["value"]
            _date = str(_row.get("date") or "")[:10]
            _vs = f"{_val:,.1f}" if abs(_val) >= 100 else f"{_val:.2f}"
            _bits.append(f"{_title}: **{_vs}** ({_date})")
        if _bits:
            st.caption("US macro (FRED) · " + " · ".join(_bits))
except Exception:
    pass

'''
out = src.replace(marker, fred + marker, 1)
# Post-condition: still full page
if "Rolling 12-month ladder" not in out or "Assumed flat annual" not in out:
    raise SystemExit("Refusing to write — post-patch Outlook would be incomplete")
p.write_text(out, encoding="utf-8")
print(f"FRED strip inserted into Outlook ({len(out)} bytes)")
