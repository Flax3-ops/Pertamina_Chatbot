"""Jawaban benar pencocokan KB (kontrak-01 §4.1, G1–G20).

FILE TERKUNCI: hanya koordinator yang boleh mengubah. Bertanda @unittest.expectedFailure sampai
Paket B di-merge; koordinator menghapus tanda itu saat merge B.

Data: folder sementara berisi salinan 11 PDF yang di-commit (kontrak-01 §2.1); PDF lain di data/
diabaikan. LLM di-patch (tidak ada panggilan jaringan).
"""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

KB = {
    1: "RKS+PEM.+SALURAN+PEMBUANG+KELURAHAN+MUNGKAJANG.pdf",
    2: "RKS-041T304-PEKERJAAN OVERHAUL TANKI.pdf",
    3: "RKS-041T314-PEKERJAAN OVERHAUL TANGKI .pdf",
    4: "RKS-36T102-PEKERJAAN RESTORASI TANGKI.pdf",
    5: "RKS-41T313-PEKERJAAN OVERHAUL TANGKI.pdf",
    6: "RKS-COA .pdf.pdf",
    7: "RKS-Dok Pge Sungai Penuh - Retender.pdf",
    8: "RKS-Jasa Kebersihan Pertamedika.pdf",
    9: "RKS-Jasa LTC.pdf",
    10: "RKS-Jasa Vapor Blasting untuk Proyek Gas.pdf",
    11: "RKS-TANKI AIR PEMADAM KAPASITAS 8.500 KL.pdf",
}

ALASAN_TURUN = "RKS acuan terlalu spesifik untuk disalin; dipakai sebagai contoh."

# (id, judul, kelas, tingkat, himpunan nomor sumber yang diterima | None)
GOLDEN = [
    ("G1", "buatkan rks overhaul tangki", "cocok_penuh", 1, {2, 3, 5}),
    ("G2", "buatkan rks overhaul tangki 041T314", "cocok_penuh", 0, {3}),
    ("G3", "RKS restorasi tangki timbun", "cocok_penuh", 1, {4}),
    ("G4", "pembangunan tangki air pemadam", "cocok_penuh", 1, {11}),
    ("G5", "pembangunan tangki timbun baru", "cocok_penuh", 1, {11}),
    ("G6", "pembangunan gedung kantor", "cocok_penuh", 1, {9}),
    ("G7", "pembangunan saluran drainase", "cocok_penuh", 1, {1}),
    ("G8", "jasa kebersihan", "cocok_penuh", 1, {8}),
    ("G9", "jasa angkutan BBM dengan kapal", "mirip_sebagian", 2, {6}),
    ("G10", "perbaikan tangki", "mirip_sebagian", 3, {2, 3, 4, 5}),
    ("G11", "jasa kebersihan dan pengamanan kantor", "mirip_sebagian", 2, {8}),
    ("G12", "sewa kendaraan operasional", "mirip_sebagian", 2, {6}),
    ("G13", "pengecatan tangki", "mirip_sebagian", 2, {10}),
    ("G14", "pembangunan fasilitas gas", "mirip_sebagian", 2, {1, 9, 11}),
    ("G15", "jasa katering karyawan terminal BBM", "mirip_sebagian", 4, {8}),
    ("G16", "jasa pengeboran sumur panas bumi", "tidak_ada", None, None),
    ("G17", "jasa konsultansi pengembangan sistem informasi", "tidak_ada", None, None),
    ("G18", "pengadaan laptop dan perangkat jaringan", "tidak_ada", None, None),
    ("G19", "survei topografi jalur pipa", "tidak_ada", None, None),
    ("G20", "tolong buatkan dokumen", "tidak_ada", None, None),
]


class KbGoldenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.data = Path(cls.temp.name) / "data"
        cls.data.mkdir()
        for name in KB.values():
            shutil.copy2(ROOT / "data" / name, cls.data / name)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        llm = patch("tools.rks.llm.complete", return_value=None)
        llm.start()
        self.addCleanup(llm.stop)

    @unittest.expectedFailure  # TODO(merge B): koordinator menghapus tanda ini
    def test_golden_g1_g20(self):
        from tools.rks.kb_match import match_kb
        for gid, judul, kelas, tingkat, nomor in GOLDEN:
            with self.subTest(gid, judul=judul):
                hasil = match_kb(judul, self.data)
                self.assertEqual(kelas, hasil["kelas"])
                self.assertEqual(tingkat, hasil["tingkat"])
                if nomor is None:
                    self.assertIsNone(hasil["sumber"])
                    self.assertEqual([], hasil["kandidat"])
                else:
                    self.assertIn(hasil["sumber"]["filename"], {KB[n] for n in nomor})
                if kelas == "mirip_sebagian":
                    self.assertEqual([], hasil["kandidat"])
                if kelas == "cocok_penuh":
                    names = [c["filename"] for c in hasil["kandidat"]]
                    self.assertNotIn(hasil["sumber"]["filename"], names)
                    self.assertTrue(all(c["tingkat"] in (0, 1) for c in hasil["kandidat"]))
                # Sumber tanpa lapisan teks tidak pernah dipilih.
                if hasil["sumber"] is not None:
                    self.assertNotEqual(KB[7], hasil["sumber"]["filename"])

    @unittest.expectedFailure  # TODO(merge B): koordinator menghapus tanda ini
    def test_g9_diturunkan_karena_tidak_dapat_disalin(self):
        from tools.rks.kb_match import match_kb
        hasil = match_kb("jasa angkutan BBM dengan kapal", self.data)
        self.assertEqual(("mirip_sebagian", 2, KB[6]), (hasil["kelas"], hasil["tingkat"], hasil["sumber"]["filename"]))
        self.assertEqual(ALASAN_TURUN, hasil["alasan"])

    @unittest.expectedFailure  # TODO(merge B): koordinator menghapus tanda ini
    def test_g16_sumber_tanpa_teks_tercatat_ditolak(self):
        from tools.rks.kb_match import match_kb
        hasil = match_kb("jasa pengeboran sumur panas bumi", self.data)
        self.assertEqual("tidak_ada", hasil["kelas"])
        self.assertIsNone(hasil["sumber"])
        self.assertIn({"filename": KB[7], "alasan": "tanpa lapisan teks"}, hasil["ditolak"])

    @unittest.expectedFailure  # TODO(merge B): koordinator menghapus tanda ini
    def test_judul_terbaca_g2_g17(self):
        from tools.rks.kb_match import match_kb
        g2 = match_kb("buatkan rks overhaul tangki 041T314", self.data)["judul_terbaca"]
        self.assertEqual({"jenis": ["overhaul"], "objek": ["tangki"], "kode_aset": ["41T314"],
                          "sub_jenis": "pemeliharaan"}, g2)
        g17 = match_kb("jasa konsultansi pengembangan sistem informasi", self.data)["judul_terbaca"]
        self.assertEqual("ti", g17["sub_jenis"])
        self.assertEqual(["perangkat_lunak"], g17["objek"])


if __name__ == "__main__":
    unittest.main()
