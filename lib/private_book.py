"""Materialize durable workbook — private path always wins over sample.

Priority (strict):
  1. Explicit path: NORTHLINE_BOOK_PATH or secrets [book].path
  2. Secrets/env base64: NORTHLINE_BOOK_B64 or [book].xlsx_b64
  3. Secrets/env URL: NORTHLINE_BOOK_URL or [book].url
  4. Repo sidecar: data/Networth_Raw_Data.xlsx.b64 or data/book_b64_parts/
  5. Committed sample: data/Networth_Raw_Data.xlsx (public demo only)

Never prefer the public sample over a configured private path.
Do not commit a real family book to the public repository.
"""
from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Optional, Tuple

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PRIVATE_BOOK_PATH = DATA_DIR / ".private_book.xlsx"
COMMITTED_XLSX = DATA_DIR / "Networth_Raw_Data.xlsx"
COMMITTED_B64 = DATA_DIR / "Networth_Raw_Data.xlsx.b64"


def _secrets_book():
    try:
        import streamlit as st
        if not hasattr(st, "secrets"):
            return None
        return st.secrets.get("book")
    except Exception:
        return None


def _set_status(msg: str) -> None:
    try:
        import streamlit as st
        st.session_state["book_private_status"] = msg
    except Exception:
        pass


def _write_private_bytes(data: bytes, label: str) -> Tuple[Optional[Path], str]:
    if len(data) <= 500:
        return None, f"{label} too small ({len(data)} bytes)"
    PRIVATE_BOOK_PATH.parent.mkdir(parents=True, exist_ok=True)
    PRIVATE_BOOK_PATH.write_bytes(data)
    _set_status(f"{label} ok · {len(data)} bytes")
    return PRIVATE_BOOK_PATH, label


def materialize_private_book() -> Tuple[Optional[Path], str]:
    """Return durable workbook path when a *private* or *explicit* source exists.

    source_label: path | b64 | url | sidecar | committed | none
    Returns committed sample only when no private source is configured.
    """
    status = "no private source configured"
    book = _secrets_book()

    # 1) Explicit path (env / secrets) — always first
    for raw in (
        (os.environ.get("NORTHLINE_BOOK_PATH") or "").strip(),
        (str(book.get("path") or "").strip() if book is not None and hasattr(book, "get") else ""),
    ):
        if not raw:
            continue
        p = Path(raw)
        try:
            if p.exists() and p.stat().st_size > 100:
                _set_status(f"path ok · {p} · {p.stat().st_size} bytes")
                return p, "path"
            status = f"path set but not readable: {raw}"
            _set_status(status)
        except Exception as exc:
            status = f"path error: {type(exc).__name__}: {raw}"
            _set_status(status)

    # 2) Secrets/env base64
    b64 = (os.environ.get("NORTHLINE_BOOK_B64") or "").strip()
    if not b64 and book is not None and hasattr(book, "get"):
        b64 = str(book.get("xlsx_b64") or book.get("content_b64") or "").strip()
    if b64:
        try:
            if "," in b64 and b64.lower().startswith("data:"):
                b64 = b64.split(",", 1)[1]
            b64 = "".join(b64.split())
            data = base64.b64decode(b64, validate=False)
            path, src = _write_private_bytes(data, "b64")
            if path is not None:
                return path, "b64"
            status = src
        except Exception as exc:
            status = f"xlsx_b64 decode failed: {type(exc).__name__}"
            _set_status(status)

    # 3) URL
    url = (os.environ.get("NORTHLINE_BOOK_URL") or "").strip()
    if not url and book is not None and hasattr(book, "get"):
        url = str(book.get("url") or "").strip()
    if url:
        try:
            import urllib.request
            with urllib.request.urlopen(url, timeout=45) as resp:
                data = resp.read()
            path, src = _write_private_bytes(data, "url")
            if path is not None:
                return path, "url"
            status = src
        except Exception as exc:
            status = f"url fetch failed: {type(exc).__name__}"
            _set_status(status)

    # 4) Repo sidecar / chunked parts (optional private deploy without secrets path)
    b64_text = ""
    if COMMITTED_B64.exists() and COMMITTED_B64.stat().st_size > 500:
        try:
            b64_text = "".join(COMMITTED_B64.read_text(encoding="utf-8").split())
        except Exception as exc:
            status = f"sidecar read failed: {type(exc).__name__}"
    if not b64_text:
        parts_dir = DATA_DIR / "book_b64_parts"
        part_files = sorted(parts_dir.glob("part_*.b64")) if parts_dir.is_dir() else []
        if part_files:
            try:
                b64_text = "".join(
                    "".join(p.read_text(encoding="utf-8").split()) for p in part_files
                )
            except Exception as exc:
                status = f"parts read failed: {type(exc).__name__}"
    if b64_text:
        try:
            data = base64.b64decode(b64_text, validate=False)
            if len(data) > 500 and data[:2] == b"PK":
                path, src = _write_private_bytes(data, "sidecar")
                if path is not None:
                    return path, "sidecar"
            status = f"sidecar/parts invalid ({len(data)} bytes)"
        except Exception as exc:
            status = f"sidecar decode failed: {type(exc).__name__}"

    # 5) Committed plain xlsx — public sample only
    if COMMITTED_XLSX.exists() and COMMITTED_XLSX.stat().st_size > 100:
        _set_status(
            f"sample xlsx only · {COMMITTED_XLSX.stat().st_size} bytes · "
            "set [book].path or NORTHLINE_BOOK_PATH for private book"
        )
        return COMMITTED_XLSX, "committed"

    _set_status(status)
    return None, "none"
