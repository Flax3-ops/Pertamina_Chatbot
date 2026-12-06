"""Unit tests for BUG-002 and BUG-011 amendment & extractor fixes."""
from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from docx import Document

from tools.amendment.archive import AmendmentArchive, build_amendment_filename
from tools.amendment.extractor import extract_context_from_contract
from tools.amendment.tool import GenerateAmendmentDocumentTool


def _make_docx_bytes(paragraphs: list[str]) -> bytes:
    doc = Document()
    for text in paragraphs:
        doc.add_paragraph(text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class AmendmentExtractorBugfixTests(unittest.TestCase):
    def test_ignores_csms_risk_line_and_clears_non_ikn_defaults(self):
        docx_bytes = _make_docx_bytes([
            "KONTRAK PEKERJAAN PEMELIHARAAN TANGKI",
            "NOMOR : SP-123/PND000/2025-S0",
            "Risiko CSMS Penyedia : Tinggi, sesuai tingkat risiko pekerjaan.",
            "Penyedia : [Nama Penyedia]",
        ])
        record = {
            "id": "non-ikn-contract-001",
            "project_name": "Pemeliharaan Tangki Terminal BBM Surabaya",
            "contract_filename": "Kontrak_Tangki_SBY.docx",
            "docx": docx_bytes,
        }

        ctx = extract_context_from_contract(record)

        self.assertNotIn("Tinggi", ctx["contractor_name"])
        self.assertNotIn("risiko", ctx["contractor_name"].lower())
        self.assertEqual("PT PGAS Solution", ctx["contractor_name"])
        self.assertEqual("", ctx["tambahan_pekerjaan"])
        self.assertEqual("SP-123/PND000/2025-S0", ctx["contract_ref"])

    def test_non_ikn_contract_ref_falls_back_to_filename_or_empty(self):
        record_with_filename = {
            "id": "non-ikn-002",
            "project_name": "Pengadaan Jasa Inspeksi Pipa",
            "contract_filename": "Kontrak_Inspeksi_2025.docx",
            "docx": b"",
        }
        ctx1 = extract_context_from_contract(record_with_filename)
        self.assertEqual("Kontrak_Inspeksi_2025.docx", ctx1["contract_ref"])
        self.assertEqual("", ctx1["tambahan_pekerjaan"])

        record_without_filename = {
            "id": "non-ikn-003",
            "project_name": "Pengadaan Jasa Inspeksi Pipa",
            "docx": b"",
        }
        ctx2 = extract_context_from_contract(record_without_filename)
        self.assertEqual("", ctx2["contract_ref"])
        self.assertEqual("", ctx2["tambahan_pekerjaan"])

    def test_extracts_valid_business_entity_after_csms_noise(self):
        docx_bytes = _make_docx_bytes([
            "Risiko CSMS Penyedia : Tinggi, sesuai tingkat risiko pekerjaan.",
            "Kontraktor : PT Maju Bersama Sejahtera",
        ])
        record = {
            "id": "non-ikn-004",
            "project_name": "Pembangunan Gudang Logistik",
            "docx": docx_bytes,
        }

        ctx = extract_context_from_contract(record)
        self.assertEqual("PT Maju Bersama Sejahtera", ctx["contractor_name"])

    def test_template_ikn_retains_default_ref_and_tambahan(self):
        record = {
            "id": "template_ikn",
            "project_name": "Pembangunan DPPU Nusantara Ibu Kota Negara (IKN) – Penajam Paser Utara",
            "docx": b"",
        }

        ctx = extract_context_from_contract(record)
        self.assertEqual("SP-068/PND900000/2024-S0", ctx["contract_ref"])
        self.assertIn("Pompa PMK", ctx["tambahan_pekerjaan"])


class AmendmentFilenameConsistencyTests(unittest.TestCase):
    def test_archive_save_and_tool_use_exact_same_filename(self):
        long_project = "Pembangunan Terminal LPG Refrigerated Jawa Timur Tahap II"
        assert len(long_project) > 30

        mock_conn = MagicMock()
        mock_conn.__enter__.return_value = mock_conn
        mock_conn.__exit__.return_value = False

        with tempfile.TemporaryDirectory() as tmpdir:
            orig_cwd = os.getcwd()
            os.chdir(tmpdir)
            try:
                archive = AmendmentArchive()
                with patch.object(archive, "_connect", return_value=mock_conn):
                    amend_id, saved_filename = archive.save(
                        project_name=long_project,
                        amendment_level="Amendemen II",
                        amendment_docx=b"PK-mock-docx-bytes",
                    )

                expected_filename = build_amendment_filename(long_project, "Amendemen II", amend_id)
                self.assertEqual(expected_filename, saved_filename)
                self.assertTrue((Path("output") / saved_filename).exists())
                self.assertTrue((Path("output/amendments") / saved_filename).exists())

                mock_contract_archive = MagicMock()
                mock_contract_archive.list.return_value = [
                    {
                        "id": "contr-long-001",
                        "project_name": long_project,
                        "contract_filename": "Kontrak_LPG.docx",
                    }
                ]
                mock_contract_archive.get.return_value = {
                    "id": "contr-long-001",
                    "project_name": long_project,
                    "contract_filename": "Kontrak_LPG.docx",
                    "docx": b"",
                }

                tool = GenerateAmendmentDocumentTool()
                with (
                    patch("tools.amendment.tool.ContractArchive", return_value=mock_contract_archive),
                    patch("tools.amendment.tool.AmendmentArchive.save", return_value=(amend_id, saved_filename)) as mock_save,
                ):
                    result = tool._run(contract_query=long_project, amendment_level="Amendemen II")

                mock_save.assert_called_once()
                self.assertIn(saved_filename, result)
                self.assertIn(f"/api/amendment/download/{saved_filename}", result)
                self.assertTrue((Path("output") / saved_filename).exists())
            finally:
                os.chdir(orig_cwd)


if __name__ == "__main__":
    unittest.main()
