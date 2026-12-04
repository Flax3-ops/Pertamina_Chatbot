import unittest

from api.main import _safe_docx_name
from tools.tender.filenames import MAX_TITLE_LEN, build_docx_name, safe_title


class SafeTitleTest(unittest.TestCase):
    def test_judul_panjang_dipotong_di_batas_kata_dan_angka_dipertahankan(self):
        title = "Pengadaan Jasa Perbaikan Tangki Timbun Kapasitas 5.000 KL pada Terminal BBM Sangat Panjang Sekali Lokasi"
        out = safe_title(title)
        self.assertLessEqual(len(out), MAX_TITLE_LEN)
        self.assertIn("Kapasitas 5000 KL", out)
        self.assertTrue(title.replace("5.000", "5000").startswith(out))
        self.assertFalse(out.endswith((" ", ".", "-")))
        # tidak memotong di tengah kata
        self.assertIn(title.replace("5.000", "5000")[len(out)], " ")

    def test_titik_koma_garis_miring(self):
        out = safe_title("Perbaikan Tangki 03 Kap. 2500 KL, Tangki 17 Kap. 5.000 KL/Jetty: A?")
        self.assertEqual("Perbaikan Tangki 03 Kap 2500 KL Tangki 17 Kap 5000 KL Jetty A", out)
        for ch in "\\/:*?\"<>|,.":
            self.assertNotIn(ch, out)

    def test_judul_pendek_dan_kosong(self):
        self.assertEqual("Tangki Baru", safe_title("Tangki Baru"))
        self.assertEqual("Dokumen", safe_title("  ... "))
        self.assertEqual("Dokumen_Tender_Tangki Baru.docx", build_docx_name("Dokumen_Tender", "Tangki Baru."))

    def test_nama_rk_otomatis_dan_traversal_ditolak(self):
        self.assertEqual("Rancangan_Kontrak_Tangki 5000 KL.docx",
                         _safe_docx_name("", "Tangki 5.000 KL", "Rancangan_Kontrak"))
        from fastapi import HTTPException
        with self.assertRaises(HTTPException):
            _safe_docx_name("../x", "t", "Rancangan_Kontrak")


if __name__ == "__main__":
    unittest.main()
