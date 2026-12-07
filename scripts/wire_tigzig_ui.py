#!/usr/bin/env python3
"""Idempotent: show TIGZIG panel on MF Health; quality banner already covers Desk."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MF = ROOT / "pages" / "5_MF_Health.py"

IMPORT = "from lib.desk_quality import render_tigzig_panel"
HOOK = """
# TIGZIG independent month-end check (read-only audit; never writes holdings cache)
with st.expander("TIGZIG independent holdings check", expanded=False):
    render_tigzig_panel(st)
"""


def main() -> int:
    text = MF.read_text(encoding="utf-8")
    changed = False

    if IMPORT not in text:
        # after theme/ui imports block — insert after last lib import
        lines = text.splitlines(keepends=True)
        insert_at = 0
        for i, ln in enumerate(lines):
            if ln.startswith("from lib.") or ln.startswith("import "):
                insert_at = i + 1
        lines.insert(insert_at, IMPORT + "\n")
        text = "".join(lines)
        changed = True

    if "render_tigzig_panel" not in text or "TIGZIG independent holdings check" not in text:
        # place after scheme period expander block if present, else after period captions
        anchor = '"SAME_PERIOD = AMC has not published a newer monthly portfolio yet."'
        if anchor in text and HOOK.strip() not in text:
            # find end of that expander (next blank line after caption)
            idx = text.find(anchor)
            # insert after the closing of the with-block — heuristic: after the caption line's enclosing section
            # safer: after _period_tbl expander entire block ends at next "raw_results"
            marker = "raw_results = []"
            if marker in text and "TIGZIG independent holdings check" not in text:
                text = text.replace(
                    marker,
                    HOOK + "\n" + marker,
                    1,
                )
                changed = True
        elif "TIGZIG independent holdings check" not in text:
            marker = "raw_results = []"
            if marker in text:
                text = text.replace(marker, HOOK + "\n" + marker, 1)
                changed = True

    if changed:
        MF.write_text(text, encoding="utf-8")
        print("wired MF_Health TIGZIG panel")
    else:
        print("MF_Health already wired or no change")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
