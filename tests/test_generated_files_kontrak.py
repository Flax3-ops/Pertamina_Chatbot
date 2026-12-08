"""Test kontrak unduhan persisten (kontrak-03 §3, §5.1). TERKUNCI: hanya koordinator yang mengubah.

Kelas bertanda expectedFailure memakai fungsi stub; koordinator menghapus penandanya saat paket D di-merge.
DB tidak disentuh: seam _put/_get/_prune di-patch.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import generated_files as gf

DOCX_MT = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class GeneratedFilesKonstantaTest(unittest.TestCase):
    """Lulus sejak P0."""

    def test_konstanta(self):
        self.assertEqual(20 * 1024 * 1024, gf.MAKS_BYTES)
        self.assertEqual(30, gf.RETENSI_HARI)
        self.assertEqual((".docx", ".pdf"), gf.EKSTENSI)

    def test_nama_aman(self):
        for ok in ("RKS_Judul 1.docx", "a-b_c (2).PDF", "Hasil.docx"):
            self.assertTrue(gf.NAMA_AMAN.fullmatch(ok), ok)
        for buruk in ("../x.docx", "a/b.docx", "a.exe", ".docx", "x.docx.exe", "a\\b.pdf", ""):
            self.assertFalse(gf.NAMA_AMAN.fullmatch(buruk), buruk)

    def test_enabled_mengikuti_database_url(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://x"}):
            self.assertTrue(gf.enabled())
        with mock.patch.dict(os.environ):
            os.environ.pop("DATABASE_URL", None)
            self.assertFalse(gf.enabled())


class _Seam:
    """Gantikan seam DB dengan dict di memori."""

    def __enter__(self):
        self.simpanan = {}
        self.pruned = []
        self.patches = [
            mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://uji"}),
            mock.patch.object(gf, "_put", lambda f, mt, b: self.simpanan.__setitem__(f, (b, mt))),
            mock.patch.object(gf, "_get", lambda f: self.simpanan.get(f)),
            mock.patch.object(gf, "_prune", lambda hari: self.pruned.append(hari)),
        ]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *exc):
        for p in reversed(self.patches):
            p.stop()


# hapus saat merge D
@unittest.expectedFailure
class GeneratedFilesFungsiTest(unittest.TestCase):
    def test_simpan_lalu_ambil(self):
        with _Seam():
            self.assertTrue(gf.simpan("RKS_Uji.docx", b"isi-docx"))
            isi, mt = gf.ambil("RKS_Uji.docx")
        self.assertEqual(b"isi-docx", isi)
        self.assertEqual(DOCX_MT, mt)

    def test_pdf_media_type(self):
        with _Seam():
            self.assertTrue(gf.simpan("Hasil.pdf", b"%PDF-1.4"))
            self.assertEqual("application/pdf", gf.ambil("Hasil.pdf")[1])

    def test_nama_tidak_aman_dan_batas_ukuran(self):
        with _Seam() as s:
            self.assertFalse(gf.simpan("../x.docx", b"a"))
            self.assertFalse(gf.simpan("a.exe", b"a"))
            self.assertFalse(gf.simpan("kosong.docx", b""))
            with mock.patch.object(gf, "MAKS_BYTES", 4):
                self.assertFalse(gf.simpan("besar.docx", b"12345"))
            self.assertEqual({}, s.simpanan)

    def test_tanpa_database_url_tidak_melempar(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("DATABASE_URL", None)
            self.assertFalse(gf.simpan("a.docx", b"x"))
            self.assertIsNone(gf.ambil("a.docx"))

    def test_simpan_dari_path_memakai_nama_dasar(self):
        with _Seam() as s, tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "Dari Path.docx"
            p.write_bytes(b"abc")
            self.assertTrue(gf.simpan_dari_path(p))
            self.assertIn("Dari Path.docx", s.simpanan)

    def test_galat_db_tidak_melempar(self):
        def rusak(*a, **k):
            raise RuntimeError("db mati")
        with _Seam():
            with mock.patch.object(gf, "_put", rusak), mock.patch.object(gf, "_get", rusak):
                self.assertFalse(gf.simpan("a.docx", b"x"))
                self.assertIsNone(gf.ambil("a.docx"))


# hapus saat merge D
@unittest.expectedFailure
class DownloadEndpointPersistenTest(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        import api.main as main
        self.main = main
        self.client = TestClient(main.app)

    def test_unduh_dari_penyimpanan_saat_disk_kosong(self):
        with _Seam() as s, tempfile.TemporaryDirectory() as tmp, mock.patch.object(self.main, "OUTPUT_DIR", Path(tmp)):
            s.simpanan["RKS_Hilang.docx"] = (b"isi-docx", DOCX_MT)
            r = self.client.get("/api/download/RKS_Hilang.docx")
        self.assertEqual(200, r.status_code)
        self.assertEqual(b"isi-docx", r.content)
        self.assertIn("attachment", r.headers.get("content-disposition", ""))

    def test_404_pesan_jelas(self):
        with _Seam(), tempfile.TemporaryDirectory() as tmp, mock.patch.object(self.main, "OUTPUT_DIR", Path(tmp)):
            r = self.client.get("/api/download/Tidak_Ada.docx")
        self.assertEqual(404, r.status_code)
        detail = r.json()["detail"]
        self.assertIn("Tidak_Ada.docx", detail)
        self.assertIn("dimulai ulang", detail)


class DownloadEndpointDiskTest(unittest.TestCase):
    """Lulus sejak P0: disk tetap didahulukan dari penyimpanan DB."""

    def test_disk_didahulukan(self):
        from fastapi.testclient import TestClient
        import api.main as main
        with _Seam() as s, tempfile.TemporaryDirectory() as tmp, mock.patch.object(main, "OUTPUT_DIR", Path(tmp)):
            (Path(tmp) / "Ada.docx").write_bytes(b"dari-disk")
            s.simpanan["Ada.docx"] = (b"dari-db", DOCX_MT)
            r = TestClient(main.app).get("/api/download/Ada.docx")
        self.assertEqual(b"dari-disk", r.content)
