"""Tidak ada data klien di repo (kontrak-02 §11.1 #6, §12 #8). TERKUNCI.

Membaca `string_sensitif` dari kunci jawaban di luar repo, lalu memeriksa semua berkas yang dilacak git.
Pesan galat hanya menyebut nama berkas dan nomor urut string, tidak pernah string-nya.
"""
from __future__ import annotations

import subprocess
import unittest
from pathlib import Path

from tools.extract import skor

REPO = Path(__file__).resolve().parents[1]
MAKS_BYTES = 5 * 1024 * 1024
EKSTENSI_DILARANG_DI_TESTS = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".png", ".jpg", ".jpeg")


def _sensitif() -> list:
    hasil = set()
    for kasus in ("tender-banjarmasin", "amandemen-palangkaraya"):
        kunci = skor.muat_kunci(kasus) or {}
        hasil.update(s for s in kunci.get("string_sensitif", []) if s and len(s) >= 6)
    return sorted(hasil)


def _basis() -> list:
    """Nama orang di data template IKN (`_string_basis`); dibersihkan paket N (kontrak-03 §4)."""
    hasil = set()
    for kasus in ("tender-banjarmasin", "amandemen-palangkaraya"):
        kunci = skor.muat_kunci(kasus) or {}
        hasil.update(s for s in kunci.get("_string_basis", []) if s and len(s) >= 6)
    return sorted(hasil)


def _tracked() -> list:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8", "replace").split("\0") if p]


@unittest.skipUnless(_sensitif(), "kunci jawaban (string_sensitif) tidak tersedia")
class DataKlienTidakDiRepoTest(unittest.TestCase):
    def test_tidak_ada_string_sensitif(self):
        sensitif = [(i, s.casefold()) for i, s in enumerate(_sensitif())]
        temuan = []
        for rel in _tracked():
            path = REPO / rel
            if not path.is_file() or path.stat().st_size > MAKS_BYTES:
                continue
            teks = path.read_bytes().decode("utf-8", "ignore").casefold()
            temuan.extend(f"{rel} (string #{i})" for i, s in sensitif if s in teks)
        self.assertFalse(temuan, f"data klien ditemukan di berkas repo: {temuan}")

    def test_tidak_ada_dokumen_biner_di_tests(self):
        biner = [p for p in _tracked() if p.startswith("tests/") and p.lower().endswith(EKSTENSI_DILARANG_DI_TESTS)]
        self.assertFalse(biner, f"berkas dokumen/gambar di tests/: {biner}")


@unittest.skipUnless(_basis(), "kunci jawaban (_string_basis) tidak tersedia")
class StringBasisTidakDiRepoTest(unittest.TestCase):
    # hapus saat merge N
    @unittest.expectedFailure
    def test_tidak_ada_string_basis(self):
        basis = [(i, s.casefold()) for i, s in enumerate(_basis())]
        temuan = []
        for rel in _tracked():
            path = REPO / rel
            if not path.is_file() or path.stat().st_size > MAKS_BYTES:
                continue
            teks = path.read_bytes().decode("utf-8", "ignore").casefold()
            temuan.extend(f"{rel} (basis #{i})" for i, s in basis if s in teks)
        self.assertFalse(temuan, f"nama orang template IKN ditemukan di berkas repo: {temuan}")


if __name__ == "__main__":
    unittest.main()
