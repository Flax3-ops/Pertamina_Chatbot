"""T4: pratinjau DOCX per halaman blok + daftar bagian, agar dokumen panjang (RK dari DP3) bisa dilihat utuh."""
import unittest

from fastapi.testclient import TestClient

from tools.tender.contract import render_rancangan_kontrak_docx
from tools.tender.docx_preview import docx_blocks


def _rk_besar():
    lines = []
    for n in range(1, 3500):
        if n % 15 == 1:
            lines.append(f"II.{n // 15 + 1} Subbab sintetis {n}")
        lines.append(f"Penyedia wajib melaksanakan pekerjaan sintetis nomor {n}.")
    items = [{"no": i, "uraian": f"Item sintetis {i}", "volume": i, "satuan": "m2"} for i in range(1, 658)]
    return render_rancangan_kontrak_docx({"nama_pengadaan": "Sintetis", "lingkup_teks": "\n".join(lines),
                                          "lingkup_sumber": "paket RKS", "boq_items": items})


class DocxPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = _rk_besar()

    def test_bagian_rk_terdeteksi_dan_bisa_dilompati(self):
        first = docx_blocks(self.data)
        self.assertGreater(first["total_blocks"], 3000)
        self.assertTrue(first["truncated"])
        self.assertEqual(3000, first["next_offset"])
        titles = [s["title"] for s in first["sections"]]
        self.assertEqual(["POKOK-POKOK KONTRAK"] + [f"LAMPIRAN {c}" for c in "ABCDEFG"], titles)
        # Lampiran C (BoQ) ada setelah blok 3000: dulu tidak pernah tampil di pratinjau.
        idx_c = next(s["index"] for s in first["sections"] if s["title"] == "LAMPIRAN C")
        self.assertGreater(idx_c, 3000)
        page = docx_blocks(self.data, max_blocks=50, offset=idx_c)
        self.assertEqual({"type": "p", "text": "LAMPIRAN C", "bold": True, "center": True}, page["blocks"][0])
        boq = next(b for b in page["blocks"] if b["type"] == "table" and len(b["rows"]) > 600)
        self.assertEqual(["1", "Item sintetis 1", "1", "m2", "[belum diisi]", "[belum diisi]"], boq["rows"][1])

    def test_halaman_bersambung_mencakup_seluruh_dokumen(self):
        blocks, offset, total = [], 0, None
        while offset is not None:
            page = docx_blocks(self.data, max_blocks=1000, offset=offset)
            self.assertEqual(offset, page["offset"])
            blocks += page["blocks"]
            offset, total = page["next_offset"], page["total_blocks"]
        self.assertEqual(total, len(blocks))
        self.assertEqual(blocks, docx_blocks(self.data, max_blocks=100000)["blocks"])
        self.assertFalse(docx_blocks(self.data, max_blocks=100000)["truncated"])

    def test_offset_lewat_akhir_kosong(self):
        page = docx_blocks(self.data, offset=10 ** 6)
        self.assertEqual([], page["blocks"])
        self.assertIsNone(page["next_offset"])

    def test_endpoint_meneruskan_offset(self):
        import tempfile
        from pathlib import Path
        from unittest import mock
        from api.main import app
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "Rancangan_Kontrak_Sintetis.docx").write_bytes(self.data)
            with mock.patch("api.main.OUTPUT_DIR", Path(tmp)):
                client = TestClient(app)
                res = client.get("/api/tender/preview/Rancangan_Kontrak_Sintetis.docx",
                                 params={"offset": 3000, "max_blocks": 10}).json()
                self.assertEqual(3000, res["offset"])
                self.assertEqual(10, len(res["blocks"]))
                self.assertEqual(8, len(res["sections"]))
                self.assertEqual(200, client.get("/api/tender/preview/Rancangan_Kontrak_Sintetis.docx",
                                                 params={"offset": -5}).status_code)


if __name__ == "__main__":
    unittest.main()
