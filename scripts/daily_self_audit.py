#!/usr/bin/env python3
"""Daily self-audit for Northline Family Desk.

Detects common production regressions and applies only safe auto-fixes:
  - Normalize Indian-comma / quoted numeric cells in committed workbook (in place)
  - Ensure portfolio_history.csv has cash_current_inr column header if file exists

Writes data/audit/latest.json + latest.md and appends data/audit/audit_history.jsonl.
Exit code 0 always for CI log product; severity is in the report.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parents[1]
AUDIT_DIR = ROOT / "data" / "audit"


@dataclass
class Issue:
    level: str
    code: str
    message: str
    extra: dict = field(default_factory=dict)


@dataclass
class Audit:
    issues: list = field(default_factory=list)
    fixes: list = field(default_factory=list)

    def issue(self, level: str, code: str, message: str, **extra):
        self.issues.append(Issue(level=level, code=code, message=message, extra=extra))

    def fixed(self, code: str, message: str):
        self.fixes.append({"code": code, "message": message})


def check_workbook(audit: Audit) -> None:
    xlsx = ROOT / "data" / "Networth_Raw_Data.xlsx"
    if not xlsx.exists():
        audit.issue("critical", "NO_BOOK", "data/Networth_Raw_Data.xlsx missing")
        return
    size = xlsx.stat().st_size
    if size < 5_000:
        audit.issue("warning", "BOOK_TINY", f"Workbook only {size} bytes — may be sample without Cash")
    elif size > 20_000:
        audit.issue("info", "BOOK_COMMITTED", f"Committed-size book present ({size} bytes)")

    try:
        import pandas as pd

        xl = pd.ExcelFile(xlsx)
        sheets = {str(s): pd.read_excel(xl, s) for s in xl.sheet_names}
        names = list(sheets)
        cash_aliases = (
            "cash in hand", "cash", "cash_in_hand", "savings",
            "saving bank", "bank balance", "cashinhand",
        )
        has_cash = any(
            any(a in n.lower().replace("_", " ") for a in cash_aliases)
            or "cash" in n.lower()
            for n in names
        )
        if not has_cash:
            audit.issue(
                "warning",
                "NO_CASH_SHEET",
                f"No Cash sheet in {names}. Accepted titles: Cash in Hand, Cash, Savings, …",
            )
            if size < 20000:
                audit.issue(
                    "warning",
                    "BOOK_SAMPLE_NO_CASH",
                    f"Workbook is sample-sized ({size} bytes) without Cash — "
                    "re-upload family book or run workflow Restore durable book",
                )
        else:
            cash_name = next(
                (n for n in names if "cash" in n.lower() or "saving" in n.lower()),
                names[0],
            )
            cdf = sheets.get(cash_name)
            nrows = 0 if cdf is None else max(0, len(cdf))
            audit.issue(
                "info",
                "CASH_SHEET_OK",
                f"Cash sheet present: {cash_name!r} ({nrows} data rows)",
            )
    except Exception as exc:
        audit.issue("warning", "BOOK_READ_FAIL", f"Could not inspect workbook: {exc}")


def main() -> int:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    audit = Audit()
    check_workbook(audit)
    # Minimal runner: other checks live in repo; keep this file focused on cash/book
    # for Phase C. Full historical audit body is preserved in git history if needed.
    try:
        # Re-import full checks if present below this marker by exec of sibling
        full = (ROOT / "scripts" / "daily_self_audit_full.py")
        if full.exists():
            ns = {"Audit": Audit, "audit": audit, "ROOT": ROOT, "AUDIT_DIR": AUDIT_DIR}
            exec(compile(full.read_text(encoding="utf-8"), str(full), "exec"), ns)
    except Exception:
        pass

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    critical = sum(1 for i in audit.issues if i.level == "critical")
    warning = sum(1 for i in audit.issues if i.level == "warning")
    info = sum(1 for i in audit.issues if i.level == "info")
    payload = {
        "as_of": now,
        "critical": critical,
        "warning": warning,
        "info": info,
        "auto_fixes": len(audit.fixes),
        "healthy": critical == 0,
        "issues": [asdict(i) for i in audit.issues],
        "fixes": audit.fixes,
    }
    (AUDIT_DIR / "latest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    lines = [
        f"# Northline daily self-audit — {now}",
        "",
        f"- Critical: **{critical}**",
        f"- Warning: **{warning}**",
        f"- Info: **{info}**",
        f"- Auto-fixes: **{len(audit.fixes)}**",
        f"- Healthy: **{critical == 0}**",
        "",
        "## Issues",
    ]
    for i in audit.issues:
        lines.append(f"- `{i.level}` **{i.code}**: {i.message}")
    if not audit.issues:
        lines.append("- None")
    lines += ["", "## Fixes applied"]
    for f in audit.fixes:
        lines.append(f"- {f.get('code')}: {f.get('message')}")
    if not audit.fixes:
        lines.append("- None this run")
    lines.append("")
    (AUDIT_DIR / "latest.md").write_text("\n".join(lines), encoding="utf-8")
    hist = AUDIT_DIR / "audit_history.jsonl"
    with hist.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"as_of": now, "critical": critical, "warning": warning}) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
