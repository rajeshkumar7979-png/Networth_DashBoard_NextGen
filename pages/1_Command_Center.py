"""Command Center loader — thin entry; body assembled from lib/cc_loader_parts."""
from __future__ import annotations

import base64
from pathlib import Path

_parts = sorted((Path(__file__).resolve().parents[1] / "lib" / "cc_loader_parts").glob("part_*.b64"))
if not _parts:
    raise RuntimeError("Command Center: missing lib/cc_loader_parts/part_*.b64")
_src = base64.b64decode("".join(p.read_text(encoding="utf-8") for p in _parts))
exec(compile(_src, "Command_Center_loader.py", "exec"), globals())
