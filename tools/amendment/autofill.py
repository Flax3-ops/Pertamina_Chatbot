"""Isi otomatis field Amandemen dari kontrak induk + dokumen dasar (kontrak-02 §5.10, §7). STUB P0, Paket W."""
from __future__ import annotations

AMANDEMEN_SPECS: tuple = ()   # Paket W: semua key kontrak §7
PERINGKAT_PERAN_AMANDEMEN = {"ba_negosiasi": 0, "nota_dinas": 1, "notulen": 2, "surat_kontraktor": 3,
                             "amandemen_sebelumnya": 4, "perhitungan": 5, "kontrak_induk": 6, "lain": 7}


def peran_dokumen(filename: str, teks: str) -> str:
    raise NotImplementedError


def deteksi_jenis(dokumen_dasar: list[dict]) -> dict:
    """Kontrak §7.2."""
    raise NotImplementedError


def deteksi_tingkat(dokumen_induk: list[dict], dokumen_dasar: list[dict], jumlah_arsip: int) -> dict:
    """Kontrak §7.3: max(A + 1, B_induk + 1, B_dasar)."""
    raise NotImplementedError


def huruf_lanjutan(dokumen_induk: list[dict]) -> str | None:
    """Kontrak §7.4."""
    raise NotImplementedError


def autofill_amandemen(kontrak_record: dict | None, kontrak_file: tuple[str, bytes] | None,
                       dasar_files: list[tuple[str, bytes]], *, jumlah_amandemen_arsip: int = 0,
                       pakai_llm: bool = True) -> dict:
    """Skema kontrak §9.2 bagian hasil job."""
    raise NotImplementedError
