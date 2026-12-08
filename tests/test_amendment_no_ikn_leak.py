"""Kontrak non-template tidak boleh mewarisi data proyek IKN (K§11)."""
from __future__ import annotations

import io
import unittest

from docx import Document

from tools.amendment.builder import build_amendment_docx
from tools.amendment.extractor import extract_context_from_contract

LEAK_TERMS = ["IKN", "PGAS","12345600000", "SP3MK-007", "NR-794", "NR-950", "10150.S"]


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)
    elif value is not None and not isinstance(value, bool):
        yield str(value)


def _docx_text(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    for section in doc.sections:
        parts.extend(p.text for p in section.header.paragraphs)
        parts.extend(p.text for p in section.footer.paragraphs)
    return "\n".join(parts)


class NoIknLeakTests(unittest.TestCase):
    def test_extractor_non_template_tanpa_docx_bebas_nilai_ikn(self):
        for project in ("Pemeliharaan Tangki Terminal BBM Surabaya", ""):
            ctx = extract_context_from_contract({"id": "kontrak-lain-1", "project_name": project})
            blob = "\n".join(_strings(ctx))
            for term in LEAK_TERMS:
                self.assertNotIn(term, blob, f"{term!r} bocor (project={project!r})")
        ctx = extract_context_from_contract({"id": "kontrak-lain-1", "project_name": "Proyek Uji"})
        self.assertEqual("Amendemen I", ctx["amendment_level"])
        self.assertEqual("", ctx["contractor_name"])
        self.assertIn("Proyek Uji", ctx["lingkup_pekerjaan"])
        self.assertEqual("PT Pertamina Patra Niaga", ctx["company_name"])
        self.assertTrue(ctx["tanggal_amendemen"])

    def test_builder_parameter_minimum_non_template_memakai_placeholder(self):
        for params in ({"project_name": "Pemeliharaan Tangki Terminal BBM Surabaya"},
                       extract_context_from_contract({"id": "x", "project_name": "Pemeliharaan Tangki Surabaya"})):
            text = _docx_text(build_amendment_docx(params))
            for term in LEAK_TERMS:
                self.assertNotIn(term, text, f"{term!r} bocor di DOCX")
            self.assertIn("[", text)
            self.assertIn("[Nama Kontraktor]", text)
            self.assertIn("[Nama Wakil Perusahaan]", text)
            self.assertIn("[Nama Wakil Kontraktor]", text)
            self.assertIn("[Nilai Pekerjaan]", text)

    def test_template_ikn_tetap_memakai_nilai_lama(self):
        ctx = extract_context_from_contract({"id": "template_ikn", "project_name": "", "docx": b""})
        self.assertEqual("PT PGAS Solution", ctx["contractor_name"])
        self.assertIsNone(ctx["mpp_hari"])  # N2: tanpa MPP bawaan
        self.assertEqual(12345600000, ctx["nilai_pekerjaan_baru"])
        text = _docx_text(build_amendment_docx(ctx))
        self.assertIn("PT PGAS Solution", text)
        self.assertIn("12.345.600.000", text)
        self.assertIn("[Rincian lingkup pekerjaan belum diisi]", text)


if __name__ == "__main__":
    unittest.main()
