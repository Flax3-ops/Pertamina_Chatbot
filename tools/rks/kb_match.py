"""Pencocokan judul dengan knowledge base RKS (kontrak-01 §4, §5.2, §6.1). Stub P0; diisi Paket B."""
from __future__ import annotations

from pathlib import Path

from .catalog import DATA_DIR


def source_profile(source: dict) -> dict:
    """{"jenis": [...], "objek": [...], "sub_jenis": str|None, "teks_tersedia": bool,
        "dapat_disalin": bool, "lokasi": [...], "judul": str, "dari_metadata": bool}"""
    raise NotImplementedError


def match_kb(judul: str, data_dir: Path = DATA_DIR) -> dict:
    """Skema hasil di §6.1. Deterministik; tanpa LLM/PGVector."""
    raise NotImplementedError


def contoh_refs(source: dict, max_chars: int = 3500) -> dict[str, str]:
    """Teks contoh per bab dari SATU sumber KB: kunci "umum", "lingkup", "evaluasi", "ketentuan".
    Baca berkas dengan tools.tender.doc_text.read_document(nama, bytes). Pilih jendela teks di sekitar
    kata kunci bab (lingkup: "lingkup|ruang lingkup|scope"; evaluasi: "evaluasi|kualifikasi|persyaratan";
    ketentuan: "ketentuan|syarat|administrasi"; umum: 2 halaman awal). String kosong bila tidak ada."""
    raise NotImplementedError
