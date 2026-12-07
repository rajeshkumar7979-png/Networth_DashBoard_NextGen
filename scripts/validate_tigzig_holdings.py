#!/usr/bin/env python3
"""M0: TIGZIG free holdings CSV as a *side validation* path.

- Downloads https://api.tigzig.com/downloads/mf_portfolio_holdings.csv
- Matches against data/mf_holdings_meta.json (book schemes)
- Writes data/audit/tigzig_validation.json + .md
- Optionally writes data/audit/tigzig_matched_sample.json (matched funds only)

NEVER writes data/mf_holdings_cache.json or data/mf_holdings_meta.json.
Exit code 0 unless the CSV is completely unreadable (then exit 1).
"""
from __future__ import annotations

import csv
import io
import json
import re
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
META_PATH = ROOT / "data" / "mf_holdings_meta.json"
AUDIT_DIR = ROOT / "data" / "audit"
TIGZIG_URL = "https://api.tigzig.com/downloads/mf_portfolio_holdings.csv"
USER_AGENT = "NorthlineDesk/1.0 (+tigzig-validate)"


def _norm(name: str) -> str:
    s = (name or "").lower()
    s = re.sub(r"[^a-z0-9]+", " ", s)
    for token in (
        "direct",
        "plan",
        "growth",
        "option",
        "regular",
        "fund",
        "the",
    ):
        s = re.sub(rf"\b{token}\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _tokens(name: str) -> set[str]:
    return {t for t in _norm(name).split() if len(t) > 2}


def _score(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    inter = len(ta & tb)
    union = len(ta | tb)
    jacc = inter / union if union else 0.0
    # boost if normalized string containment
    na, nb = _norm(a), _norm(b)
    if na and nb and (na in nb or nb in na):
        jacc = max(jacc, 0.75)
    return jacc


def _fetch_csv() -> str:
    req = urllib.request.Request(TIGZIG_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=90) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _load_meta() -> dict:
    if not META_PATH.exists():
        return {}
    return json.loads(META_PATH.read_text(encoding="utf-8"))


def main() -> int:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)

    try:
        raw = _fetch_csv()
    except Exception as exc:
        report = {
            "generated_at": now,
            "ok": False,
            "error": f"download_failed: {type(exc).__name__}: {exc}",
            "source_url": TIGZIG_URL,
        }
        (AUDIT_DIR / "tigzig_validation.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        (AUDIT_DIR / "tigzig_validation.md").write_text(
            f"# TIGZIG validation — {now}\n\n**FAILED** download: `{exc}`\n",
            encoding="utf-8",
        )
        print("TIGZIG download failed", exc)
        return 1

    reader = csv.DictReader(io.StringIO(raw))
    rows = list(reader)
    if not rows:
        print("TIGZIG CSV empty")
        return 1

    # index by fund_name -> set of month_ends + row counts
    by_fund: dict[str, dict] = {}
    months_global: set[str] = set()
    for row in rows:
        fname = (row.get("fund_name") or "").strip()
        month = (row.get("month_end") or "").strip()
        if not fname:
            continue
        slot = by_fund.setdefault(
            fname,
            {"months": set(), "rows": 0, "fund_code": row.get("fund_code") or ""},
        )
        if month:
            slot["months"].add(month)
            months_global.add(month)
        slot["rows"] += 1

    tigzig_funds = sorted(by_fund.keys())
    latest_global = max(months_global) if months_global else None

    meta = _load_meta()
    book_funds = []
    for key, info in meta.items():
        if not isinstance(info, dict):
            continue
        book_funds.append(
            {
                "scheme_code": str(info.get("scheme_code") or key),
                "fund_name": info.get("fund_name") or "",
                "as_of": str(info.get("as_of") or "")[:10],
                "source": info.get("source") or "",
                "holding_count": info.get("holding_count") or info.get("count"),
            }
        )

    matches = []
    unmatched = []
    for bf in book_funds:
        best_name = None
        best_sc = 0.0
        for tf in tigzig_funds:
            sc = _score(bf["fund_name"], tf)
            if sc > best_sc:
                best_sc = sc
                best_name = tf
        if best_name is None or best_sc < 0.45:
            unmatched.append({**bf, "match_score": round(best_sc, 3), "tigzig_name": best_name})
            continue
        info = by_fund[best_name]
        months = sorted(info["months"])
        latest = months[-1] if months else None
        our = bf["as_of"]
        status = "unknown"
        if latest and our:
            if latest > our:
                status = "tigzig_newer"
            elif latest == our:
                status = "same_as_of"
            else:
                status = "ours_newer_or_equal_other_source"
        matches.append(
            {
                **bf,
                "tigzig_name": best_name,
                "tigzig_fund_code": info.get("fund_code"),
                "match_score": round(best_sc, 3),
                "tigzig_latest_month_end": latest,
                "tigzig_months_available": months,
                "status": status,
            }
        )

    # sample holdings for matched funds at latest month only (cap rows)
    matched_names = {m["tigzig_name"] for m in matches}
    sample_rows = []
    for row in rows:
        if (row.get("fund_name") or "").strip() not in matched_names:
            continue
        if (row.get("month_end") or "").strip() != latest_global:
            continue
        sample_rows.append(
            {
                "fund_name": row.get("fund_name"),
                "month_end": row.get("month_end"),
                "isin": row.get("isin"),
                "security_name": row.get("security_name"),
                "nse_symbol": row.get("nse_symbol"),
                "pct_of_fund": row.get("pct_of_fund"),
                "quantity": row.get("quantity"),
                "amfi_ssd_fund_id": row.get("amfi_ssd_fund_id"),
            }
        )
        if len(sample_rows) >= 500:
            break

    report = {
        "generated_at": now,
        "ok": True,
        "source_url": TIGZIG_URL,
        "tigzig_row_count": len(rows),
        "tigzig_fund_count": len(tigzig_funds),
        "tigzig_latest_month_end": latest_global,
        "tigzig_months": sorted(months_global),
        "book_scheme_count": len(book_funds),
        "matched_count": len(matches),
        "unmatched_count": len(unmatched),
        "matches": matches,
        "unmatched": unmatched,
        "note": (
            "Side validation only. Does not update mf_holdings_cache.json. "
            "TIGZIG covers ~24 large equity funds; many book schemes will not match."
        ),
    }

    (AUDIT_DIR / "tigzig_validation.json").write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    (AUDIT_DIR / "tigzig_matched_sample.json").write_text(
        json.dumps(
            {
                "generated_at": now,
                "month_end": latest_global,
                "row_count": len(sample_rows),
                "rows": sample_rows,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Markdown summary
    lines = [
        f"# TIGZIG holdings validation — {now}",
        "",
        f"- Source: `{TIGZIG_URL}`",
        f"- TIGZIG funds: **{len(tigzig_funds)}** · rows: **{len(rows)}**",
        f"- Latest month_end in file: **{latest_global}**",
        f"- Book schemes: **{len(book_funds)}** · matched: **{len(matches)}** · unmatched: **{len(unmatched)}**",
        "",
        "## Matches",
        "",
        "| Scheme | Our as_of | TIGZIG month_end | Status | Score |",
        "|--------|----------|-----------------|--------|-------|",
    ]
    for m in sorted(matches, key=lambda x: x.get("fund_name") or ""):
        lines.append(
            f"| {m.get('fund_name','')[:40]} | {m.get('as_of')} | "
            f"{m.get('tigzig_latest_month_end')} | {m.get('status')} | {m.get('match_score')} |"
        )
    lines.extend(["", "## Unmatched (expected for non-overlap schemes)", ""])
    for u in unmatched:
        lines.append(f"- `{u.get('scheme_code')}` {u.get('fund_name')} (score={u.get('match_score')})")
    lines.extend(
        [
            "",
            "## Policy",
            "",
            "- This job **never** overwrites `data/mf_holdings_cache.json` or `mf_holdings_meta.json`.",
            "- Use matches with `tigzig_newer` as a signal to re-pull AMC/AMFI packs for those schemes.",
            "",
        ]
    )
    (AUDIT_DIR / "tigzig_validation.md").write_text("\n".join(lines), encoding="utf-8")

    print(
        f"TIGZIG OK funds={len(tigzig_funds)} latest={latest_global} "
        f"matched={len(matches)} unmatched={len(unmatched)}"
    )
    for m in matches:
        print(
            f"  MATCH {m['fund_name'][:40]!r} our={m['as_of']} "
            f"tigzig={m['tigzig_latest_month_end']} {m['status']} score={m['match_score']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
