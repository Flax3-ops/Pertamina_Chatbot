"""Pratinjau DOCX sebagai blok teks terstruktur (paragraf dan tabel) untuk ditampilkan di browser.

Sengaja tidak menghasilkan HTML: frontend merender blok sebagai teks biasa sehingga isi dokumen tidak pernah
ditafsirkan sebagai markup. Pratinjau bersifat ringkas (tanpa gambar, tata letak, header/footer).

Dokumen panjang (mis. Rancangan Kontrak dari DP3 dengan ratusan item BoQ) dipratinjau per halaman blok:
`offset` + `max_blocks`, ditambah daftar bagian (`sections`: Pokok Kontrak, Lampiran A-G, BAB, BAGIAN)
beserta indeks blok awalnya sehingga frontend bisa melompat langsung ke bagian mana pun.
"""
from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any, Dict, List, Union

MAX_BLOCKS = 3000
MAX_SECTIONS = 80

# Judul bagian: baris pendek, huruf kapital, tebal. Contoh: "POKOK-POKOK KONTRAK", "LAMPIRAN B",
# "BAB II KETENTUAN UMUM IKPP", "BAGIAN A - DOKUMEN TENDER".
_SECTION_RE = re.compile(r"^(POKOK-POKOK KONTRAK|LAMPIRAN(\s+[A-Z0-9]{1,4})?\b|BAB\s+[IVXLC]+\b|BAGIAN\s+[A-Z]\b)")


def _is_section_title(text: str, bold: bool) -> bool:
    text = text.strip()
    return bool(bold and text and len(text) <= 100 and text == text.upper() and _SECTION_RE.match(text))


def _table_rows(tbl) -> List[List[str]]:
    # Akses elemen XML langsung: Table.rows/row.cells membangun ulang grid sel di setiap baris
    # (kuadratik untuk tabel BoQ ratusan baris). Tiap <w:tc> muncul sekali, jadi sel gabungan
    # horizontal tidak terulang.
    from docx.table import _Cell

    return [[_Cell(tc, None).text for tc in tr.tc_lst] for tr in tbl.tr_lst]


def docx_blocks(source: Union[str, Path, bytes], max_blocks: int = MAX_BLOCKS, offset: int = 0) -> Dict[str, Any]:
    from docx import Document
    from docx.text.paragraph import Paragraph

    handle = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else str(source)
    doc = Document(handle)
    offset = max(0, int(offset))
    end = offset + max(1, int(max_blocks))
    blocks: List[Dict[str, Any]] = []
    sections: List[Dict[str, Any]] = []
    total = 0
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        in_page = offset <= total < end
        if tag == "p":
            para = Paragraph(child, doc)
            text = para.text
            if not text.strip() and total == 0:
                continue
            runs = [r for r in para.runs if r.text.strip()]
            bold = bool(runs) and all(r.bold for r in runs)
            if _is_section_title(text, bold) and len(sections) < MAX_SECTIONS:
                title = text.strip()
                # Judul yang sama berturut-turut (mis. daftar isi lalu isi) cukup sekali; yang terakhir menang.
                if sections and sections[-1]["title"] == title:
                    sections[-1]["index"] = total
                else:
                    sections.append({"title": title, "index": total})
            item = {"type": "p", "text": text, "bold": bold, "center": para.alignment == 1} if in_page else None
        elif tag == "tbl":
            item = {"type": "table", "rows": _table_rows(child)} if in_page else None
        else:
            continue
        if item is not None:
            blocks.append(item)
        total += 1
    next_offset = offset + len(blocks)
    return {
        "blocks": blocks,
        "offset": offset,
        "next_offset": next_offset if next_offset < total else None,
        "total_blocks": total,
        "truncated": offset > 0 or next_offset < total,
        "sections": sections,
    }
