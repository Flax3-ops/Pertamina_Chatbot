"""Test logika OCR dengan mesin tiruan (kontrak-03 §5.2, paket O). Tanpa Tesseract, tanpa jaringan."""
from __future__ import annotations

import unittest
from unittest import mock

import config
from tests.test_ocr_kontrak import MesinTiruan, TEKS_PALSU, buat_pdf_scan
from tools.amendment import autofill
from tools.extract import engine, ocr, pages
from tools.extract.ocr import HasilOcr, OcrGagal, TesseractMesin
from tools.extract.schema import FieldSpec
from tools.tender import doc_text

TEKS = "halaman berisi teks biasa yang cukup panjang untuk lolos"


def _pdf(n_scan: int, kosong: int = 0) -> bytes:
    return buat_pdf_scan([TEKS] + [("scan", TEKS_PALSU)] * n_scan + [None] * kosong)


class OcrPagesTest(unittest.TestCase):
    def tearDown(self):
        ocr.pasang_mesin(None)

    def test_batas_halaman(self):
        ocr.pasang_mesin(MesinTiruan())
        with mock.patch.object(config, "OCR_MAX_PAGES", 2):
            h = pages.read_pages("a.pdf", _pdf(3), ocr=True)
        self.assertEqual([2, 3], h["halaman_ocr"])
        self.assertEqual([4], h["halaman_scan"])
        self.assertEqual([{"halaman": 4, "alasan": "melewati OCR_MAX_PAGES"}], h["ocr_info"]["dilewati"])
        self.assertIsNone(h["skip_reason"])

    def test_batas_waktu_total(self):
        ocr.pasang_mesin(MesinTiruan())
        jam = iter([0.0, 1.0, 400.0, 400.0, 400.0])
        with mock.patch.object(pages.time, "monotonic", side_effect=lambda: next(jam)):
            h = pages.read_pages("a.pdf", _pdf(2), ocr=True)
        self.assertEqual([2], h["halaman_ocr"])
        self.assertEqual([3], h["halaman_scan"])
        self.assertIn("OCR_TOTAL_TIMEOUT", h["ocr_info"]["dilewati"][0]["alasan"])

    def test_gagal_keyakinan_dan_teks_pendek(self):
        for mesin in (MesinTiruan(gagal=True), MesinTiruan(keyakinan=5.0), MesinTiruan(teks="ab"),):
            ocr.pasang_mesin(mesin)
            h = pages.read_pages("a.pdf", _pdf(1), ocr=True)
            self.assertEqual([2], h["halaman_scan"])
            self.assertEqual([], h["halaman_ocr"])
            self.assertEqual(1, len(h["ocr_info"]["dilewati"]))

    def test_keyakinan_none_diterima(self):
        ocr.pasang_mesin(MesinTiruan(keyakinan=None))
        h = pages.read_pages("a.pdf", _pdf(1), ocr=True)
        self.assertEqual([2], h["halaman_ocr"])
        self.assertIsNone(h["halaman"][1]["keyakinan"])

    def test_nonaktif_identik_tahap_1(self):
        ocr.pasang_mesin(MesinTiruan())
        pdf = _pdf(1, kosong=1)
        manual = pages.read_pages("a.pdf", pdf, ocr=False)
        with mock.patch.object(config, "OCR_ENABLED", False):
            otomatis = pages.read_pages("a.pdf", pdf)
        self.assertEqual(manual, otomatis)
        self.assertEqual([2, 3], manual["halaman_scan"])
        self.assertEqual([], manual["halaman_ocr"])
        self.assertFalse(manual["ocr_info"]["aktif"])
        self.assertTrue(all(h["ocr"] is False and h["keyakinan"] is None for h in manual["halaman"]))

    def test_skip_reason_semua_atau_sebagian(self):
        ocr.pasang_mesin(MesinTiruan(gagal=True))
        semua = pages.read_pages("a.pdf", buat_pdf_scan([("scan", TEKS_PALSU)]), ocr=True)
        self.assertEqual(doc_text.REASON_PDF_SCAN, semua["skip_reason"])
        sebagian = pages.read_pages("a.pdf", _pdf(1), ocr=True)
        self.assertIsNone(sebagian["skip_reason"])

    def test_tanpa_mesin_sama_dengan_tahap_1(self):
        class Mati(MesinTiruan):
            def tersedia(self):
                return False
        ocr.pasang_mesin(Mati())
        h = pages.read_pages("a.pdf", _pdf(1), ocr=True)
        self.assertEqual([2], h["halaman_scan"])
        self.assertFalse(h["ocr_info"]["aktif"])
        self.assertTrue(h["ocr_info"]["alasan"])


class OcrEngineTest(unittest.TestCase):
    SPEC = FieldSpec("durasi", "Durasi", "hari", "Masa pelaksanaan")

    def _hasil(self, halaman_ocr):
        dok = [{"filename": "a.pdf", "halaman": [], "halaman_ocr": halaman_ocr}]
        kand = {"durasi": [{"value": 460, "filename": "a.pdf", "halaman": 3, "kutipan": "460 HARI",
                            "location": "x", "metode": "regex", "catatan": "lama"}]}
        return engine.ekstrak([self.SPEC], dok, kand, pakai_llm=False)["fields"]["durasi"]

    def test_kandidat_halaman_ocr_perlu_dicek(self):
        h = self._hasil([3])
        self.assertTrue(h["perlu_dicek"])
        self.assertIn("OCR halaman 3", h["catatan"])
        self.assertIn("lama", h["catatan"])
        self.assertEqual("ditemukan", h["status"])
        self.assertEqual("regex", h["metode"])

    def test_kandidat_non_ocr_tidak_berubah(self):
        h = self._hasil([4])
        self.assertFalse(h["perlu_dicek"])
        self.assertNotIn("OCR", h["catatan"])


class OcrAutofillTest(unittest.TestCase):
    def tearDown(self):
        ocr.pasang_mesin(None)

    def test_isu_dan_dokumen(self):
        class DuaLaluGagal(MesinTiruan):
            def baca_gambar(self, png, *, bahasa, timeout):
                self.gagal = self.dipanggil >= 2
                return super().baca_gambar(png, bahasa=bahasa, timeout=timeout)

        ocr.pasang_mesin(DuaLaluGagal())
        pdf = buat_pdf_scan([TEKS, ("scan", TEKS_PALSU), ("scan", TEKS_PALSU), None])
        hasil = autofill.autofill_amandemen(None, None, [("dasar.pdf", pdf)], pakai_llm=False)
        self.assertIn("dasar.pdf halaman 2–3 dibaca dengan OCR; mohon dicek.", hasil["issues"])
        self.assertIn("dasar.pdf halaman 4 berupa scan; perlu dibaca manual.", hasil["issues"])
        d = hasil["dokumen"][0]
        self.assertEqual([2, 3], d["halaman_ocr"])
        self.assertEqual([4], d["halaman_scan"])


class TesseractMesinTest(unittest.TestCase):
    TSV = (b"level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
           b"1\t1\t0\t0\t0\t0\t0\t0\t10\t10\t-1\t\n"
           b"5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t90.0\tKONTRAK\n"
           b"5\t1\t1\t1\t1\t2\t0\t0\t1\t1\t70.0\tNOMOR\n"
           b"5\t1\t1\t1\t2\t1\t0\t0\t1\t1\t80.0\t460\n"
           b"5\t1\t1\t1\t2\t2\t0\t0\t1\t1\t-1\t \n")

    def test_tersedia_false_tanpa_binary(self):
        with mock.patch.object(config, "TESSERACT_CMD", ""), mock.patch("shutil.which", return_value=None):
            self.assertFalse(TesseractMesin().tersedia())

    def test_tersedia_cek_bahasa(self):
        out = mock.Mock(returncode=0, stdout=b"List of available languages (2):\neng\nind\n", stderr=b"")
        with mock.patch.object(config, "TESSERACT_CMD", "tess"), mock.patch.object(config, "OCR_LANG", "ind+eng"), \
                mock.patch("subprocess.run", return_value=out) as run:
            m = TesseractMesin()
            self.assertTrue(m.tersedia())
            self.assertTrue(m.tersedia())
        self.assertEqual(1, run.call_count)
        with mock.patch.object(config, "TESSERACT_CMD", "tess"), mock.patch.object(config, "OCR_LANG", "ind+fra"), \
                mock.patch("subprocess.run", return_value=out):
            self.assertFalse(TesseractMesin().tersedia())

    def test_baca_gambar_subprocess(self):
        out = mock.Mock(returncode=0, stdout=self.TSV, stderr=b"")
        with mock.patch.object(config, "TESSERACT_CMD", "tess"), mock.patch("subprocess.run", return_value=out) as run:
            h = TesseractMesin().baca_gambar(b"png", bahasa="ind+eng", timeout=5)
        self.assertEqual("KONTRAK NOMOR\n460", h.teks)
        self.assertAlmostEqual(80.0, h.keyakinan)
        args, kw = run.call_args
        self.assertIsInstance(args[0], list)
        self.assertEqual(["tess", "stdin", "stdout", "-l", "ind+eng", "--psm", "3", "tsv"], args[0])
        self.assertFalse(kw.get("shell", False))
        self.assertEqual(b"png", kw["input"])
        self.assertEqual("1", kw["env"]["OMP_THREAD_LIMIT"])

    def test_baca_gambar_galat(self):
        import subprocess
        with mock.patch.object(config, "TESSERACT_CMD", "tess"):
            with mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("tess", 1)):
                with self.assertRaises(OcrGagal):
                    TesseractMesin().baca_gambar(b"x", bahasa="eng", timeout=1)
            with mock.patch("subprocess.run", return_value=mock.Mock(returncode=1, stdout=b"", stderr=b"")):
                with self.assertRaises(OcrGagal):
                    TesseractMesin().baca_gambar(b"x", bahasa="eng", timeout=1)
            with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0, stdout=b"sampah", stderr=b"")):
                with self.assertRaises(OcrGagal):
                    TesseractMesin().baca_gambar(b"x", bahasa="eng", timeout=1)


if __name__ == "__main__":
    unittest.main()
