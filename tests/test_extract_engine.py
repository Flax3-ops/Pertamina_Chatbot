"""Test inti ekstraktor (kontrak-02 §11.2 baris A). Fixture sintetis, tanpa jaringan/LLM."""
from __future__ import annotations

import io
import unittest
from datetime import date
from unittest import mock

import docx
import pymupdf

import config
from tools.extract import engine, llm, pages, verify
from tools.extract.schema import STATUS_DITEMUKAN, STATUS_KONFLIK, STATUS_KOSONG, FieldSpec


def pdf_bytes(halaman: list) -> bytes:
    doc = pymupdf.open()
    for teks in halaman:
        page = doc.new_page()
        if teks:
            page.insert_text((72, 72), teks, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def dok(filename: str, halaman: list, **extra) -> dict:
    d = {"filename": filename, "format": "pdf",
         "halaman": [{"no": i + 1, "teks": t, "scan": False} for i, t in enumerate(halaman)],
         "halaman_scan": [], "skip_reason": None, "bertanda_tangan": False, "tanggal_dokumen": None,
         "tables": [], "peran": "lain"}
    d.update(extra)
    return d


def kand(value, filename="a.pdf", **extra) -> dict:
    k = {"value": value, "filename": filename, "halaman": 1, "kutipan": "menjadi 460 hari kalender",
         "location": "teks", "metode": "regex"}
    k.update(extra)
    return k


class PagesTest(unittest.TestCase):
    def test_pdf_halaman_scan(self):
        hasil = pages.read_pages("x.pdf", pdf_bytes(["Halaman satu berisi teks yang cukup panjang.",
                                                      "Halaman dua berisi teks yang cukup panjang juga.", None]))
        self.assertEqual(hasil["halaman_scan"], [3])
        self.assertEqual([h["no"] for h in hasil["halaman"]], [1, 2, 3])
        self.assertIsNone(hasil["skip_reason"])

    def test_pdf_semua_scan(self):
        from tools.tender.doc_text import REASON_PDF_SCAN
        hasil = pages.read_pages("x.pdf", pdf_bytes([None, None]))
        self.assertEqual(hasil["skip_reason"], REASON_PDF_SCAN)

    def test_docx_satu_halaman(self):
        d = docx.Document()
        d.add_paragraph("Isi dokumen sintetis untuk uji.")
        buf = io.BytesIO()
        d.save(buf)
        hasil = pages.read_pages("x.docx", buf.getvalue())
        self.assertEqual(len(hasil["halaman"]), 1)
        self.assertIsNone(hasil["halaman"][0]["no"])
        self.assertIn("Isi dokumen", hasil["halaman"][0]["teks"])

    def test_tanggal_dan_tanda_tangan(self):
        self.assertEqual(pages.parse_tanggal_id("03 Desember 2030"), date(2030, 12, 3))
        self.assertEqual(pages.parse_tanggal_id("2030-12-03"), date(2030, 12, 3))
        self.assertIsNone(pages.parse_tanggal_id("bukan tanggal"))
        self.assertEqual(pages.format_tanggal_id(date(2030, 3, 7)), "07 Maret 2030")
        self.assertEqual(pages.tanggal_dokumen("Kota Contoh, 5 Mei 2030\nPerihal"), date(2030, 5, 5))
        self.assertEqual(pages.tanggal_dokumen("Surat tanggal 9 Juli 2030 ini"), date(2030, 7, 9))
        self.assertIsNone(pages.tanggal_dokumen("tanpa tanggal"))
        self.assertTrue(pages.is_signed("Nota fully signed.pdf", ""))
        self.assertTrue(pages.is_signed("a.pdf", "Ditandatangani oleh Pejabat"))
        self.assertFalse(pages.is_signed("a.pdf", "biasa"))


class VerifyTest(unittest.TestCase):
    def test_normalisasi(self):
        self.assertEqual(verify.normalisasi("A B"), "a b")
        self.assertEqual(verify.normalisasi("“Ku” ‘x’"), "\"ku\" 'x'")
        self.assertEqual(verify.normalisasi("a – b—c"), "a-b-c")
        self.assertEqual(verify.normalisasi("No 1 / 2 / X\nbaris   dua"), "no 1/2/x baris dua")
        self.assertEqual(verify.normalisasi("ab­c​d"), "abcd")

    def test_cari_kutipan(self):
        d = [dok("a.pdf", ["Pengantar.", "MPL menjadi 460 Hari Kalender sesuai."])]
        self.assertEqual(verify.cari_kutipan("menjadi 460 hari kalender", d, "a.pdf", 2),
                         {"filename": "a.pdf", "halaman": 2})
        self.assertEqual(verify.cari_kutipan("menjadi 460  Hari\nKalender", d, "a.pdf", 2)["halaman"], 2)
        self.assertEqual(verify.cari_kutipan("menjadi 460 hari kalender", d, "a.pdf", 1)["halaman"], 2)
        self.assertIsNone(verify.cari_kutipan("menjadi 999 hari kalender", d, "a.pdf", 2))
        self.assertIsNone(verify.cari_kutipan("menjadi 460 hari kalender", d, "b.pdf", 2))
        self.assertIsNone(verify.cari_kutipan("pendek", d, "a.pdf", 1))

    def test_nilai_didukung(self):
        s = lambda tipe, **kw: FieldSpec("k", "K", tipe, "-", **kw)  # noqa: E731
        self.assertTrue(verify.nilai_didukung(s("hari"), 460, "menjadi 460 (empat ratus enam puluh) hari"))
        self.assertFalse(verify.nilai_didukung(s("hari"), 450, "menjadi 460 hari"))
        self.assertTrue(verify.nilai_didukung(s("persen"), 35.1, "TKDN minimal 35,10%"))
        self.assertTrue(verify.nilai_didukung(s("persen"), "35.1", "TKDN 35,1 %"))
        self.assertTrue(verify.nilai_didukung(s("uang"), 1500000, "Rp 1.500.000,00 termasuk pajak"))
        self.assertFalse(verify.nilai_didukung(s("uang"), 1500001, "Rp 1.500.000,00"))
        self.assertTrue(verify.nilai_didukung(s("tanggal"), "2030-12-03", "pada 3 Desember 2030"))
        self.assertFalse(verify.nilai_didukung(s("tanggal"), "2030-12-04", "pada 3 Desember 2030"))
        self.assertTrue(verify.nilai_didukung(s("enum", enum=("Kecil", "Menengah")), "Menengah", "✔ Menengah"))
        self.assertFalse(verify.nilai_didukung(s("enum", enum=("Kecil", "Menengah")), "Kecil", "Kecilnya usaha"))
        self.assertTrue(verify.nilai_didukung(s("teks"), "Pengadaan Pipa Contoh", "judul: pengadaan pipa contoh."))
        self.assertFalse(verify.nilai_didukung(s("teks"), "Pengadaan Pompa Baru Besar", "judul lain sama sekali"))

    def test_sama(self):
        self.assertTrue(verify.sama("hari", 460, 460.005))
        self.assertFalse(verify.sama("hari", 460, 455))
        self.assertTrue(verify.sama("uang", 1000, 1001))
        self.assertTrue(verify.sama("tanggal", "3 Desember 2030", date(2030, 12, 3)))
        self.assertTrue(verify.sama("teks", "Pipa Contoh.", "pipa  contoh"))
        self.assertTrue(verify.sama("enum", "Kecil", "kecil"))
        self.assertTrue(verify.sama("daftar", ["No 123/A-1 tahun", "No. 9/B"], ["No 9/B", "No 123/A-1 tahun"]))
        self.assertFalse(verify.sama("daftar", ["No 1/A"], ["No 1/A", "No 2/B"]))


class GabungKandidatTest(unittest.TestCase):
    spec = FieldSpec("mpl_hari", "MPL", "hari", "-")

    def test_ditandatangani_menang(self):
        dokumen = [dok("a.pdf", ["x"]), dok("b.pdf", ["x"], bertanda_tangan=True)]
        h = engine.gabung_kandidat(self.spec, [kand(460, "a.pdf"), kand(455, "b.pdf")], dokumen)
        self.assertEqual(h["value"], 455)
        self.assertEqual(h["status"], STATUS_KONFLIK)
        self.assertEqual(h["konflik"][0]["value"], 460)

    def test_terbaru_menang_dan_nilai_sama_jadi_alternatif(self):
        dokumen = [dok("a.pdf", ["x"], tanggal_dokumen=date(2030, 1, 1)),
                   dok("b.pdf", ["x"], tanggal_dokumen=date(2030, 6, 1)),
                   dok("c.pdf", ["x"])]
        h = engine.gabung_kandidat(self.spec, [kand(460, "a.pdf"), kand(460, "b.pdf"), kand(460, "c.pdf")], dokumen)
        self.assertEqual(h["source"]["filename"], "b.pdf")
        self.assertEqual(h["status"], STATUS_DITEMUKAN)
        self.assertEqual([a["source"]["filename"] for a in h["alternatif"]], ["a.pdf", "c.pdf"])
        self.assertEqual(h["konflik"], [])

    def test_peringkat_dan_peran(self):
        dokumen = [dok("a.pdf", ["x"], peran="nota_dinas"), dok("b.pdf", ["x"], peran="ba_negosiasi")]
        h = engine.gabung_kandidat(self.spec, [kand(1, "a.pdf"), kand(2, "b.pdf")], dokumen,
                                   {"ba_negosiasi": 0, "nota_dinas": 1})
        self.assertEqual(h["value"], 2)
        h = engine.gabung_kandidat(self.spec, [kand(1, "a.pdf"), kand(2, "b.pdf", peringkat=-1)], dokumen,
                                   {"ba_negosiasi": 1, "nota_dinas": 0})
        self.assertEqual(h["value"], 2)

    def test_kosong(self):
        self.assertEqual(engine.gabung_kandidat(self.spec, [], [])["status"], STATUS_KOSONG)


class IsiCelahLlmTest(unittest.TestCase):
    spec = FieldSpec("mpa_hari", "MPA (hari)", "hari", "-", llm_boleh=True, kata_kunci=("MPA",))
    teks = "Masa Penyelesaian Administrasi (MPA) adalah 90 hari kalender."

    def jawab(self, **isi):
        return {"fields": {"mpa_hari": {"nilai": 90, "kutipan": "(MPA) adalah 90 hari kalender",
                                        "berkas": "a.pdf", "halaman": 1, **isi}}}

    def test_diterima(self):
        with mock.patch("tools.extract.llm.complete_json", return_value=self.jawab()):
            baru, issues = engine.isi_celah_llm([self.spec], {"mpa_hari": {"status": STATUS_KOSONG}},
                                                [dok("a.pdf", [self.teks])])
        self.assertEqual((baru["mpa_hari"]["metode"], baru["mpa_hari"]["value"]), ("llm", 90))
        self.assertTrue(baru["mpa_hari"]["perlu_dicek"])
        self.assertEqual(issues, [])

    def test_karangan_ditolak(self):
        with mock.patch("tools.extract.llm.complete_json", return_value=self.jawab(kutipan="MPA selama 90 hari")):
            baru, issues = engine.isi_celah_llm([self.spec], {"mpa_hari": {"status": STATUS_KOSONG}},
                                                [dok("a.pdf", [self.teks])])
        self.assertEqual(baru, {})
        self.assertIn("Nilai AI untuk MPA (hari) ditolak: kutipan tidak ditemukan di a.pdf.", issues)

    def test_kutipan_tidak_mendukung_nilai(self):
        with mock.patch("tools.extract.llm.complete_json", return_value=self.jawab(nilai=60)):
            baru, issues = engine.isi_celah_llm([self.spec], {"mpa_hari": {"status": STATUS_KOSONG}},
                                                [dok("a.pdf", [self.teks])])
        self.assertEqual(baru, {})
        self.assertIn("tidak mendukung nilai", issues[0])

    def test_key_tak_diminta_diabaikan_dan_none(self):
        j = self.jawab()
        j["fields"]["lain"] = {"nilai": 1, "kutipan": "(MPA) adalah 90 hari kalender", "berkas": "a.pdf", "halaman": 1}
        with mock.patch("tools.extract.llm.complete_json", return_value=j):
            baru, _ = engine.isi_celah_llm([self.spec], {"mpa_hari": {"status": STATUS_KOSONG}},
                                           [dok("a.pdf", [self.teks])])
        self.assertEqual(list(baru), ["mpa_hari"])
        with mock.patch("tools.extract.llm.complete_json", return_value=None):
            baru, issues = engine.isi_celah_llm([self.spec], {"mpa_hari": {"status": STATUS_KOSONG}},
                                                [dok("a.pdf", [self.teks])])
        self.assertEqual((baru, issues), ({}, []))

    def test_field_terisi_tidak_dipanggil(self):
        with mock.patch("tools.extract.llm.complete_json") as m:
            engine.isi_celah_llm([self.spec], {"mpa_hari": {"status": STATUS_DITEMUKAN}}, [dok("a.pdf", [self.teks])])
        m.assert_not_called()

    def test_batas_karakter_dan_halaman_scan(self):
        dokumen = [dok("a.pdf", ["MPA " + "x" * 5000, "RAHASIA-SCAN MPA"])]
        dokumen[0]["halaman"][1]["scan"] = True
        with mock.patch.object(config, "EXTRACT_LLM_MAX_CHARS", 1000):
            with mock.patch("tools.extract.llm.complete_json", return_value=None) as m:
                engine.isi_celah_llm([self.spec], {"mpa_hari": {"status": STATUS_KOSONG}}, dokumen)
        prompt = m.call_args.args[0]
        self.assertLessEqual(len(prompt), 1000)
        self.assertNotIn("RAHASIA-SCAN", prompt)
        self.assertIn("=== BERKAS: a.pdf | HALAMAN 1 ===", prompt)
        self.assertEqual(m.call_args.kwargs["system"], engine.SYSTEM_PROMPT)


class CompleteJsonTest(unittest.TestCase):
    def test_memakai_model_ekstraksi(self):
        fake = mock.MagicMock()
        fake.return_value.invoke.return_value.content = '{"fields": {}}'
        with mock.patch.object(config, "EXTRACT_LLM_ENABLED", True), \
                mock.patch.object(config, "OPENROUTER_API_KEY", "kunci-palsu"), \
                mock.patch.object(config, "EXTRACT_LLM_MODEL", "model/uji"), \
                mock.patch("langchain_openrouter.ChatOpenRouter", fake):
            hasil = llm.complete_json("p", system="s")
        self.assertEqual(hasil, {"fields": {}})
        self.assertEqual(fake.call_args.kwargs["model"], "model/uji")
        self.assertEqual(fake.call_args.kwargs["temperature"], 0)

    def test_nonaktif(self):
        with mock.patch.object(config, "EXTRACT_LLM_ENABLED", False), \
                mock.patch.object(config, "OPENROUTER_API_KEY", "kunci-palsu"), \
                mock.patch("langchain_openrouter.ChatOpenRouter") as fake:
            self.assertIsNone(llm.complete_json("p", system="s"))
        fake.assert_not_called()

    def test_tanpa_api_key(self):
        with mock.patch.object(config, "EXTRACT_LLM_ENABLED", True), \
                mock.patch.object(config, "OPENROUTER_API_KEY", ""):
            self.assertIsNone(llm.complete_json("p", system="s"))


if __name__ == "__main__":
    unittest.main()
