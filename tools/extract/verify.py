"""Normalisasi teks dan verifikasi kutipan (kontrak-02 §4, §5.4). STUB P0, diimplementasikan Paket A."""
from __future__ import annotations

from .schema import FieldSpec


def normalisasi(teks: str) -> str:
    """Kontrak §4.1."""
    raise NotImplementedError


def cari_kutipan(kutipan: str, dokumen: list[dict], filename: str, halaman: int | None) -> dict | None:
    """{"filename", "halaman"} (halaman terkoreksi) atau None. Kontrak §4.2 butir 1-2."""
    raise NotImplementedError


def nilai_didukung(spec: FieldSpec, nilai, kutipan: str) -> bool:
    """Kontrak §4.2 butir 3."""
    raise NotImplementedError


def sama(spec_tipe: str, a, b) -> bool:
    """Kontrak §4.3."""
    raise NotImplementedError
