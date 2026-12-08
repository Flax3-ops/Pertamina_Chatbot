"""Test OCR dengan Tesseract sungguhan (kontrak-03 §5.2). Skip bila binary/bahasa tidak ada. Fixture sintetis."""
from __future__ import annotations

import shutil
import subprocess
import unittest

import pymupdf

from tools.extract import engine, ocr, pages
from tools.extract.schema import FieldSpec


def _ada_tesseract() -> bool:
    cmd = shutil.which("tesseract")
    if not cmd:
        return False
    try:
        r = subprocess.run([cmd, "--list-langs"], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False
    return b"eng" in (r.stdout + r.stderr).split()


def _pdf() -> bytes:
    doc = pymupdf.open()
    sumber = pymupdf.open()
    sp = sumber.new_page()
    sp.insert_text((50, 150), "KONTRAK SP-999/PZZ00000/2030-S0", fontsize=26)
    sp.insert_text((50, 250), "460 HARI KALENDER", fontsize=26)
    png = sp.get_pixmap(dpi=200).tobytes("png")
    doc.new_page().insert_text((72, 72), "halaman biasa dengan teks yang cukup panjang", fontsize=12)
    doc.new_page().insert_image(doc[0].rect, stream=png)
    kosong = pymupdf.open()
    kp = kosong.new_page()
    kp.draw_rect(pymupdf.Rect(100, 100, 300, 200), fill=(0.5, 0.5, 0.5))
    doc.new_page().insert_image(doc[0].rect, stream=kp.get_pixmap(dpi=100).tobytes("png"))
    data = doc.tobytes()
    doc.close()
    return data


@unittest.skipUnless(_ada_tesseract(), "Tesseract tidak terpasang")
class TesseractNyataTest(unittest.TestCase):
    def test_baca_halaman_scan(self):
        ocr.pasang_mesin(None)
        h = pages.read_pages("sintetis.pdf", _pdf(), ocr=True)
        self.assertIn(2, h["halaman_ocr"])
        teks = h["halaman"][1]["teks"]
        self.assertIn("KONTRAK", teks)
        self.assertIn("460", teks)
        self.assertIn(3, h["halaman_scan"])
        self.assertNotIn(3, h["halaman_ocr"])

    def test_kandidat_dari_halaman_ocr_perlu_dicek(self):
        h = pages.read_pages("sintetis.pdf", _pdf(), ocr=True)
        spec = FieldSpec("durasi", "Durasi", "hari", "Masa pelaksanaan")
        kand = {"durasi": [{"value": 460, "filename": "sintetis.pdf", "halaman": 2, "kutipan": "460 HARI",
                            "location": "x", "metode": "regex"}]}
        hasil = engine.ekstrak([spec], [h], kand, pakai_llm=False)["fields"]["durasi"]
        self.assertTrue(hasil["perlu_dicek"])


if __name__ == "__main__":
    unittest.main()
