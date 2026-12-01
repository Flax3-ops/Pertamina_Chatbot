"""Render isi RKS hasil penyusunan per bab menjadi DOCX yang dapat disunting."""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from .document import _field
from .structure import normalize_text

LAMPIRAN_II_HEADING = "LAMPIRAN II - LINGKUP PEKERJAAN"
LAMPIRAN_II_TITLE = "LINGKUP PEKERJAAN"


def _setup(doc: Document) -> None:
    page = doc.sections[0]
    page.page_width, page.page_height = Cm(21), Cm(29.7)
    page.top_margin = page.bottom_margin = Cm(2.5)
    page.left_margin, page.right_margin = Cm(3), Cm(2.5)
    for name in ("Normal", "Title", "Heading 1", "Heading 2"):
        doc.styles[name].font.name = "Arial"
    doc.styles["Normal"].font.size = Pt(10)
    footer = page.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run("Rencana Kerja dan Syarat - halaman ")
    _field(footer, "PAGE")


def _lines(doc: Document, text: str) -> None:
    """Satu paragraf per baris; butir diawali '- ' dijorok. Teks tidak diubah."""
    for line in normalize_text(text).splitlines():
        p = doc.add_paragraph(line)
        p.paragraph_format.space_after = Pt(4)
        if line.startswith("- "):
            p.paragraph_format.left_indent = Cm(0.8)


def _table(doc: Document, headers: list[str], rows: list[list[str]], widths: list[float]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for cell, text in zip(table.rows[0].cells, headers):
        cell.text = ""
        run = cell.paragraphs[0].add_run(text)
        run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for cell, text in zip(cells, row):
            cell.text = str(text)
    for row in table.rows:
        for cell, width in zip(row.cells, widths):
            cell.width = Cm(width)
    doc.add_paragraph()


def render_rks(content: dict, output: Path) -> None:
    doc = Document()
    _setup(doc)
    cover = content["cover"]
    title = doc.add_paragraph("RENCANA KERJA DAN SYARAT", "Title")
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph(cover["judul"])
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.runs[0].bold = True
    p.runs[0].font.size = Pt(14)
    doc.add_paragraph(f"Nomor RKS: {cover['nomor_rks']}").alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph("Kode Bidang Usaha Pertamina (KBUP)").runs[0].bold = True
    _table(doc, ["Kode", "Kode Sub Bidang - Deskripsi"],
           [[x["kode"], x["deskripsi"]] for x in cover["kbup"]], [4, 11.5])
    doc.add_paragraph("Klasifikasi Baku Lapangan Usaha Indonesia (KBLI)").runs[0].bold = True
    _table(doc, ["Kode", "Kategori - Deskripsi"],
           [[x["kode"], x["deskripsi"]] for x in cover["kbli"]], [4, 11.5])
    if cover.get("perlu_dicek"):
        note = doc.add_paragraph(f"Catatan: {cover.get('catatan', '')}")
        note.runs[0].italic = True
    doc.add_page_break()

    doc.add_paragraph("KETENTUAN PENGADAAN", "Heading 1")
    _table(doc, ["No", "Ketentuan", "Uraian"],
           [[x["no"], x["label"], x["isi"]] for x in content["ketentuan"]], [1.2, 4.5, 9.8])

    doc.add_paragraph("PERSYARATAN KUALIFIKASI KHUSUS", "Heading 1")
    _table(doc, ["No", "Kriteria", "Persyaratan", "Dokumen yang Diperlukan"],
           [[x["no"], x["kriteria"], x["persyaratan"], x["dokumen"]] for x in content["kualifikasi"]],
           [1.2, 3.3, 6.0, 5.0])

    doc.add_paragraph("PERSYARATAN EVALUASI TEKNIS", "Heading 1")
    evaluasi = content["evaluasi"]
    _table(doc, ["No", "Kriteria", "Parameter Evaluasi", "Dokumen Pembuktian", "Bobot"],
           [[x["no"], x["kriteria"], x["parameter"], x["dokumen"], x["bobot"]] for x in evaluasi]
           + [["", "TOTAL", "", "", sum(int(x["bobot"]) for x in evaluasi)]],
           [1.0, 3.2, 5.3, 4.5, 1.5])
    doc.add_page_break()

    doc.add_paragraph("LAMPIRAN I - PENJELASAN PROYEK", "Heading 1")
    for part in content["lampiran_i"]:
        doc.add_paragraph(f"{part['nomor']} {part['judul']}", "Heading 2")
        _lines(doc, part["isi"])

    # Lampiran II harus menjadi bagian terakhir: ruang_lingkup.teks == paragraf setelah judul ini.
    doc.add_page_break()
    doc.add_paragraph(LAMPIRAN_II_HEADING, "Heading 1")
    for sub in content["lampiran_ii"]["subbab"]:
        doc.add_paragraph(f"{sub['nomor']} {sub['judul']}", "Heading 2")
        _lines(doc, sub["isi"])

    doc.core_properties.title = f"RKS - {cover['judul']}"[:200]
    doc.core_properties.comments = "Draf RKS hasil penyusunan otomatis; nilai dalam kurung siku wajib dilengkapi."
    doc.save(output)


def read_lingkup_from_docx(path: Path) -> str:
    """Teks Lingkup Pekerjaan di DOCX: seluruh paragraf badan setelah judul Lampiran II."""
    doc = Document(str(path))
    out, active = [], False
    for p in doc.paragraphs:
        if active:
            out.append(p.text)
        elif p.text.strip() == LAMPIRAN_II_HEADING:
            active = True
    return "\n".join(out)
