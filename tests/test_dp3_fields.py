"""Test ekstraksi field kunci dari paket DP3 (fixture sintetis; tanpa LLM/jaringan)."""
from __future__ import annotations

import io
import unittest
import zipfile
from unittest import mock

import docx
import openpyxl
import pymupdf
from fastapi.testclient import TestClient

import tools.tender.extractor as extractor
from api.main import app
from tools.tender import doc_text
from tools.tender.dp3_fields import (
    FIELD_LABELS, NOT_FOUND, build_field_status, classify_role, extract_oe_info)

OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
TITLE = "Pembangunan Pagar Depo Contoh Fiktif"


def oe_xlsx(*, broken: bool = False, kind: str = "OWNER ESTIMATE (OE)") -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Rekap"
    ws["D2"] = kind
    ws["D3"] = "PT CONTOH SUBHOLDING"
    ws["D4"] = TITLE
    ws["A10"], ws["B10"], ws["L10"] = "NO", "URAIAN PEKERJAAN", "JUMLAH HARGA"
    ws["B13"], ws["L13"], ws["M13"] = "PEKERJAAN A", 100, 200
    ws["B19"], ws["L19"], ws["M19"] = "TOTAL SUB JUMLAH I - V", 400_000_000, 600_000_000
    if broken:  # meniru sel rumus yang rusak di berkas klien
        ws["B20"], ws["M20"] = "TOTAL SUB JUMLAH", "#REF!"
        ws["B21"], ws["D21"], ws["M21"] = "KEUNTUNGAN & RESIKO*", 0.1, "#REF!"
        ws["B22"], ws["M22"] = "TOTAL + KEUNTUNGAN & RESIKO", "#REF!"
    else:
        ws["B20"], ws["M20"] = "TOTAL SUB JUMLAH", 1_000_000_000
        ws["B21"], ws["D21"], ws["M21"] = "KEUNTUNGAN & RESIKO*", 0.1, 100_000_000
        ws["B22"], ws["M22"] = "TOTAL + KEUNTUNGAN & RESIKO", 1_100_000_000
        ws["B23"], ws["M23"] = "PEMBULATAN", 1_100_000_000
    big = wb.create_sheet("Detail")
    big["B2"], big["M2"] = "Sub Total", 5  # subtotal bagian, bukan total proyek
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def rks_docx(*, with_csms: bool = True) -> bytes:
    d = docx.Document()
    d.add_paragraph("RENCANA KERJA DAN SYARAT")
    d.add_paragraph(f"1. Judul Pekerjaan : Pengadaan Barang & Jasa {TITLE}")
    d.add_paragraph("2. Kondisi Pengadaan : Normal")
    if with_csms:
        d.add_paragraph("9. Syarat Kualifikasi CSMS : Medium Risk")
    d.add_paragraph("12. Mekanisme Pemilihan Penyedia : Tender Terbuka")
    d.add_paragraph("13. Jenis Kontrak : Lumpsum")
    d.add_paragraph("14. Lainnya : -")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def text_pdf(lines, password: str | None = None, owner: str | None = None) -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page()
    for i, line in enumerate(lines):
        page.insert_text((50, 80 + 18 * i), line)
    kwargs = {}
    if password is not None or owner is not None:
        kwargs = dict(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password or "", owner_pw=owner or "own")
    return pdf.tobytes(**kwargs)


def oe_pdf() -> bytes:
    pdf = pymupdf.open()
    page = pdf.new_page(width=842, height=595)
    rows = [("TOTAL SUB JUMLAH", "2.000.000.000,00"), ("KEUNTUNGAN & RESIKO*", "10%   200.000.000,00"),
            ("TOTAL + KEUNTUNGAN & RESIKO", "2.200.000.000,00"), ("PEMBULATAN", "2.200.000.000,00")]
    for i, (label, value) in enumerate(rows):
        page.insert_text((50, 100 + 20 * i), label)
        page.insert_text((500, 100 + 20 * i), value)
    return pdf.tobytes()


class OeExtractionTest(unittest.TestCase):
    def test_xlsx_oe_with_common_labels(self):
        info = extract_oe_info(oe_xlsx(), "OE Contoh.xlsx")
        self.assertEqual(info["prime_cost"], 1_000_000_000)
        self.assertEqual(info["total_dengan_kr"], 1_100_000_000)
        self.assertEqual(info["sources"]["prime_cost"]["method"], "eksplisit")
        self.assertIn("Rekap", info["sources"]["prime_cost"]["location"])

    def test_broken_formula_cells_are_computed_and_flagged(self):
        info = extract_oe_info(oe_xlsx(broken=True), "OE Rusak.xlsx")
        self.assertEqual(info["prime_cost"], 1_000_000_000)  # material + jasa pada baris subtotal
        self.assertEqual(info["total_dengan_kr"], 1_100_000_000)
        self.assertTrue(info["sources"]["prime_cost"]["method"].startswith("dihitung"))
        self.assertTrue(info["sources"]["total_dengan_kr"]["method"].startswith("dihitung"))
        self.assertTrue(any("error rumus" in i for i in info["issues"]))

    def test_pdf_oe_rows_and_rounding_preferred(self):
        info = extract_oe_info(oe_pdf(), "[Fully Signed] OE.pdf")
        self.assertEqual(info["prime_cost"], 2_000_000_000)
        self.assertEqual(info["total_dengan_kr"], 2_200_000_000)
        self.assertEqual(info["kr_rate"], 0.1)

    def test_total_smaller_than_prime_is_rejected(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws["B2"], ws["M2"] = "TOTAL SUB JUMLAH", 900
        ws["B3"], ws["M3"] = "TOTAL + KEUNTUNGAN & RESIKO", 100
        buf = io.BytesIO()
        wb.save(buf)
        info = extract_oe_info(buf.getvalue(), "x.xlsx")
        self.assertIsNone(info["total_dengan_kr"])


class RoleTest(unittest.TestCase):
    def test_roles_from_filename(self):
        cases = {
            "1. OE P40 - Pekerjaan X.xlsx": "oe",
            "2. BoQ - Pekerjaan X.xlsx": "boq",
            "4. RKS RK Docgen - Pekerjaan X.pdf": "rks",
            "4. Lampiran RKS Aspek Teknis - X.docx": "rks",
            "5. Risk Register - X.pdf": "risk",
            "6. Risk Assessment - X.pdf": "risk",
            "NR Pratender [001] - X.docx": "nr",
            "Form_A1_123.pdf": "form",
            "Absensi.csv": "other",
            "8. Pakta Integritas - X.pdf": "other",
        }
        for name, role in cases.items():
            self.assertEqual(classify_role(name), role, name)

    def test_role_from_content_when_name_uninformative(self):
        self.assertEqual(classify_role("dokumen1.pdf", "OWNER ESTIMATE (OE)\nPT X"), "oe")
        self.assertEqual(classify_role("dokumen2.pdf", "RENCANA KERJA DAN SYARAT\n..."), "rks")
        self.assertEqual(classify_role("dokumen3.pdf", "tidak jelas"), "other")


class Dp3FieldsTest(unittest.TestCase):
    def run_dp3(self, files):
        with mock.patch.object(extractor, "_summarize_dp3", return_value=("ringkasan uji", "llm")):
            return extractor.extract_dp3_info(files)

    def test_dp3_with_rks_and_oe_fills_fields_with_sources(self):
        result = self.run_dp3([
            (f"4. RKS Docgen - {TITLE}.docx", rks_docx()),
            (f"1. OE P40 - {TITLE}.xlsx", oe_xlsx()),
        ])
        status = build_field_status({}, result["dp3_fields"])
        self.assertEqual(status["nama_pengadaan"]["value"], TITLE)
        self.assertEqual(status["resiko_csms"]["value"], "Sedang")
        self.assertEqual(status["prime_cost"]["value"], 1_000_000_000)
        self.assertEqual(status["total_dengan_kr"]["value"], 1_100_000_000)
        self.assertEqual(status["metode_pemenuhan"]["value"], "Tender Terbuka")
        self.assertEqual(status["jenis_kontrak"]["value"], "Lumpsum")
        self.assertIn("RKS", status["nama_pengadaan"]["source"]["filename"])
        self.assertIn("OE", status["prime_cost"]["source"]["filename"])
        self.assertEqual(status["golongan_usaha"]["status"], NOT_FOUND)

    def test_missing_fields_are_marked_not_found(self):
        status = build_field_status({}, {})
        self.assertEqual(set(status), set(FIELD_LABELS))
        for entry in status.values():
            self.assertEqual(entry["status"], NOT_FOUND)
            self.assertIsNone(entry["value"])

    def test_rks_without_csms_marks_csms_not_found(self):
        result = self.run_dp3([(f"RKS - {TITLE}.docx", rks_docx(with_csms=False))])
        status = build_field_status({}, result["dp3_fields"])
        self.assertEqual(status["resiko_csms"]["status"], NOT_FOUND)
        self.assertEqual(status["nama_pengadaan"]["value"], TITLE)

    def test_title_falls_back_to_oe_header_then_filename(self):
        result = self.run_dp3([("1. OE - Nama Dari File.xlsx", oe_xlsx())])
        self.assertEqual(result["dp3_fields"]["nama_pengadaan"]["value"], TITLE)
        wb = openpyxl.Workbook()
        wb.active["A1"] = "isi"
        buf = io.BytesIO()
        wb.save(buf)
        result = self.run_dp3([("2. BoQ - Judul Dari Nama Berkas Saja.xlsx", buf.getvalue())])
        self.assertEqual(result["dp3_fields"]["nama_pengadaan"]["value"], "Judul Dari Nama Berkas Saja")

    def test_user_input_beats_dp3(self):
        result = self.run_dp3([(f"RKS - {TITLE}.docx", rks_docx()), (f"OE - {TITLE}.xlsx", oe_xlsx())])
        user = {"nama_pengadaan": ("Nama dari pengguna", {"filename": "rks_user.docx"}),
                "prime_cost": (5.0, {"filename": "boq_user.xlsx"})}
        status = build_field_status(user, result["dp3_fields"])
        self.assertEqual(status["nama_pengadaan"]["value"], "Nama dari pengguna")
        self.assertEqual(status["prime_cost"]["value"], 5.0)
        self.assertEqual(status["prime_cost"]["asal"], "berkas RKS/BoQ yang diunggah")
        self.assertEqual(status["total_dengan_kr"]["value"], 1_100_000_000)  # tidak diberikan user -> DP3

    def test_endpoint_user_rks_wins_over_dp3(self):
        user_rks = docx.Document()
        user_rks.add_paragraph("MELAKSANAKAN PEKERJAAN PENGGANTIAN ATAP GUDANG USER DAFTAR ISI")
        user_rks.add_paragraph("RISIKO PEKERJAAN (ASPEK CSMS): LOW")
        buf = io.BytesIO()
        user_rks.save(buf)
        with mock.patch.object(extractor, "_summarize_dp3", return_value=("r", "llm")):
            resp = TestClient(app).post(
                "/api/tender/extract-context",
                files=[("rks_file", ("RKS User.docx", buf.getvalue())),
                       ("dp3_files", (f"RKS - {TITLE}.docx", rks_docx())),
                       ("dp3_files", (f"1. OE - {TITLE}.xlsx", oe_xlsx()))])
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("PENGGANTIAN ATAP GUDANG USER", data["nama_pengadaan"])
        self.assertEqual(data["resiko_csms"], "Rendah")
        self.assertEqual(data["prime_cost"], 1_000_000_000)  # BoQ tidak diunggah -> dari OE di DP3
        self.assertEqual(data["field_status"]["nama_pengadaan"]["asal"], "berkas RKS/BoQ yang diunggah")
        self.assertEqual(data["field_status"]["prime_cost"]["status"], "ditemukan")
        self.assertEqual(data["field_status"]["golongan_usaha"]["status"], NOT_FOUND)
        self.assertIn("nama_pengadaan", data["field_sources"])


class ResilienceTest(unittest.TestCase):
    def read(self, name, raw):
        return doc_text.read_document(name, raw)

    def test_fake_docx_that_is_ole_without_libreoffice_is_skipped_with_reason(self):
        with mock.patch.object(doc_text, "find_soffice", return_value=None):
            result = self.read("Lampiran RKS.docx", OLE)
        self.assertEqual(result["format"], "doc")
        self.assertEqual(result["skip_reason"], doc_text.REASON_DOC_NO_CONVERTER)
        self.assertIn("LibreOffice", result["skip_reason"])

    def test_ole_doc_is_converted_when_converter_available(self):
        with mock.patch.object(doc_text, "convert_doc_to_docx", return_value=rks_docx()) as conv:
            result = self.read("Lampiran RKS.docx", OLE)
        conv.assert_called_once()
        self.assertIsNone(result["skip_reason"])
        self.assertIn("Judul Pekerjaan", result["text"])
        self.assertIn("dikonversi", result["note"])

    def test_converter_failure_gives_reason(self):
        with mock.patch.object(doc_text, "convert_doc_to_docx", side_effect=RuntimeError("boom")):
            result = self.read("lama.doc", OLE)
        self.assertIn("Konversi .doc ke DOCX gagal", result["skip_reason"])

    def test_encrypted_pdf_gives_clear_reason(self):
        locked = text_pdf(["rahasia"], password="kunci")
        self.assertEqual(self.read("ABL.pdf", locked)["skip_reason"], "PDF terkunci password")

    def test_pdf_with_empty_user_password_is_readable(self):
        pdf = text_pdf(["Judul Pekerjaan : terbuka"], password="", owner="pemilik")
        result = self.read("terbuka.pdf", pdf)
        self.assertIsNone(result["skip_reason"])
        self.assertIn("terbuka", result["text"])

    def test_scanned_pdf_without_text_layer(self):
        blank = pymupdf.open()
        blank.new_page()
        self.assertEqual(self.read("scan.pdf", blank.tobytes())["skip_reason"], "PDF hasil scan, butuh OCR")

    def test_csv_is_read_as_simple_text_table(self):
        result = self.read("data.csv", b"item;qty\r\npipa;10\r\n")
        self.assertIsNone(result["skip_reason"])
        self.assertIn("pipa | 10", result["text"])

    def test_attendance_csv_is_skipped(self):
        with mock.patch.object(extractor, "_summarize_dp3", return_value=("r", "llm")):
            result = extractor.extract_dp3_info([("Absensi.csv", b"nama;hadir\nA;ya\n"),
                                                 ("catatan.txt", b"Jadwal pelaksanaan 30 hari kalender.")])
        reasons = {s["filename"]: s["reason"] for s in result["files_skipped"]}
        self.assertIn("daftar hadir", reasons["Absensi.csv"])
        self.assertEqual([f["filename"] for f in result["files_processed"]], ["catatan.txt"])

    def test_problem_files_do_not_break_the_package(self):
        scan = pymupdf.open()
        scan.new_page()
        with mock.patch.object(doc_text, "find_soffice", return_value=None), \
                mock.patch.object(extractor, "_summarize_dp3", return_value=("r", "llm")):
            result = extractor.extract_dp3_info([
                ("Lampiran.docx", OLE), ("ABL.pdf", text_pdf(["x"], password="k")),
                ("scan.pdf", scan.tobytes()), (f"1. OE - {TITLE}.xlsx", oe_xlsx())])
        self.assertEqual([f["filename"] for f in result["files_processed"]], [f"1. OE - {TITLE}.xlsx"])
        self.assertEqual({s["filename"] for s in result["files_skipped"]}, {"Lampiran.docx", "ABL.pdf", "scan.pdf"})
        self.assertEqual(result["dp3_fields"]["prime_cost"]["value"], 1_000_000_000)

    def test_zip_and_individual_upload_are_equivalent(self):
        members = [(f"RKS - {TITLE}.docx", rks_docx()), (f"1. OE - {TITLE}.xlsx", oe_xlsx()),
                   ("notulen.txt", b"Jangka waktu 90 hari."), ("gambar.dwg", b"cad"),
                   ("Absensi.csv", b"a;b\n")]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for name, data in members:
                zf.writestr(f"00. Folder/Sub/{name}", data)
        corpora = []

        def capture(text, processed):
            corpora.append(text)
            return "ringkasan", "llm"

        with mock.patch.object(extractor, "_summarize_dp3", side_effect=capture):
            per_file = extractor.extract_dp3_info(list(reversed(members)))
            zipped = extractor.extract_dp3_info([("paket.zip", buf.getvalue())])
        self.assertEqual(corpora[0], corpora[1])
        self.assertEqual(per_file["files_processed"], zipped["files_processed"])
        self.assertEqual(per_file["files_skipped"], zipped["files_skipped"])
        self.assertEqual({k: v["value"] for k, v in per_file["dp3_fields"].items() if not k.startswith("_")},
                         {k: v["value"] for k, v in zipped["dp3_fields"].items() if not k.startswith("_")})

    def test_identical_files_are_deduplicated(self):
        data = rks_docx()
        with mock.patch.object(extractor, "_summarize_dp3", return_value=("r", "llm")):
            result = extractor.extract_dp3_info([("RKS a.docx", data), ("RKS b.docx", data)])
        self.assertEqual(len(result["files_processed"]), 1)
        self.assertTrue(any("Duplikat" in s["reason"] for s in result["files_skipped"]))


if __name__ == "__main__":
    unittest.main()
