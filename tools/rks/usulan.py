"""Usulan paket pengadaan dari judul (kontrak-01 §5.3). Stub P0; diisi Paket C."""
from __future__ import annotations


def usulan_paket(judul: str) -> dict:
    """{"jenis_pengadaan": "Barang"|"Jasa"|"Barang & Jasa",
        "sub_jenis": <enum>,
        "kualifikasi_csms": "Tinggi"|"Sedang"|"Rendah",
        "golongan_usaha": "Kecil"|"Menengah"|"Besar",
        "alasan": {"jenis_pengadaan": str, "sub_jenis": str, "kualifikasi_csms": str, "golongan_usaha": str}}"""
    raise NotImplementedError
