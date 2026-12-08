"""Penyimpanan persisten hasil konversi chat di PostgreSQL (kontrak-03 §3.1). Antarmuka terkunci.

Pola mengikuti tools/rks/archive.py: best-effort, tidak pernah melempar; tanpa DATABASE_URL perilaku lama.
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path

MAKS_BYTES = 20 * 1024 * 1024
RETENSI_HARI = 30
log = logging.getLogger(__name__)
_MEDIA = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pdf": "application/pdf",
}
EKSTENSI = (".docx", ".pdf")
NAMA_AMAN = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()\-]{0,150}\.(?:docx|pdf)", re.I)


def enabled() -> bool:
    return bool(os.getenv("DATABASE_URL"))


def _media_type(filename: str) -> str:
    return _MEDIA.get(os.path.splitext(filename)[1].lower(), "application/octet-stream")


def simpan(filename: str, content: bytes) -> bool:
    """Upsert per filename. False bila nonaktif/nama tidak aman/kosong/terlalu besar/galat. Tidak melempar."""
    try:
        if not enabled():
            return False
        if not isinstance(filename, str) or not NAMA_AMAN.fullmatch(filename):
            log.warning("Hasil konversi tidak disimpan: nama berkas tidak aman.")
            return False
        if not content or len(content) > MAKS_BYTES:
            log.warning("Hasil konversi %s tidak disimpan: ukuran kosong atau melebihi batas.", filename)
            return False
        _put(filename, _media_type(filename), bytes(content))
        try:
            _prune(RETENSI_HARI)
        except Exception:
            log.warning("Pemangkasan hasil konversi lama gagal.", exc_info=True)
        return True
    except Exception:
        log.warning("Penyimpanan hasil konversi ke database gagal.", exc_info=True)
        return False


def simpan_dari_path(path: str | Path) -> bool:
    """Baca berkas lalu simpan(os.path.basename(path), ...)."""
    try:
        return simpan(os.path.basename(str(path)), Path(path).read_bytes())
    except Exception:
        log.warning("Membaca hasil konversi untuk disimpan gagal.", exc_info=True)
        return False


def ambil(filename: str) -> tuple[bytes, str] | None:
    """(isi, media_type) atau None. Tidak melempar."""
    try:
        if not enabled() or not isinstance(filename, str) or not NAMA_AMAN.fullmatch(filename):
            return None
        return _get(filename)
    except Exception:
        log.warning("Pengambilan hasil konversi dari database gagal.", exc_info=True)
        return None


# --- seam akses DB (diganti pada uji) -----------------------------------------------------------
def _connect():
    import psycopg
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)


def _init(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS generated_files (
            filename TEXT PRIMARY KEY,
            media_type TEXT NOT NULL,
            size_bytes INT NOT NULL,
            content BYTEA NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)


def _put(filename: str, media_type: str, blob: bytes) -> None:
    with _connect() as conn:
        _init(conn)
        conn.execute("""
            INSERT INTO generated_files (filename, media_type, size_bytes, content)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (filename) DO UPDATE SET media_type = EXCLUDED.media_type,
                size_bytes = EXCLUDED.size_bytes, content = EXCLUDED.content, updated_at = now()
        """, (filename, media_type, len(blob), blob))


def _get(filename: str) -> tuple[bytes, str] | None:
    with _connect() as conn:
        _init(conn)
        row = conn.execute("SELECT content, media_type FROM generated_files WHERE filename = %s",
                           (filename,)).fetchone()
    return (bytes(row[0]), row[1]) if row else None


def _prune(hari: int) -> None:
    with _connect() as conn:
        _init(conn)
        conn.execute("DELETE FROM generated_files WHERE updated_at < now() - make_interval(days => %s)",
                     (int(hari),))
