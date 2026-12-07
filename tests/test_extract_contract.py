"""Test kontrak swarm-02 (kontrak-02 §3, §5, §11.1 #1 dan #5). TERKUNCI: hanya koordinator yang mengubah.

Kelas bertanda expectedFailure memakai fungsi stub; koordinator menghapus penandanya saat paket pemilik di-merge.
Fixture sintetis saja (kode palsu), tanpa LLM/jaringan.
"""
from __future__ import annotations

import os
import unittest
from datetime import date
from unittest import mock

import pymupdf

from tools.extract import schema, skor
from tools.extract.schema import (STATUS_DIHITUNG, STATUS_DITEMUKAN, STATUS_KONFLIK, STATUS_KOSONG, FieldSpec,
                                  hasil_dari, hasil_kosong)
from tools.tender.dp3_fields import NOT_FOUND

KUNCI_HASIL = {"label", "status", "value", "metode", "perlu_dicek", "source", "alternatif", "konflik", "catatan"}


def pdf_sintetis(halaman: list) -> bytes:
    """PDF kecil; entri None = halaman tanpa teks (dianggap scan)."""
    doc = pymupdf.open()
    for teks in halaman:
        page = doc.new_page()
        if teks:
            page.insert_text((72, 72), teks, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def dok_sintetis(filename: str, halaman: list, **extra) -> dict:
    """Dokumen berbentuk keluaran read_pages (kontrak §5.3), dibuat manual."""
    dok = {"filename": filename, "format": "pdf",
           "halaman": [{"no": i + 1, "teks": t, "scan": False} for i, t in enumerate(halaman)],
           "halaman_scan": [], "skip_reason": None, "bertanda_tangan": False, "tanggal_dokumen": None,
           "tables": [], "peran": "lain"}
    dok.update(extra)
    return dok


# ---------------------------------------------------------------------------
# Lulus sejak P0
# ---------------------------------------------------------------------------

class SchemaTest(unittest.TestCase):
    def test_status_dan_kompatibilitas_tender(self):
        self.assertEqual(STATUS_KOSONG, NOT_FOUND)
        self.assertEqual(schema.STATUS_SEMUA, ("ditemukan", "dihitung", "konflik", "tidak ditemukan"))
        self.assertEqual(schema.TEKS_STATUS_KOSONG, "Perlu diisi")

    def test_fieldspec_validasi(self):
        spec = FieldSpec("mpa_hari", "MPA (hari)", "hari", "Masa penyelesaian administrasi")
        self.assertFalse(spec.llm_boleh)
        self.assertTrue(spec.sumber_mungkin)
        with self.assertRaises(ValueError):
            FieldSpec("x", "X", "bilangan", "tipe salah")
        with self.assertRaises(ValueError):
            FieldSpec("x", "X", "enum", "enum tanpa daftar")

    def test_hasil_kosong(self):
        h = hasil_kosong(FieldSpec("tanggal", "Tanggal", "tanggal", "-"))
        self.assertEqual(set(h), KUNCI_HASIL)
        self.assertEqual((h["status"], h["value"], h["source"], h["metode"]), (STATUS_KOSONG, None, None, None))
        self.assertEqual(hasil_kosong(FieldSpec("dasar", "Dasar", "daftar", "-"))["value"], [])

    def test_hasil_dari(self):
        spec = FieldSpec("mpl_hari", "MPL", "hari", "-")
        kand = {"value": 345, "filename": "nd.pdf", "halaman": 1, "kutipan": "menjadi 345 Hari Kalender",
                "location": "tabel", "metode": "regex"}
        h = hasil_dari(spec, kand)
        self.assertEqual(set(h), KUNCI_HASIL)
        self.assertEqual(h["status"], STATUS_DITEMUKAN)
        self.assertFalse(h["perlu_dicek"])
        self.assertEqual(h["source"]["halaman"], 1)
        self.assertTrue(hasil_dari(spec, {**kand, "metode": "llm"})["perlu_dicek"])
        self.assertTrue(hasil_dari(spec, {**kand, "metode": "dihitung"}, status=STATUS_DIHITUNG)["perlu_dicek"])
        self.assertEqual(hasil_dari(spec, kand, status=STATUS_KONFLIK)["status"], STATUS_KONFLIK)
        with self.assertRaises(ValueError):
            hasil_dari(spec, {**kand, "metode": "tebakan"})
        with self.assertRaises(ValueError):
            hasil_dari(spec, kand, status=STATUS_KOSONG)
        self.assertLessEqual(len(hasil_dari(spec, {**kand, "kutipan": "x" * 500})["source"]["kutipan"]), 300)


class SkorTest(unittest.TestCase):
    KUNCI = {"field": {
        "ref": {"nilai": "SP-999/PZZ00000/2030-S0", "tipe": "teks", "ada_sumber": True, "pasti": True},
        "tgl": {"nilai": "03 Desember 2030", "tipe": "tanggal", "ada_sumber": True, "pasti": True},
        "tkdn": {"nilai": 35.1, "tipe": "persen", "ada_sumber": True, "pasti": True},
        "hps": {"nilai": 1234567.0, "tipe": "uang", "ada_sumber": True, "pasti": True},
        "pengawas": {"nilai_boleh": ["Manajer A", "Manajer B"], "status_wajib": "konflik", "tipe": "teks",
                     "ada_sumber": True, "pasti": True},
        "dasar": {"nilai": ["No. 12/ABC/2030", "No. 34/DEF/2030-S5"], "tipe": "daftar_nomor",
                  "ada_sumber": True, "pasti": True},
        "jenis": {"nilai": ["waktu"], "tipe": "daftar", "ada_sumber": True, "pasti": True},
        "golongan": {"nilai": "Menengah", "tipe": "enum", "ada_sumber": True, "pasti": False},
        "prebid": {"nilai": None, "ada_sumber": False, "pasti": True},
        "hilang": {"nilai": None, "ada_sumber": False, "pasti": True},
    }}

    def test_skor(self):
        f = {
            "ref": {"status": "ditemukan", "value": "SP- 999/PZZ00000/2030-S0"},
            "tgl": {"status": "dihitung", "value": "3 Desember 2030"},
            "tkdn": {"status": "ditemukan", "value": "35,10"},
            "hps": {"status": "ditemukan", "value": 1234567},
            "pengawas": {"status": "konflik", "value": "Manajer B"},
            "dasar": {"status": "ditemukan", "value": ["Surat No. 34/DEF/ 2030-S5 tanggal x", "Notulen No.12/ABC/2030"]},
            "jenis": {"status": "ditemukan", "value": ["Waktu"]},
            "golongan": {"status": "ditemukan", "value": "Kecil"},
            "prebid": {"status": "tidak ditemukan", "value": None},
        }
        hasil = skor.skor_akurasi(f, self.KUNCI)
        self.assertEqual(hasil["ada_sumber"], {"benar": 7, "total": 7, "persen": 100.0})
        self.assertEqual(hasil["tanpa_sumber"], {"benar": 1, "total": 2, "persen": 50.0})
        self.assertEqual(hasil["belum_pasti"], {"golongan": False})
        self.assertEqual(hasil["salah"], ["hilang"])

    def test_status_wajib_dan_kosong(self):
        f = {"pengawas": {"status": "ditemukan", "value": "Manajer A"},
             "tkdn": {"status": "tidak ditemukan", "value": None},
             "prebid": {"status": "ditemukan", "value": "10 Januari 2030"}}
        hasil = skor.skor_akurasi(f, self.KUNCI)
        for key in ("pengawas", "tkdn", "prebid"):
            self.assertIn(key, hasil["salah"])

    def test_samarkan(self):
        self.assertEqual(skor.samarkan("prime_cost", 1000), "[disamarkan]")
        self.assertEqual(skor.samarkan("contractor_rep_name", "Budi"), "[disamarkan]")
        self.assertEqual(skor.samarkan("mpl_hari", 460), "460")
        self.assertEqual(skor.samarkan("x", None), "-")

    def test_tanpa_sampel(self):
        with mock.patch.dict(os.environ, {skor.ENV_SAMPLE_DIR: "Z:/tidak/ada/folder"}):
            self.assertIsNone(skor.muat_kunci("tender-banjarmasin"))
            self.assertIsNone(skor.muat_masukan("tender-banjarmasin"))
        with self.assertRaises(ValueError):
            with mock.patch.dict(os.environ, {skor.ENV_SAMPLE_DIR: os.getcwd()}):
                skor.muat_masukan("kasus-lain")


# ---------------------------------------------------------------------------
# Bentuk keluaran fungsi stub (expectedFailure sampai paket pemilik di-merge)
# ---------------------------------------------------------------------------

@unittest.expectedFailure  # hapus saat merge A
class PaketAKontrakTest(unittest.TestCase):
    def test_read_pages_bentuk(self):
        from tools.extract.pages import read_pages
        raw = pdf_sintetis(["Halaman satu berisi teks yang cukup panjang.",
                            "Halaman dua juga berisi teks yang cukup panjang.", None])
        hasil = read_pages("contoh.pdf", raw)
        for key in ("filename", "format", "halaman", "halaman_scan", "skip_reason", "bertanda_tangan",
                    "tanggal_dokumen", "tables"):
            self.assertIn(key, hasil)
        self.assertEqual(len(hasil["halaman"]), 3)
        self.assertEqual(hasil["halaman"][0]["no"], 1)
        self.assertEqual(hasil["halaman_scan"], [3])
        self.assertIsNone(hasil["skip_reason"])

    def test_tanggal_bentuk(self):
        from tools.extract.pages import format_tanggal_id, parse_tanggal_id
        self.assertEqual(parse_tanggal_id("3 Desember 2030"), date(2030, 12, 3))
        self.assertEqual(format_tanggal_id(date(2030, 3, 7)), "07 Maret 2030")

    def test_cari_kutipan_bentuk(self):
        from tools.extract.verify import cari_kutipan
        dok = [dok_sintetis("a.pdf", ["Pengantar.", "MPL menjadi 460 Hari Kalender sesuai kesepakatan."])]
        self.assertEqual(cari_kutipan("menjadi 460 Hari   Kalender", dok, "a.pdf", 2), {"filename": "a.pdf", "halaman": 2})
        self.assertEqual(cari_kutipan("menjadi 460 Hari Kalender", dok, "a.pdf", 1), {"filename": "a.pdf", "halaman": 2})
        self.assertIsNone(cari_kutipan("menjadi 999 Hari Kalender", dok, "a.pdf", 2))
        self.assertIsNone(cari_kutipan("menjadi 460 Hari Kalender", dok, "b.pdf", 2))

    def test_ekstrak_bentuk(self):
        from tools.extract.engine import ekstrak
        spec = FieldSpec("mpl_hari", "MPL", "hari", "-")
        dok = [dok_sintetis("a.pdf", ["MPL menjadi 460 Hari Kalender."])]
        kand = {"value": 460, "filename": "a.pdf", "halaman": 1, "kutipan": "menjadi 460 Hari Kalender",
                "location": "teks", "metode": "regex"}
        hasil = ekstrak([spec], dok, {"mpl_hari": [kand]}, pakai_llm=False)
        self.assertEqual(set(hasil), {"fields", "issues", "llm"})
        self.assertEqual(hasil["fields"]["mpl_hari"]["status"], STATUS_DITEMUKAN)
        self.assertEqual(hasil["fields"]["mpl_hari"]["value"], 460)
        self.assertFalse(hasil["llm"]["dipanggil"])


@unittest.expectedFailure  # hapus saat merge A
class LlmPolicyTest(unittest.TestCase):
    """Spec llm_boleh=False / sumber_mungkin=False tidak pernah dikirim ke LLM dan tidak pernah diisi dari jawabannya."""

    def test_kebijakan_llm(self):
        from tools.extract.engine import ekstrak
        specs = [
            FieldSpec("mpa_hari", "MPA (hari)", "hari", "Masa penyelesaian administrasi", llm_boleh=True,
                      kata_kunci=("MPA",)),
            FieldSpec("pejabat_berwenang", "Pejabat Berwenang", "teks", "Jabatan pejabat", llm_boleh=False),
            FieldSpec("prebid_tanggal", "Tanggal Prebid", "tanggal", "Tanggal rapat prebid", llm_boleh=True,
                      sumber_mungkin=False),
        ]
        dok = dok_sintetis("a.pdf", ["Masa Penyelesaian Administrasi (MPA) adalah 90 hari kalender. "
                                     "Pejabat Berwenang: Manajer Contoh Area. Rapat prebid 10 Januari 2030."])
        jawaban = {"fields": {
            "mpa_hari": {"nilai": 90, "kutipan": "(MPA) adalah 90 hari kalender", "berkas": "a.pdf", "halaman": 1},
            "pejabat_berwenang": {"nilai": "Manajer Contoh Area", "kutipan": "Pejabat Berwenang: Manajer Contoh Area",
                                  "berkas": "a.pdf", "halaman": 1},
            "prebid_tanggal": {"nilai": "10 Januari 2030", "kutipan": "Rapat prebid 10 Januari 2030",
                               "berkas": "a.pdf", "halaman": 1},
        }}
        with mock.patch("tools.extract.llm.complete_json", return_value=jawaban) as llm:
            hasil = ekstrak(specs, [dok], {}, pakai_llm=True)
        self.assertEqual(llm.call_count, 1)
        prompt = llm.call_args.kwargs.get("prompt") or llm.call_args.args[0]
        self.assertIn("mpa_hari", prompt)
        self.assertNotIn("pejabat_berwenang", prompt)
        self.assertNotIn("prebid_tanggal", prompt)
        f = hasil["fields"]
        self.assertEqual((f["mpa_hari"]["status"], f["mpa_hari"]["metode"], f["mpa_hari"]["value"]),
                         (STATUS_DITEMUKAN, "llm", 90))
        self.assertTrue(f["mpa_hari"]["perlu_dicek"])
        self.assertEqual(f["pejabat_berwenang"]["status"], STATUS_KOSONG)
        self.assertEqual(f["prebid_tanggal"]["status"], STATUS_KOSONG)
        self.assertEqual(hasil["llm"]["diterima"], ["mpa_hari"])

    def test_kutipan_karangan_ditolak(self):
        from tools.extract.engine import ekstrak
        spec = FieldSpec("mpa_hari", "MPA (hari)", "hari", "-", llm_boleh=True)
        dok = dok_sintetis("a.pdf", ["Dokumen ini tidak menyebut masa administrasi sama sekali."])
        jawaban = {"fields": {"mpa_hari": {"nilai": 90, "kutipan": "MPA selama 90 hari kalender",
                                           "berkas": "a.pdf", "halaman": 1}}}
        with mock.patch("tools.extract.llm.complete_json", return_value=jawaban):
            hasil = ekstrak([spec], [dok], {}, pakai_llm=True)
        self.assertEqual(hasil["fields"]["mpa_hari"]["status"], STATUS_KOSONG)
        self.assertEqual(hasil["llm"]["ditolak"], ["mpa_hari"])
        self.assertTrue(any("ditolak" in i for i in hasil["issues"]))


TENDER_KEYS = {"nama_pengadaan", "resiko_csms", "golongan_usaha", "prime_cost", "total_dengan_kr", "tkdn_minimal",
               "metode_pemenuhan", "jenis_kontrak", "jangka_waktu_hari", "mpa_hari", "nomor_tender",
               "pejabat_berwenang", "pengawas_pekerjaan", "pejabat_procurement_nama", "pejabat_procurement_jabatan",
               "tanggal", "prebid_tanggal", "prebid_waktu", "prebid_tempat", "pemasukan_mulai", "pemasukan_selesai"}
TENDER_TANPA_SUMBER = {"tanggal", "prebid_tanggal", "prebid_waktu", "prebid_tempat", "pemasukan_mulai",
                       "pemasukan_selesai"}
TENDER_TANPA_LLM = TENDER_TANPA_SUMBER | {"nomor_tender", "pejabat_berwenang", "pengawas_pekerjaan",
                                         "pejabat_procurement_nama", "pejabat_procurement_jabatan"}


@unittest.expectedFailure  # hapus saat merge T
class PaketTKontrakTest(unittest.TestCase):
    def test_specs(self):
        from tools.tender.autofill import TENDER_SPECS
        specs = {s.key: s for s in TENDER_SPECS}
        self.assertEqual(set(specs), TENDER_KEYS)
        for key in TENDER_TANPA_LLM:
            self.assertFalse(specs[key].llm_boleh, key)
        for key in TENDER_TANPA_SUMBER:
            self.assertFalse(specs[key].sumber_mungkin, key)

    def test_autofill_bentuk(self):
        from tools.tender.autofill import TENDER_SPECS, autofill_tender
        with mock.patch("tools.extract.llm.complete_json", return_value=None):
            hasil = autofill_tender([], {}, None, pakai_llm=False)
        self.assertEqual(set(hasil), {"field_status", "issues", "llm"})
        self.assertEqual(set(hasil["field_status"]), {s.key for s in TENDER_SPECS})
        for entry in hasil["field_status"].values():
            self.assertEqual(entry["status"], STATUS_KOSONG)


AMANDEMEN_KEYS_WAJIB = {
    "project_name", "contract_ref", "contract_date", "tanggal_mulai_pekerjaan", "amendment_level", "jenis_amandemen",
    "company_rep_name", "company_rep_title", "contractor_name", "contractor_office", "contractor_rep_name",
    "contractor_rep_title", "nilai_pekerjaan_baru", "nilai_kontrak_induk", "tanggal_sp3mk", "nomor_sp3mk",
    "mpl_awal_hari", "tambahan_hari", "mpl_hari", "mpa_hari", "masa_pemeliharaan_hari", "durasi_bulan_pemeliharaan",
    "durasi_kontrak_hari", "mpp_hari", "mpl_tanggal", "mpa_tanggal", "tanggal_berlaku_amendemen",
    "tanggal_akhir_kontrak", "dasar_dokumen", "huruf_awal_dasar", "dokumen_pengadaan", "lingkup_pekerjaan",
    "tambahan_pekerjaan", "tanggal_amendemen"}


@unittest.expectedFailure  # hapus saat merge W
class PaketWKontrakTest(unittest.TestCase):
    def test_hitung_waktu_bentuk(self):
        from tools.amendment.waktu import hitung_waktu
        hasil = hitung_waktu(date(2030, 1, 10), 300, 45, 60, 180, 180)
        for key in ("mpl_hari", "mpp_hari", "mpl_tanggal", "mpa_tanggal", "tanggal_berlaku_amendemen",
                    "tanggal_akhir_kontrak", "jaminan_pelaksanaan_min_hari", "mpl_tanggal_iso", "mpa_tanggal_iso",
                    "tanggal_berlaku_amendemen_iso", "tanggal_akhir_kontrak_iso"):
            self.assertIn(key, hasil)

    def test_specs(self):
        from tools.amendment.autofill import AMANDEMEN_SPECS
        specs = {s.key: s for s in AMANDEMEN_SPECS}
        self.assertTrue(AMANDEMEN_KEYS_WAJIB <= set(specs), AMANDEMEN_KEYS_WAJIB - set(specs))
        for key in ("company_rep_name", "company_rep_title", "contractor_rep_name", "contractor_rep_title",
                    "amendment_level", "jenis_amandemen", "tanggal_amendemen"):
            self.assertFalse(specs[key].llm_boleh, key)
        self.assertFalse(specs["tanggal_amendemen"].sumber_mungkin)

    def test_autofill_bentuk(self):
        from tools.amendment.autofill import AMANDEMEN_SPECS, autofill_amandemen
        with mock.patch("tools.extract.llm.complete_json", return_value=None):
            hasil = autofill_amandemen(None, None, [], pakai_llm=False)
        self.assertEqual(set(hasil), {"status", "context", "field_status", "jenis_amandemen", "amendment_level",
                                      "dokumen", "issues", "peringatan", "llm"})
        self.assertEqual(set(hasil["field_status"]), {s.key for s in AMANDEMEN_SPECS})
        self.assertFalse(hasil["amendment_level"]["bisa_otomatis"])
        self.assertIsNone(hasil["peringatan"])


@unittest.expectedFailure  # hapus saat merge B
class PaketBKontrakTest(unittest.TestCase):
    def test_lampiran_untuk(self):
        from tools.amendment.builder import lampiran_untuk
        self.assertEqual(lampiran_untuk({"amendment_level": "Amendemen II"}), ["B-I", "C-I", "D-II", "G-II"])
        self.assertEqual(lampiran_untuk({"jenis_amandemen": [], "amendment_level": "Amendemen I"}),
                         ["B-I", "C-I", "D-II", "G-II"])
        self.assertEqual(lampiran_untuk({"jenis_amandemen": ["waktu"], "amendment_level": "Amendemen I"}),
                         ["C-I", "D-I", "G-I"])
        self.assertEqual(lampiran_untuk({"jenis_amandemen": ["waktu"], "amendment_level": "Amendemen II"}),
                         ["C-II", "D-II", "G-II"])
        self.assertEqual(lampiran_untuk({"jenis_amandemen": ["lingkup", "nilai"], "amendment_level": "Amendemen I"}),
                         ["B-I", "C-I", "G-I"])


if __name__ == "__main__":
    unittest.main()
