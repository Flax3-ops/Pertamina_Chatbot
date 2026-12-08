"""T-01 rekap Lampiran C (Rencana-04, kontrak antarmuka brief-04 §2.1-2.2). Data sepenuhnya sintetis.

Test bertanda `expectedFailure` dikunci paket P0 dan dibuat lulus paket R (dekorator dicabut koordinator).
"""
from __future__ import annotations

import inspect
import re
import unittest
from pathlib import Path

from tests.test_amendment_jenis_builder import BASE, _teks
from tools.amendment import rekap
from tools.amendment.builder import build_amendment_docx

BUILDER = Path(__file__).resolve().parents[1] / "tools" / "amendment" / "builder.py"
BANNER = "AMANDEMEN BERNILAI BELUM TERVALIDASI"
KALIMAT_TANPA_REKAP = "rincian sesuai Berita Acara Klarifikasi dan Negosiasi terlampir"
TANDA_TABEL_REKAP = ("SUB TOTAL", "MATERIAL DAN JASA", "PEMBULATAN", "RESIKO & KEUNTUNGAN")

BARIS = [
    {"uraian": "Pekerjaan Persiapan", "material": None, "jasa": 1000000},
    {"uraian": "Pekerjaan Sipil", "material": 2000000, "jasa": 500000},
    {"uraian": "", "material": None, "jasa": None},  # baris kosong diabaikan
]
# material 2.000.000 + jasa 1.500.000 = 3.500.000; risiko 8% = 280.000; total 3.780.000; bulat 3.800.000

# Pola generik data rupiah besar (tanpa memuat angka asli): >= 10 digit, atau format d.ddd.ddd.ddd.
POLA_ANGKA_BESAR = re.compile(r"(?<![\d.])(?:[1-9]\d{9,}|\d{1,3}(?:\.\d{3}){3,})(?![\d.])")
# Pangkat sepuluh murni (batas satuan terbilang) bukan data klien.
POLA_PANGKAT_SEPULUH = re.compile(r"^10+$")


def _angka_besar(teks: str) -> list[str]:
    return [m for m in POLA_ANGKA_BESAR.findall(teks) if not POLA_PANGKAT_SEPULUH.match(m)]


class AntarmukaRekapTest(unittest.TestCase):
    def test_signature(self):
        sig = inspect.signature(rekap.hitung_rekap)
        self.assertEqual(["baris", "persen_risiko", "pembulatan", "nilai_baru"], list(sig.parameters))
        self.assertEqual(8.0, sig.parameters["persen_risiko"].default)
        self.assertIsNone(sig.parameters["pembulatan"].default)
        self.assertIsNone(sig.parameters["nilai_baru"].default)


class HitungRekapTest(unittest.TestCase):
    @unittest.expectedFailure
    def test_subtotal_risiko_dan_pembulatan(self):
        h = rekap.hitung_rekap(BARIS)
        self.assertAlmostEqual(2000000, h["subtotal_material"])
        self.assertAlmostEqual(1500000, h["subtotal_jasa"])
        self.assertAlmostEqual(3500000, h["total_material_jasa"])
        self.assertAlmostEqual(280000, h["risiko"])
        self.assertAlmostEqual(8.0, h["persen_risiko"])
        self.assertAlmostEqual(3780000, h["total_sebelum_bulat"])
        self.assertAlmostEqual(3800000, h["pembulatan"])
        self.assertEqual([], h["peringatan"])

    @unittest.expectedFailure
    def test_items_romawi_dan_strip_untuk_kosong(self):
        h = rekap.hitung_rekap(BARIS)
        self.assertEqual([("I", "Pekerjaan Persiapan", "-", "1.000.000,00"),
                          ("II", "Pekerjaan Sipil", "2.000.000,00", "500.000,00")], list(map(tuple, h["items"])))

    @unittest.expectedFailure
    def test_persen_risiko_diubah(self):
        h = rekap.hitung_rekap(BARIS, persen_risiko=10)
        self.assertAlmostEqual(350000, h["risiko"])
        self.assertAlmostEqual(3850000, h["total_sebelum_bulat"])
        self.assertAlmostEqual(3900000, h["pembulatan"])  # naik ke kelipatan 100.000

    @unittest.expectedFailure
    def test_pembulatan_manual_dipakai(self):
        h = rekap.hitung_rekap(BARIS, pembulatan=3790000)
        self.assertAlmostEqual(3790000, h["pembulatan"])
        self.assertAlmostEqual(3780000, h["total_sebelum_bulat"])

    @unittest.expectedFailure
    def test_total_pas_kelipatan_tidak_naik(self):
        h = rekap.hitung_rekap([{"uraian": "Satu", "material": 1000000, "jasa": 250000}], persen_risiko=0)
        self.assertAlmostEqual(1250000, h["pembulatan"])

    @unittest.expectedFailure
    def test_selisih_kecil_tanpa_peringatan(self):
        h = rekap.hitung_rekap(BARIS, nilai_baru=3850000)  # selisih -50.000 <= 100.000
        self.assertAlmostEqual(-50000, h["selisih"])
        self.assertEqual([], h["peringatan"])

    @unittest.expectedFailure
    def test_selisih_besar_memberi_peringatan_bukan_error(self):
        h = rekap.hitung_rekap(BARIS, nilai_baru=4000000)  # selisih -200.000
        self.assertAlmostEqual(-200000, h["selisih"])
        self.assertEqual(1, len(h["peringatan"]))
        self.assertIn("Total rekap berbeda dengan Nilai Pekerjaan Baru", h["peringatan"][0])

    @unittest.expectedFailure
    def test_tanpa_nilai_baru_selisih_kosong(self):
        h = rekap.hitung_rekap(BARIS)
        self.assertIsNone(h.get("selisih"))

    @unittest.expectedFailure
    def test_baris_kosong_semua_mengembalikan_none(self):
        self.assertIsNone(rekap.hitung_rekap([]))
        self.assertIsNone(rekap.hitung_rekap([{"uraian": "", "material": None, "jasa": None},
                                              {"uraian": "  ", "material": None, "jasa": None}]))


class LampiranCTest(unittest.TestCase):
    def _lampiran_c(self, **extra) -> str:
        return _teks(build_amendment_docx({**BASE, "jenis_amandemen": ["nilai"], "nilai_pekerjaan_baru": 3800000,
                                           **extra}))

    @unittest.expectedFailure
    def test_tanpa_rekap_tanpa_tabel(self):
        t = self._lampiran_c()
        self.assertIn("Lampiran C-I", t)
        for tanda in TANDA_TABEL_REKAP:
            self.assertNotIn(tanda, t)

    @unittest.expectedFailure
    def test_tanpa_rekap_kalimat_rujukan_ba(self):
        t = self._lampiran_c()
        self.assertIn(KALIMAT_TANPA_REKAP, t)
        self.assertIn("3.800.000", t)  # total tetap tampil

    @unittest.expectedFailure
    def test_tanpa_rekap_tanpa_banner_merah(self):
        self.assertNotIn(BANNER, self._lampiran_c())

    @unittest.expectedFailure
    def test_baris_kosong_dianggap_tanpa_rekap(self):
        t = self._lampiran_c(rekap_harga=[{"uraian": "", "material": None, "jasa": None}])
        self.assertNotIn("PEMBULATAN", t)
        self.assertIn(KALIMAT_TANPA_REKAP, t)

    @unittest.expectedFailure
    def test_dengan_rekap_tabel_hasil_hitung_dan_tanpa_banner(self):
        t = self._lampiran_c(rekap_harga=BARIS)
        for s in ("Pekerjaan Persiapan", "Pekerjaan Sipil", "SUB TOTAL", "2.000.000,00", "1.500.000,00",
                  "3.500.000,00", "280.000,00", "3.780.000,00", "3.800.000,00"):
            self.assertIn(s, t)
        self.assertNotIn(BANNER, t)
        self.assertNotIn(KALIMAT_TANPA_REKAP, t)

    @unittest.expectedFailure
    def test_persen_risiko_dan_pembulatan_params_dipakai(self):
        t = self._lampiran_c(rekap_harga=BARIS, persen_risiko=10, pembulatan_rekap=3860000)
        self.assertIn("350.000,00", t)
        self.assertIn("3.850.000,00", t)
        self.assertIn("3.860.000,00", t)

    @unittest.expectedFailure
    def test_key_lama_tidak_didukung(self):
        t = self._lampiran_c(rekapitulasi_harga=[("I", "BARIS LAMA UJI", "-", "9.999.999,00")],
                             subtotal_material="1,00", subtotal_jasa="2,00", total_material_jasa="3,00",
                             resiko_keuntungan_8pct="4,00", total_sebelum_bulat="5,00")
        self.assertNotIn("BARIS LAMA UJI", t)
        self.assertNotIn("PEMBULATAN", t)


class BuilderBersihRupiahTest(unittest.TestCase):
    def test_pola_generik_mengenali_angka_besar(self):
        self.assertTrue(_angka_besar("x = 12345600000"))
        self.assertTrue(_angka_besar('"12.345.600.000,00"'))
        self.assertFalse(_angka_besar("bilangan < 1000000000"))
        self.assertFalse(_angka_besar("Rp 123.456,00"))

    @unittest.expectedFailure
    def test_builder_tanpa_literal_rupiah_besar(self):
        temuan = _angka_besar(BUILDER.read_text(encoding="utf-8"))
        self.assertEqual(0, len(temuan), f"{len(temuan)} literal angka besar masih ada di builder.py")


if __name__ == "__main__":
    unittest.main()
