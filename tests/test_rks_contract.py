"""Test kontrak-01 (RKS di luar KB): taksonomi (§3, §5.1) dan bentuk skema (§6.1, §6.2, §6.4).

FILE TERKUNCI: hanya koordinator yang boleh mengubah. Test bentuk skema bertanda
@unittest.expectedFailure sampai paket pemiliknya di-merge (koordinator menghapus tandanya):
- MatchKbSchemaTest (§6.1)           -> Paket B
- PerluKonfirmasiSchemaTest (§6.2)   -> Paket B + C
- PrepareComposeLinkSchemaTest (§6.4) -> Paket G
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf

from tools.rks import taxonomy as tx

ROOT = Path(__file__).resolve().parents[1]
SUB_JENIS = ("konstruksi", "pemeliharaan", "konsultansi", "layanan_lokasi", "angkutan_sewa", "ti", "barang")


class TaxonomyTest(unittest.TestCase):
    def test_konstanta_dan_enum(self):
        self.assertEqual(SUB_JENIS, tx.SUB_JENIS)
        self.assertEqual(16, len(tx.JENIS))
        self.assertEqual(12, len(tx.OBJEK))
        for key, info in tx.JENIS.items():
            self.assertIn(info["sub_jenis"], tx.SUB_JENIS, key)
            self.assertTrue(info["sinonim"], key)
        self.assertEqual({"perangkat_ti", "perangkat_lunak"}, {k for k, v in tx.OBJEK.items() if v["ti"]})
        self.assertIsInstance(tx.KATA_UMUM, frozenset)
        self.assertIn("sistem", tx.KATA_UMUM)
        self.assertIn("kantor pusat", tx.KATA_UMUM)

    def test_normalize(self):
        self.assertEqual("rks pem saluran pembuang", tx.normalize("RKS+PEM.+SALURAN_PEMBUANG"))
        self.assertEqual("a b c d", tx.normalize("  A-b/c,  D "))
        self.assertEqual("", tx.normalize(""))

    def test_kode_aset_dan_kode_baku(self):
        self.assertEqual("41T314", tx.kode_baku("041T-314"))
        self.assertEqual("41T314", tx.kode_baku("41t314"))
        self.assertEqual("36T102", tx.kode_baku("36T102"))
        found = [m.group(0) for m in tx.KODE_ASET_RE.finditer("Tangki 041T314, 041T-304, 36t102 dan 41T313")]
        self.assertEqual(["041T314", "041T-304", "36t102", "41T313"], found)
        self.assertEqual(["41T304", "41T314"], tx.profile_text("overhaul 041T-314 dan 041T304")["kode_aset"])
        self.assertEqual([], tx.profile_text("kapasitas 8.500 KL")["kode_aset"])

    def test_profile_text_urutan_tabel_dan_sinonim(self):
        p = tx.profile_text("Jasa Pengamanan dan Kebersihan Kantor")
        self.assertEqual(["kebersihan", "pengamanan"], p["jenis"])
        self.assertEqual(["gedung"], p["objek"])
        self.assertEqual(["tangki"], tx.profile_text("RKS-041T304-PEKERJAAN OVERHAUL TANKI.pdf")["objek"])
        self.assertEqual(["pengecatan"], tx.profile_text("Jasa Vapor Blasting")["jenis"])
        self.assertEqual(["fasilitas_gas"], tx.profile_text("untuk Proyek Gas")["objek"])

    def test_batas_kata_dan_frasa_terpanjang(self):
        # "tanker" bukan "tank"; "rks" bukan "rs"; "oh" hanya kata utuh.
        self.assertEqual(["kapal"], tx.profile_text("sewa tanker")["objek"])
        self.assertEqual([], tx.profile_text("dokumen rks john")["objek"])
        self.assertEqual([], tx.profile_text("dokumen rks john")["jenis"])
        # "sistem informasi" = objek TI; "sistem" sendiri = kata umum.
        self.assertEqual(["perangkat_lunak"], tx.profile_text("pengembangan sistem informasi")["objek"])
        self.assertEqual({"jenis": [], "objek": [], "kode_aset": []}, tx.profile_text("sistem kerja"))
        # "kantor pusat" = kata umum (frasa lebih panjang), "kantor" = objek gedung.
        self.assertEqual([], tx.profile_text("kantor pusat")["objek"])
        self.assertEqual(["gedung"], tx.profile_text("gedung kantor")["objek"])
        # "pengadaan barang" = jenis pembelian; "pengadaan" sendiri = kata umum.
        self.assertEqual(["pembelian"], tx.profile_text("pengadaan barang")["jenis"])
        self.assertEqual([], tx.profile_text("pengadaan laptop")["jenis"])
        self.assertEqual({"jenis": [], "objek": [], "kode_aset": []}, tx.profile_text("tolong buatkan dokumen"))

    def test_sub_jenis_dari_profil(self):
        self.assertEqual("ti", tx.sub_jenis_dari_profil(tx.profile_text("jasa konsultansi sistem informasi")))
        self.assertEqual("ti", tx.sub_jenis_dari_profil(tx.profile_text("pengadaan laptop")))
        self.assertEqual("pemeliharaan", tx.sub_jenis_dari_profil(tx.profile_text("overhaul tangki")))
        self.assertEqual("konstruksi", tx.sub_jenis_dari_profil(tx.profile_text("pembangunan dan overhaul")))
        self.assertEqual("angkutan_sewa", tx.sub_jenis_dari_profil(tx.profile_text("sewa kendaraan")))
        self.assertEqual("layanan_lokasi", tx.sub_jenis_dari_profil(tx.profile_text("jasa katering")))
        self.assertEqual("konsultansi", tx.sub_jenis_dari_profil(tx.profile_text("survei topografi")))
        self.assertEqual("barang", tx.sub_jenis_dari_profil(tx.profile_text("pembelian pompa")))
        self.assertIsNone(tx.sub_jenis_dari_profil(tx.profile_text("tangki")))
        self.assertIsNone(tx.sub_jenis_dari_profil({"jenis": [], "objek": []}))


class KbMetadataTest(unittest.TestCase):
    def test_kb_metadata_11_entri_valid(self):
        meta = json.loads((ROOT / "tools" / "rks" / "kb_metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(11, len(meta))
        keys = {"judul", "jenis", "objek", "sub_jenis", "teks_tersedia", "dapat_disalin", "lokasi"}
        for name, entry in meta.items():
            self.assertEqual(keys, set(entry), name)
            self.assertTrue(set(entry["jenis"]) <= set(tx.JENIS), name)
            self.assertTrue(set(entry["objek"]) <= set(tx.OBJEK), name)
            self.assertIn(entry["sub_jenis"], tx.SUB_JENIS, name)
        self.assertEqual(["RKS-COA .pdf.pdf"], [n for n, e in meta.items() if not e["dapat_disalin"]])
        self.assertEqual(["RKS-Dok Pge Sungai Penuh - Retender.pdf"],
                         [n for n, e in meta.items() if not e["teks_tersedia"]])


def _fixture_pdf(path: Path, title: str = "OVERHAUL TANGKI 001") -> None:
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 60), "RENCANA KERJA DAN SYARAT-SYARAT")
        page.insert_text((60, 85), title)
        body = pdf.new_page()
        body.insert_text((60, 60), "1. LINGKUP PEKERJAAN")
        body.insert_text((60, 85), "Pekerjaan overhaul tangki timbun.")
        pdf.save(path)


MATCH_KEYS = {"kelas", "tingkat", "judul_terbaca", "sumber", "kandidat", "ditolak", "alasan"}
USULAN_KEYS = {"jenis_pengadaan", "sub_jenis", "kualifikasi_csms", "golongan_usaha", "alasan"}


class MatchKbSchemaTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name) / "data"
        self.data.mkdir()
        _fixture_pdf(self.data / "RKS-overhaul-tangki-001.pdf")
        llm = patch("tools.rks.llm.complete", return_value=None)
        llm.start()
        self.addCleanup(llm.stop)

    @unittest.expectedFailure  # TODO(merge B): hapus
    def test_bentuk_hasil_match_kb(self):
        from tools.rks.kb_match import match_kb
        hit = match_kb("overhaul tangki", self.data)
        self.assertEqual(MATCH_KEYS, set(hit))
        self.assertEqual("cocok_penuh", hit["kelas"])
        self.assertIn(hit["tingkat"], (0, 1))
        self.assertEqual({"jenis", "objek", "kode_aset", "sub_jenis"}, set(hit["judul_terbaca"]))
        for key in ("source_id", "filename", "judul", "jenis", "objek", "sub_jenis"):
            self.assertIn(key, hit["sumber"])
        self.assertNotIn("path", hit["sumber"])
        self.assertNotIn("search_text", hit["sumber"])
        self.assertIsInstance(hit["kandidat"], list)
        self.assertIsInstance(hit["ditolak"], list)
        if hit["tingkat"] == 1:
            self.assertEqual("Jenis kegiatan dan objek sama dengan RKS acuan.", hit["alasan"])

        miss = match_kb("jasa konsultansi pengembangan sistem informasi", self.data)
        self.assertEqual(MATCH_KEYS, set(miss))
        self.assertEqual("tidak_ada", miss["kelas"])
        self.assertIsNone(miss["tingkat"])
        self.assertIsNone(miss["sumber"])
        self.assertEqual([], miss["kandidat"])
        self.assertEqual("Belum ada RKS di knowledge base yang sesuai.", miss["alasan"])


class PerluKonfirmasiSchemaTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.data = root / "data"
        self.data.mkdir()
        self.output = root / "output"
        _fixture_pdf(self.data / "RKS-overhaul-tangki-001.pdf")
        llm = patch("tools.rks.llm.complete", return_value=None)
        llm.start()
        self.addCleanup(llm.stop)

    @unittest.expectedFailure  # TODO(merge B dan C): hapus
    def test_bentuk_payload_perlu_konfirmasi(self):
        from tools.rks.service import create_document
        result = create_document("sewa kendaraan operasional", data_dir=self.data,
                                 output_dir=self.output, render_preview=False)
        self.assertEqual({"status", "mode", "request_query", "kb_match", "usulan", "message"}, set(result))
        self.assertEqual("perlu_konfirmasi", result["status"])
        self.assertEqual("perlu konfirmasi", result["mode"])
        self.assertEqual("sewa kendaraan operasional", result["request_query"])
        self.assertEqual(MATCH_KEYS, set(result["kb_match"]))
        self.assertNotEqual("cocok_penuh", result["kb_match"]["kelas"])
        self.assertEqual(USULAN_KEYS, set(result["usulan"]))
        self.assertEqual({"jenis_pengadaan", "sub_jenis", "kualifikasi_csms", "golongan_usaha"},
                         set(result["usulan"]["alasan"]))
        self.assertIn(result["usulan"]["sub_jenis"], SUB_JENIS)
        self.assertIn(result["usulan"]["kualifikasi_csms"], ("Tinggi", "Sedang", "Rendah"))
        self.assertIn(result["usulan"]["golongan_usaha"], ("Kecil", "Menengah", "Besar"))
        for key in ("artifact_id", "docx_url", "preview_url"):
            self.assertNotIn(key, result)
        self.assertFalse(self.output.exists() and any(self.output.iterdir()))


class PrepareComposeLinkSchemaTest(unittest.TestCase):
    @unittest.expectedFailure  # TODO(merge G): hapus
    def test_bentuk_hasil_prepare_rks_compose_link(self):
        import agent
        raw = agent.prepare_rks_compose_link.func(judul="Sewa Kendaraan Operasional 24 Bulan",
                                                  kualifikasi_csms="Sedang", golongan_usaha="Menengah")
        data = json.loads(raw) if isinstance(raw, str) else raw
        self.assertEqual({"status", "judul", "kualifikasi_csms", "golongan_usaha", "rks_page_url", "message"},
                         set(data))
        self.assertEqual("siap_disusun", data["status"])
        self.assertEqual("/generate-rks?judul=Sewa%20Kendaraan%20Operasional%2024%20Bulan&csms=Sedang"
                         "&golongan=Menengah", data["rks_page_url"])


if __name__ == "__main__":
    unittest.main()
