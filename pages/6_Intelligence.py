# ==================================================
# INTELLIGENCE — thin loader (body in lib/intelligence/intel_page_parts).
# ==================================================
from pathlib import Path

_parts_dir = Path(__file__).resolve().parents[1] / "lib" / "intelligence" / "intel_page_parts"
_parts = sorted(_parts_dir.glob("part_*.py"))
if not _parts:
    raise RuntimeError("Intelligence page body missing: lib/intelligence/intel_page_parts/part_*.py")
_src = "".join(p.read_text(encoding="utf-8") for p in _parts)
exec(compile(_src, "pages/6_Intelligence_body.py", "exec"), globals())
