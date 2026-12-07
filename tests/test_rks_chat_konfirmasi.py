"""Paket G: alur usul-konfirmasi RKS di chat (K§5.11, K§6.4, K§8.3)."""
import json
import unittest
from urllib.parse import parse_qs, urlparse

from langchain_core.messages import ToolMessage

import agent
from tools.rks.chat import current_document


def _link(**kw):
    raw = agent.prepare_rks_compose_link.func(**kw)
    return json.loads(raw) if isinstance(raw, str) else raw


class PrepareLinkTest(unittest.TestCase):
    def test_valid(self):
        data = _link(judul="Sewa Kendaraan Operasional 24 Bulan", kualifikasi_csms="Sedang",
                     golongan_usaha="Menengah")
        self.assertEqual("siap_disusun", data["status"])
        self.assertEqual("/generate-rks?judul=Sewa%20Kendaraan%20Operasional%2024%20Bulan&csms=Sedang"
                         "&golongan=Menengah", data["rks_page_url"])

    def test_url_encoding_spasi_dan_ampersand(self):
        judul = "Jasa Kebersihan & Pengamanan Kantor"
        data = _link(judul=judul, kualifikasi_csms="Rendah", golongan_usaha="Kecil")
        url = data["rks_page_url"]
        self.assertIn("Kebersihan%20%26%20Pengamanan", url)
        self.assertNotIn(" ", url)
        qs = parse_qs(urlparse(url).query)
        self.assertEqual([judul], qs["judul"])
        self.assertEqual(["Rendah"], qs["csms"])
        self.assertEqual(["Kecil"], qs["golongan"])

    def test_nilai_tidak_valid_gagal(self):
        for kw in ({"kualifikasi_csms": "Sangat Tinggi", "golongan_usaha": "Kecil"},
                   {"kualifikasi_csms": "Tinggi", "golongan_usaha": "Raksasa"}):
            data = _link(judul="Sewa Kendaraan Operasional", **kw)
            self.assertEqual("gagal", data["status"])
            self.assertTrue(data["message"])
        self.assertEqual("gagal", _link(judul="pendek", kualifikasi_csms="Tinggi",
                                        golongan_usaha="Kecil")["status"])

    def test_tool_terdaftar_dan_prompt(self):
        self.assertIn("prepare_rks_compose_link", [t.name for t in agent.tools])
        self.assertIn("prepare_rks_compose_link", agent.RKS_POLICY)
        self.assertIn("perlu_konfirmasi", agent.RKS_POLICY)
        doc = agent.create_rks_document.description
        self.assertNotIn("general template", doc.lower())


class CurrentDocumentKonfirmasiTest(unittest.TestCase):
    def test_perlu_konfirmasi_bukan_dokumen(self):
        payload = {"status": "perlu_konfirmasi", "mode": "perlu konfirmasi", "request_query": "sewa kendaraan",
                   "kb_match": {"kelas": "mirip_sebagian", "sumber": {"filename": "RKS-COA .pdf.pdf"}},
                   "usulan": {}, "message": "Belum ada RKS acuan."}
        msg = ToolMessage(content=json.dumps(payload), name="create_rks_document", tool_call_id="1")
        result = current_document([msg])
        self.assertIsNone(result["pdf_path"])
        self.assertEqual("", result["source_file"])
        self.assertEqual("", result["content"])
        self.assertEqual("perlu_konfirmasi", result["rks_result"]["status"])
        self.assertNotIn("COA", result["title"])


if __name__ == "__main__":
    unittest.main()
