"""N2: template IKN dengan konteks kosong tanpa bawaan nomor/tanggal proyek. N1: urutan seksi romawi."""
from __future__ import annotations

import io
import re
import unittest

from docx import Document

from tools.amendment.builder import build_amendment_docx
from tools.amendment.extractor import extract_context_from_contract
from tools.amendment.lingkup import rapikan_seksi

POLA_NOMOR = re.compile(r"PND\d{6}|SP3MK-\d|\bSP-\d{3}/")
POLA_TANGGAL = re.compile(
    r"\b\d{1,2}\s+(Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember)\s+20\d{2}\b")


def _teks(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    bagian = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            bagian.extend(c.text for c in row.cells)
    return "\n".join(bagian)


class IknBawaanBersihTest(unittest.TestCase):
    def test_docx_ikn_konteks_kosong_tanpa_nomor_dan_tanggal_bawaan(self):
        ctx = extract_context_from_contract({"id": "template_ikn", "project_name": "", "docx": b""})
        teks = _teks(build_amendment_docx(ctx))
        self.assertIsNone(POLA_NOMOR.search(teks))
        # tanggal_amendemen = hari ini (dinamis); selain itu tidak boleh ada tanggal bawaan
        sisa = [m.group(0) for m in POLA_TANGGAL.finditer(teks) if m.group(0) != ctx["tanggal_amendemen"]]
        self.assertEqual(sisa, [])
        self.assertIn("[Nomor Kontrak]", teks)
        self.assertIn("[Tanggal Kontrak]", teks)

    def test_docx_ikn_params_minimal_tanpa_bawaan(self):
        teks = _teks(build_amendment_docx({"project_name": "Proyek IKN Uji"}))
        self.assertIsNone(POLA_NOMOR.search(teks))
        self.assertEqual([m.group(0) for m in POLA_TANGGAL.finditer(teks)], [])
        for ph in ("[Nomor Kontrak]", "[Tanggal SP3MK]", "[MPP hari]", "[Tanggal Berlaku Amendemen]"):
            self.assertIn(ph, teks)

    def test_nilai_dari_request_tetap_dipakai(self):
        teks = _teks(build_amendment_docx({"project_name": "Proyek IKN Uji", "contract_ref": "XX-1/ABC/2000"}))
        self.assertIn("XX-1/ABC/2000", teks)


class UrutanSeksiTest(unittest.TestCase):
    def test_seksi_tanpa_nomor_ditempatkan_sesuai_nomor(self):
        items = [
            {"title": "Pekerjaan Tambah", "sub_items": ["a. Material"]},
            {"title": "I. Persiapan", "sub_items": ["a. x"]},
            {"title": "II. Struktur", "sub_items": ["a. y"]},
            {"title": "III. Arsitektur", "sub_items": ["a. z"]},
            {"title": "IV. Mekanikal", "sub_items": ["a. w"]},
            {"title": "VI. Penutup", "sub_items": ["a. v"]},
        ]
        judul = [it["title"] for it in rapikan_seksi(items)]
        self.assertEqual([j.split(".")[0] for j in judul], ["I", "II", "III", "IV", "V", "VI"])
        self.assertEqual(judul[4], "V. Pekerjaan Tambah")


if __name__ == "__main__":
    unittest.main()
