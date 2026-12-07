"""Paket C: sub-jenis, usulan paket, kerangka Lampiran II (kontrak-01 §5.3, §5.4)."""
import re
import unittest
from unittest.mock import patch

from tools.rks import structure, taxonomy
from tools.rks.classify import classify_sub_jenis
from tools.rks.structure import Ctx, baseline_subbab, subbab_plan
from tools.rks.usulan import usulan_paket

PETA = {
    "konstruksi": ["umum", "persiapan", "utama", "material", "metode", "mutu", "personel", "hsse", "jadwal", "serah"],
    "pemeliharaan": ["umum", "persiapan", "kondisi_awal", "utama", "material", "metode", "mutu", "hsse", "jadwal", "serah"],
    "konsultansi": ["umum", "metodologi", "tenaga_ahli", "keluaran", "jadwal", "kerahasiaan", "hsse", "serah"],
    "layanan_lokasi": ["umum", "sla", "personel", "shift", "peralatan_bahan", "hsse", "kinerja", "jadwal"],
    "angkutan_sewa": ["umum", "armada", "sla", "personel", "pemeliharaan_armada", "asuransi", "hsse", "jadwal"],
    "ti": ["umum", "kebutuhan_fungsional", "arsitektur", "pengembangan", "uji_golive", "dok", "dukungan",
           "keamanan_data", "jadwal", "serah"],
    "barang": ["umum", "spek", "standar", "kirim", "uji", "garansi", "dok", "hsse", "jadwal", "serah"],
}
KUNCI_BARU = ["kondisi_awal", "metodologi", "tenaga_ahli", "keluaran", "kerahasiaan", "sla", "shift", "peralatan_bahan",
              "kinerja", "armada", "pemeliharaan_armada", "asuransi", "kebutuhan_fungsional", "arsitektur",
              "pengembangan", "uji_golive", "dukungan", "keamanan_data"]


class ClassifySubJenisTest(unittest.TestCase):
    def _c(self, judul, llm_answer=None):
        with patch("tools.rks.classify.llm.complete", return_value=llm_answer):
            return classify_sub_jenis(judul)

    def test_aturan(self):
        for judul, sub in [("Jasa katering karyawan", "layanan_lokasi"), ("Sewa kendaraan operasional", "angkutan_sewa"),
                           ("Jasa konsultansi pengembangan sistem informasi", "ti"),
                           ("Overhaul tangki 041T314", "pemeliharaan"), ("Pembangunan gedung kantor", "konstruksi"),
                           ("Pengadaan pompa", "barang")]:
            r = self._c(judul)
            self.assertEqual(r["sub_jenis"], sub, judul)
            self.assertEqual(r["metode"], "aturan", judul)
            self.assertTrue(r["alasan"])

    def test_default_bila_llm_none(self):
        r = self._c("Tolong buatkan dokumen")
        self.assertEqual((r["sub_jenis"], r["metode"]), ("konstruksi", "default"))

    def test_llm_dipakai_dan_divalidasi(self):
        r = self._c("Pekerjaan khusus xyz", "konsultansi")
        self.assertEqual((r["sub_jenis"], r["metode"]), ("konsultansi", "llm"))
        r = self._c("Pekerjaan khusus xyz", "jawaban ngawur")
        self.assertEqual((r["sub_jenis"], r["metode"]), ("konstruksi", "default"))


class UsulanPaketTest(unittest.TestCase):
    def _u(self, judul, category):
        with patch("tools.rks.classify.llm.complete", return_value=None), \
             patch("tools.rks.csms.assess_csms", return_value={"category": category, "reason": "indikator risiko"}):
            return usulan_paket(judul)

    def test_bentuk_dan_alasan(self):
        u = self._u("Overhaul tangki", "HIGH")
        self.assertEqual(set(u), {"jenis_pengadaan", "sub_jenis", "kualifikasi_csms", "golongan_usaha", "alasan"})
        self.assertIn(u["jenis_pengadaan"], ("Barang", "Jasa", "Barang & Jasa"))
        self.assertIn(u["sub_jenis"], taxonomy.SUB_JENIS)
        self.assertIn(u["golongan_usaha"], ("Kecil", "Menengah", "Besar"))
        self.assertEqual(set(u["alasan"]), {"jenis_pengadaan", "sub_jenis", "kualifikasi_csms", "golongan_usaha"})
        for v in u["alasan"].values():
            self.assertTrue(v.strip())

    def test_csms_dan_golongan(self):
        self.assertEqual(self._u("Overhaul tangki", "HIGH")["kualifikasi_csms"], "Tinggi")
        self.assertEqual(self._u("Overhaul tangki", "MIDDLE")["kualifikasi_csms"], "Sedang")
        self.assertEqual(self._u("Overhaul tangki", "LOW")["kualifikasi_csms"], "Rendah")
        kosong = self._u("Overhaul tangki", None)
        self.assertEqual(kosong["kualifikasi_csms"], "Sedang")
        self.assertIn("mohon dikonfirmasi", kosong["alasan"]["kualifikasi_csms"])
        self.assertEqual(self._u("Pembangunan gedung", "LOW")["golongan_usaha"], "Besar")
        self.assertEqual(self._u("Jasa kebersihan", "LOW")["golongan_usaha"], "Kecil")
        self.assertEqual(self._u("Sewa kendaraan", "LOW")["golongan_usaha"], "Menengah")
        self.assertIn("nilai HPS belum diketahui", self._u("Sewa kendaraan", "LOW")["alasan"]["golongan_usaha"])


class SubbabPlanTest(unittest.TestCase):
    def test_urutan_kunci(self):
        for sub, keys in PETA.items():
            plan = subbab_plan(Ctx("Judul", "Sedang", "Menengah", "Jasa", sub_jenis=sub))
            self.assertEqual([p["key"] for p in plan], keys, sub)
            self.assertEqual([p["nomor"] for p in plan], [f"II.{i}" for i in range(1, len(keys) + 1)])

    def test_layanan_lokasi_tanpa_metode_material(self):
        keys = [p["key"] for p in subbab_plan(Ctx("Katering", "Sedang", "Kecil", "Jasa", sub_jenis="layanan_lokasi"))]
        self.assertNotIn("metode", keys)
        self.assertNotIn("material", keys)

    def test_barang_dan_jasa_tetap_lama(self):
        lama = subbab_plan(Ctx("X", "Sedang", "Menengah", "Barang & Jasa"))
        for sub in taxonomy.SUB_JENIS:
            self.assertEqual(subbab_plan(Ctx("X", "Sedang", "Menengah", "Barang & Jasa", sub_jenis=sub)), lama)

    def test_sub_jenis_none_perilaku_lama(self):
        for jenis in ("Jasa", "Barang", "Barang & Jasa"):
            self.assertEqual(subbab_plan(Ctx("X", "Sedang", "Menengah", jenis)),
                             subbab_plan(Ctx("X", "Sedang", "Menengah", jenis, sub_jenis=None)))
        self.assertEqual([p["key"] for p in subbab_plan(Ctx("X", "Sedang", "Menengah", "Barang"))], PETA["barang"])


class TemplateBaruTest(unittest.TestCase):
    def test_template_baru(self):
        ctx = Ctx("Judul Uji", "Sedang", "Menengah", "Jasa")
        for key in KUNCI_BARU:
            isi = baseline_subbab(ctx, key)
            self.assertGreaterEqual(len(isi.split()), 40, key)
            self.assertRegex(isi, r"\[[^\]]+\]", key)
            self.assertNotRegex(isi, r"\*\*|^#|`|__", key)
            self.assertLessEqual(len([l for l in isi.splitlines() if l.strip()]), 6, key)
            self.assertGreaterEqual(len([l for l in isi.splitlines() if l.strip()]), 3, key)
            self.assertNotIn("Patra Niaga", isi)

    def test_template_lama_tak_berubah_kuncinya(self):
        for key in ("umum", "persiapan", "utama", "spek", "dok", "serah"):
            self.assertTrue(baseline_subbab(Ctx("J", "Tinggi", "Besar", "Jasa"), key))


if __name__ == "__main__":
    unittest.main()
