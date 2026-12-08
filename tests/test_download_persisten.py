"""Uji unduhan persisten (kontrak-03 §3, paket D). DB tidak disentuh: seam atau psycopg di-patch."""
from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tools import generated_files as gf

DOCX_MT = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class PangkasDanSkemaTest(unittest.TestCase):
    def test_simpan_memangkas_retensi(self):
        panggilan = []
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://uji"}), \
                mock.patch.object(gf, "_put"), mock.patch.object(gf, "_prune", panggilan.append):
            self.assertTrue(gf.simpan("A.docx", b"x"))
        self.assertEqual([gf.RETENSI_HARI], panggilan)

    def test_galat_prune_tidak_menggagalkan_simpan(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://uji"}), \
                mock.patch.object(gf, "_put"), mock.patch.object(gf, "_prune", side_effect=RuntimeError("x")):
            self.assertTrue(gf.simpan("A.docx", b"x"))

    def test_sql_memakai_tabel_dan_tidak_menyentuh_jaringan(self):
        sql = []
        conn = mock.MagicMock()
        conn.__enter__.return_value = conn
        conn.execute.side_effect = lambda q, *a: sql.append(q) or mock.MagicMock(fetchone=lambda: None)
        fake = types.SimpleNamespace(connect=lambda *a, **k: conn)
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://uji"}), \
                mock.patch.dict(sys.modules, {"psycopg": fake}):
            gf._put("A.docx", DOCX_MT, b"x")
            self.assertIsNone(gf._get("A.docx"))
            gf._prune(30)
        gabung = " ".join(sql)
        self.assertIn("CREATE TABLE IF NOT EXISTS generated_files", gabung)
        self.assertIn("ON CONFLICT (filename)", gabung)
        self.assertIn("DELETE FROM generated_files", gabung)

    def test_ambil_menolak_nama_tidak_aman(self):
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://uji"}), \
                mock.patch.object(gf, "_get", side_effect=AssertionError("tidak boleh dipanggil")):
            self.assertIsNone(gf.ambil("../rahasia.docx"))
            self.assertIsNone(gf.ambil("a.exe"))


class EndpointTest(unittest.TestCase):
    def setUp(self):
        from fastapi.testclient import TestClient
        import api.main as main
        self.main = main
        self.client = TestClient(main.app)

    def _get(self, nama, simpanan=None):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(self.main, "OUTPUT_DIR", Path(tmp)), \
                mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://uji"}), \
                mock.patch.object(gf, "_get", lambda f: (simpanan or {}).get(f)):
            return self.client.get(f"/api/download/{nama}")

    def test_pdf_dari_penyimpanan(self):
        r = self._get("Hasil.pdf", {"Hasil.pdf": (b"%PDF", "application/pdf")})
        self.assertEqual(200, r.status_code)
        self.assertEqual("application/pdf", r.headers["content-type"])

    def test_traversal_tidak_keluar_dan_404(self):
        r = self._get("..%2F..%2Fetc%2Fpasswd.docx")
        self.assertEqual(404, r.status_code)

    def test_db_mati_tetap_404_jelas(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(self.main, "OUTPUT_DIR", Path(tmp)), \
                mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://uji"}), \
                mock.patch.object(gf, "_get", side_effect=RuntimeError("db mati")):
            r = self.client.get("/api/download/X.docx")
        self.assertEqual(404, r.status_code)
        self.assertIn("dimulai ulang", r.json()["detail"])


class ConvertSimpanTest(unittest.TestCase):
    def test_titik_simpan_ada_di_convert(self):
        import ast
        sumber = (Path(__file__).resolve().parent.parent / "agent.py").read_text(encoding="utf-8")
        fungsi = next(n for n in ast.parse(sumber).body
                      if isinstance(n, ast.FunctionDef) and n.name == "convert_pdf_to_docx")
        self.assertIn("generated_files.simpan_dari_path(output_path)", ast.get_source_segment(sumber, fungsi))


if __name__ == "__main__":
    unittest.main()
