"""Kunci jawaban kasus B: Amendemen II, waktu + nilai + lingkup (QA amandemen 8 Des 2026, bug 1-3).

Masukan: kontrak induk scan penuh + Nota Dinas + salinan amendemen sebelumnya + surat vendor. Kunci dan dokumen ada
di luar repo (PERTAMINA_SAMPLE_DIR); di-skip bila tidak ada. Tanpa jaringan/LLM. Field waktu diturunkan dari tanggal SP3MK dan
Amendemen I berteks (tanpa OCR kontrak induk).
"""
from __future__ import annotations

import unittest
from unittest import mock

from tools.extract import skor

KASUS = "amandemen-ikn-ii"
FIELD_DIUJI = ("contract_ref", "contract_date", "amendment_level", "jenis_amandemen", "mpl_awal_hari",
               "tambahan_hari", "mpl_hari", "dasar_dokumen", "huruf_awal_dasar")


def _tersedia() -> bool:
    return skor.sample_dir() is not None and skor.muat_kunci(KASUS) is not None and skor.muat_masukan(KASUS) is not None


@unittest.skipUnless(_tersedia(), "PERTAMINA_SAMPLE_DIR/kunci amandemen IKN II tidak tersedia")
class KunciAmandemenIknIiTest(unittest.TestCase):
    _cache: dict = {}

    def _autofill(self):
        if "hasil" not in self._cache:
            from tools.amendment.autofill import autofill_amandemen
            masukan = skor.muat_masukan(KASUS)
            with mock.patch("tools.extract.llm.complete_json", return_value=None):
                type(self)._cache["hasil"] = autofill_amandemen(None, masukan["kontrak_file"], masukan["dasar_files"],
                                                               pakai_llm=False)
        return self._cache["hasil"]

    def test_tingkat_amendemen_ii(self):
        info = self._autofill()["amendment_level"]
        self.assertEqual(info["tingkat"], 2)
        self.assertEqual(info["label"], "Amendemen II")

    def test_jenis_waktu_dan_nilai_serta_peringatan(self):
        hasil = self._autofill()
        jenis = hasil["jenis_amandemen"]["nilai"]
        self.assertIn("waktu", jenis)
        self.assertIn("nilai", jenis)
        self.assertTrue(hasil["peringatan"])

    def test_mpl_awal_dari_kolom_amendemen_sebelumnya(self):
        fs = self._autofill()["field_status"]
        self.assertEqual(fs["mpl_awal_hari"]["value"], 539)
        self.assertEqual(fs["tambahan_hari"]["value"], 210)
        self.assertEqual(fs["mpl_hari"]["value"], 749)
        self.assertEqual(fs["mpl_hari"]["status"], "ditemukan")  # bukan konflik 575 vs 749

    def test_field_bersumber_teks_sesuai_kunci(self):
        s = skor.skor_akurasi(self._autofill()["field_status"], skor.muat_kunci(KASUS))
        for key in FIELD_DIUJI:
            self.assertTrue(s["detail"][key]["benar"], key)

    def test_akurasi_tanpa_llm_minimal_85_persen(self):
        s = skor.skor_akurasi(self._autofill()["field_status"], skor.muat_kunci(KASUS))
        self.assertGreaterEqual(s["ada_sumber"]["persen"], 85.0, s["salah"])
        self.assertEqual(s["ada_sumber"]["benar"], 15, s["salah"])  # tercapai: semua field pasti dari teks

    def test_field_waktu_dan_kontraktor_tanpa_llm(self):
        fs = self._autofill()["field_status"]
        self.assertEqual(fs["tanggal_mulai_pekerjaan"]["value"], "14 Maret 2024")
        self.assertTrue(fs["tanggal_mulai_pekerjaan"]["perlu_dicek"])  # diturunkan dari tanggal SP3MK
        self.assertEqual(fs["contractor_name"]["value"], "PT PGAS Solution")
        for key in ("mpa_hari", "mpp_hari", "masa_pemeliharaan_hari", "durasi_kontrak_hari", "mpl_tanggal",
                    "mpa_tanggal", "tanggal_berlaku_amendemen", "tanggal_akhir_kontrak"):
            self.assertNotEqual(fs[key]["status"], "tidak ditemukan", key)

    def test_nilai_baru_tidak_dari_llm_atau_surat_vendor(self):
        masukan = skor.muat_masukan(KASUS)
        from tools.amendment.autofill import autofill_amandemen
        jawaban = {"fields": {"nilai_pekerjaan_baru": {"nilai": 1, "kutipan": "Total Material dan Jasa",
                                                       "berkas": "x.pdf", "halaman": 1}}}
        with mock.patch("tools.extract.llm.complete_json", return_value=jawaban):
            h = autofill_amandemen(None, masukan["kontrak_file"], masukan["dasar_files"], pakai_llm=True)
        nb = h["field_status"]["nilai_pekerjaan_baru"]
        self.assertNotEqual(nb.get("metode"), "llm")
        self.assertNotIn("nilai_pekerjaan_baru", h["llm"]["diterima"])
        self.assertNotEqual(nb["value"], 1)

    def test_halaman_scan_ditandai_tanpa_crash(self):
        hasil = self._autofill()
        induk = next(d for d in hasil["dokumen"] if d["peran"] == "kontrak_induk")
        self.assertFalse(induk["terbaca"])
        self.assertTrue(any("scan" in isu and "perlu dibaca manual" in isu for isu in hasil["issues"]))


if __name__ == "__main__":
    unittest.main()
