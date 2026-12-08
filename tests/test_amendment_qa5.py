"""Perbaikan bug QA putaran 5 amandemen (semua data sintetis)."""
from __future__ import annotations

import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from docx import Document
from fastapi.testclient import TestClient

from api.main import app
from tools.amendment import lingkup
from tools.amendment.builder import build_amendment_docx
from tools.extract.engine import gabung_kandidat
from tools.extract.schema import STATUS_DITEMUKAN, STATUS_KONFLIK, FieldSpec


def _teks_docx(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    bagian = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for row in t.rows:
            bagian.extend(c.text for c in row.cells)
    return chr(10).join(bagian)


BODY = {
    "project_name": "Pemeliharaan Tangki Contoh Utara", "jenis_amandemen": ["nilai", "lingkup"],
    "nilai_pekerjaan_baru": 3000000,
    "scope_items": [{"title": "I. PEKERJAAN SINTETIS ALFA", "sub_items": [{"title": "a. Butir uji unik sintetis", "bullets": []}]}],
    "rekap_harga": [{"uraian": "Uraian Rekap Sintetis", "material": 1000000, "jasa": 2000000}],
    "persen_risiko": 8, "pembulatan_rekap": 3300000,
}


class ApiGenerateTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def _generate(self, body, save_error=None):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("api.amendment.OUTPUT_DIR", Path(tmp)),                 mock.patch("api.amendment.AmendmentArchive.save",
                           side_effect=save_error or RuntimeError("postgresql://user:rahasia@host/db")):
            r = self.client.post("/api/amendment/generate", json=body)
            teks = _teks_docx((Path(tmp) / r.json()["filename"]).read_bytes()) if r.status_code == 200 else ""
        return r, teks

    def test_scope_items_dan_rekap_sampai_ke_dokumen(self):
        r, teks = self._generate(BODY)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn("Butir uji unik sintetis", teks)
        self.assertIn("PEKERJAAN SINTETIS ALFA", teks)
        self.assertNotIn("[Rincian lingkup pekerjaan belum diisi]", teks)
        self.assertIn("Uraian Rekap Sintetis", teks)

    def test_scope_items_bentuk_salah_ditolak(self):
        r = self.client.post("/api/amendment/generate", json={**BODY, "scope_items": [{"title": 5}]})
        self.assertEqual(r.status_code, 422)
        r = self.client.post("/api/amendment/generate", json={**BODY, "scope_items": [{"sub_items": "x"}]})
        self.assertEqual(r.status_code, 422)

    def test_gagal_arsip_beri_peringatan_dan_id_null(self):
        with self.assertLogs("api.amendment", level="WARNING") as log:
            r, teks = self._generate(BODY)
        j = r.json()
        self.assertEqual(j["status"], "success")
        self.assertIsNone(j["amendment_id"])
        self.assertIn("Draf tidak tersimpan di arsip", j["peringatan"])
        self.assertTrue(teks)
        self.assertNotIn("rahasia", " ".join(log.output))

    def test_arsip_sukses_tanpa_peringatan_arsip(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch("api.amendment.OUTPUT_DIR", Path(tmp)),                 mock.patch("api.amendment.AmendmentArchive.save", return_value=("id-1", "a.docx")):
            j = self.client.post("/api/amendment/generate", json=BODY).json()
        self.assertEqual(j["amendment_id"], "id-1")
        self.assertNotIn("tidak tersimpan", j["peringatan"] or "")


class TemplateIknTanpaNomorBawaanTest(unittest.TestCase):
    def test_mode_ikn_memakai_placeholder(self):
        teks = _teks_docx(build_amendment_docx({"project_name": "Proyek Sintetis IKN"}))
        for istilah in ("10150.S", "NR-794", "NR-950", "951/PND95C000"):
            self.assertNotIn(istilah, teks)
        self.assertIn("[Dasar dokumen amandemen belum diisi]", teks)


class KonflikTeksTerpotongTest(unittest.TestCase):
    SPEC = FieldSpec("project_name", "Nama Pekerjaan", "teks", "uji")
    PENUH = "Pembangunan Fasilitas Sintetis Terminal Contoh Kabupaten Penajam Paser Utara"

    def _kand(self, nilai, peringkat, nama):
        return {"value": nilai, "filename": nama, "peringkat": peringkat, "peran": "x", "halaman": 1, "metode": "regex"}

    def test_prefiks_terpotong_bukan_konflik_dan_pilih_lengkap(self):
        k = [self._kand(self.PENUH[:-1], -1, "nd.pdf"), self._kand(self.PENUH, 0, "induk.pdf")]
        hasil = gabung_kandidat(self.SPEC, k, [])
        self.assertEqual(hasil["status"], STATUS_DITEMUKAN)
        self.assertEqual(hasil["value"], self.PENUH)
        self.assertEqual(hasil["konflik"], [])

    def test_nilai_beda_sungguhan_tetap_konflik(self):
        k = [self._kand(self.PENUH, 0, "a.pdf"), self._kand("Pekerjaan Lain Sama Sekali Berbeda Sintetis", 0, "b.pdf")]
        self.assertEqual(gabung_kandidat(self.SPEC, k, [])["status"], STATUS_KONFLIK)


class RapikanSeksiTest(unittest.TestCase):
    def test_duplikat_digabung_dan_nomor_tidak_berulang(self):
        items = [{"title": "Pekerjaan Tambah", "sub_items": [{"title": "a. x", "bullets": []}]},
                 {"title": "I. PEKERJAAN PERSIAPAN", "sub_items": []},
                 {"title": "III. PEKERJAAN SIPIL", "sub_items": []},
                 {"title": "I. Pekerjaan Tambah", "sub_items": [{"title": "b. y", "bullets": []}]}]
        hasil = lingkup.rapikan_seksi(items)
        judul = [h["title"] for h in hasil]
        self.assertEqual(judul, ["II. Pekerjaan Tambah", "I. PEKERJAAN PERSIAPAN", "III. PEKERJAAN SIPIL"])
        self.assertEqual(len(hasil[0]["sub_items"]), 2)

    def test_tanpa_nomor_urut_romawi(self):
        hasil = lingkup.rapikan_seksi([{"title": "Alfa", "sub_items": []}, {"title": "Beta", "sub_items": []}])
        self.assertEqual([h["title"] for h in hasil], ["I. Alfa", "II. Beta"])

    def test_nomor_sumber_dipakai(self):
        hasil = lingkup.rapikan_seksi([{"title": "VIII. A", "sub_items": []}, {"title": "IX. B", "sub_items": []}])
        self.assertEqual([h["title"] for h in hasil], ["VIII. A", "IX. B"])


if __name__ == "__main__":
    unittest.main()
