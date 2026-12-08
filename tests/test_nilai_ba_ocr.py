"""`nilai_pekerjaan_baru` dari teks BA negosiasi hasil OCR (Rencana-04, brief-04 §2.4). Angka sintetis.

Teks OCR ditiru dengan PDF teks (mesin OCR tidak ada di Windows). Variasi yang sudah lulus tidak diberi dekorator;
variasi rusak yang belum tertangkap regex dikunci `expectedFailure` dan dibuat lulus paket N.
"""
from __future__ import annotations

import unittest
from unittest import mock

from tests.fixtures.t3 import sintetis as S
from tools.amendment import autofill
from tools.extract.schema import STATUS_DITEMUKAN, STATUS_KOSONG


def _hasil(nama: str, raw: bytes, llm=None) -> dict:
    with mock.patch("tools.extract.llm.complete_json", return_value=llm):
        return autofill.autofill_amandemen(None, None, [(nama, raw)], pakai_llm=llm is not None)


class _Dasar:
    def cek(self, kunci_variasi: str):
        h = _hasil(S.NAMA_BA_NEGOSIASI, S.pdf_ba_negosiasi(S.VARIASI_NILAI_OCR[kunci_variasi]))
        f = h["field_status"]["nilai_pekerjaan_baru"]
        self.assertEqual(STATUS_DITEMUKAN, f["status"])
        self.assertEqual(S.NILAI_BA_SINTETIS, f["value"])
        self.assertTrue(f["perlu_dicek"])
        self.assertNotEqual("llm", f.get("metode"))
        self.assertEqual(S.NAMA_BA_NEGOSIASI, f["source"]["filename"])


class NilaiBaOcrTest(_Dasar, unittest.TestCase):
    # variasi yang sudah tertangkap regex saat ini: tanpa dekorator
    def test_rp_koma_strip(self):
        self.cek("titik_koma_strip")

    def test_rp_menempel_angka(self):
        self.cek("rp_menempel")

    def test_rp_dan_angka_beda_baris(self):
        self.cek("rp_baris_baru")

    # variasi rusak yang belum tertangkap: dikunci untuk paket N
    @unittest.expectedFailure
    def test_rp_titik_dan_pemisah_spasi(self):
        self.cek("rp_titik_spasi")

    @unittest.expectedFailure
    def test_spasi_setelah_titik_pemisah(self):
        self.cek("spasi_setelah_titik")


class NilaiBaTetapAmanTest(unittest.TestCase):
    """Pagar yang harus tetap berlaku setelah regex disetel (tanpa dekorator)."""

    def test_surat_vendor_bukan_sumber_nilai(self):
        teks = S.teks_ba("Rp 12.345.600.000,-").replace("BERITA ACARA KLARIFIKASI DAN NEGOSIASI",
                                                        "Surat Permohonan Amendemen")
        h = _hasil("Surat Permohonan Vendor.pdf", S.pdf_halaman([teks]))
        self.assertEqual(STATUS_KOSONG, h["field_status"]["nilai_pekerjaan_baru"]["status"])

    def test_llm_tidak_dipakai_untuk_nilai_baru(self):
        jawaban = {"fields": {"nilai_pekerjaan_baru": {"nilai": 1, "kutipan": "x", "berkas": "x.pdf", "halaman": 1}}}
        h = _hasil(S.NAMA_BA_NEGOSIASI, S.pdf_ba_negosiasi("Rp 12.345.600.000,-"), llm=jawaban)
        self.assertNotEqual(1, h["field_status"]["nilai_pekerjaan_baru"]["value"])
        self.assertNotIn("nilai_pekerjaan_baru", h["llm"]["diterima"])


if __name__ == "__main__":
    unittest.main()
