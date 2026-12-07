"""Pencocokan KB tingkat 0-5, penurunan, penolakan, tie-break, contoh_refs, dan /api/rks/match."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tools.rks import kb_match
from tools.rks.kb_match import contoh_refs, match_kb, source_profile
from tools.rks.catalog import list_sources, search_sources


def make_pdf(path: Path, *lines: str):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        y = 60
        for line in lines:
            page.insert_text((50, y), line)
            y += 18
        pdf.save(path)


class KbMatchTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        # Tanpa metadata nyata: profil otomatis dari nama berkas.
        meta = patch.object(kb_match, "_metadata", return_value={})
        meta.start()
        self.addCleanup(meta.stop)

    def pdf(self, name, *lines):
        make_pdf(self.data / name, *(lines or ("RENCANA KERJA DAN SYARAT", name)))

    def test_tingkat_0_kode_aset(self):
        self.pdf("RKS-041T314-uji.pdf")
        self.pdf("RKS-overhaul-tangki-9.pdf")
        hit = match_kb("tolong buatkan 41T-314", self.data)
        self.assertEqual(("cocok_penuh", 0), (hit["kelas"], hit["tingkat"]))
        self.assertEqual("RKS-041T314-uji.pdf", hit["sumber"]["filename"])
        self.assertEqual("Kode aset sama dengan RKS acuan.", hit["alasan"])

    def test_tingkat_0_kode_di_halaman_awal(self):
        self.pdf("RKS-dokumen-a.pdf", "Overhaul tangki 036T777 area 30")
        hit = match_kb("overhaul 36T777", self.data)
        self.assertEqual(0, hit["tingkat"])

    def test_tingkat_1_jenis_dan_objek(self):
        self.pdf("RKS-overhaul-tangki-1.pdf")
        hit = match_kb("overhaul tangki", self.data)
        self.assertEqual(("cocok_penuh", 1), (hit["kelas"], hit["tingkat"]))
        self.assertEqual("Jenis kegiatan dan objek sama dengan RKS acuan.", hit["alasan"])

    def test_tingkat_1_judul_tanpa_objek(self):
        self.pdf("RKS-overhaul-tangki-1.pdf")
        self.assertEqual(1, match_kb("jasa overhaul", self.data)["tingkat"])

    def test_tingkat_2_jenis_sama_objek_beda(self):
        self.pdf("RKS-overhaul-pompa-1.pdf")
        hit = match_kb("overhaul tangki", self.data)
        self.assertEqual(("mirip_sebagian", 2), (hit["kelas"], hit["tingkat"]))
        self.assertEqual([], hit["kandidat"])

    def test_tingkat_3_objek_dan_sub_jenis_sama(self):
        self.pdf("RKS-pembangunan-tangki-1.pdf")
        hit = match_kb("pemasangan tangki", self.data)
        self.assertEqual(("mirip_sebagian", 3), (hit["kelas"], hit["tingkat"]))

    def test_tingkat_4_hanya_bila_judul_tanpa_objek(self):
        self.pdf("RKS-pembangunan-gedung-1.pdf")
        hit = match_kb("jasa pemasangan", self.data)
        self.assertEqual(("mirip_sebagian", 4), (hit["kelas"], hit["tingkat"]))
        # Judul yang menyebut objek yang tidak ada di KB tidak memakai contoh sekelompok.
        miss = match_kb("pemasangan pompa", self.data)
        self.assertEqual("tidak_ada", miss["kelas"])
        self.assertIsNone(miss["sumber"])

    def test_tingkat_5_objek_sama_sub_jenis_beda(self):
        self.pdf("RKS-perbaikan-tangki-1.pdf")
        hit = match_kb("pembangunan tangki", self.data)
        self.assertEqual(("mirip_sebagian", 5), (hit["kelas"], hit["tingkat"]))

    def test_tidak_dapat_disalin_diturunkan_ke_tingkat_2(self):
        self.pdf("RKS-sewa-kapal-1.pdf")
        with patch.object(kb_match, "_metadata", return_value={
                "RKS-sewa-kapal-1.pdf": {"judul": "Sewa Kapal", "jenis": ["sewa"], "objek": ["kapal"],
                                         "sub_jenis": "angkutan_sewa", "teks_tersedia": True,
                                         "dapat_disalin": False, "lokasi": []}}):
            hit = match_kb("sewa kapal", self.data)
        self.assertEqual(("mirip_sebagian", 2), (hit["kelas"], hit["tingkat"]))
        self.assertEqual("RKS acuan terlalu spesifik untuk disalin; dipakai sebagai contoh.", hit["alasan"])
        self.assertEqual("Sewa Kapal", hit["sumber"]["judul"])

    def test_tanpa_teks_masuk_ditolak(self):
        with pymupdf.open() as pdf:
            pdf.new_page()
            pdf.save(self.data / "RKS-pengeboran-sumur-scan.pdf")
        hit = match_kb("pengeboran sumur", self.data)
        self.assertEqual("tidak_ada", hit["kelas"])
        self.assertIn({"filename": "RKS-pengeboran-sumur-scan.pdf", "alasan": "tanpa lapisan teks"}, hit["ditolak"])

    def test_tie_break_nama_berkas_dan_kandidat(self):
        self.pdf("RKS-overhaul-tangki-b.pdf")
        self.pdf("RKS-overhaul-tangki-a.pdf")
        hit = match_kb("overhaul tangki", self.data)
        self.assertEqual("RKS-overhaul-tangki-a.pdf", hit["sumber"]["filename"])
        self.assertEqual(["RKS-overhaul-tangki-b.pdf"], [c["filename"] for c in hit["kandidat"]])
        self.assertEqual({"source_id", "filename", "tingkat"}, set(hit["kandidat"][0]))

    def test_irisan_lebih_banyak_menang(self):
        self.pdf("RKS-a-overhaul-pompa-tangki.pdf")
        self.pdf("RKS-b-overhaul-tangki.pdf")
        hit = match_kb("overhaul tangki", self.data)
        self.assertEqual("RKS-a-overhaul-pompa-tangki.pdf", hit["sumber"]["filename"])

    def test_profil_kosong_tidak_ada_dan_tanpa_path(self):
        self.pdf("RKS-overhaul-tangki-1.pdf")
        hit = match_kb("tolong buatkan dokumen", self.data)
        self.assertEqual(("tidak_ada", None, None), (hit["kelas"], hit["tingkat"], hit["sumber"]))
        ok = match_kb("overhaul tangki", self.data)
        self.assertNotIn("path", ok["sumber"])
        self.assertNotIn("search_text", ok["sumber"])

    def test_search_sources_hanya_cocok_penuh_format_lama(self):
        self.pdf("RKS-overhaul-tangki-1.pdf")
        self.pdf("RKS-pembangunan-tangki-3.pdf")
        found = search_sources("overhaul tangki", self.data)
        self.assertEqual(["RKS-overhaul-tangki-1.pdf"], [s["filename"] for s in found])
        for key in ("score", "match_score", "matched_terms", "path", "source_id"):
            self.assertIn(key, found[0])
        self.assertEqual([], search_sources("pemasangan tangki", self.data))

    def test_source_profile_metadata_dan_otomatis(self):
        self.pdf("RKS-overhaul-tangki-1.pdf")
        source = list_sources(self.data)[0]
        auto = source_profile(source)
        self.assertFalse(auto["dari_metadata"])
        self.assertEqual((["overhaul"], ["tangki"], "pemeliharaan"), (auto["jenis"], auto["objek"], auto["sub_jenis"]))
        self.assertTrue(auto["teks_tersedia"] and auto["dapat_disalin"])
        self.assertEqual("RKS-overhaul-tangki-1", auto["judul"])
        with patch.object(kb_match, "_metadata", return_value={source["filename"]: {
                "judul": "Judul Meta", "jenis": ["restorasi"], "objek": ["gedung"], "sub_jenis": "pemeliharaan",
                "teks_tersedia": True, "dapat_disalin": True, "lokasi": ["X"]}}):
            meta = source_profile(source)
        self.assertTrue(meta["dari_metadata"])
        self.assertEqual("Judul Meta", meta["judul"])

    def test_contoh_refs_empat_kunci_dan_batas(self):
        lines = ["RENCANA KERJA DAN SYARAT"] + [f"Baris umum {i}" for i in range(5)] + [
            "RUANG LINGKUP PEKERJAAN", "Pekerjaan pelat dan cat."] + [f"isi {i} " + "x" * 60 for i in range(20)] + [
            "Kualifikasi penyedia jasa", "Ketentuan administrasi dan syarat"]
        self.pdf("RKS-overhaul-tangki-1.pdf", *lines)
        source = list_sources(self.data)[0]
        refs = contoh_refs(source, max_chars=300)
        self.assertEqual({"umum", "lingkup", "evaluasi", "ketentuan"}, set(refs))
        self.assertTrue(all(len(v) <= 300 for v in refs.values()))
        self.assertIn("LINGKUP", refs["lingkup"].upper())
        self.assertIn("RENCANA KERJA", refs["umum"])
        public = {k: v for k, v in source.items() if k not in {"path", "search_text"}}
        with patch.object(kb_match, "DATA_DIR", self.data):
            self.assertEqual({"umum", "lingkup", "evaluasi", "ketentuan"}, set(contoh_refs(public)))

    def test_contoh_refs_berkas_hilang_kosong(self):
        refs = contoh_refs({"filename": "tidak-ada.pdf", "path": str(self.data / "tidak-ada.pdf")})
        self.assertEqual({"umum": "", "lingkup": "", "evaluasi": "", "ketentuan": ""}, refs)


class ApiMatchTest(unittest.TestCase):
    def test_api_match_mengembalikan_kb_match_dan_usulan(self):
        from api import rks as api_rks
        app = FastAPI()
        app.include_router(api_rks.router)
        usulan = {"jenis_pengadaan": "Jasa", "sub_jenis": "konstruksi", "kualifikasi_csms": "Sedang",
                  "golongan_usaha": "Menengah", "alasan": {}}
        with TemporaryDirectory() as tmp:
            make_pdf(Path(tmp) / "RKS-overhaul-tangki-1.pdf", "RENCANA KERJA", "OVERHAUL TANGKI")
            with patch.object(api_rks, "match_kb", wraps=lambda judul: match_kb(judul, Path(tmp))), \
                    patch("tools.rks.usulan.usulan_paket", return_value=usulan):
                client = TestClient(app)
                res = client.post("/api/rks/match", json={"judul": "overhaul tangki"})
                self.assertEqual(200, res.status_code)
                body = res.json()
                self.assertEqual({"kb_match", "usulan"}, set(body))
                self.assertEqual("cocok_penuh", body["kb_match"]["kelas"])
                self.assertEqual(usulan, body["usulan"])
                self.assertEqual(422, client.post("/api/rks/match", json={"judul": "ab"}).status_code)


if __name__ == "__main__":
    unittest.main()
