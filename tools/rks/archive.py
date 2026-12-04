"""Arsip artifact RKS di PostgreSQL (Supabase): disk container hanya cache.

Container Azure bersifat sementara, jadi folder ``output/rks/<artifact_id>/`` disimpan juga
sebagai satu blob ZIP. Semua fungsi publik tahan gagal: tanpa ``DATABASE_URL`` atau saat DB
bermasalah, perilaku sama seperti sebelumnya (hanya lokal) dan hanya mencatat peringatan.
"""
from __future__ import annotations

import io
import json
import logging
import os
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .catalog import ROOT

log = logging.getLogger(__name__)
# Hanya folder output produksi yang diarsipkan; folder lain (mis. direktori uji) dilewati.
ARCHIVE_ROOT = ROOT / "output" / "rks"
_ID = re.compile(r"[0-9a-f]{32}")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_SKIP_SUFFIX = (".tmp",)


def _connect():
    import psycopg
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=5)


def enabled(output_dir: Path) -> bool:
    try:
        return bool(os.getenv("DATABASE_URL")) and Path(output_dir).resolve() == Path(ARCHIVE_ROOT).resolve()
    except OSError:
        return False


def _init(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS rks_artifacts (
            artifact_id TEXT PRIMARY KEY,
            created_at TEXT,
            title TEXT,
            status TEXT,
            mode TEXT,
            source_id TEXT,
            source_filename TEXT,
            preview_available BOOLEAN NOT NULL DEFAULT FALSE,
            files_zip BYTEA NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)


# --- akses DB (diganti pada uji) ---------------------------------------------------------------
def _put(artifact_id: str, meta: dict, blob: bytes) -> None:
    with _connect() as conn:
        _init(conn)
        conn.execute("""
            INSERT INTO rks_artifacts (artifact_id, created_at, title, status, mode, source_id,
                                       source_filename, preview_available, files_zip)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (artifact_id) DO UPDATE SET created_at = EXCLUDED.created_at,
                title = EXCLUDED.title, status = EXCLUDED.status, mode = EXCLUDED.mode,
                source_id = EXCLUDED.source_id, source_filename = EXCLUDED.source_filename,
                preview_available = EXCLUDED.preview_available, files_zip = EXCLUDED.files_zip,
                updated_at = now()
        """, (artifact_id, meta["created_at"], meta["title"], meta["status"], meta["mode"],
              meta["source_id"], meta["source_filename"], meta["preview_available"], blob))


def _get(artifact_id: str) -> bytes | None:
    with _connect() as conn:
        _init(conn)
        row = conn.execute("SELECT files_zip FROM rks_artifacts WHERE artifact_id = %s",
                           (artifact_id,)).fetchone()
    return bytes(row[0]) if row else None


def _list(limit: int) -> list[dict]:
    with _connect() as conn:
        _init(conn)
        rows = conn.execute("""
            SELECT artifact_id, created_at, title, status, mode, source_id, source_filename,
                   preview_available FROM rks_artifacts ORDER BY updated_at DESC LIMIT %s
        """, (limit,)).fetchall()
    return [{"artifact_id": r[0], "created_at": r[1], "title": r[2], "status": r[3], "mode": r[4],
             "source": {"source_id": r[5], "filename": r[6]} if (r[5] or r[6]) else None,
             "preview_available": bool(r[7]), "related_documents": []} for r in rows]


# --- API publik --------------------------------------------------------------------------------
def save_folder(folder: Path) -> bool:
    """Arsipkan isi folder artifact. Tidak pernah melempar; True bila tersimpan."""
    folder = Path(folder)
    try:
        if not enabled(folder.parent) or not _ID.fullmatch(folder.name):
            return False
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(folder.iterdir()):
                if path.is_file() and _NAME.fullmatch(path.name) and not path.name.endswith(_SKIP_SUFFIX):
                    zf.write(path, path.name)
        source = manifest.get("source") or {}
        _put(folder.name, {
            "created_at": manifest.get("created_at"),
            "title": manifest.get("request_query") or source.get("filename") or "Template umum RKS",
            "status": manifest.get("status", "tidak diketahui"),
            "mode": manifest.get("mode"),
            "source_id": source.get("source_id"), "source_filename": source.get("filename"),
            "preview_available": bool((manifest.get("preview") or {}).get("available")),
        }, buffer.getvalue())
        return True
    except Exception:
        log.warning("Arsip RKS %s ke database gagal; hanya tersimpan lokal.", folder.name, exc_info=True)
        return False


def restore_folder(artifact_id: str, output_dir: Path) -> bool:
    """Pulihkan folder artifact dari arsip ke ``output_dir``. Tidak pernah melempar."""
    try:
        if not _ID.fullmatch(artifact_id) or not enabled(output_dir):
            return False
        blob = _get(artifact_id)
        if not blob:
            return False
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        temp = output_dir / f".restore-{uuid4().hex}"
        temp.mkdir()
        try:
            with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                for info in zf.infolist():
                    # Tolak nama berbahaya (path traversal, sub-folder, nama aneh) tanpa menulis apa pun.
                    if not _NAME.fullmatch(info.filename):
                        raise ValueError(f"Nama berkas arsip tidak aman: {info.filename!r}")
                for info in zf.infolist():
                    (temp / info.filename).write_bytes(zf.read(info))
            if not (temp / "manifest.json").is_file():
                raise ValueError("Arsip tanpa manifest.")
            target = output_dir / artifact_id
            if (target / "manifest.json").is_file():
                return True  # sudah dipulihkan oleh permintaan lain; jangan hapus folder yang sedang dibaca
            if target.exists():
                shutil.rmtree(target, ignore_errors=True)
            temp.replace(target)
            return True
        finally:
            shutil.rmtree(temp, ignore_errors=True)
    except Exception:
        log.warning("Pemulihan RKS %s dari database gagal.", artifact_id, exc_info=True)
        return False


def list_archived(output_dir: Path, limit: int) -> list[dict]:
    """Metadata artifact yang diarsipkan (tanpa byte berkas). Kosong bila arsip tidak aktif/gagal."""
    try:
        if not enabled(output_dir):
            return []
        return [d for d in _list(limit) if _ID.fullmatch(d["artifact_id"])]
    except Exception:
        log.warning("Daftar arsip RKS dari database gagal.", exc_info=True)
        return []
