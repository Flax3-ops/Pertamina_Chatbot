"""Unit tests for BUG-001: XML control-character sanitization across tender & RKS modules."""
from __future__ import annotations

import io
import unittest
from unittest import mock

import docx
import pymupdf

from tools.rks import text_extraction
from tools.tender import doc_text
from tools.tender.contract import lampiran_b_text, render_rancangan_kontrak_docx
from tools.tender.doc_text import sanitize_xml_text


class SanitizeXmlTextTests(unittest.TestCase):
    def test_strips_null_and_control_chars_preserves_whitespace_and_unicode(self):
        raw = "Pengadaan\x00 Jasa\x0b Pemeliharaan\x0c — \tRp100.000,00\nBaris 2\r\nSelesai\x01\x1f\x7f"
        cleaned = sanitize_xml_text(raw)
        self.assertEqual(cleaned, "Pengadaan Jasa Pemeliharaan — \tRp100.000,00\nBaris 2\r\nSelesai")

    def test_empty_string_returns_empty(self):
        self.assertEqual(sanitize_xml_text(""), "")


class DocTextSanitizationTests(unittest.TestCase):
    def test_read_document_pdf_sanitizes_text_and_tables(self):
        fake_page = mock.MagicMock()
        fake_page.get_text.side_effect = lambda mode=None: (
            [(10, 10, 50, 20, "Kolom\x00A", 0, 0, 0), (80, 10, 120, 20, "Nilai\x0b1", 0, 0, 1)]
            if mode == "words"
            else "Lingkup\x00 Pekerjaan\x0b\nSub-item\x01"
        )
        fake_pdf = mock.MagicMock()
        fake_pdf.needs_pass = False
        fake_pdf.__iter__.side_effect = lambda: iter([fake_page])
        fake_pdf.__enter__.return_value = fake_pdf
        fake_pdf.__exit__.return_value = False

        with mock.patch.object(pymupdf, "open", return_value=fake_pdf):
            result = doc_text.read_document("lingkup.pdf", b"%PDF-1.4 synthetic")

        self.assertIsNone(result["skip_reason"])
        self.assertEqual(result["text"], "Lingkup Pekerjaan\nSub-item")
        self.assertEqual(result["tables"], [("halaman 1", [["KolomA", "Nilai1"]])])


class ContractDocxSanitizationTests(unittest.TestCase):
    def test_render_rancangan_kontrak_docx_handles_null_and_control_chars(self):
        data = {
            "nama_pengadaan": "Pengadaan\x00 Sistem\x0b Uji",
            "nomor_tender": "TND-\x00001",
            "lingkup_teks": "1. Pekerjaan\x00 Persiapan\x0b\n2. Pelaksanaan\tUtama\x01\x7f",
            "boq_items": [
                {"no": "1\x00", "uraian": "Item\x0b Uji", "volume": "1", "satuan": "LS\x0c"},
            ],
        }
        docx_bytes = render_rancangan_kontrak_docx(data)
        self.assertTrue(docx_bytes.startswith(b"PK"))

        parsed = docx.Document(io.BytesIO(docx_bytes))
        self.assertGreater(len(parsed.paragraphs), 0)
        lingkup_out = lampiran_b_text(docx_bytes)
        self.assertIn("1. Pekerjaan Persiapan", lingkup_out)
        self.assertIn("2. Pelaksanaan\tUtama", lingkup_out)
        self.assertNotIn("\x00", lingkup_out)
        self.assertNotIn("\x0b", lingkup_out)


class RksTextExtractionSanitizationTests(unittest.TestCase):
    def test_rks_clean_strips_other_control_chars_and_flags_null(self):
        cleaned, damaged = text_extraction._clean("Pasal\x0b 1\x0c: Uji\x00")
        self.assertTrue(damaged)
        self.assertEqual(cleaned, "Pasal 1: Uji[simbol tidak terbaca]")


if __name__ == "__main__":
    unittest.main()
