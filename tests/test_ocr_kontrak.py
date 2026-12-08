"""Test kontrak OCR lokal (kontrak-03 §2, §5.1). TERKUNCI: hanya koordinator yang mengubah.

Kelas bertanda expectedFailure memakai fungsi stub; koordinator menghapus penandanya saat paket O di-merge.
Fixture sintetis saja (teks palsu dirender ke gambar di memori); tanpa Tesseract, tanpa jaringan.
"""
from __future__ import annotations

import ast
import unittest
from pathlib import Path
from unittest import mock

import pymupdf

import config
from tools.extract import ocr
from tools.extract.ocr import HasilOcr, OcrGagal

TEKS_PALSU = "KONTRAK NOMOR SP-999/PZZ00000/2030-S0 MASA PELAKSANAAN 460 HARI KALENDER"
IMPOR_DILARANG = {"requests", "httpx", "urllib", "urllib3", "socket", "openai", "langchain", "langchain_openai",
                  "azure", "boto3", "aiohttp", "http"}


def buat_pdf_scan(halaman: list) -> bytes:
    """PDF sintetis. Entri str = halaman TEKS; entri ("scan", teks) = halaman berisi hanya gambar teks tersebut
    (tanpa lapisan teks); entri None = halaman gambar tanpa teks (persegi saja)."""
    doc = pymupdf.open()
    for item in halaman:
        page = doc.new_page()
        if isinstance(item, str):
            page.insert_text((72, 72), item, fontsize=12)
            continue
        sumber = pymupdf.open()
        sp = sumber.new_page()
        if item:
            sp.insert_text((60, 120), item[1], fontsize=28)
        else:
            sp.draw_rect(pymupdf.Rect(100, 100, 300, 200), fill=(0.5, 0.5, 0.5))
        png = sp.get_pixmap(dpi=100).tobytes("png")
        sumber.close()
        page.insert_image(page.rect, stream=png)
    data = doc.tobytes()
    doc.close()
    return data


def _lepas_mesin():
    try:
        ocr.pasang_mesin(None)
    except NotImplementedError:   # stub P0
        pass


class MesinTiruan:
    nama = "tiruan"

    def __init__(self, teks=TEKS_PALSU, keyakinan=90.0, gagal=False):
        self.teks, self.keyakinan, self.gagal, self.dipanggil = teks, keyakinan, gagal, 0

    def tersedia(self) -> bool:
        return True

    def baca_gambar(self, png: bytes, *, bahasa: str, timeout: float) -> HasilOcr:
        self.dipanggil += 1
        if self.gagal:
            raise OcrGagal("tiruan gagal")
        return HasilOcr(self.teks, self.keyakinan)


class OcrKonstantaTest(unittest.TestCase):
    """Lulus sejak P0."""

    def test_config(self):
        self.assertEqual("ind+eng", config.OCR_LANG)
        for nama in ("OCR_ENABLED", "OCR_DPI", "OCR_MAX_PAGES", "OCR_PAGE_TIMEOUT", "OCR_TOTAL_TIMEOUT",
                     "OCR_MIN_KEYAKINAN", "TESSERACT_CMD"):
            self.assertTrue(hasattr(config, nama), nama)
        self.assertEqual(30, config.OCR_MAX_PAGES)

    def test_bentuk_antarmuka(self):
        self.assertEqual(HasilOcr("a", None), HasilOcr("a", None))
        self.assertTrue(issubclass(OcrGagal, RuntimeError))
        self.assertEqual("tesseract", ocr.TesseractMesin.nama)

    def test_ocr_py_tanpa_impor_jaringan_atau_cloud(self):
        pohon = ast.parse(Path(ocr.__file__).read_text(encoding="utf-8"))
        impor = set()
        for node in ast.walk(pohon):
            if isinstance(node, ast.Import):
                impor.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                impor.add(node.module.split(".")[0])
        self.assertFalse(impor & IMPOR_DILARANG, sorted(impor & IMPOR_DILARANG))

    def test_helper_pdf_scan_tanpa_lapisan_teks(self):
        data = buat_pdf_scan(["teks biasa halaman satu cukup panjang", ("scan", "KONTRAK 460"), None])
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            self.assertGreaterEqual(len(pdf[0].get_text().strip()), 20)
            self.assertEqual("", pdf[1].get_text().strip())
            self.assertEqual("", pdf[2].get_text().strip())


# hapus saat merge O
@unittest.expectedFailure
class OcrMesinTest(unittest.TestCase):
    def tearDown(self):
        _lepas_mesin()

    def test_mesin_aktif_none_bila_dimatikan(self):
        ocr.pasang_mesin(MesinTiruan())
        with mock.patch.object(config, "OCR_ENABLED", False):
            self.assertIsNone(ocr.mesin_aktif())
            st = ocr.status()
            self.assertFalse(st["aktif"])
            self.assertTrue(st["alasan"])

    def test_pasang_mesin(self):
        tiruan = MesinTiruan()
        ocr.pasang_mesin(tiruan)
        with mock.patch.object(config, "OCR_ENABLED", True):
            self.assertIs(tiruan, ocr.mesin_aktif())
            st = ocr.status()
        self.assertEqual({"aktif", "mesin", "alasan"}, set(st))
        self.assertTrue(st["aktif"])
        self.assertEqual("tiruan", st["mesin"])

    def test_mesin_tidak_tersedia(self):
        class Mati(MesinTiruan):
            def tersedia(self):
                return False
        ocr.pasang_mesin(Mati())
        with mock.patch.object(config, "OCR_ENABLED", True):
            self.assertIsNone(ocr.mesin_aktif())
            self.assertFalse(ocr.status()["aktif"])


# hapus saat merge O
@unittest.expectedFailure
class ReadPagesOcrTest(unittest.TestCase):
    def setUp(self):
        self.pdf = buat_pdf_scan(["halaman satu berisi teks biasa yang cukup panjang",
                                  "halaman dua juga berisi teks biasa yang cukup panjang", ("scan", "KONTRAK 460")])

    def tearDown(self):
        _lepas_mesin()

    def test_ocr_nonaktif_perilaku_lama(self):
        from tools.extract.pages import read_pages
        ocr.pasang_mesin(MesinTiruan())
        hasil = read_pages("a.pdf", self.pdf, ocr=False)
        self.assertEqual([3], hasil["halaman_scan"])
        self.assertEqual([], hasil["halaman_ocr"])
        self.assertIn("ocr_info", hasil)
        self.assertFalse(hasil["ocr_info"]["aktif"])
        self.assertTrue(hasil["halaman"][2]["scan"])

    def test_ocr_membaca_halaman_scan(self):
        from tools.extract.pages import read_pages
        tiruan = MesinTiruan()
        ocr.pasang_mesin(tiruan)
        hasil = read_pages("a.pdf", self.pdf, ocr=True)
        self.assertEqual([], hasil["halaman_scan"])
        self.assertEqual([3], hasil["halaman_ocr"])
        h3 = hasil["halaman"][2]
        self.assertTrue(h3["ocr"])
        self.assertFalse(h3["scan"])
        self.assertIn("460", h3["teks"])
        self.assertFalse(hasil["halaman"][0].get("ocr"))
        self.assertIsNone(hasil["skip_reason"])
        self.assertEqual(1, tiruan.dipanggil)

    def test_ocr_gagal_tidak_crash_dan_tetap_scan(self):
        from tools.extract.pages import read_pages
        ocr.pasang_mesin(MesinTiruan(gagal=True))
        hasil = read_pages("a.pdf", self.pdf, ocr=True)
        self.assertEqual([3], hasil["halaman_scan"])
        self.assertEqual([], hasil["halaman_ocr"])
