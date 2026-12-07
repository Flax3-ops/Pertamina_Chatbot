"""Gelombang 3d: sambungan nyata Generate RKS (3b) -> Dokumen Tender & Rancangan Kontrak (3c).

RKS disusun dengan kode 3b yang sebenarnya (LLM dan KB dimatikan, sehingga memakai isi dasar),
lalu dibaca oleh endpoint 3c. Lampiran B Rancangan Kontrak harus sama persis dengan ruang lingkup RKS,
baik di manifest (`paket.ruang_lingkup.teks`) maupun di DOCX RKS. Tanpa jaringan; arsip kontrak di-mock.
"""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

from api.main import app
from tools.rks import compose
from tools.rks.render import read_lingkup_from_docx
from tools.tender.contract import lampiran_b_text
from tools.tender.paket import load_paket as real_load_paket

JUDUL = "Pengadaan Jasa Perbaikan Tangki Timbun Kapasitas 5.000 KL"


KB_TIDAK_ADA = {"kelas": "tidak_ada", "tingkat": None, "sumber": None, "kandidat": [], "ditolak": [],
                "judul_terbaca": {"jenis": [], "objek": [], "kode_aset": [], "sub_jenis": None},
                "alasan": "Belum ada RKS di knowledge base yang sesuai."}


def _no_llm(prompt, **kwargs):
    return None


class IntegrasiRksTenderTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.rks_dir, self.out = root / "rks", root / "tender"
        self.rks_dir.mkdir()
        self.out.mkdir()
        patches = [
            mock.patch("tools.rks.llm.complete", _no_llm),
            mock.patch("tools.rks.compose.match_kb", lambda *a, **k: KB_TIDAK_ADA),
            mock.patch("api.main.OUTPUT_DIR", self.out),
            mock.patch("tools.tender.docx.OUTPUT_DIR", self.out),
            mock.patch("api.main.load_paket", lambda aid: real_load_paket(aid, output_dir=self.rks_dir)),
            mock.patch("api.main.ContractArchive"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.manifest = compose.compose_rks(JUDUL, "Tinggi", "Besar", output_dir=self.rks_dir, render_preview=False)
        self.aid = self.manifest["artifact_id"]
        self.paket = self.manifest["paket"]
        self.client = TestClient(app)

    def test_paket_rks_terbaca_di_halaman_tender(self):
        info = self.client.get(f"/api/tender/rks-info/{self.aid}").json()
        self.assertEqual("paket", info["sumber"])
        self.assertEqual(JUDUL, info["judul"])
        self.assertEqual("Tinggi", info["kualifikasi_csms"])
        self.assertEqual("Besar", info["golongan_usaha"])
        self.assertEqual(self.paket["ruang_lingkup"]["teks"], info["ruang_lingkup"]["teks"])

    def test_lampiran_b_sama_persis_dengan_lingkup_rks(self):
        lingkup = self.paket["ruang_lingkup"]["teks"]
        self.assertTrue(lingkup.strip(), "RKS harus punya teks lingkup walau tanpa LLM/KB")
        # Paket di manifest sama dengan Lingkup Pekerjaan yang tertulis di DOCX RKS.
        self.assertEqual(lingkup, read_lingkup_from_docx(self.rks_dir / self.aid / "RKS.docx"))

        res = self.client.post("/api/tender/contract", json={
            "nama_pengadaan": JUDUL, "rks_artifact_id": self.aid,
            "lingkup_teks": "teks lain yang tidak boleh dipakai", "lingkup_sumber": "manual"}).json()
        self.assertIn("filename", res, res)
        rk = self.client.get(f"/api/tender/contract/download/{res['filename']}")
        self.assertEqual(200, rk.status_code)
        self.assertEqual(rk.content[:2], b"PK")
        self.assertEqual(lingkup, lampiran_b_text(rk.content))


if __name__ == "__main__":
    unittest.main()
