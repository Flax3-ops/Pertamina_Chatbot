"""Kunci jawaban Tender Banjarmasin (kontrak-02 §2, §11.1 #3, §12 #2). TERKUNCI.

Dokumen klien dibaca dari PERTAMINA_SAMPLE_DIR (di luar repo); di-skip bila tidak ada. Tanpa jaringan/LLM.
Pesan galat hanya memuat persen dan nama field (tanpa nilai klien).
"""
from __future__ import annotations

import unittest
from unittest import mock

from tools.extract import skor

KASUS = "tender-banjarmasin"
TARGET_ADA_SUMBER = 80.0


def _tersedia() -> bool:
    return skor.sample_dir() is not None and skor.muat_kunci(KASUS) is not None


@unittest.skipUnless(_tersedia(), "PERTAMINA_SAMPLE_DIR/kunci tender tidak tersedia")
@unittest.expectedFailure  # hapus saat merge T
class KunciTenderBanjarmasinTest(unittest.TestCase):
    _cache: dict = {}

    def _jalankan(self, jawaban_llm):
        mode = "karangan" if jawaban_llm else "tanpa_llm"
        if mode not in self._cache:
            from api.main import _extract_context_sync
            masukan = skor.muat_masukan(KASUS)
            with mock.patch("tools.extract.llm.complete_json", return_value=jawaban_llm), \
                    mock.patch("tools.tender.extractor._summarize_dp3", return_value=("", "heuristik")):
                type(self)._cache[mode] = _extract_context_sync(dp3_tuples=masukan["dp3_tuples"])
        return self._cache[mode]

    def _periksa(self, hasil):
        kunci = skor.muat_kunci(KASUS)
        fs = hasil["field_status"]
        s = skor.skor_akurasi(fs, kunci)
        pesan = f"ada_sumber={s['ada_sumber']} tanpa_sumber={s['tanpa_sumber']} salah={s['salah']}"
        self.assertGreaterEqual(s["ada_sumber"]["persen"], TARGET_ADA_SUMBER, pesan)
        self.assertEqual(s["tanpa_sumber"]["persen"], 100.0, pesan)
        for key, entry in fs.items():
            if key.startswith("pejabat_") or key == "pengawas_pekerjaan":
                self.assertNotEqual(entry.get("metode"), "llm", key)
        return s

    def test_akurasi_tanpa_llm(self):
        hasil = self._jalankan(None)
        self._periksa(hasil)
        self.assertFalse([k for k, v in hasil["field_status"].items() if v.get("metode") == "llm"])

    def test_kutipan_karangan_ditolak(self):
        karangan = {"fields": {k: {"nilai": "Nilai Karangan 999", "kutipan": "kutipan ini tidak ada di dokumen manapun",
                                   "berkas": "tidak-ada.pdf", "halaman": 1}
                               for k in skor.muat_kunci(KASUS)["field"]}}
        dasar = self._periksa(self._jalankan(None))
        hasil = self._jalankan(karangan)
        s = self._periksa(hasil)
        self.assertGreaterEqual(s["ada_sumber"]["benar"], dasar["ada_sumber"]["benar"])
        self.assertFalse([k for k, v in hasil["field_status"].items() if v.get("metode") == "llm"])


if __name__ == "__main__":
    unittest.main()
