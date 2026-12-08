"""Penyimpanan persisten hasil konversi chat di PostgreSQL (kontrak-03 §3.1). STUB P0: antarmuka terkunci, badan diisi paket D.

Pola mengikuti tools/rks/archive.py: best-effort, tidak pernah melempar; tanpa DATABASE_URL perilaku lama.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

MAKS_BYTES = 20 * 1024 * 1024
RETENSI_HARI = 30
EKSTENSI = (".docx", ".pdf")
NAMA_AMAN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()\-]{0,150}\.(?:docx|pdf)", re.I)


def enabled() -> bool:
    return bool(os.getenv("DATABASE_URL"))


def simpan(filename: str, content: bytes) -> bool:
    """Upsert per filename. False bila nonaktif/nama tidak aman/kosong/terlalu besar/galat. Tidak melempar."""
    raise NotImplementedError


def simpan_dari_path(path: str | Path) -> bool:
    """Baca berkas lalu simpan(os.path.basename(path), ...)."""
    raise NotImplementedError


def ambil(filename: str) -> tuple[bytes, str] | None:
    """(isi, media_type) atau None. Tidak melempar."""
    raise NotImplementedError


# --- seam akses DB (diganti pada uji) -----------------------------------------------------------
def _connect():
    raise NotImplementedError


def _put(filename: str, media_type: str, blob: bytes) -> None:
    raise NotImplementedError


def _get(filename: str) -> tuple[bytes, str] | None:
    raise NotImplementedError


def _prune(hari: int) -> None:
    raise NotImplementedError
