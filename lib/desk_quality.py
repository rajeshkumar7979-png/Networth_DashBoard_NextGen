"""desk_quality — restored from chunked base64 parts."""
from __future__ import annotations
import base64
from pathlib import Path

_parts_dir = Path(__file__).resolve().parent / "_parts"
_chunks = sorted(_parts_dir.glob("desk_quality_*.b64"))
if not _chunks:
    raise ImportError("desk_quality: missing lib/_parts/desk_quality_*.b64 restore chunks")
_src = base64.b64decode("".join(p.read_text(encoding="utf-8") for p in _chunks))
exec(compile(_src, str(Path(__file__).resolve()), "exec"), globals())
