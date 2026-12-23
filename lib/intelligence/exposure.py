# Runtime bootstrap for exposure (canonical body + holdings cache fix).
# Loads the last known-good exposure module from GitHub by COMMIT sha, then
# overrides load_holdings_cache so on-disk entry dicts unwrap to holdings lists
# and ISIN: keys work when amfi_codes is missing.
from __future__ import annotations

import json as _json
import urllib.request
from pathlib import Path as _Path

_URL = (
    "https://raw.githubusercontent.com/rajeshkumar7979-png/"
    "Networth_DashBoard_NextGen/"
    "08d1d74d6cbbf3f23b2ed263b4c1f94c36327fbf/"
    "lib/intelligence/exposure.py"
)

_code = urllib.request.urlopen(_URL, timeout=60).read().decode("utf-8")
if "def build_exposure_facts" not in _code or len(_code) < 5000:
    raise RuntimeError("exposure bootstrap: canonical body failed integrity check")

_g = globals()
exec(compile(_code, "exposure_canonical.py", "exec"), _g)


def load_holdings_cache(path=None):
    """scheme_code + ISIN:… → holdings list (unwraps on-disk entry dicts)."""
    from lib.config import DATA_DIR

    path = _Path(path) if path is not None else DATA_DIR / "mf_holdings_cache.json"
    if not path.exists():
        return {}
    try:
        data = _json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    out = {}
    for key, val in data.items():
        holdings_list = None
        isin = None
        if isinstance(val, list):
            holdings_list = val
        elif isinstance(val, dict):
            h = val.get("holdings")
            if isinstance(h, list):
                holdings_list = h
            isin = str(val.get("isin") or "").strip().upper() or None
        if not holdings_list:
            continue
        sk = str(key).strip()
        out[sk] = holdings_list
        try:
            out[str(int(sk))] = holdings_list
        except (TypeError, ValueError):
            pass
        if isin:
            out["ISIN:" + isin] = holdings_list
    return out


# Patch matching: prefer ISIN index when scheme code miss
_orig_build = _g.get("build_exposure_facts")


def build_exposure_facts(*, register, mf_valid=None, stocks_valid=None, gold_valid=None,
                         fd_valid=None, amfi_codes=None, holdings_by_scheme=None,
                         now=None):
    """Wrap canonical build; ensure holdings_by_scheme uses unwrapped cache."""
    if holdings_by_scheme is None:
        holdings_by_scheme = load_holdings_cache()
    elif holdings_by_scheme:
        # If caller passed raw on-disk dict, unwrap
        sample = next(iter(holdings_by_scheme.values()), None)
        if isinstance(sample, dict) and "holdings" in sample:
            holdings_by_scheme = load_holdings_cache()
    return _orig_build(
        register=register,
        mf_valid=mf_valid,
        stocks_valid=stocks_valid,
        gold_valid=gold_valid,
        fd_valid=fd_valid,
        amfi_codes=amfi_codes,
        holdings_by_scheme=holdings_by_scheme,
        now=now,
    )


_g["load_holdings_cache"] = load_holdings_cache
_g["build_exposure_facts"] = build_exposure_facts
