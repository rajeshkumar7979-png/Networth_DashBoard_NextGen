# Runtime bootstrap for exposure (restores canonical module + holdings fix).
from __future__ import annotations
import urllib.request, json as _json
from pathlib import Path as _Path

_URL = (
    "https://raw.githubusercontent.com/rajeshkumar7979-png/"
    "Networth_DashBoard_NextGen/"
    "a3df1f0be0f351e4f1d96ea37519c3c7f56a5baa/"
    "lib/intelligence/exposure.py"
)
_code = urllib.request.urlopen(_URL, timeout=60).read().decode("utf-8")
_g = globals()
exec(compile(_code, "exposure_canonical.py", "exec"), _g)

def load_holdings_cache(path=None):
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

_g["load_holdings_cache"] = load_holdings_cache
