"""Ambil bagian "Lingkup Pekerjaan" dari teks RKS / Lampiran RKS Aspek Teknis.

Dipakai sebagai cadangan (fallback) untuk Lampiran B Rancangan Kontrak bila artifact RKS tidak membawa
objek ``paket`` (artifact lama) atau bila paket DP3 diunggah langsung. Hasilnya adalah salinan teks apa adanya
(tidak diringkas); ``sumber`` selalu menandai asal teks.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

MAX_LINGKUP_CHARS = 200_000
MIN_LINGKUP_CHARS = 200

_START = re.compile(
    r"^\s*(?:LAMPIRAN\s+(?:II|2)\b[\s.:\-–—]*)?LINGKUP\s+(?:PEKERJAAN|KERJA)\b[\s.:\-–—]*$", re.I)
_START_LAMPIRAN = re.compile(r"^\s*LAMPIRAN\s+(?:II|2)\b[\s.:\-–—]+LINGKUP\s+(?:PEKERJAAN|KERJA)\b", re.I)
_END = re.compile(
    r"^\s*(?:LAMPIRAN\s+(?:III|IV|V|3|4|5)\b|LAMPIRAN\s+[C-G]\s*$|RINCIAN\s+(?:OE|BOQ|BIAYA)\b"
    r"|ESTIMATE\s+REV|TOTAL\s+SUB\s*JUMLAH\b|SUB\s*JUMLAH\s+[IVX]+\s*$|(?:OWNER\s+ESTIMATE|BILL\s+OF\s+QUANTIT\w*)\s*$)",
    re.I)
_HEADING_SUB = re.compile(r"^\s*II\.\d+\b")


def extract_lingkup_text(text: str) -> Optional[str]:
    """Kembalikan teks Lingkup Pekerjaan (tanpa judul bagian) atau None bila tidak ditemukan."""
    if not text:
        return None
    lines = text.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ").split("\n")
    best: Optional[List[str]] = None
    for i, line in enumerate(lines):
        if not (_START.match(line) or _START_LAMPIRAN.match(line)):
            continue
        body: List[str] = []
        for later in lines[i + 1:]:
            if _END.match(later):
                break
            body.append(later.rstrip())
            if sum(len(x) for x in body) > MAX_LINGKUP_CHARS:
                break
        # Kepala/kaki halaman PDF ("LAMPIRAN ..." berulang) bukan bagian isi.
        repeated = {x.strip() for x in body if re.match(r"^\s*LAMPIRAN\b", x)
                    and sum(1 for y in body if y.strip() == x.strip()) >= 3}
        body = [x for x in body if x.strip() not in repeated]
        while body and not body[0].strip():
            body.pop(0)
        while body and not body[-1].strip():
            body.pop()
        # Daftar isi memuat judul yang sama tetapi tanpa isi: pilih kandidat terpanjang.
        if body and (best is None or sum(len(x) for x in body) > sum(len(x) for x in best)):
            best = body
    if not best:
        return None
    result = "\n".join(best)
    return result if len(result) >= MIN_LINGKUP_CHARS else None


def docx_plain_text(path_or_bytes: Union[str, Path, bytes]) -> str:
    """Teks DOCX berurutan (paragraf dan sel tabel) dipisah baris baru."""
    import io
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    source = io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, (bytes, bytearray)) else str(path_or_bytes)
    doc = Document(source)
    out: List[str] = []
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            out.append(Paragraph(child, doc).text)
        elif tag == "tbl":
            for row in Table(child, doc).rows:
                seen, cells = set(), []
                for cell in row.cells:
                    if id(cell._tc) in seen:
                        continue
                    seen.add(id(cell._tc))
                    cells.append(cell.text.strip())
                out.append(" | ".join(cells))
    return "\n".join(out)


def lingkup_from_docx(path_or_bytes: Union[str, Path, bytes]) -> Optional[str]:
    return extract_lingkup_text(docx_plain_text(path_or_bytes))


def lingkup_info(teks: Optional[str], sumber: str) -> Dict[str, Any]:
    return {"teks": teks, "sumber": sumber, "ditemukan": bool(teks)}
