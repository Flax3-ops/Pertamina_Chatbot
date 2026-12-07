"""Paket C: isi bawaan format v2 per sub-jenis (kontrak-01 §5.4a, §10 'Test baru')."""
import json
import unittest

from tools.rks.structure import (Ctx, baseline_cover, baseline_lampiran_i, baseline_lampiran_iii,
                                 baseline_tabel_teknis, baseline_ketentuan, subbab_plan, baseline_subbab)

TERLARANG = ("ptw", "site engineer", "api / asme", "as-built", "hydrotest", "fat")
SUB_BARU = ("konsultansi", "layanan_lokasi", "angkutan_sewa", "ti")
SEMUA = ("konstruksi", "pemeliharaan", "konsultansi", "layanan_lokasi", "angkutan_sewa", "ti", "barang")


def _ctx(sub, jenis="Jasa", **kw):
    return Ctx("Pekerjaan Uji Coba", "Sedang", "Menengah", jenis, sub_jenis=sub, **kw)


def _standar(ctx):
    return baseline_lampiran_i(ctx)[5]["tabel_standar"]


class BaselineSubJenisTest(unittest.TestCase):
    def test_tanpa_kata_terlarang(self):
        for sub in SUB_BARU:
            teks = json.dumps([baseline_tabel_teknis(_ctx(sub)), baseline_lampiran_iii(_ctx(sub)), _standar(_ctx(sub))],
                              ensure_ascii=False).casefold()
            for kata in TERLARANG:
                self.assertNotIn(kata, teks, f"{sub}: {kata}")

    def test_konstruksi_dan_barang_identik_cabang_lama(self):
        for sub, jenis in (("konstruksi", "Jasa"), ("barang", "Barang")):
            for jw in (None, 90):
                a, b = _ctx(sub, "Jasa" if sub == "konstruksi" else "Barang", jangka_waktu_hari=jw), \
                    Ctx("Pekerjaan Uji Coba", "Sedang", "Menengah", jenis, jangka_waktu_hari=jw)
                self.assertEqual(baseline_tabel_teknis(a), baseline_tabel_teknis(b))
                self.assertEqual(baseline_lampiran_iii(a), baseline_lampiran_iii(b))
                self.assertEqual(_standar(a), _standar(b))

    def test_barang_dan_jasa_tetap_cabang_lama(self):
        for sub in SEMUA:
            self.assertEqual(baseline_lampiran_iii(_ctx(sub, "Barang & Jasa")), baseline_lampiran_iii(_ctx(None, "Barang & Jasa")))
            self.assertEqual(baseline_tabel_teknis(_ctx(sub, "Barang & Jasa")), baseline_tabel_teknis(_ctx(None, "Barang & Jasa")))

    def test_bentuk_data_sama(self):
        ref = baseline_tabel_teknis(_ctx(None))
        ref3 = baseline_lampiran_iii(_ctx(None))
        for sub in SEMUA:
            t = baseline_tabel_teknis(_ctx(sub))
            self.assertEqual(set(t), set(ref), sub)
            for k in ("personil_inti", "milestone_jadwal", "spesifikasi_abl"):
                self.assertTrue(t[k], f"{sub}:{k}")
                for row in t[k]:
                    self.assertEqual(set(row), set(ref[k][0]), f"{sub}:{k}")
            self.assertEqual(t["matriks_csms"], ref["matriks_csms"])
            self.assertEqual(len(t["milestone_jadwal"]), 4)
            l3 = baseline_lampiran_iii(_ctx(sub))
            self.assertEqual(set(l3), set(ref3), sub)
            for it in l3["items"]:
                self.assertEqual(set(it), set(ref3["items"][0]))
                self.assertEqual((it["material"], it["jasa"]), ("[Diisi Penawar]", "[Diisi Penawar]"))
            for row in _standar(_ctx(sub)):
                self.assertEqual(set(row), {"no", "kode", "judul"})

    def test_milestone_terakhir_pakai_jangka_waktu(self):
        for sub in SEMUA:
            m = baseline_tabel_teknis(_ctx(sub, jangka_waktu_hari=120))["milestone_jadwal"]
            self.assertEqual(m[-1]["durasi"], "Total 120 hari kalender", sub)

    def test_isi_minimum_per_cabang(self):
        boq = lambda s: [i["uraian"] for i in baseline_lampiran_iii(_ctx(s))["items"]]
        self.assertEqual(len(boq("pemeliharaan")), 5)
        self.assertIn("Pekerjaan Pemeliharaan/Perbaikan Utama: Pekerjaan Uji Coba", boq("pemeliharaan"))
        self.assertEqual(len(boq("konsultansi")), 4)
        self.assertEqual(len(boq("layanan_lokasi")), 5)
        self.assertEqual(len(boq("angkutan_sewa")), 4)
        self.assertEqual(len(boq("ti")), 5)
        self.assertEqual([r["kode"] for r in _standar(_ctx("ti"))],
                         ["ISO/IEC 27001", "ISO/IEC 25010", "UU No. 27 Tahun 2022 (PDP)", "PP No. 71 Tahun 2019 (PSTE)"])
        self.assertEqual(_standar(_ctx("pemeliharaan")), _standar(_ctx("konstruksi", "Jasa")))
        self.assertEqual(baseline_tabel_teknis(_ctx("pemeliharaan"))["personil_inti"],
                         baseline_tabel_teknis(_ctx(None))["personil_inti"])

    def test_tanpa_patra_niaga_dan_integrated_terminal(self):
        for sub in SEMUA + (None,):
            for jenis in ("Jasa", "Barang", "Barang & Jasa"):
                c = _ctx(sub, jenis)
                teks = json.dumps([baseline_cover(c), baseline_ketentuan(c), baseline_lampiran_i(c),
                                   baseline_tabel_teknis(c), baseline_lampiran_iii(c),
                                   [baseline_subbab(c, p["key"]) for p in subbab_plan(c)]],
                                  ensure_ascii=False).casefold()
                self.assertNotIn("patra niaga", teks, (sub, jenis))
                self.assertNotIn("integrated terminal", teks, (sub, jenis))


if __name__ == "__main__":
    unittest.main()
