"""Lingkup B-II dari tabel 'pekerjaan tambah' surat vendor (Rencana-04, brief-04 §2.3). Data sintetis.

Test bertanda `expectedFailure` dikunci paket P0 dan dibuat lulus paket L (dekorator dicabut koordinator).
"""
from __future__ import annotations

import inspect
import re
import unittest
from pathlib import Path
from unittest import mock

from tests.fixtures.t3 import sintetis as S
from tools.amendment import autofill, lingkup
from tools.extract.schema import STATUS_DITEMUKAN, STATUS_KOSONG

BUILDER = Path(__file__).resolve().parents[1] / "tools" / "amendment" / "builder.py"


def _rapat(teks: str) -> str:
    return re.sub(r"\s+", " ", teks).strip().casefold()


def _normal(items: list) -> list:
    """Bentuk pembanding: judul/sub/poin dirapatkan dan di-casefold; sub berupa str disamakan dengan dict."""
    hasil = []
    for it in items:
        subs = []
        for sub in it.get("sub_items", []):
            if isinstance(sub, dict):
                subs.append((_rapat(sub.get("title", "")), [_rapat(b) for b in sub.get("bullets", [])]))
            else:
                subs.append((_rapat(str(sub)), []))
        hasil.append((_rapat(it.get("title", "")), subs))
    return hasil


def _dokumen(nama=S.NAMA_SURAT_VENDOR, raw=None, peran="surat_kontraktor") -> dict:
    return autofill._siapkan(nama, raw if raw is not None else S.pdf_surat_vendor(), peran)


def _autofill(dasar: list) -> dict:
    with mock.patch("tools.extract.llm.complete_json", return_value=None):
        return autofill.autofill_amandemen(None, None, dasar, pakai_llm=False)


class AntarmukaLingkupTest(unittest.TestCase):
    def test_signature(self):
        self.assertEqual(["dokumen"], list(inspect.signature(lingkup.ekstrak_scope_items).parameters))

    def test_fixture_punya_tabel_dan_peran(self):
        d = _dokumen()
        self.assertEqual("surat_kontraktor", d["peran"])
        teks_tabel = " ".join(" ".join(c for c in row) for _, rows in d["tables"] for row in rows).casefold()
        self.assertIn("pekerjaan tambah", teks_tabel)


class EkstrakScopeItemsTest(unittest.TestCase):
    def test_struktur_judul_romawi_sub_huruf_poin(self):
        hasil = lingkup.ekstrak_scope_items([_dokumen()])
        self.assertIsNotNone(hasil)
        self.assertEqual(_normal(S.SCOPE_ITEMS_HARAPAN), _normal(hasil["nilai"]))

    def test_metadata_sumber_halaman_perlu_dicek(self):
        hasil = lingkup.ekstrak_scope_items([_dokumen()])
        self.assertIsNotNone(hasil)
        self.assertEqual(S.NAMA_SURAT_VENDOR, hasil["sumber"])
        self.assertEqual([2], hasil["halaman"])
        self.assertIs(hasil["perlu_dicek"], True)
        self.assertEqual({"nilai", "sumber", "halaman", "perlu_dicek"}, set(hasil))

    def test_ba_negosiasi_juga_sumber_sah(self):
        hasil = lingkup.ekstrak_scope_items([_dokumen("BA Klarifikasi dan Negosiasi Contoh.pdf",
                                                      peran="ba_negosiasi")])
        self.assertIsNotNone(hasil)
        self.assertEqual("BA Klarifikasi dan Negosiasi Contoh.pdf", hasil["sumber"])

    def test_peran_lain_diabaikan(self):
        for peran in ("lain", "nota_dinas", "kontrak_induk", "amandemen_sebelumnya"):
            self.assertIsNone(lingkup.ekstrak_scope_items([_dokumen(peran=peran)]), peran)

    def test_tanpa_bagian_pekerjaan_tambah_mengembalikan_none(self):
        tanpa = S.pdf_halaman(["Surat biasa.\nTidak ada tabel pekerjaan tambah di sini, hanya basa-basi surat."])
        self.assertIsNone(lingkup.ekstrak_scope_items([_dokumen(raw=tanpa)]))
        self.assertIsNone(lingkup.ekstrak_scope_items([]))

    def test_surat_vendor_diutamakan_atas_ba_tanpa_tabel(self):
        ba = _dokumen("BA Klarifikasi dan Negosiasi Contoh.pdf", S.pdf_ba_negosiasi("Rp 1,-"), "ba_negosiasi")
        hasil = lingkup.ekstrak_scope_items([ba, _dokumen()])
        self.assertIsNotNone(hasil)
        self.assertEqual(S.NAMA_SURAT_VENDOR, hasil["sumber"])


def _pdf_tabel_harga() -> bytes:
    """Surat sintetis: tabel rincian harga. Baris induk tanpa volume = butir; baris detail (volume + harga) dibuang."""
    import pymupdf
    doc = pymupdf.open()
    pg = doc.new_page()
    pg.insert_text((50, 50), "LAMPIRAN. RINCIAN PEKERJAAN TAMBAH", fontsize=10)
    baris = [
        ("No.", "Uraian", "Volume", "Satuan", "Harga", "Jumlah"),
        ("A", "PEKERJAAN SIPIL CONTOH"),
        ("1", "Pondasi menara contoh"),
        ("", "Besi beton contoh", "10,00", "kg", "1.000", "2.000", "3.000", "4.000"),
        ("", "Semen contoh", "20,00", "zak", "5.000", "6.000", "7.000", "8.000"),
        ("2", "Drainase keliling contoh"),
        ("", "Besi beton contoh", "30,00", "kg", "1.000", "2.000", "3.000", "4.000"),
        ("3", "Pondasi menara contoh"),
        ("", "Pasir contoh", "40,00", "m3", "9.000", "1.000", "2.000", "3.000"),
        ("B", "PEKERJAAN ELEKTRIKAL CONTOH"),
        ("1", "Kabel daya contoh"),
        ("", "Kabel NYY contoh", "50,00", "m", "4.000", "5.000", "6.000", "7.000"),
    ]
    y = 80
    for row in baris:
        x = 40
        for i, sel in enumerate(row):
            if sel:
                pg.insert_text((x, y), sel, fontsize=8)
            x += 30 if i == 0 else 110 if i == 1 else 45
        y += 14
    data = doc.tobytes()
    doc.close()
    return data


class PenyaringanLevelTabelHargaTest(unittest.TestCase):
    def test_baris_detail_dan_duplikat_dibuang(self):
        hasil = lingkup.ekstrak_scope_items([_dokumen(raw=_pdf_tabel_harga())])
        self.assertIsNotNone(hasil)
        subs = [_rapat(re.sub(r"^[a-z]+\.\s+", "", s["title"])) for it in hasil["nilai"] for s in it["sub_items"]]
        self.assertEqual(["pondasi menara contoh", "drainase keliling contoh", "kabel daya contoh"], subs)
        self.assertEqual(2, len(hasil["nilai"]))
        teks = str(hasil["nilai"]).casefold()
        for detail in ("besi beton", "semen", "pasir", "kabel nyy", "1.000"):
            self.assertNotIn(detail, teks)


class AutofillScopeItemsTest(unittest.TestCase):
    def test_field_scope_items_terisi_untuk_jenis_lingkup(self):
        h = _autofill([(S.NAMA_SURAT_VENDOR, S.pdf_surat_vendor())])
        self.assertIn("lingkup", h["jenis_amandemen"]["nilai"])
        f = h["field_status"]["scope_items"]
        self.assertEqual(STATUS_DITEMUKAN, f["status"])
        self.assertTrue(f["perlu_dicek"])
        self.assertEqual(_normal(S.SCOPE_ITEMS_HARAPAN), _normal(f["value"]))
        self.assertEqual(S.NAMA_SURAT_VENDOR, f["source"]["filename"])

    def test_scope_items_tidak_terisi_tanpa_jenis_lingkup(self):
        teks = "Nota Dinas\nPerihal: Perpanjangan waktu pelaksanaan pekerjaan 30 hari kalender."
        h = _autofill([("Nota Dinas Contoh.pdf", S.pdf_halaman([teks]))])
        self.assertNotIn("lingkup", h["jenis_amandemen"]["nilai"])
        f = h["field_status"].get("scope_items")
        self.assertTrue(f is None or f["status"] == STATUS_KOSONG)


class BuilderBersihLingkupTest(unittest.TestCase):
    """Pola generik: daftar butir lingkup tidak boleh ditulis langsung di builder.py."""
    POLA_SUB = re.compile(r"_add_bullet\(\s*doc,\s*f?[\"'][a-z]\.\s+\S", re.I)
    POLA_ROMAWI = re.compile(r"_add_bullet\(\s*doc,\s*f?[\"'](?:[IVX]{1,5})\.\s+\S")

    def test_pola_mengenali_butir_tertulis(self):
        self.assertTrue(self.POLA_SUB.search('    _add_bullet(doc, "a. Contoh", indent_inches=0.4)'))
        self.assertTrue(self.POLA_ROMAWI.search('    _add_bullet(doc, "VIII. Contoh", indent_inches=0.2)'))
        self.assertFalse(self.POLA_SUB.search('_add_bullet(doc, sub.get("title", ""), indent_inches=0.4)'))

    def test_builder_tanpa_daftar_lingkup_tertulis(self):
        kode = BUILDER.read_text(encoding="utf-8")
        self.assertEqual(0, len(self.POLA_SUB.findall(kode)), "butir sub huruf masih tertulis di builder.py")
        self.assertEqual(0, len(self.POLA_ROMAWI.findall(kode)), "judul romawi masih tertulis di builder.py")


if __name__ == "__main__":
    unittest.main()
