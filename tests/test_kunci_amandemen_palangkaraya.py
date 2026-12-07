"""Kunci jawaban Amandemen waktu Palangkaraya (kontrak-02 §2, §11.1 #4, §12 #3 dan #5). TERKUNCI.

Masukan: Nota Dinas + halaman 7-15 berkas gabungan (kontrak induk), dipotong di memori. Halaman jawaban (1-5) dan
scan (16-25) tidak pernah masuk. Di-skip bila PERTAMINA_SAMPLE_DIR tidak ada. Tanpa jaringan/LLM.
"""
from __future__ import annotations

import io
import unittest
from unittest import mock

from tools.extract import skor

KASUS = "amandemen-palangkaraya"
TARGET_ADA_SUMBER = 85.0
FIELD_WAKTU = ("mpl_hari", "mpp_hari", "mpl_tanggal", "mpa_tanggal", "tanggal_berlaku_amendemen",
               "tanggal_akhir_kontrak")


def _tersedia() -> bool:
    return skor.sample_dir() is not None and skor.muat_kunci(KASUS) is not None


@unittest.skipUnless(_tersedia(), "PERTAMINA_SAMPLE_DIR/kunci amandemen tidak tersedia")
@unittest.expectedFailure  # hapus saat merge W dan B
class KunciAmandemenPalangkarayaTest(unittest.TestCase):
    _cache: dict = {}

    def _autofill(self):
        if "hasil" not in self._cache:
            from tools.amendment.autofill import autofill_amandemen
            masukan = skor.muat_masukan(KASUS)
            with mock.patch("tools.extract.llm.complete_json", return_value=None):
                type(self)._cache["hasil"] = autofill_amandemen(None, masukan["kontrak_file"], masukan["dasar_files"],
                                                               pakai_llm=False)
        return self._cache["hasil"]

    def test_akurasi_tanpa_llm(self):
        hasil = self._autofill()
        s = skor.skor_akurasi(hasil["field_status"], skor.muat_kunci(KASUS))
        pesan = f"ada_sumber={s['ada_sumber']} tanpa_sumber={s['tanpa_sumber']} salah={s['salah']}"
        self.assertGreaterEqual(s["ada_sumber"]["persen"], TARGET_ADA_SUMBER, pesan)
        self.assertEqual(s["tanpa_sumber"]["persen"], 100.0, pesan)
        for key in FIELD_WAKTU:
            self.assertTrue(s["detail"][key]["benar"], key)
        self.assertEqual(hasil["jenis_amandemen"]["nilai"], ["waktu"])
        self.assertIsNone(hasil["peringatan"])
        self.assertTrue(hasil["field_status"]["company_rep_title"]["perlu_dicek"])

    def test_docx_amandemen_waktu(self):
        import docx
        from tools.amendment.builder import build_amendment_docx
        hasil = self._autofill()
        params = {k: v for k, v in hasil["context"].items() if v not in (None, "", [])}
        params.setdefault("project_name", "[Nama Pekerjaan]")
        params["jenis_amandemen"] = ["waktu"]
        doc = docx.Document(io.BytesIO(build_amendment_docx(params)))
        teks = "\n".join(p.text for p in doc.paragraphs)
        teks += "\n" + "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
        kunci = skor.muat_kunci(KASUS)
        hilang = [s for s in kunci["docx_wajib_ada"] if s not in teks]
        terlarang = [s for s in kunci["docx_wajib_tidak_ada"] if s in teks]
        self.assertFalse(hilang, f"{len(hilang)} teks wajib tidak ada")
        self.assertFalse(terlarang, f"teks terlarang ada: {terlarang}")
        for huruf in ("l.", "m.", "n."):
            self.assertTrue(any(line.strip().startswith(huruf) for line in teks.splitlines()), huruf)


if __name__ == "__main__":
    unittest.main()
