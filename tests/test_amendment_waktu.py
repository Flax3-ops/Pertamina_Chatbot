"""Rumus jangka waktu amandemen (kontrak-02 §8, §11.1 #2). TERKUNCI. Data sintetis S1-S3."""
from __future__ import annotations

import unittest
from datetime import date

KASUS = [
    # mulai, mpl_awal, tambah, mpa, mp, durasi -> mpl, mpp, mpl_tgl, mpa_tgl, berlaku, akhir
    ("S1", date(2025, 1, 10), 300, 45, 60, 180, 180,
     345, 405, "20 Desember 2025", "18 Februari 2026", "06 November 2025", "13 Februari 2027"),
    ("S2 kabisat", date(2027, 11, 15), 120, 30, 90, 90, 180,
     150, 240, "12 April 2028", "11 Juli 2028", "14 Maret 2028", "07 April 2029"),
    ("S3 tanpa tambahan", date(2025, 6, 30), 200, 0, 30, 0, 90,
     200, 230, "15 Januari 2026", "14 Februari 2026", "16 Januari 2026", "15 Mei 2026"),
]


@unittest.expectedFailure  # hapus saat merge W
class HitungWaktuTest(unittest.TestCase):
    def test_kasus_sintetis(self):
        from tools.amendment.waktu import hitung_waktu
        for (nama, mulai, awal, tambah, mpa, mp, durasi,
             mpl, mpp, mpl_tgl, mpa_tgl, berlaku, akhir) in KASUS:
            with self.subTest(nama):
                h = hitung_waktu(mulai, awal, tambah, mpa, mp, durasi)
                self.assertEqual(h["mpl_hari"], mpl)
                self.assertEqual(h["mpp_hari"], mpp)
                self.assertEqual(h["mpl_tanggal"], mpl_tgl)
                self.assertEqual(h["mpa_tanggal"], mpa_tgl)
                self.assertEqual(h["tanggal_berlaku_amendemen"], berlaku)
                self.assertEqual(h["tanggal_akhir_kontrak"], akhir)
                self.assertEqual(h["jaminan_pelaksanaan_min_hari"], mpp + 30)

    def test_iso_dan_dua_digit(self):
        from tools.amendment.waktu import hitung_waktu
        h = hitung_waktu(date(2025, 1, 10), 300, 45, 60, 180, 180)
        self.assertEqual(h["mpl_tanggal_iso"], "2025-12-20")
        self.assertEqual(h["tanggal_berlaku_amendemen"][:3], "06 ")

    def test_masukan_tidak_valid(self):
        from tools.amendment.waktu import hitung_waktu
        with self.assertRaises(ValueError):
            hitung_waktu(date(2025, 1, 10), -1, 45, 60, 180, 180)
        with self.assertRaises(ValueError):
            hitung_waktu(date(2025, 1, 10), 0, 0, 60, 180, 180)

    def test_romawi_dan_tingkat(self):
        from tools.amendment.waktu import romawi, tingkat_dari_label
        self.assertEqual([romawi(n) for n in (1, 2, 4, 9, 14, 30)], ["I", "II", "IV", "IX", "XIV", "XXX"])
        with self.assertRaises(ValueError):
            romawi(0)
        self.assertEqual(tingkat_dari_label("Amendemen II"), 2)
        self.assertEqual(tingkat_dari_label("Amandemen Kedua"), 2)
        self.assertEqual(tingkat_dari_label("AMD 2"), 2)
        self.assertEqual(tingkat_dari_label("Amendemen I"), 1)
        self.assertIsNone(tingkat_dari_label("Kontrak"))


if __name__ == "__main__":
    unittest.main()
