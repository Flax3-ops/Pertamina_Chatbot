"""Pratinjau DOCX sebagai blok teks terstruktur (paragraf dan tabel) untuk ditampilkan di browser.

Sengaja tidak menghasilkan HTML: frontend merender blok sebagai teks biasa sehingga isi dokumen tidak pernah
ditafsirkan sebagai markup. Pratinjau bersifat ringkas (tanpa gambar, tata letak, header/footer).
"""
from __future__ import annotations

import io
from pathlib import Path
from typing import Any, Dict, List, Union

MAX_BLOCKS = 3000


def docx_blocks(source: Union[str, Path, bytes], max_blocks: int = MAX_BLOCKS) -> Dict[str, Any]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    handle = io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else str(source)
    doc = Document(handle)
    blocks: List[Dict[str, Any]] = []
    total = 0
    for child in doc.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            text = para.text
            if not text.strip() and not blocks:
                continue
            runs = [r for r in para.runs if r.text.strip()]
            bold = bool(runs) and all(r.bold for r in runs)
            item = {"type": "p", "text": text, "bold": bold, "center": para.alignment == 1}
        elif tag == "tbl":
            table = Table(child, doc)
            rows = []
            for row in table.rows:
                seen, cells = set(), []
                for cell in row.cells:
                    if id(cell._tc) in seen:
                        continue
                    seen.add(id(cell._tc))
                    cells.append(cell.text)
                rows.append(cells)
            item = {"type": "table", "rows": rows}
        else:
            continue
        total += 1
        if len(blocks) < max_blocks:
            blocks.append(item)
    return {"blocks": blocks, "total_blocks": total, "truncated": total > len(blocks)}
