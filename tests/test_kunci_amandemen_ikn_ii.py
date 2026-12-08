"""Kunci jawaban kasus B: Amendemen II, waktu + nilai + lingkup (QA amandemen 8 Des 2026, bug 1-3).

Masukan: kontrak induk scan penuh + Nota Dinas + salinan amendemen sebelumnya + surat vendor. Kunci dan dokumen ada
di luar repo (PERTAMINA_SAMPLE_DIR); di-skip bila tidak ada. Tanpa jaringan/LLM. Field waktu diturunkan dari tanggal SP3MK dan
Amendemen I berteks (tanpa OCR kontrak induk).
"""
from __future__ import annotations

import re
import shutil
import unittest
from pathlib import Path
from unittest import mock

from tools.extract import skor
from tools.extract.schema import STATUS_DITEMUKAN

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
        # keputusan pemilik: tanpa banner "belum tervalidasi / jangan dipakai"; peringatan hanya selisih rekap
        self.assertNotIn("kontrak sungguhan", (hasil["peringatan"] or "").lower())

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
        if shutil.which("tesseract"):
            # dengan OCR aktif halaman scan dibaca: tidak crash, ditandai sebagai hasil OCR (perlu dicek)
            self.assertTrue(induk["terbaca"])
            self.assertTrue(induk["halaman_ocr"])
        else:
            # tanpa OCR halaman scan hanya ditandai agar dibaca manual
            self.assertFalse(induk["terbaca"])
            self.assertTrue(any("scan" in isu and "perlu dibaca manual" in isu for isu in hasil["issues"]))


# ---------------------------------------------------------------------------
# Rencana-04 (T-01 & lingkup B-II): kunci `scope_items` dan `nilai_pekerjaan_baru`
# ---------------------------------------------------------------------------
BA_NEGOSIASI = Path("contoh-dokumen") / "103. Amendemen Pembangunan DPPU IKN" / "Dokumen Pendukung" / (
    "06. BA Klarifikasi dan Negosiasi Amandemen Waktu & Biaya.pdf")
MIN_BUTIR_COCOK = 34


def _judul(teks: str) -> str:
    """Judul butir tanpa awalan huruf/romawi/poin ('a. ', 'VIII. ', '- ') dan dinormalkan."""
    return skor._normalisasi(re.sub(r"^\s*(?:[a-z]|[ivx]+|-)\.?\s+", "", str(teks), flags=re.I))


def _butir(scope_items) -> list[str]:
    """Daftar judul butir tingkat sub (a, b, ...) dari struktur `scope_items`."""
    hasil = []
    for it in scope_items or []:
        for sub in (it.get("sub_items", []) if isinstance(it, dict) else []):
            hasil.append(_judul(sub.get("title", "") if isinstance(sub, dict) else sub))
    return hasil


def skor_scope_items(harap, dapat) -> tuple[int, int]:
    """(cocok, total) butir kunci yang muncul (sama, atau salah satunya memuat yang lain) di hasil."""
    hasil = [x for x in _butir(dapat) if x]
    kunci = [x for x in _butir(harap) if x]
    cocok = sum(1 for k in kunci if any(k == h or k in h or h in k for h in hasil))
    return cocok, len(kunci)


def _kunci_lingkup() -> bool:
    k = skor.muat_kunci(KASUS)
    return bool(k and "scope_items" in k.get("field", {}))


@unittest.skipUnless(_kunci_lingkup(), "kunci scope_items amandemen IKN II tidak tersedia")
class KunciScopeItemsBentukTest(unittest.TestCase):
    """Tanpa OCR: memastikan kunci sendiri utuh dan pembanding skor bekerja (skor kunci vs dirinya = penuh)."""

    def test_kunci_memuat_40_butir_dan_nilai_baru(self):
        field = skor.muat_kunci(KASUS)["field"]
        self.assertEqual(40, len(_butir(field["scope_items"]["nilai"])))
        self.assertGreater(field["nilai_pekerjaan_baru"]["nilai"], 0)
        self.assertEqual("ba_negosiasi", field["nilai_pekerjaan_baru"]["sumber_peran"])

    def test_skor_kunci_terhadap_dirinya_penuh(self):
        harap = skor.muat_kunci(KASUS)["field"]["scope_items"]["nilai"]
        self.assertEqual((40, 40), skor_scope_items(harap, harap))
        self.assertEqual(0, skor_scope_items(harap, [])[0])


@unittest.skipUnless(_tersedia() and _kunci_lingkup() and shutil.which("tesseract"),
                     "butuh PERTAMINA_SAMPLE_DIR, kunci scope_items, dan Tesseract (jalankan di Docker)")
class KunciLingkupDanNilaiBaOcrTest(unittest.TestCase):
    """BA negosiasi berupa scan -> wajib OCR. Tanpa LLM, tanpa jaringan."""
    _cache: dict = {}

    def _autofill(self):
        if "hasil" not in self._cache:
            from tools.amendment.autofill import autofill_amandemen
            masukan = skor.muat_masukan(KASUS)
            ba = skor.sample_dir() / BA_NEGOSIASI
            dasar = masukan["dasar_files"] + ([(ba.name, ba.read_bytes())] if ba.is_file() else [])
            with mock.patch("tools.extract.llm.complete_json", return_value=None):
                type(self)._cache["hasil"] = autofill_amandemen(None, masukan["kontrak_file"], dasar, pakai_llm=False)
        return self._cache["hasil"]

    def test_scope_items_minimal_34_dari_40(self):
        f = self._autofill()["field_status"].get("scope_items")
        self.assertIsNotNone(f)
        self.assertEqual(STATUS_DITEMUKAN, f["status"])
        self.assertTrue(f["perlu_dicek"])
        cocok, total = skor_scope_items(skor.muat_kunci(KASUS)["field"]["scope_items"]["nilai"], f["value"])
        self.assertEqual(40, total)
        self.assertGreaterEqual(cocok, MIN_BUTIR_COCOK, f"{cocok}/{total} butir cocok")

    def test_nilai_pekerjaan_baru_benar_dari_ba_negosiasi(self):
        hasil = self._autofill()
        f = hasil["field_status"]["nilai_pekerjaan_baru"]
        spec = skor.muat_kunci(KASUS)["field"]["nilai_pekerjaan_baru"]
        self.assertTrue(skor.nilai_sama("uang", spec["nilai"], f["value"]), "nilai tidak sama dengan kunci")
        self.assertTrue(f["perlu_dicek"])
        self.assertNotEqual("llm", f.get("metode"))
        peran = {d["filename"]: d["peran"] for d in hasil["dokumen"]}
        self.assertEqual(spec["sumber_peran"], peran.get(f["source"]["filename"]))


if __name__ == "__main__":
    unittest.main()
