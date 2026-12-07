"""Rumus jangka waktu amandemen (kontrak-02 §5.9, §8). STUB P0, diimplementasikan Paket W."""
from __future__ import annotations

from datetime import date


def hitung_waktu(tanggal_mulai: date, mpl_awal_hari: int, tambahan_hari: int, mpa_hari: int,
                 masa_pemeliharaan_hari: int, durasi_kontrak_hari: int) -> dict:
    """Kunci: mpl_hari, mpp_hari, mpl_tanggal, mpa_tanggal, tanggal_berlaku_amendemen, tanggal_akhir_kontrak,
    jaminan_pelaksanaan_min_hari, dan <nama>_iso untuk setiap tanggal. Kontrak §8."""
    raise NotImplementedError


def romawi(n: int) -> str:
    """1..30 -> 'I'..'XXX'; lainnya ValueError."""
    raise NotImplementedError


def tingkat_dari_label(label: str) -> int | None:
    """'Amendemen II' / 'Amandemen Kedua' / 'AMD 2' -> 2; tidak dikenali -> None."""
    raise NotImplementedError
