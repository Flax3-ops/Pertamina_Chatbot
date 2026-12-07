"""Usulan paket pengadaan dari judul (kontrak-01 §5.3)."""
from __future__ import annotations

from . import csms
from .classify import classify_jenis_pengadaan, classify_sub_jenis

_CSMS_MAP = {"HIGH": "Tinggi", "MIDDLE": "Sedang", "LOW": "Rendah"}


def _golongan(sub_jenis: str) -> str:
    if sub_jenis == "konstruksi":
        return "Besar"
    if sub_jenis == "layanan_lokasi":
        return "Kecil"
    return "Menengah"


def usulan_paket(judul: str) -> dict:
    """{"jenis_pengadaan": "Barang"|"Jasa"|"Barang & Jasa",
        "sub_jenis": <enum>,
        "kualifikasi_csms": "Tinggi"|"Sedang"|"Rendah",
        "golongan_usaha": "Kecil"|"Menengah"|"Besar",
        "alasan": {"jenis_pengadaan": str, "sub_jenis": str, "kualifikasi_csms": str, "golongan_usaha": str}}"""
    klas = classify_jenis_pengadaan(judul)
    sub = classify_sub_jenis(judul)
    penilaian = csms.assess_csms(judul, {"pages": []})
    kategori = _CSMS_MAP.get(penilaian.get("category") or "")
    if kategori:
        alasan_csms = f"{penilaian.get('reason') or 'Rekomendasi awal dari indikator risiko pada judul'}; mohon dikonfirmasi."
    else:
        kategori = "Sedang"
        alasan_csms = "bukti dari judul belum cukup; nilai awal, mohon dikonfirmasi"
    golongan = _golongan(sub["sub_jenis"])
    return {
        "jenis_pengadaan": klas["jenis"],
        "sub_jenis": sub["sub_jenis"],
        "kualifikasi_csms": kategori,
        "golongan_usaha": golongan,
        "alasan": {
            "jenis_pengadaan": klas["alasan"] or "klasifikasi dari judul",
            "sub_jenis": sub["alasan"],
            "kualifikasi_csms": alasan_csms,
            "golongan_usaha": "usulan awal karena nilai HPS belum diketahui",
        },
    }
