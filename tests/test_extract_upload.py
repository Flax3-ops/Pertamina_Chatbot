"""Validasi unggahan dan ekstraksi ZIP aman (kontrak-02 §5.7a, §11.1 #7). TERKUNCI. ZIP dibuat di memori."""
from __future__ import annotations

import io
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tools.extract import upload

PDF = b"%PDF-1.4 sintetis"
DOCX = b"PK docx sintetis"
XLSX = b"PK xlsx sintetis"


def buat_zip(entri: list, *, symlink: str | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for nama, isi in entri:
            zf.writestr(nama, isi)
        if symlink:
            info = zipfile.ZipInfo(symlink)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(info, "/etc/passwd")
    return buf.getvalue()


def sisa_tmp() -> set:
    return {p.name for p in Path(tempfile.gettempdir()).glob(upload.PREFIX_TMP + "*")}


class UnggahanKonstantaTest(unittest.TestCase):
    """Lulus sejak P0: konstanta terkunci di stub."""

    def test_konstanta(self):
        self.assertEqual(upload.MAKS_BERKAS, 10)
        self.assertEqual(upload.MAKS_BYTES, 20 * 1024 * 1024)
        self.assertEqual(upload.EKSTENSI_ZIP, frozenset({".pdf", ".doc", ".docx", ".xls", ".xlsx"}))
        self.assertTrue(issubclass(upload.UnggahanDitolak, ValueError))


@unittest.expectedFailure  # hapus saat merge A
class UnggahanZipTest(unittest.TestCase):
    def test_zip_normal(self):
        sebelum = sisa_tmp()
        berkas, dilewati = upload.ekstrak_zip("paket.zip", buat_zip(
            [("a.pdf", PDF), ("sub/b.docx", DOCX), ("c.xlsx", XLSX)]))
        self.assertEqual(sorted(berkas), sorted([("a.pdf", PDF), ("b.docx", DOCX), ("c.xlsx", XLSX)]))
        self.assertEqual(dilewati, [])
        self.assertEqual(sisa_tmp(), sebelum)

    def test_path_traversal_dan_absolut_ditolak(self):
        for nama in ("../x.pdf", "sub/../../x.pdf", "/abs.pdf", "C:/x.pdf", "..\\x.pdf"):
            with self.subTest(nama):
                sebelum = sisa_tmp()
                with self.assertRaises(upload.UnggahanDitolak):
                    upload.ekstrak_zip("jahat.zip", buat_zip([("ok.pdf", PDF), (nama, PDF)]))
                self.assertEqual(sisa_tmp(), sebelum)

    def test_symlink_ditolak(self):
        with self.assertRaises(upload.UnggahanDitolak):
            upload.ekstrak_zip("link.zip", buat_zip([("ok.pdf", PDF)], symlink="tautan.pdf"))

    def test_terlalu_banyak_entri(self):
        entri = [(f"f{i}.pdf", PDF) for i in range(upload.MAKS_ZIP_ENTRI + 1)]
        with self.assertRaises(upload.UnggahanDitolak):
            upload.ekstrak_zip("banyak.zip", buat_zip(entri))

    def test_zip_bomb(self):
        isi = b"\0" * (2 * 1024 * 1024)
        with mock.patch.object(upload, "MAKS_ZIP_TOTAL", 1024 * 1024):
            with self.assertRaises(upload.UnggahanDitolak):
                upload.ekstrak_zip("bomb.zip", buat_zip([("a.pdf", isi)]))

    def test_zip_rusak(self):
        with self.assertRaises(upload.UnggahanDitolak):
            upload.ekstrak_zip("rusak.zip", b"PK\x03\x04 bukan zip utuh")

    def test_entri_dilewati(self):
        berkas, dilewati = upload.ekstrak_zip("campur.zip", buat_zip([
            ("a.pdf", PDF), ("data.csv", b"a,b"), ("prog.exe", b"MZ"), ("dalam.zip", buat_zip([("x.pdf", PDF)])),
            ("__MACOSX/a.pdf", PDF), ("~$draft.docx", DOCX), (".tersembunyi.pdf", PDF)]))
        self.assertEqual(berkas, [("a.pdf", PDF)])
        self.assertEqual(sorted(d["filename"] for d in dilewati),
                         sorted([".tersembunyi.pdf", "__MACOSX/a.pdf", "data.csv", "dalam.zip", "prog.exe",
                                 "~$draft.docx"]))
        self.assertTrue(all(d["reason"] for d in dilewati))

    def test_nama_ganda(self):
        berkas, _ = upload.ekstrak_zip("ganda.zip", buat_zip([("x/a.pdf", PDF), ("y/a.pdf", PDF + b"2")]))
        self.assertEqual(sorted(n for n, _ in berkas), ["a (2).pdf", "a.pdf"])

    def test_validasi_unggahan(self):
        upload.validasi_unggahan([(f"f{i}.pdf", PDF) for i in range(10)])
        with self.assertRaises(upload.UnggahanDitolak) as ctx:
            upload.validasi_unggahan([(f"f{i}.pdf", PDF) for i in range(11)])
        self.assertIn("Maksimal 10 berkas", str(ctx.exception))
        with mock.patch.object(upload, "MAKS_BYTES", 4):
            with self.assertRaises(upload.UnggahanDitolak) as ctx:
                upload.validasi_unggahan([("besar.pdf", PDF)])
        self.assertIn("besar.pdf", str(ctx.exception))

    def test_siapkan_unggahan(self):
        berkas, dilewati = upload.siapkan_unggahan([
            ("lepas.pdf", PDF), ("catatan.txt", b"teks"), ("paket.zip", buat_zip([("a.pdf", PDF), ("b.csv", b"x")]))])
        self.assertEqual(berkas, [("lepas.pdf", PDF), ("catatan.txt", b"teks"), ("a.pdf", PDF)])
        self.assertEqual([d["filename"] for d in dilewati], ["b.csv"])


if __name__ == "__main__":
    unittest.main()
