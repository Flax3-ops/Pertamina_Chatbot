"""Render isi RKS hasil penyusunan per bab menjadi DOCX standar korporat yang dapat disunting."""
from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

from .structure import ENTITAS_PLACEHOLDER, LOKASI_PLACEHOLDER, UNIT_KERJA_PLACEHOLDER, normalize_text

LAMPIRAN_II_HEADING = "LAMPIRAN II - LINGKUP PEKERJAAN"
LAMPIRAN_II_TITLE = "LINGKUP PEKERJAAN"
LAMPIRAN_II_TABEL_HEADING = "TABEL TEKNIS PENDUKUNG LINGKUP PEKERJAAN"
LAMPIRAN_III_HEADING = "LAMPIRAN III - STRUKTUR BILL OF QUANTITY (BoQ — TANPA HARGA)"
_STOP_HEADINGS = {LAMPIRAN_II_TABEL_HEADING, LAMPIRAN_III_HEADING}

LOGO_PATH = Path(__file__).resolve().parents[2] / "assets" / "logo_pertamina.png"

NAVY = RGBColor(0x1B, 0x36, 0x5D)
BLUE = RGBColor(0x00, 0x6C, 0xB7)
DARK = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x64, 0x74, 0x8B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

HEX_NAVY = "1B365D"
HEX_SUBHDR = "E8EEF6"
HEX_ZEBRA = "F8FAFC"
HEX_TOTAL = "DCE7F5"
HEX_BORDER = "94A3B8"
HEX_DARK_BORDER = "1B365D"
HEX_COVER_INNER = "475569"


# ── XML & Styling Helpers ─────────────────────────────────────────────────────

def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    old = tc_pr.find(qn("w:shd"))
    if old is not None:
        tc_pr.remove(old)
    tc_pr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def _set_cell_margins(cell, top: int = 80, bottom: int = 80, left: int = 120, right: int = 120) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    old = tc_pr.find(qn("w:tcMar"))
    if old is not None:
        tc_pr.remove(old)
    tc_mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def _set_table_borders(table, color: str = HEX_BORDER, sz: str = "4",
                       outer_color: str = HEX_DARK_BORDER, outer_sz: str = "8") -> None:
    tbl_pr = table._tbl.tblPr
    old = tbl_pr.find(qn("w:tblBorders"))
    if old is not None:
        tbl_pr.remove(old)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="{outer_sz}" w:space="0" w:color="{outer_color}"/>'
        f'  <w:bottom w:val="single" w:sz="{outer_sz}" w:space="0" w:color="{outer_color}"/>'
        f'  <w:left w:val="single" w:sz="{outer_sz}" w:space="0" w:color="{outer_color}"/>'
        f'  <w:right w:val="single" w:sz="{outer_sz}" w:space="0" w:color="{outer_color}"/>'
        f'  <w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'  <w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(borders)


def _set_fixed_layout(table, widths_cm: list[float]) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is None:
        layout = OxmlElement("w:tblLayout")
        tbl_pr.append(layout)
    layout.set(qn("w:type"), "fixed")
    for idx, width in enumerate(widths_cm):
        table.columns[idx].width = Cm(width)


def _set_row_repeat_header(row) -> None:
    row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))


def _set_row_cant_split(row) -> None:
    row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))


def _set_row_height(row, cm_val: float, rule: str = "atLeast") -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_height = OxmlElement("w:trHeight")
    tr_height.set(qn("w:val"), str(int(cm_val * 567)))
    tr_height.set(qn("w:hRule"), rule)
    tr_pr.append(tr_height)


def _add_p_border_bottom(paragraph, color: str = HEX_DARK_BORDER, sz: str = "12") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_pr.append(parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="{sz}" w:space="4" w:color="{color}"/>'
        f"</w:pBdr>"
    ))


def _add_p_border_top(paragraph, color: str = HEX_BORDER, sz: str = "6") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_pr.append(parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="{sz}" w:space="4" w:color="{color}"/>'
        f"</w:pBdr>"
    ))


def _style_run(run, *, size: float = 9.0, bold: bool = False, italic: bool = False, color: RGBColor = DARK) -> None:
    run.font.name = "Arial"
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color


def _add_field(paragraph, instruction: str, *, fallback: str = "•",
               size: float = 8.5, bold: bool = False, color: RGBColor = MUTED) -> None:
    """Tambahkan complex OOXML field (PAGE, NUMPAGES, PAGEREF) dengan separator dan fallback."""
    begin_run = paragraph.add_run()
    _style_run(begin_run, size=size, bold=bold, color=color)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    begin_run._r.append(fld_begin)

    instr_run = paragraph.add_run()
    _style_run(instr_run, size=size, bold=bold, color=color)
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction.strip()} "
    instr_run._r.append(instr)

    sep_run = paragraph.add_run()
    _style_run(sep_run, size=size, bold=bold, color=color)
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    sep_run._r.append(fld_sep)

    val_run = paragraph.add_run(fallback)
    _style_run(val_run, size=size, bold=bold, color=color)

    end_run = paragraph.add_run()
    _style_run(end_run, size=size, bold=bold, color=color)
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    end_run._r.append(fld_end)


def _add_bookmark(paragraph, name: str, bm_id: int) -> None:
    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), str(bm_id))
    start.set(qn("w:name"), name)
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), str(bm_id))
    p_el = paragraph._p
    p_pr = p_el.find(qn("w:pPr"))
    if p_pr is not None:
        p_pr.addnext(start)
    else:
        p_el.insert(0, start)
    p_el.append(end)


def _cell_write(cell, text: str, *, size: float = 8.5, bold: bool = False, italic: bool = False,
                color: RGBColor = DARK, align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT,
                space_after: float = 1.0) -> None:
    cell.text = ""
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(1)
    p.paragraph_format.space_after = Pt(space_after)
    for idx, line in enumerate(str(text).split("\n")):
        if idx > 0:
            p = cell.add_paragraph()
            p.alignment = align
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(space_after)
        _style_run(p.add_run(line), size=size, bold=bold, italic=italic, color=color)


class _BookmarkRegistry:
    def __init__(self) -> None:
        self._next_id = 1

    def attach(self, paragraph, name: str) -> None:
        _add_bookmark(paragraph, name, self._next_id)
        self._next_id += 1


# ── Document Setup, Header & Footer ───────────────────────────────────────────

def _setup_styles(doc: Document) -> None:
    for name in ("Normal", "Title", "Heading 1", "Heading 2", "Heading 3"):
        style = doc.styles[name]
        style.font.name = "Arial"
        for border in style.element.xpath(".//w:pBdr"):
            border.getparent().remove(border)
        for fonts in style.element.xpath(".//w:rFonts"):
            for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
                fonts.attrib.pop(qn(f"w:{attr}"), None)
    normal = doc.styles["Normal"]
    normal.font.size = Pt(9.5)
    normal.font.color.rgb = DARK
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.12

    h1 = doc.styles["Heading 1"]
    h1.font.size = Pt(12)
    h1.font.bold = True
    h1.font.color.rgb = NAVY
    h1.paragraph_format.space_before = Pt(10)
    h1.paragraph_format.space_after = Pt(6)
    h1.paragraph_format.keep_with_next = True

    h2 = doc.styles["Heading 2"]
    h2.font.size = Pt(10.5)
    h2.font.bold = True
    h2.font.color.rgb = BLUE
    h2.paragraph_format.space_before = Pt(8)
    h2.paragraph_format.space_after = Pt(3)
    h2.paragraph_format.keep_with_next = True

    h3 = doc.styles["Heading 3"]
    h3.font.size = Pt(10)
    h3.font.bold = True
    h3.font.color.rgb = NAVY
    h3.paragraph_format.space_before = Pt(6)
    h3.paragraph_format.space_after = Pt(2)
    h3.paragraph_format.keep_with_next = True


def _setup_page_and_header_footer(doc: Document, judul: str, revisi: str, entitas: str = "") -> None:
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin, sec.bottom_margin = Cm(2.8), Cm(2.2)
    sec.left_margin, sec.right_margin = Cm(2.5), Cm(2.5)
    sec.header_distance = Cm(1.0)
    sec.different_first_page_header_footer = True

    # Running Header (halaman 2+)
    hdr = sec.header
    p0 = hdr.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(0)
    p0.paragraph_format.line_spacing = Pt(1)
    p0.add_run().font.size = Pt(1)

    htbl = hdr.add_table(rows=1, cols=2, width=Cm(16.0))
    _set_fixed_layout(htbl, [12.2, 3.8])
    htbl._tbl.addnext(p0._p)  # pindahkan paragraf kosong ke belakang agar tabel rapat di header_distance

    tbl_pr = htbl._tbl.tblPr
    old_bdr = tbl_pr.find(qn("w:tblBorders"))
    if old_bdr is not None:
        tbl_pr.remove(old_bdr)
    tbl_pr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="none"/><w:left w:val="none"/><w:right w:val="none"/>'
        f'  <w:insideH w:val="none"/><w:insideV w:val="none"/>'
        f'  <w:bottom w:val="single" w:sz="12" w:space="0" w:color="{HEX_DARK_BORDER}"/>'
        f"</w:tblBorders>"
    ))
    c_left, c_right = htbl.rows[0].cells[0], htbl.rows[0].cells[1]
    c_left.width, c_right.width = Cm(12.2), Cm(3.8)
    _set_cell_margins(c_left, top=20, bottom=60, left=0, right=60)
    _set_cell_margins(c_right, top=20, bottom=60, left=60, right=0)
    _cell_write(
        c_left,
        f"RENCANA KERJA DAN SYARAT-SYARAT (RKS) & ASPEK TEKNIS   |   REV. {revisi}\n{judul.upper()}",
        size=7.5, bold=True, color=NAVY,
    )
    c_right.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p_r = c_right.paragraphs[0]
    p_r.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_r.paragraph_format.space_before = Pt(0)
    p_r.paragraph_format.space_after = Pt(0)
    if LOGO_PATH.is_file():
        p_r.add_run().add_picture(str(LOGO_PATH), width=Cm(3.2))

    # Running Footer (halaman 2+)
    p_f = sec.footer.paragraphs[0]
    p_f.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_f.paragraph_format.space_before = Pt(4)
    p_f.paragraph_format.space_after = Pt(0)
    _add_p_border_top(p_f, color=HEX_BORDER, sz="6")
    _style_run(p_f.add_run(f"{entitas or ENTITAS_PLACEHOLDER} — RKS Pengadaan   |   hal. "), size=8.5, color=MUTED)
    _add_field(p_f, "PAGE", fallback="1", size=8.5, color=MUTED)
    _style_run(p_f.add_run(" dari "), size=8.5, color=MUTED)
    _add_field(p_f, "NUMPAGES", fallback="1", size=8.5, color=MUTED)


# ── Content Building Blocks ───────────────────────────────────────────────────

def _add_section_heading(doc: Document, text: str, *, page_break: bool = False,
                         bm: _BookmarkRegistry | None = None, bookmark_name: str | None = None):
    p = doc.add_paragraph(style="Heading 1")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.page_break_before = page_break
    p.paragraph_format.space_before = Pt(4 if page_break else 10)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    _add_p_border_bottom(p, color=HEX_DARK_BORDER, sz="12")
    _style_run(p.add_run(text), size=12.0, bold=True, color=NAVY)
    if bm is not None and bookmark_name:
        bm.attach(p, bookmark_name)
    return p


def _add_sub_heading(doc: Document, nomor: str, judul: str, *,
                     bm: _BookmarkRegistry | None = None, bookmark_name: str | None = None,
                     single_space: bool = False):
    p = doc.add_paragraph(style="Heading 2")
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    sep = " " if single_space else "  "
    _style_run(p.add_run(f"{nomor}{sep}{judul}"), size=10.5, bold=True, color=BLUE)
    if bm is not None and bookmark_name:
        bm.attach(p, bookmark_name)
    return p


def _lines(doc: Document, text: str) -> None:
    """Satu paragraf per baris; butir diawali '- ' dijorok. Teks tidak diubah."""
    for line in normalize_text(text).splitlines():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(3.5)
        p.paragraph_format.left_indent = Cm(0.8 if line.startswith("- ") else 0.2)
        _style_run(p.add_run(line), size=9.5, color=DARK)


def _add_styled_table(doc: Document, headers: list[str], rows: list[list], widths_cm: list[float],
                      *, center_cols: set[int] | None = None, last_row_total: bool = False) -> None:
    center_cols = center_cols or set()
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    _set_fixed_layout(table, widths_cm)
    _set_table_borders(table)

    hdr_row = table.rows[0]
    _set_row_repeat_header(hdr_row)
    _set_row_cant_split(hdr_row)
    for i, text in enumerate(headers):
        cell = hdr_row.cells[i]
        cell.width = Cm(widths_cm[i])
        _set_cell_shading(cell, HEX_NAVY)
        _set_cell_margins(cell, top=90, bottom=90, left=100, right=100)
        _cell_write(
            cell, text, size=8.5, bold=True, color=WHITE,
            align=WD_ALIGN_PARAGRAPH.CENTER if (i in center_cols or i == 0) else WD_ALIGN_PARAGRAPH.LEFT,
        )

    for r_idx, row_vals in enumerate(rows):
        row = table.rows[r_idx + 1]
        _set_row_cant_split(row)
        is_total = last_row_total and len(rows) > 0 and (r_idx == len(rows) - 1)
        for c_idx, val in enumerate(row_vals):
            cell = row.cells[c_idx]
            cell.width = Cm(widths_cm[c_idx])
            _set_cell_margins(cell, top=65, bottom=65, left=100, right=100)
            if is_total:
                _set_cell_shading(cell, HEX_TOTAL)
            elif r_idx % 2 == 1:
                _set_cell_shading(cell, HEX_ZEBRA)
            _cell_write(
                cell, str(val), size=8.5, bold=is_total, color=NAVY if is_total else DARK,
                align=WD_ALIGN_PARAGRAPH.CENTER if c_idx in center_cols else WD_ALIGN_PARAGRAPH.LEFT,
            )

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


# ── Page 1: Framed Title Block Cover ──────────────────────────────────────────

def _format_rev_rows(riwayat: list[dict] | None, fallback_rev: str, fallback_date: str) -> list[list[str]]:
    if not riwayat:
        rows = [[fallback_rev, fallback_date, "All", "Issued for Tender / Draft Awal",
                 "[Inisial]", "[Inisial]", "[Inisial]", "[Inisial]"]]
    else:
        rows = []
        for entry in riwayat[-3:]:
            v = int(entry.get("versi") or 1)
            rev_code = f"{v - 1:02d}"
            dibuat = str(entry.get("dibuat") or "")[:10] or fallback_date
            instruksi = (entry.get("instruksi") or "").strip()
            if v == 1 and not instruksi:
                desc = "Issued for Tender / Draft Awal"
            elif instruksi:
                desc = instruksi if len(instruksi) <= 72 else instruksi[:69] + "..."
            else:
                changed = ", ".join(entry.get("bagian_diubah") or [])
                desc = f"Revisi: {changed}" if changed else "Revisi dokumen"
            rows.append([rev_code, dibuat, "All", desc, "[Inisial]", "[Inisial]", "[Inisial]", "[Inisial]"])
    while len(rows) < 3:
        rows.append(["", "", "", "", "", "", "", ""])
    return rows


def _build_cover_page(doc: Document, cover: dict, revisi: str, riwayat: list[dict] | None) -> None:
    judul = str(cover.get("judul") or "[Judul Pengadaan]")
    unit_kerja = cover.get("unit_kerja") or UNIT_KERJA_PLACEHOLDER
    mata_anggaran = cover.get("mata_anggaran") or "[ABI RKAP / ABO — Tahun Anggaran]"
    tanggal = cover.get("tanggal") or "[Bulan Tahun]"
    nomor_rks = cover.get("nomor_rks") or "[Nomor RKS]"
    ppc_pr_no = cover.get("ppc_pr_no") or "[No. PPC / PR]"
    jenis = cover.get("jenis_pengadaan") or "-"
    csms = cover.get("kualifikasi_csms") or "-"
    golongan = cover.get("golongan_usaha") or "-"
    lokasi = cover.get("lokasi_ringkas") or LOKASI_PLACEHOLDER

    # Part A: Upper Title & Approval Block (7 rows x 6 cols = 16.0 cm)
    tbl = doc.add_table(rows=7, cols=6)
    col_w = [2.6, 2.6, 1.5, 2.9, 2.9, 3.5]
    _set_fixed_layout(tbl, col_w)
    _set_table_borders(tbl, color=HEX_COVER_INNER, sz="6", outer_color=HEX_DARK_BORDER, outer_sz="12")
    for row in tbl.rows:
        _set_row_cant_split(row)
        for i, w in enumerate(col_w):
            row.cells[i].width = Cm(w)
            _set_cell_margins(row.cells[i], top=65, bottom=65, left=90, right=90)

    c_logo = tbl.cell(0, 0).merge(tbl.cell(1, 1))
    c_logo.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p_logo = c_logo.paragraphs[0]
    p_logo.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_logo.paragraph_format.space_before = Pt(0)
    p_logo.paragraph_format.space_after = Pt(0)
    if LOGO_PATH.is_file():
        p_logo.add_run().add_picture(str(LOGO_PATH), width=Cm(4.2))
    p_unit = c_logo.add_paragraph()
    p_unit.paragraph_format.space_before = Pt(5)
    p_unit.paragraph_format.space_after = Pt(0)
    _style_run(p_unit.add_run(unit_kerja), size=8.5, bold=True, color=NAVY)

    c_ma = tbl.cell(0, 2).merge(tbl.cell(0, 4))
    _cell_write(c_ma, f"MATA ANGGARAN\n{mata_anggaran}", size=8.5, bold=True, color=NAVY)
    _set_cell_shading(c_ma, HEX_SUBHDR)

    c_rev = tbl.cell(0, 5)
    _cell_write(c_rev, f"REV\n{revisi}", size=8.5, bold=True, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER)
    _set_cell_shading(c_rev, HEX_SUBHDR)

    c_date = tbl.cell(1, 2).merge(tbl.cell(1, 4))
    _cell_write(c_date, f"DATE : {tanggal}\nNOMOR RKS : {nomor_rks}", size=8.5, bold=True, color=DARK)

    c_ppc = tbl.cell(1, 5)
    _cell_write(c_ppc, f"PPC / PR NO.\n{ppc_pr_no}", size=8.0, color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER)

    c_spec = tbl.cell(2, 0).merge(tbl.cell(2, 1))
    _cell_write(c_spec, "PROJECT SPECIFICATION", size=9.0, bold=True, italic=True, color=NAVY)
    _set_cell_shading(c_spec, HEX_SUBHDR)

    c_doctitle = tbl.cell(3, 0).merge(tbl.cell(5, 1))
    _cell_write(c_doctitle, "RENCANA KERJA\nDAN SYARAT-SYARAT\n(RKS) & ASPEK TEKNIS",
                size=10.5, bold=True, color=NAVY)

    approvals = (
        ("PREP'D", "[Jabatan Penyusun / Engineer]", "[Nama Penyusun]"),
        ("CHK'D", "[Jabatan Pemeriksa / Ast. Manager]", "[Nama Pemeriksa]"),
        ("APP'D", "[Jabatan Penyetuju / Region Manager]", "[Nama Penyetuju]"),
        ("CLIENT", "[Fungsi Pengguna / User]", "[Nama Perwakilan User]"),
    )
    for offset, (role, jab, nama) in enumerate(approvals):
        r_idx = 2 + offset
        _set_row_height(tbl.rows[r_idx], 1.40)
        c_role = tbl.cell(r_idx, 2)
        _cell_write(c_role, role, size=8.5, bold=True, color=NAVY, align=WD_ALIGN_PARAGRAPH.CENTER)
        _set_cell_shading(c_role, HEX_ZEBRA)

        c_name = tbl.cell(r_idx, 3).merge(tbl.cell(r_idx, 4))
        _cell_write(c_name, f"{jab}\n{nama}", size=8.0, color=DARK)

        c_sign = tbl.cell(r_idx, 5)
        _cell_write(c_sign, "[Tanda Tangan /\nE-Sign]", size=7.5, italic=True, color=MUTED,
                    align=WD_ALIGN_PARAGRAPH.CENTER)

    # Row 6: Panel Judul Pekerjaan (tinggi disesuaikan agar selalu muat 1 halaman penuh di Word & LibreOffice)
    _set_row_height(tbl.rows[6], 6.7)
    c_title = tbl.cell(6, 0).merge(tbl.cell(6, 5))
    c_title.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    title_size = 14.5 if len(judul) <= 100 else 13.0
    _cell_write(c_title, judul.upper(), size=title_size, bold=True, color=NAVY,
                align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
    p_sub = c_title.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_before = Pt(2)
    p_sub.paragraph_format.space_after = Pt(0)
    _style_run(
        p_sub.add_run(f"Jenis Pengadaan: {jenis}  •  Kualifikasi CSMS: {csms}  •  Golongan Usaha: {golongan}\n{lokasi}"),
        size=9.5, color=MUTED,
    )

    # Part B: Bottom Revision Block (4 rows x 8 cols = 16.0 cm)
    tbl_rev = doc.add_table(rows=4, cols=8)
    rev_w = [1.1, 1.9, 1.1, 5.1, 1.7, 1.7, 1.7, 1.7]
    _set_fixed_layout(tbl_rev, rev_w)
    _set_table_borders(tbl_rev, color=HEX_COVER_INNER, sz="6", outer_color=HEX_DARK_BORDER, outer_sz="12")
    for row in tbl_rev.rows:
        _set_row_cant_split(row)
        for i, w in enumerate(rev_w):
            row.cells[i].width = Cm(w)
            _set_cell_margins(row.cells[i], top=55, bottom=55, left=70, right=70)

    for idx, vals in enumerate(_format_rev_rows(riwayat, revisi, "[Tanggal]")):
        _set_row_height(tbl_rev.rows[idx], 0.70)
        for c_i, val in enumerate(vals):
            _cell_write(
                tbl_rev.cell(idx, c_i), val, size=7.5, color=DARK,
                align=WD_ALIGN_PARAGRAPH.CENTER if c_i != 3 else WD_ALIGN_PARAGRAPH.LEFT,
            )

    rev_headers = ("REV", "DATE", "PAGE", "DESCRIPTION", "PREP'D", "CHK'D", "APP'D", "CLIENT")
    _set_row_height(tbl_rev.rows[3], 0.68)
    for c_i, h in enumerate(rev_headers):
        _set_cell_shading(tbl_rev.cell(3, c_i), HEX_NAVY)
        _cell_write(tbl_rev.cell(3, c_i), h, size=7.5, bold=True, color=WHITE,
                    align=WD_ALIGN_PARAGRAPH.CENTER)


# ── Page 2: Revision Log & Daftar Isi (Standar Dokumen, Non-Tabel) ────────────

def _build_revision_log_rows(riwayat: list[dict] | None, revisi: str, tanggal: str) -> list[list[str]]:
    if not riwayat:
        return [
            [revisi, "All", "Penerbitan awal dokumen RKS & Aspek Teknis untuk proses Tender", tanggal],
            ["", "", "", ""],
        ]
    rows: list[list[str]] = []
    for entry in riwayat:
        v = int(entry.get("versi") or 1)
        rev_num = f"{v - 1:02d}"
        instruksi = (entry.get("instruksi") or "").strip()
        bagian = ", ".join(entry.get("bagian_diubah") or [])
        if v == 1 and not instruksi:
            desc = "Penerbitan awal dokumen RKS & Aspek Teknis untuk proses Tender"
        else:
            desc = instruksi or "Revisi dokumen"
            if bagian and bagian != "semua":
                desc = f"{desc} [{bagian}]"
        date_issue = str(entry.get("dibuat") or "")[:10] or tanggal
        rows.append([rev_num, "All", desc, date_issue])
    if len(rows) == 1:
        rows.append(["", "", "", ""])
    return rows


def _add_toc_entry(doc: Document, label: str, bookmark_name: str, *, level: int = 1) -> None:
    """Baris Daftar Isi standar dokumen: dot leader + PAGEREF rata kanan (tanpa tabel)."""
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.left_indent = Cm(0.0 if level == 1 else 0.75)
    p.paragraph_format.space_before = Pt(4 if level == 1 else 1.5)
    p.paragraph_format.space_after = Pt(2 if level == 1 else 1.5)
    p.paragraph_format.tab_stops.add_tab_stop(Cm(16.0), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)

    is_l1 = level == 1
    sz = 9.5 if is_l1 else 9.0
    col = NAVY if is_l1 else DARK

    _style_run(p.add_run(label), size=sz, bold=is_l1, color=col)
    _style_run(p.add_run("\t"), size=9.0, color=MUTED)
    _add_field(p, f"PAGEREF {bookmark_name} \\h", fallback="•", size=sz, bold=is_l1, color=col)


def _collect_toc_items(content: dict) -> list[tuple[int, str, str]]:
    items: list[tuple[int, str, str]] = [
        (1, "REVISION LOG", "sec_revision_log"),
        (1, "DAFTAR ISI", "sec_daftar_isi"),
        (1, "BAGIAN I — KLASIFIKASI BIDANG USAHA (KBUP & KBLI)", "sec_bagian_i"),
        (1, "BAGIAN II — KETENTUAN PENGADAAN", "sec_bagian_ii"),
        (1, "BAGIAN III — PERSYARATAN KUALIFIKASI KHUSUS", "sec_bagian_iii"),
        (1, "BAGIAN IV — PERSYARATAN EVALUASI TEKNIS", "sec_bagian_iv"),
        (1, "LAMPIRAN I - PENJELASAN PROYEK", "sec_lampiran_i"),
    ]
    for idx, part in enumerate(content.get("lampiran_i", [])):
        items.append((2, f"{part['nomor']}  {part['judul']}", f"sec_li_{idx}"))

    items.append((1, LAMPIRAN_II_HEADING, "sec_lampiran_ii"))
    lampiran_ii = content.get("lampiran_ii") or {}
    for idx, sub in enumerate(lampiran_ii.get("subbab", [])):
        items.append((2, f"{sub['nomor']}  {sub['judul']}", f"sec_lii_{idx}"))

    tabel_teknis = lampiran_ii.get("tabel_teknis") or {}
    if tabel_teknis:
        if tabel_teknis.get("personil_inti"):
            items.append((2, "Tabel II.1  Kualifikasi Personil Inti Proyek", "sec_tbl_ii_1"))
        if tabel_teknis.get("milestone_jadwal"):
            items.append((2, "Tabel II.2  Rencana Jangka Waktu & Milestone Pelaksanaan", "sec_tbl_ii_2"))
        if tabel_teknis.get("spesifikasi_abl"):
            items.append((2, "Tabel II.3  Spesifikasi Teknis Material & Approved Brand List (ABL)", "sec_tbl_ii_3"))
        if tabel_teknis.get("matriks_csms"):
            items.append((2, "Tabel II.4  Matriks Klasifikasi Risiko & Kualifikasi CSMS", "sec_tbl_ii_4"))
        if tabel_teknis.get("daftar_gambar"):
            items.append((2, "Slot Lampiran  Daftar Gambar Teknis (Drawing)", "sec_tbl_ii_5"))

    if content.get("lampiran_iii"):
        items.append((1, LAMPIRAN_III_HEADING, "sec_lampiran_iii"))
    return items


# ── Lampiran II Technical Tables & Lampiran III BoQ ───────────────────────────

def _render_tabel_teknis(doc: Document, tabel_teknis: dict, bm: _BookmarkRegistry) -> None:
    p_marker = doc.add_paragraph(style="Heading 1")
    p_marker.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p_marker.paragraph_format.space_before = Pt(12)
    p_marker.paragraph_format.space_after = Pt(6)
    p_marker.paragraph_format.keep_with_next = True
    _add_p_border_bottom(p_marker, color=HEX_DARK_BORDER, sz="12")
    _style_run(p_marker.add_run(LAMPIRAN_II_TABEL_HEADING), size=12.0, bold=True, color=NAVY)

    if personil := tabel_teknis.get("personil_inti"):
        _add_sub_heading(doc, "Tabel II.1", "Kualifikasi Personil Inti Proyek", bm=bm, bookmark_name="sec_tbl_ii_1")
        _add_styled_table(
            doc,
            ["No", "Jabatan", "Pengalaman Min.", "Pendidikan", "Sertifikasi / Disiplin Ilmu"],
            [[r.get("no", i), r.get("jabatan", ""), r.get("pengalaman", ""),
              r.get("pendidikan", ""), r.get("sertifikasi", "")] for i, r in enumerate(personil, 1)],
            [1.0, 3.6, 2.7, 2.5, 6.2],
            center_cols={0, 2, 3},
        )

    if milestone := tabel_teknis.get("milestone_jadwal"):
        _add_sub_heading(doc, "Tabel II.2", "Rencana Jangka Waktu & Milestone Pelaksanaan",
                         bm=bm, bookmark_name="sec_tbl_ii_2")
        rows = [[r.get("no", i), r.get("tahapan", ""), r.get("durasi", ""), r.get("output", "")]
                for i, r in enumerate(milestone, 1)]
        has_total = bool(milestone) and (
            "TOTAL" in str(milestone[-1].get("tahapan", "")).upper() or str(milestone[-1].get("no", "")).strip() == ""
        )
        _add_styled_table(
            doc,
            ["No", "Uraian Tahapan Pekerjaan", "Durasi", "Output / Deliverable"],
            rows,
            [1.0, 6.8, 2.5, 5.7],
            center_cols={0, 2},
            last_row_total=has_total,
        )

    if abl := tabel_teknis.get("spesifikasi_abl"):
        _add_sub_heading(doc, "Tabel II.3", "Spesifikasi Teknis Material & Approved Brand List (ABL)",
                         bm=bm, bookmark_name="sec_tbl_ii_3")
        _add_styled_table(
            doc,
            ["No", "Produk / Material", "Spesifikasi Minimum", "Approved Brand / Origin"],
            [[r.get("no", i), r.get("material", ""), r.get("spesifikasi", ""), r.get("approved_brand", "")]
             for i, r in enumerate(abl, 1)],
            [1.0, 3.6, 6.2, 5.2],
            center_cols={0},
        )

    if matriks := tabel_teknis.get("matriks_csms"):
        _add_sub_heading(doc, "Tabel II.4", "Matriks Klasifikasi Risiko & Kualifikasi CSMS",
                         bm=bm, bookmark_name="sec_tbl_ii_4")
        _add_styled_table(
            doc,
            ["Kualifikasi CSMS Penyedia", "Risiko Rendah (Low)", "Risiko Sedang (Medium)", "Risiko Tinggi (High)"],
            [[r.get("kualifikasi", ""), r.get("low", ""), r.get("medium", ""), r.get("high", "")] for r in matriks],
            [4.3, 3.6, 3.8, 4.3],
            center_cols={1, 2, 3},
        )

    if gambar := tabel_teknis.get("daftar_gambar"):
        _add_sub_heading(doc, "Slot Lampiran", "Daftar Gambar Teknis (Drawing)", bm=bm, bookmark_name="sec_tbl_ii_5")
        _lines(doc, str(gambar))


def _render_lampiran_iii(doc: Document, lampiran_iii: dict, bm: _BookmarkRegistry) -> None:
    _add_section_heading(doc, LAMPIRAN_III_HEADING, page_break=True, bm=bm, bookmark_name="sec_lampiran_iii")
    if catatan := lampiran_iii.get("catatan"):
        p_note = doc.add_paragraph()
        p_note.paragraph_format.space_after = Pt(5)
        _style_run(p_note.add_run(str(catatan)), size=9.0, italic=True, color=MUTED)

    items = lampiran_iii.get("items") or []
    if not items:
        return
    rows = [[it.get("no", ""), it.get("uraian", ""), it.get("volume", ""), it.get("satuan", ""),
             it.get("material", "[Diisi Penawar]"), it.get("jasa", "[Diisi Penawar]")] for it in items]
    has_total = "TOTAL" in str(items[-1].get("uraian", "")).upper() or str(items[-1].get("no", "")).strip() == ""
    if not has_total:
        rows.append(["", "TOTAL HARGA PENAWARAN (BELUM TERMASUK PPN)", "", "", "[Total Material]", "[Total Jasa]"])
    _add_styled_table(
        doc,
        ["No", "Uraian Pekerjaan", "Vol.", "Sat.", "Material (Rp)", "Jasa (Rp)"],
        rows,
        [1.1, 7.1, 1.3, 1.3, 2.6, 2.6],
        center_cols={0, 2, 3, 4, 5},
        last_row_total=True,
    )


# ── Main Render & Extractor ───────────────────────────────────────────────────

def render_rks(content: dict, output: Path, *, versi: int = 1, riwayat: list[dict] | None = None) -> None:
    doc = Document()
    _setup_styles(doc)

    cover = content["cover"]
    judul = str(cover.get("judul") or "[Judul Pengadaan]")
    revisi = f"{versi - 1:02d}" if versi > 1 else str(cover.get("revisi") or "00")
    tanggal = str(cover.get("tanggal") or "[Tanggal Terbit]")

    _setup_page_and_header_footer(doc, judul, revisi, str(cover.get("entitas") or ""))
    bm = _BookmarkRegistry()

    # Halaman 1: Sampul Title Block Berbingkai Penuh
    _build_cover_page(doc, cover, revisi, riwayat)

    # Halaman 2: Revision Log & Daftar Isi (standar dokumen, dot leaders + PAGEREF)
    _add_section_heading(doc, "REVISION LOG", page_break=True, bm=bm, bookmark_name="sec_revision_log")
    _add_styled_table(
        doc,
        ["REV. NUMBER", "PAGE NUMBER", "DESCRIPTION OF CHANGE", "DATE OF ISSUE"],
        _build_revision_log_rows(riwayat, revisi, tanggal),
        [2.6, 2.6, 7.6, 3.2],
        center_cols={0, 1, 3},
    )

    _add_section_heading(doc, "DAFTAR ISI", bm=bm, bookmark_name="sec_daftar_isi")
    for lvl, lbl, bm_name in _collect_toc_items(content):
        _add_toc_entry(doc, lbl, bm_name, level=lvl)

    # Halaman 3+: Bagian I (KBUP & KBLI) + Bagian II (Ketentuan Pengadaan)
    p_banner = doc.add_paragraph()
    p_banner.paragraph_format.page_break_before = True
    p_banner.paragraph_format.space_before = Pt(0)
    p_banner.paragraph_format.space_after = Pt(2)
    p_banner.paragraph_format.keep_with_next = True
    _style_run(p_banner.add_run("RENCANA KERJA DAN SYARAT-SYARAT (RKS)"), size=10.5, bold=True, color=BLUE)

    _add_section_heading(doc, "BAGIAN I — KLASIFIKASI BIDANG USAHA (KBUP & KBLI)",
                         bm=bm, bookmark_name="sec_bagian_i")
    if cover.get("perlu_dicek") or cover.get("catatan"):
        note = doc.add_paragraph()
        note.paragraph_format.space_after = Pt(5)
        _style_run(note.add_run(f"Catatan: {cover.get('catatan', '')}"), size=9.0, italic=True, color=MUTED)
    _add_styled_table(
        doc,
        ["Kode KBUP", "Kode Sub Bidang - Deskripsi"],
        [[x["kode"], x["deskripsi"]] for x in cover["kbup"]],
        [4.0, 12.0],
        center_cols={0},
    )
    _add_styled_table(
        doc,
        ["Kode KBLI", "Kategori - Deskripsi"],
        [[x["kode"], x["deskripsi"]] for x in cover["kbli"]],
        [4.0, 12.0],
        center_cols={0},
    )

    _add_section_heading(doc, "BAGIAN II — KETENTUAN PENGADAAN", bm=bm, bookmark_name="sec_bagian_ii")
    _add_styled_table(
        doc,
        ["No", "Ketentuan", "Uraian"],
        [[x["no"], x["label"], x["isi"]] for x in content["ketentuan"]],
        [1.3, 4.7, 10.0],
        center_cols={0},
    )

    # Bagian III & IV
    _add_section_heading(doc, "BAGIAN III — PERSYARATAN KUALIFIKASI KHUSUS",
                         page_break=True, bm=bm, bookmark_name="sec_bagian_iii")
    _add_styled_table(
        doc,
        ["No", "Kriteria", "Persyaratan", "Dokumen yang Diperlukan"],
        [[x["no"], x["kriteria"], x["persyaratan"], x["dokumen"]] for x in content["kualifikasi"]],
        [1.1, 3.3, 6.4, 5.2],
        center_cols={0},
    )

    evaluasi = content["evaluasi"]
    _add_section_heading(doc, "BAGIAN IV — PERSYARATAN EVALUASI TEKNIS", bm=bm, bookmark_name="sec_bagian_iv")
    _add_styled_table(
        doc,
        ["No", "Kriteria", "Parameter Evaluasi", "Dokumen Pembuktian", "Bobot"],
        [[x["no"], x["kriteria"], x["parameter"], x["dokumen"], x["bobot"]] for x in evaluasi]
        + [["", "TOTAL BOBOT EVALUASI TEKNIS", "", "", sum(int(x["bobot"]) for x in evaluasi)]],
        [1.0, 3.3, 5.5, 4.7, 1.5],
        center_cols={0, 4},
        last_row_total=True,
    )

    # Lampiran I
    _add_section_heading(doc, "LAMPIRAN I - PENJELASAN PROYEK",
                         page_break=True, bm=bm, bookmark_name="sec_lampiran_i")
    for idx, part in enumerate(content["lampiran_i"]):
        _add_sub_heading(doc, part["nomor"], part["judul"], bm=bm, bookmark_name=f"sec_li_{idx}")
        _lines(doc, part["isi"])
        if standar := part.get("tabel_standar"):
            _add_styled_table(
                doc,
                ["No", "Kode / Standar", "Judul / Ruang Lingkup Acuan"],
                [[r.get("no", i), r.get("kode", ""), r.get("judul", "")] for i, r in enumerate(standar, 1)],
                [1.1, 4.4, 10.5],
                center_cols={0},
            )

    # Lampiran II: subbab II.1..II.N wajib berurutan tanpa paragraf kosong agar read_lingkup_from_docx() identik 100%.
    _add_section_heading(doc, LAMPIRAN_II_HEADING, page_break=True, bm=bm, bookmark_name="sec_lampiran_ii")
    lampiran_ii = content["lampiran_ii"]
    for idx, sub in enumerate(lampiran_ii["subbab"]):
        _add_sub_heading(doc, sub["nomor"], sub["judul"], bm=bm, bookmark_name=f"sec_lii_{idx}", single_space=True)
        _lines(doc, sub["isi"])

    if tabel_teknis := lampiran_ii.get("tabel_teknis"):
        _render_tabel_teknis(doc, tabel_teknis, bm)

    if lampiran_iii := content.get("lampiran_iii"):
        _render_lampiran_iii(doc, lampiran_iii, bm)

    settings = doc.settings.element
    if settings.find(qn("w:updateFields")) is None:
        update = OxmlElement("w:updateFields")
        update.set(qn("w:val"), "true")
        settings.append(update)

    doc.core_properties.title = f"RKS - {judul}"[:200]
    doc.core_properties.comments = "Draf RKS hasil penyusunan otomatis; nilai dalam kurung siku wajib dilengkapi."
    doc.save(output)


def read_lingkup_from_docx(path: Path) -> str:
    """Teks Lingkup Pekerjaan di DOCX: paragraf setelah judul Lampiran II sampai tabel teknis/Lampiran III."""
    doc = Document(str(path))
    out, active = [], False
    for p in doc.paragraphs:
        txt = p.text.strip()
        if active:
            if txt in _STOP_HEADINGS or txt.startswith("LAMPIRAN III"):
                break
            if txt:
                out.append(p.text)
        elif txt == LAMPIRAN_II_HEADING:
            active = True
    return "\n".join(out)
