"""Validasi unggahan dan ekstraksi ZIP yang aman (kontrak-02 §5.7a).

STUB P0 (konstanta terkunci), diimplementasikan Paket A. Dipakai endpoint Tender (Paket T) dan Amandemen (Paket W).
"""
from __future__ import annotations

MAKS_BERKAS = 10                       # unggahan per permintaan; satu ZIP = 1 berkas
MAKS_BYTES = 20 * 1024 * 1024          # per berkas unggahan (ZIP: ukuran terkompresi)
MAKS_ZIP_ENTRI = 200                   # entri di dalam satu ZIP (termasuk direktori)
MAKS_ZIP_TOTAL = 100 * 1024 * 1024     # total ukuran terurai satu ZIP
MAKS_ZIP_ENTRI_BYTES = 20 * 1024 * 1024
EKSTENSI_ZIP = frozenset({".pdf", ".doc", ".docx", ".xls", ".xlsx"})
PREFIX_TMP = "ekstr-zip-"


class UnggahanDitolak(ValueError):
    """Pesan Bahasa Indonesia; endpoint mengubahnya menjadi HTTP 422 dengan pesan ini."""


def validasi_unggahan(berkas: list[tuple[str, bytes]]) -> None:
    """> MAKS_BERKAS -> 'Maksimal 10 berkas per unggahan.'; berkas > MAKS_BYTES -> '<nama> melebihi 20 MB.'"""
    raise NotImplementedError


def ekstrak_zip(nama: str, raw: bytes) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """(berkas_hasil, dilewati[{"filename", "reason"}]). Ekstrak ke tempfile.TemporaryDirectory(prefix=PREFIX_TMP),
    baca kembali sebagai bytes, direktori selalu dihapus (juga saat galat). Aturan tolak/lewati: kontrak §5.7a."""
    raise NotImplementedError


def siapkan_unggahan(berkas: list[tuple[str, bytes]]) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """validasi_unggahan lalu ganti setiap .zip dengan isinya (ekstrak_zip); berkas non-ZIP diteruskan apa adanya."""
    raise NotImplementedError
