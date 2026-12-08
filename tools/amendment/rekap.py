"""Rekap harga Lampiran C (T-01, Rencana-04). STUB paket P0: diimplementasikan paket R (brief-04 §2.1)."""
from __future__ import annotations


def hitung_rekap(baris: list[dict], persen_risiko: float = 8.0,
                 pembulatan: float | None = None, nilai_baru: float | None = None) -> dict:
    """Hitung rekap dari baris isian `[{"uraian", "material", "jasa"}]`; `None` bila semua baris kosong."""
    raise NotImplementedError("hitung_rekap diimplementasikan paket R")
