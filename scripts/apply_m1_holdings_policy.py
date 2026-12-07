#!/usr/bin/env python3
"""Idempotent M1 patch: newest-as_of keep + TIGZIG candidate in update_holdings_cache."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "scripts" / "update_holdings_cache.py"

HELPER = '''
def _as_of_key(value) -> str:
    s = str(value or "").strip()[:10]
    return s if len(s) >= 7 else ""


def _select_holdings_m1(session, code: str, fund_name: str, prior_cache_entry: dict | None):
    """M1: multi-source ingest + optional TIGZIG; never regress vs prior cache as_of."""
    holdings, info = ingest_scheme_holdings(session, str(code))
    info = dict(info or {})
    # TIGZIG candidate (name match, high confidence only)
    try:
        from lib.tigzig_holdings import lookup_by_fund_name, as_of_key as t_as_of

        t_holdings, t_meta = lookup_by_fund_name(fund_name or "")
        if t_holdings:
            t_as = t_as_of((t_meta or {}).get("as_of"))
            c_as = _as_of_key(info.get("as_of") or info.get("portfolio_date"))
            if t_as and (not c_as or t_as > c_as or (t_as == c_as and len(t_holdings) > len(holdings or []))):
                holdings = t_holdings
                info = dict(t_meta or {})
                info["m1_winner"] = "tigzig"
                info["prior_ingest_as_of"] = c_as
            else:
                info.setdefault("sources_tried", [])
                if isinstance(info["sources_tried"], list) and "tigzig" not in info["sources_tried"]:
                    info["sources_tried"] = list(info["sources_tried"]) + ["tigzig"]
                info["tigzig_as_of"] = t_as
                info["tigzig_match_score"] = (t_meta or {}).get("match_score")
    except Exception as t_exc:
        info["tigzig_error"] = f"{type(t_exc).__name__}:{t_exc}"

    new_as = _as_of_key(info.get("as_of") or info.get("portfolio_date"))
    if prior_cache_entry and isinstance(prior_cache_entry, dict):
        old_as = _as_of_key(prior_cache_entry.get("as_of"))
        old_n = len(prior_cache_entry.get("holdings") or [])
        new_n = len(holdings or [])
        # Never replace a good cache with empty / older filing
        if not holdings:
            return (
                prior_cache_entry.get("holdings") or [],
                {
                    **info,
                    "as_of": prior_cache_entry.get("as_of"),
                    "source": prior_cache_entry.get("source"),
                    "m1_kept": "prior_nonempty",
                },
            )
        if old_as and new_as and new_as < old_as:
            return (
                prior_cache_entry.get("holdings") or [],
                {
                    "as_of": prior_cache_entry.get("as_of"),
                    "source": prior_cache_entry.get("source"),
                    "m1_kept": "prior_newer_as_of",
                    "rejected_as_of": new_as,
                    "rejected_source": info.get("source"),
                },
            )
        if old_as and new_as and new_as == old_as and old_n and new_n and new_n < max(5, int(old_n * 0.5)):
            return (
                prior_cache_entry.get("holdings") or [],
                {
                    "as_of": prior_cache_entry.get("as_of"),
                    "source": prior_cache_entry.get("source"),
                    "m1_kept": "prior_richer_same_as_of",
                    "rejected_count": new_n,
                },
            )
    info.setdefault("m1_winner", info.get("source"))
    return holdings, info

'''

OLD_CALL = """        try:
            holdings, info = ingest_scheme_holdings(session, str(code))
            if not holdings:
                failed += 1
                print(f"EMPTY {code} {isin}")
                continue
            as_of = (info or {}).get("as_of") or (info or {}).get("portfolio_date")
            key = str(code)
"""

NEW_CALL = """        try:
            key = str(code)
            prior_entry = cache.get(key) if isinstance(cache.get(key), dict) else None
            holdings, info = _select_holdings_m1(session, str(code), fund_name, prior_entry)
            if not holdings:
                failed += 1
                print(f"EMPTY {code} {isin}")
                continue
            as_of = (info or {}).get("as_of") or (info or {}).get("portfolio_date")
"""


def main() -> int:
    text = PATH.read_text(encoding="utf-8")
    changed = False

    if "def _select_holdings_m1" not in text:
        # insert helpers before def main
        anchor = "def main() -> int:"
        if anchor not in text:
            print("anchor main not found")
            return 1
        text = text.replace(anchor, HELPER + "\n" + anchor, 1)
        changed = True

    if "_select_holdings_m1(" not in text:
        if OLD_CALL not in text:
            print("OLD_CALL block not found — manual review needed")
            return 1
        text = text.replace(OLD_CALL, NEW_CALL, 1)
        changed = True

    # enrich OK print with m1 flag
    old_print = (
        '                print(\n'
        '                    f"OK {code} {isin} rows={len(holdings)} as_of={as_of} "\n'
        '                    f"cmp={prior_cmp.get(\'comparison_status\')}"\n'
        '                )'
    )
    new_print = (
        '                print(\n'
        '                    f"OK {code} {isin} rows={len(holdings)} as_of={as_of} "\n'
        '                    f"src={(info or {}).get(\'source\')} "\n'
        '                    f"m1={(info or {}).get(\'m1_winner\' or (info or {}).get(\'m1_kept\'))} "\n'
        '                    f"cmp={prior_cmp.get(\'comparison_status\')}"\n'
        '                )'
    )
    # simpler print patch
    if "m1=" not in text and 'f"OK {code} {isin} rows={len(holdings)} as_of={as_of} "' in text:
        text = text.replace(
            'f"OK {code} {isin} rows={len(holdings)} as_of={as_of} "\n'
            '                    f"cmp={prior_cmp.get(\'comparison_status\')}"',
            'f"OK {code} {isin} rows={len(holdings)} as_of={as_of} "\n'
            '                    f"src={(info or {}).get(\'source\')} m1={(info or {}).get(\'m1_kept") or (info or {}).get("m1_winner")} "\n'
            '                    f"cmp={prior_cmp.get(\'comparison_status\')}"',
            1,
        )
        changed = True

    if changed:
        PATH.write_text(text, encoding="utf-8")
        print("patched", PATH)
    else:
        print("no change")
    # syntax check
    compile(PATH.read_text(encoding="utf-8"), str(PATH), "exec")
    print("syntax OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
