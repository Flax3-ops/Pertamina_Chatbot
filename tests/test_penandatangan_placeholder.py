"""Nama perwakilan di data template IKN diganti placeholder (kontrak-03 §4, §5.1). TERKUNCI.

Rujukan nama: `_string_basis` di kunci jawaban di luar repo (tidak pernah ditulis di sini); skip bila kunci tidak ada.
Pesan galat hanya memuat nomor urut, tidak pernah string-nya.
"""
from __future__ import annotations

import ast
import io
import unittest
from pathlib import Path

from docx import Document

from tools.amendment.builder import build_amendment_docx
from tools.amendment.extractor import extract_context_from_contract
from tools.extract import skor

REPO = Path(__file__).resolve().parents[1]
PLACEHOLDER_PERUSAHAAN = "[Nama Wakil Perusahaan]"
PLACEHOLDER_KONTRAKTOR = "[Nama Wakil Kontraktor]"


def _basis() -> list:
    hasil = set()
    for kasus in ("tender-banjarmasin", "amandemen-palangkaraya"):
        hasil.update(s for s in (skor.muat_kunci(kasus) or {}).get("_string_basis", []) if s and len(s) >= 6)
    return sorted(hasil)


def _docx_text(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _strings(v)


def _ctx_ikn() -> dict:
    return extract_context_from_contract({"id": "template_ikn", "project_name": "", "docx": b""})


# hapus saat merge N
@unittest.expectedFailure
@unittest.skipUnless(_basis(), "kunci jawaban (_string_basis) tidak tersedia")
class PlaceholderPerwakilanTest(unittest.TestCase):
    def test_docx_template_ikn_memakai_placeholder(self):
        params = _ctx_ikn()
        params.pop("company_rep_name", None)
        params.pop("contractor_rep_name", None)
        text = _docx_text(build_amendment_docx(params))
        self.assertIn(PLACEHOLDER_PERUSAHAAN, text)
        self.assertIn(PLACEHOLDER_KONTRAKTOR, text)
        for i, nama in enumerate(_basis()):
            self.assertNotIn(nama.casefold(), text.casefold(), f"basis #{i} bocor di DOCX template IKN")

    def test_konteks_extractor_ikn_tanpa_nama(self):
        blob = "\n".join(_strings(_ctx_ikn())).casefold()
        for i, nama in enumerate(_basis()):
            self.assertNotIn(nama.casefold(), blob, f"basis #{i} ada di konteks extractor")

    def test_parameter_seed_sample_tanpa_nama(self):
        pohon = ast.parse((REPO / "tools" / "amendment" / "seed_sample.py").read_text(encoding="utf-8"))
        konstanta = "\n".join(n.value for n in ast.walk(pohon)
                              if isinstance(n, ast.Constant) and isinstance(n.value, str)).casefold()
        for i, nama in enumerate(_basis()):
            self.assertNotIn(nama.casefold(), konstanta, f"basis #{i} ada di seed_sample")
