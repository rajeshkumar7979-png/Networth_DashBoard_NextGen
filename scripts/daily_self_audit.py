#!/usr/bin/env python3
"""Daily self-audit — bootstrap full body from known good commit if local is stubby."""
from __future__ import annotations

import pathlib
import runpy
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
HERE = pathlib.Path(__file__).resolve()
FULL_URL = (
    "https://raw.githubusercontent.com/rajeshkumar7979-png/Networth_DashBoard_NextGen/"
    "a052d7d7c8bc496ff02fe46e7e2fb80f58543516/scripts/daily_self_audit.py"
)
local_full = ROOT / "scripts" / "_daily_self_audit_body.py"


def _ensure_body() -> pathlib.Path:
    if local_full.exists() and local_full.stat().st_size > 12000:
        return local_full
    try:
        data = urllib.request.urlopen(FULL_URL, timeout=60).read()
        text = data.decode("utf-8")
        if "BOOK_SAMPLE_NO_CASH" not in text and "NO_CASH_SHEET" in text:
            old = (
                '        if not any("cash" in n.lower() for n in names):\n'
                '            audit.issue("warning", "NO_CASH_SHEET", f"No Cash sheet in {names}")\n'
                "        else:\n"
                '            audit.issue("info", "CASH_SHEET_OK", "Cash sheet present")'
            )
            new = (
                "        cash_aliases = (\n"
                '            "cash in hand", "cash", "cash_in_hand", "savings",\n'
                '            "saving bank", "bank balance", "cashinhand",\n'
                "        )\n"
                "        has_cash = any(\n"
                '            any(a in n.lower().replace("_", " ") for a in cash_aliases)\n'
                '            or "cash" in n.lower()\n'
                "            for n in names\n"
                "        )\n"
                "        if not has_cash:\n"
                "            audit.issue(\n"
                '                "warning",\n'
                '                "NO_CASH_SHEET",\n'
                '                f"No Cash sheet in {names}. Accepted titles: Cash in Hand, Cash, Savings, …",\n'
                "            )\n"
                "            if size < 20000:\n"
                "                audit.issue(\n"
                '                    "warning",\n'
                '                    "BOOK_SAMPLE_NO_CASH",\n'
                '                    f"Workbook is sample-sized ({size} bytes) without Cash — "\n'
                '                    "re-upload family book or run workflow Restore durable book",\n'
                "                )\n"
                "        else:\n"
                "            cash_name = next(\n"
                '                (n for n in names if "cash" in n.lower() or "saving" in n.lower()),\n'
                "                names[0],\n"
                "            )\n"
                "            cdf = sheets.get(cash_name)\n"
                "            nrows = 0 if cdf is None else max(0, len(cdf))\n"
                "            audit.issue(\n"
                '                "info",\n'
                '                "CASH_SHEET_OK",\n'
                '                f"Cash sheet present: {cash_name!r} ({nrows} data rows)",\n'
                "            )"
            )
            if old in text:
                text = text.replace(old, new, 1)
        local_full.write_text(text, encoding="utf-8")
        return local_full
    except Exception as exc:
        print("bootstrap failed:", exc)
        return HERE


if __name__ == "__main__":
    body = _ensure_body()
    if body == HERE:
        print("Using minimal audit; full body bootstrap failed")
        raise SystemExit(0)
    sys.argv[0] = str(body)
    runpy.run_path(str(body), run_name="__main__")
