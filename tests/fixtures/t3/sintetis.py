"""Fixture sintetis paket T-01 (Rencana-04). Semua isi karangan; tidak ada data klien.

PDF dibuat saat runtime (berkas PDF dilarang di `tests/`). Teks BA meniru noise OCR dengan angka sintetis.
"""
from __future__ import annotations

import pymupdf

# Struktur harapan `scope_items` dari surat vendor sintetis (format builder: judul, sub_items, bullets).
SCOPE_ITEMS_HARAPAN = [
    {"title": "I. Pekerjaan Persiapan", "sub_items": [
        {"title": "a. Mobilisasi alat uji", "bullets": []},
        {"title": "b. Pembongkaran pagar lama", "bullets": []},
    ]},
    {"title": "II. Pekerjaan Sipil dan Struktur", "sub_items": [
        {"title": "a. Pondasi menara contoh", "bullets": []},
        {"title": "b. Perkerasan area parkir contoh", "bullets": [
            "Penambahan lingkup perkerasan beton area uji",
            "Perubahan volume agregat dari ukuran 2/3 menjadi 3/5",
        ]},
        {"title": "c. Drainase keliling", "bullets": []},
    ]},
    {"title": "III. Pekerjaan Elektrikal", "sub_items": [
        {"title": "a. Kabel daya contoh", "bullets": ["Terminasi dan pengujian"]},
    ]},
]

NAMA_SURAT_VENDOR = "Surat Permohonan Amendemen Vendor Contoh.pdf"
NAMA_BA_NEGOSIASI = "BA Klarifikasi dan Negosiasi Contoh.pdf"
NILAI_BA_SINTETIS = 12345600000

# Variasi teks hasil OCR ringan (spasi/titik rusak, "Rp" terpisah). Semua bernilai 12.345.600.000.
VARIASI_NILAI_OCR = {
    "titik_koma_strip": "Rp 12.345.600.000,-",
    "rp_titik_spasi": "Rp. 12 345 600 000",
    "rp_menempel": "Rp12.345.600.000",
    "rp_baris_baru": "Rp\n12.345.600.000,-",
    "spasi_setelah_titik": "Rp 12. 345. 600. 000,-",
}


def teks_ba(nilai_teks: str) -> str:
    """Satu halaman ringkasan BA negosiasi sintetis dengan kalimat nilai pekerjaan baru."""
    return ("BERITA ACARA KLARIFIKASI DAN NEGOSIASI\nAmendemen II Pekerjaan Uji Contoh\n\n"
            "Pada hari ini para pihak telah melakukan klarifikasi dan negosiasi atas perubahan nilai pekerjaan "
            "dan lingkup pekerjaan.\n"
            f"Nilai pekerjaan setelah negosiasi menjadi {nilai_teks} belum termasuk PPN.\n")


def pdf_halaman(halaman: list[str]) -> bytes:
    doc = pymupdf.open()
    for teks in halaman:
        doc.new_page().insert_textbox(pymupdf.Rect(40, 40, 555, 800), teks, fontsize=9)
    data = doc.tobytes()
    doc.close()
    return data


def pdf_ba_negosiasi(nilai_teks: str) -> bytes:
    return pdf_halaman([teks_ba(nilai_teks)])


def pdf_surat_vendor() -> bytes:
    """Surat vendor sintetis: halaman 1 surat pengantar, halaman 2 bagian 'PEKERJAAN TAMBAH' berisi tabel
    (kolom nomor, kolom uraian) dengan judul romawi, sub huruf, dan poin '-'."""
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_textbox(pymupdf.Rect(40, 40, 555, 400),
                      "Surat Permohonan Amendemen\nNomor 001/VENDOR-CONTOH/2030\n\n"
                      "Dengan hormat, bersama ini kami mengajukan permohonan amendemen untuk Pekerjaan Uji Contoh "
                      "dengan penambahan waktu dan penambahan lingkup pekerjaan sebagaimana terlampir.", fontsize=10)
    p2 = doc.new_page()
    p2.insert_text((50, 60), "LAMPIRAN 1. PEKERJAAN TAMBAH", fontsize=11)
    p2.insert_text((50, 80), "Rincian Pekerjaan Tambah", fontsize=9)
    y = 110
    for item in SCOPE_ITEMS_HARAPAN:
        no, _, judul = item["title"].partition(". ")
        p2.insert_text((60, y), no + ".", fontsize=9)
        p2.insert_text((120, y), judul.upper(), fontsize=9)
        y += 16
        for sub in item["sub_items"]:
            huruf, _, uraian = sub["title"].partition(". ")
            p2.insert_text((90, y), huruf + ".", fontsize=9)
            p2.insert_text((150, y), uraian, fontsize=9)
            y += 14
            for poin in sub["bullets"]:
                p2.insert_text((130, y), "-", fontsize=9)
                p2.insert_text((180, y), poin, fontsize=9)
                y += 14
        y += 6
    data = doc.tobytes()
    doc.close()
    return data
