#!/usr/bin/env python3
"""Idempotent: add FRED macro caption to pages/7_Outlook.py."""
from pathlib import Path
p = Path("pages/7_Outlook.py")
src = p.read_text(encoding="utf-8")
if "fred_client" in src:
    print("FRED already on Outlook")
    raise SystemExit(0)
marker = 'st.markdown(ui_section("Next 90 days · maturity calendar"'
if marker not in src:
    raise SystemExit("Outlook marker missing")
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
p.write_text(src.replace(marker, fred + marker, 1), encoding="utf-8")
print("FRED strip inserted into Outlook")
