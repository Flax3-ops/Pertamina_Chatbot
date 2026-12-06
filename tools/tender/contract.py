"""Rancangan Kontrak (RK) sebagai berkas DOCX tersendiri.

Struktur mengikuti dokumen RKS+RK klien (generik): Pokok-Pokok Kontrak, Lampiran A (Syarat-syarat dan Ketentuan
Umum), B (Lingkup Pekerjaan), C (Harga Kontrak dan Ketentuan Pembayaran), D (Jangka Waktu dan Jadwal), E (HSSE),
F (Asuransi), G (Lain-lain).

Aturan isi:
- Tidak memakai LLM. Seluruh isi deterministik, sehingga Lampiran B dapat disalin persis dari teks lingkup RKS.
- Fakta yang baru ada setelah pemenang ditetapkan (nomor kontrak, vendor, nilai, tanggal, tanda tangan) dikosongkan
  dengan penanda ``[... belum diisi]``; tidak ada angka contoh.
- Teks standar Lampiran A, F, G adalah draf sementara (asumsi: "OC/LC" = syarat-syarat dan ketentuan umum standar;
  menunggu konfirmasi klien) dan perlu ditinjau Legal sebelum dipakai.
"""
from __future__ import annotations

from io import BytesIO
from typing import Any, Dict, List, Optional

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from docx.table import _Cell

from . import placeholders as ph
from .doc_text import sanitize_xml_text

FONT = "Arial"
STANDARD_TEXT_NOTE = ("Teks standar (draf sementara). Tinjau oleh fungsi Legal sebelum dipakai; "
                      "arti \"OC/LC\" masih menunggu konfirmasi klien.")


def format_rupiah(value: float) -> str:
    return "Rp" + f"{int(round(value)):,}".replace(",", ".") + ",00"


def _money(value: Any, placeholder: str) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return placeholder
    return format_rupiah(number) if number > 0 else placeholder


def _text(value: Any, placeholder: str) -> str:
    return ph.text_or_placeholder(value, placeholder)


def _tkdn(value: Any) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return ph.TKDN
    return f"minimal {number:g}%" if number > 0 else ph.TKDN


# --------------------------------------------------------------------------
# Helper DOCX
# --------------------------------------------------------------------------

def _para(doc, text: str = "", *, size: float = 10, bold: bool = False, italic: bool = False,
          align=None, before: float = 0, after: float = 4, indent: Optional[float] = None,
          page_break_before: bool = False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before, pf.space_after = Pt(before), Pt(after)
    if indent:
        pf.left_indent = Cm(indent)
    if align is not None:
        p.alignment = align
    if page_break_before:
        pf.page_break_before = True
    run = p.add_run(sanitize_xml_text(text))
    run.font.name, run.font.size = FONT, Pt(size)
    run.bold, run.italic = bold, italic
    return p


def _heading(doc, text: str, *, page_break: bool = False, size: float = 13):
    return _para(doc, text, size=size, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, before=6, after=6,
                 page_break_before=page_break)


def _pasal(doc, nomor: Any, judul: str):
    _para(doc, f"PASAL {nomor}", size=10.5, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, before=10, after=0)
    _para(doc, judul.upper(), size=10.5, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=4)


def _table(doc, rows: List[List[str]], widths: Optional[List[float]] = None, header: bool = False):
    table = doc.add_table(rows=len(rows), cols=max(len(r) for r in rows))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    # Sel lewat elemen XML langsung: table.cell(r, c) membangun ulang seluruh grid sel tiap panggilan
    # (kuadratik untuk tabel BoQ ratusan baris).
    for r, (tr, row) in enumerate(zip(table._tbl.tr_lst, rows)):
        for c, (tc, value) in enumerate(zip(tr.tc_lst, row)):
            if widths:
                tc.width = Cm(widths[c])
            run = _Cell(tc, table).paragraphs[0].add_run(sanitize_xml_text(str(value)))
            run.font.name, run.font.size = FONT, Pt(9.5)
            run.bold = header and r == 0
    _para(doc, "", after=4)
    return table


def _clauses(doc, lines: List[str]):
    for line in lines:
        _para(doc, line, size=9.5, after=3, indent=0.6)


# --------------------------------------------------------------------------
# Teks standar generik
# --------------------------------------------------------------------------

LAMPIRAN_A: List[Dict[str, Any]] = [
    {"judul": "Definisi dan Penafsiran Istilah", "isi": [
        "1.1 Istilah yang ditulis dengan huruf kapital dalam KONTRAK ini memiliki arti sebagaimana ditetapkan dalam pasal ini, kecuali konteks menentukan lain.",
        "1.2 PERUSAHAAN adalah pihak pemberi pekerjaan dan KONTRAKTOR adalah penyedia yang ditunjuk untuk melaksanakan PEKERJAAN, sebagaimana tercantum dalam Pokok-Pokok Kontrak.",
        "1.3 PEKERJAAN, HARGA KONTRAK, MASA PENYELESAIAN dan MASA PEMELIHARAAN memiliki arti sesuai uraian dalam Lampiran B, C dan D."]},
    {"judul": "Isi dan Penafsiran Isi Kontrak", "isi": [
        "2.1 KONTRAK terdiri atas Pokok-Pokok Kontrak dan Lampiran A sampai dengan G yang merupakan satu kesatuan.",
        "2.2 Apabila terdapat pertentangan antar dokumen, urutan berlaku: Pokok-Pokok Kontrak, Lampiran B, Lampiran C, Lampiran D, Lampiran A, lampiran lainnya.",
        "2.3 Perubahan atas KONTRAK hanya sah bila dibuat tertulis dan ditandatangani PARA PIHAK."]},
    {"judul": "Korespondensi", "isi": [
        "3.1 Seluruh pemberitahuan dan korespondensi dibuat tertulis dalam Bahasa Indonesia dan disampaikan kepada pihak yang ditunjuk dalam Lampiran G.",
        "3.2 Pemberitahuan dianggap diterima pada saat dikirim melalui sarana resmi yang disepakati."]},
    {"judul": "Jangka Waktu Kontrak dan Pelaksanaan Pekerjaan", "isi": [
        "4.1 KONTRAK berlaku sejak tanggal penandatanganan sampai seluruh kewajiban PARA PIHAK terpenuhi.",
        "4.2 KONTRAKTOR wajib menyelesaikan PEKERJAAN dalam MASA PENYELESAIAN sebagaimana diatur dalam Lampiran D."]},
    {"judul": "Pernyataan dan Jaminan Kontraktor", "isi": [
        "5.1 KONTRAKTOR menyatakan memiliki keahlian, personel, peralatan dan izin yang diperlukan untuk melaksanakan PEKERJAAN.",
        "5.2 KONTRAKTOR menjamin bahwa informasi yang disampaikan pada saat pemilihan penyedia adalah benar."]},
    {"judul": "Kewajiban Kontraktor Berkaitan dengan Pelaksanaan Pekerjaan", "isi": [
        "6.1 KONTRAKTOR melaksanakan PEKERJAAN sesuai lingkup, spesifikasi, standar mutu dan jadwal dalam KONTRAK.",
        "6.2 KONTRAKTOR menyediakan tenaga kerja, bahan, peralatan dan pengawasan internal yang cukup serta bertanggung jawab atas seluruh tindakan personelnya.",
        "6.3 KONTRAKTOR menyampaikan laporan kemajuan pekerjaan secara berkala kepada Direksi Pekerjaan."]},
    {"judul": "Perubahan Pekerjaan", "isi": [
        "7.1 PERUSAHAAN dapat memerintahkan perubahan lingkup pekerjaan secara tertulis.",
        "7.2 Dampak perubahan terhadap harga dan waktu dinegosiasikan dan dituangkan dalam amandemen KONTRAK sebelum dilaksanakan."]},
    {"judul": "Penundaan Pekerjaan", "isi": [
        "8.1 PERUSAHAAN dapat memerintahkan penundaan PEKERJAAN secara tertulis dengan alasan yang wajar.",
        "8.2 Penyesuaian waktu akibat penundaan di luar kendali KONTRAKTOR diatur melalui amandemen KONTRAK."]},
    {"judul": "Keselamatan dan Kesehatan Kerja serta Lindungan Lingkungan", "isi": [
        "9.1 KONTRAKTOR wajib mematuhi seluruh peraturan K3LL yang berlaku serta ketentuan HSSE dalam Lampiran E.",
        "9.2 Pelanggaran terhadap ketentuan HSSE dapat dikenai sanksi sampai dengan penghentian pekerjaan."]},
    {"judul": "Pengawasan dan Pemeriksaan Pekerjaan", "isi": [
        "10.1 Direksi Pekerjaan berhak mengawasi dan memeriksa PEKERJAAN setiap saat.",
        "10.2 Hasil pekerjaan yang tidak sesuai KONTRAK wajib diperbaiki atau diganti KONTRAKTOR atas biaya sendiri."]},
    {"judul": "Serah Terima Pekerjaan", "isi": [
        "11.1 Serah terima dilakukan setelah PEKERJAAN selesai dan diterima Direksi Pekerjaan, dituangkan dalam berita acara.",
        "11.2 Serah terima tidak membebaskan KONTRAKTOR dari kewajiban pada MASA PEMELIHARAAN."]},
    {"judul": "Masa Pemeliharaan", "isi": [
        "12.1 KONTRAKTOR bertanggung jawab memperbaiki cacat atau kerusakan hasil PEKERJAAN selama MASA PEMELIHARAAN pada Lampiran D.",
        "12.2 Jaminan pemeliharaan diatur dalam Lampiran C."]},
    {"judul": "Hak Kekayaan Intelektual dan Kerahasiaan", "isi": [
        "13.1 KONTRAKTOR wajib menjaga kerahasiaan seluruh informasi PERUSAHAAN yang diperoleh selama KONTRAK.",
        "13.2 Hasil pekerjaan berupa dokumen dan data menjadi milik PERUSAHAAN, kecuali ditentukan lain secara tertulis."]},
    {"judul": "Informasi dan Sarana yang Disediakan oleh Perusahaan", "isi": [
        "14.1 PERUSAHAAN menyediakan informasi, akses dan sarana sebagaimana tercantum dalam Lampiran B.",
        "14.2 Selain yang tercantum, seluruh sarana menjadi tanggung jawab KONTRAKTOR."]},
    {"judul": "Pengalihan Kontrak dan Subkontrak", "isi": [
        "15.1 KONTRAKTOR dilarang mengalihkan KONTRAK kepada pihak lain.",
        "15.2 Subkontrak atas sebagian PEKERJAAN hanya dengan persetujuan tertulis PERUSAHAAN dan tidak mengurangi tanggung jawab KONTRAKTOR."]},
    {"judul": "Harga Kontrak dan Ketentuan Pembayaran", "isi": [
        "16.1 HARGA KONTRAK dan tata cara pembayaran diatur dalam Lampiran C.",
        "16.2 Pembayaran dilakukan setelah KONTRAKTOR menyampaikan tagihan lengkap dan dokumen pendukung yang disetujui Direksi Pekerjaan."]},
    {"judul": "Pajak dan Pungutan-Pungutan Lainnya", "isi": [
        "17.1 Seluruh pajak dan pungutan atas pelaksanaan KONTRAK menjadi tanggung jawab pihak yang ditetapkan peraturan perundang-undangan.",
        "17.2 PERUSAHAAN memotong pajak yang wajib dipotong dari setiap pembayaran."]},
    {"judul": "Penilaian Kinerja dan Denda", "isi": [
        "18.1 Kinerja KONTRAKTOR dinilai berkala sesuai Lampiran G.",
        "18.2 Keterlambatan penyelesaian PEKERJAAN dikenai denda sesuai Lampiran C."]},
    {"judul": "Tanggung Jawab dan Ganti Rugi", "isi": [
        "19.1 KONTRAKTOR bertanggung jawab atas kerugian pihak ketiga dan PERUSAHAAN yang timbul akibat kelalaiannya.",
        "19.2 Pertanggungan asuransi diatur dalam Lampiran F."]},
    {"judul": "Keadaan Kahar", "isi": [
        "20.1 Keadaan kahar adalah peristiwa di luar kendali PARA PIHAK yang tidak dapat dihindari dengan upaya yang wajar.",
        "20.2 Pihak yang terkena wajib memberitahu pihak lain secara tertulis dalam waktu yang wajar disertai bukti."]},
    {"judul": "Pemutusan Kontrak Lebih Awal", "isi": [
        "21.1 PERUSAHAAN dapat memutus KONTRAK bila KONTRAKTOR melakukan pelanggaran berat setelah diberi peringatan tertulis.",
        "21.2 Akibat pemutusan, hak dan kewajiban PARA PIHAK diselesaikan sesuai ketentuan KONTRAK dan hukum yang berlaku."]},
    {"judul": "Kepatuhan, Anti Suap dan Tata Kelola", "isi": [
        "22.1 KONTRAKTOR dilarang memberi atau menerima suap, gratifikasi atau imbalan lain terkait KONTRAK.",
        "22.2 KONTRAKTOR mematuhi pakta integritas dan kebijakan tata kelola perusahaan PERUSAHAAN."]},
    {"judul": "Penyelesaian Perselisihan", "isi": [
        "23.1 Perselisihan diselesaikan terlebih dahulu secara musyawarah untuk mufakat.",
        "23.2 Bila musyawarah tidak berhasil, perselisihan diselesaikan melalui forum yang ditetapkan PARA PIHAK sesuai hukum yang berlaku."]},
    {"judul": "Hukum yang Berlaku atas Kontrak", "isi": [
        "24.1 KONTRAK tunduk pada dan ditafsirkan berdasarkan hukum Republik Indonesia."]},
]

# (judul, isi); isi None = diisi dari tingkat risiko CSMS.
HSSE_PASAL: List[Any] = [
    ("Komitmen Perusahaan terhadap Kinerja Aspek HSSE",
     "KONTRAKTOR berkomitmen menjalankan seluruh kegiatan dengan memenuhi ketentuan keselamatan, kesehatan kerja, keamanan dan lindungan lingkungan."),
    ("Implementasi Kesistemaan CSMS",
     "KONTRAKTOR menerapkan sistem manajemen CSMS (Contractor Safety Management System) selama pelaksanaan PEKERJAAN."),
    ("Bahaya dan Risiko Pekerjaan", None),
    ("Persyaratan Kualifikasi CSMS", None),
    ("Evaluasi Dokumen HSSE Plan Kontraktor saat Pengadaan",
     "Dokumen HSSE Plan dievaluasi pada tahap pengadaan; KONTRAKTOR terpilih wajib menyesuaikan HSSE Plan dengan lokasi dan kondisi kerja."),
    ("Persyaratan HSSE Plan yang Harus Dipenuhi Kontraktor",
     "HSSE Plan memuat kebijakan, organisasi, identifikasi bahaya dan pengendalian risiko, prosedur kerja aman, kesiapan tanggap darurat, serta pelaporan insiden."),
    ("Organisasi, Tanggung Jawab, Sumber Daya dan Dokumentasi",
     "KONTRAKTOR menunjuk personel HSSE yang kompeten dan memelihara dokumentasi HSSE yang dapat diperiksa PERUSAHAAN."),
    ("Manajemen Risiko",
     "Setiap pekerjaan dinilai risikonya sebelum dimulai dan pengendalian risiko dilaksanakan sesuai hierarki pengendalian."),
    ("Perencanaan dan Prosedur",
     "Pekerjaan berbahaya dilaksanakan berdasarkan prosedur tertulis dan izin kerja yang sah."),
    ("Implementasi dan Pengendalian Operasi",
     "KONTRAKTOR menerapkan pengendalian operasi, inspeksi berkala, dan pelatihan induksi bagi seluruh pekerja."),
    ("Pemantauan, Pelaporan dan Investigasi",
     "Insiden, nyaris celaka dan temuan dilaporkan segera; insiden diinvestigasi dan tindakan perbaikan ditindaklanjuti."),
    ("Tinjauan terhadap Pelaksanaan Pekerjaan Kontrak",
     "PERUSAHAAN dan KONTRAKTOR meninjau kinerja HSSE secara berkala dalam pertemuan yang dicatat."),
]

CSMS_RISK_TEXT = {
    "Tinggi": ("Risiko pekerjaan dinilai TINGGI (high risk). HSSE Plan wajib disampaikan dan dievaluasi, "
               "pengawasan HSSE penuh waktu di lokasi dipersyaratkan, dan pekerjaan berisiko tinggi memerlukan izin kerja khusus."),
    "Sedang": ("Risiko pekerjaan dinilai SEDANG (medium risk). HSSE Plan disampaikan dan dievaluasi, "
               "dan pengawasan HSSE dilaksanakan sesuai kebutuhan lokasi."),
    "Rendah": "Risiko pekerjaan dinilai RENDAH (low risk). KONTRAKTOR tetap wajib mematuhi ketentuan HSSE umum PERUSAHAAN.",
}

MARK_LINGKUP_TITLE = "LINGKUP PEKERJAAN"


def _scope_lines(teks: str) -> List[str]:
    return teks.replace("\r\n", "\n").replace("\r", "\n").split("\n")


# --------------------------------------------------------------------------
# Render
# --------------------------------------------------------------------------

def render_rancangan_kontrak_docx(data: Dict[str, Any]) -> bytes:
    """Bangun DOCX Rancangan Kontrak dari ``data`` (lihat docstring modul)."""
    judul = _text(data.get("nama_pengadaan"), "[Judul pekerjaan belum diisi]")
    lingkup = data.get("lingkup_teks")
    lingkup_sumber = data.get("lingkup_sumber") or ""
    csms = data.get("resiko_csms") if data.get("resiko_csms") in CSMS_RISK_TEXT else None
    jangka = data.get("jangka_waktu_hari")
    mpa = data.get("mpa_hari")

    doc = Document()
    for section in doc.sections:
        section.top_margin = section.bottom_margin = Cm(2.5)
        section.left_margin = section.right_margin = Cm(2.5)
    doc.styles["Normal"].font.name = FONT
    doc.styles["Normal"].font.size = Pt(10)

    # Sampul
    _para(doc, "RANCANGAN KONTRAK", size=20, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, before=140, after=18)
    _para(doc, judul.upper(), size=14, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=12)
    _para(doc, f"Nomor Dokumen Tender: {_text(data.get('nomor_tender'), ph.NOMOR_TENDER)}", size=11,
          align=WD_ALIGN_PARAGRAPH.CENTER)

    # Pokok-Pokok Kontrak
    _heading(doc, "POKOK-POKOK KONTRAK", page_break=True, size=14)
    _para(doc, "Data di bawah baru diketahui setelah penyedia ditetapkan sebagai pemenang. "
               "Isian berformat [ ... ] dikosongkan dan diisi oleh Pertamina saat penyusunan kontrak.",
          size=9, italic=True, after=8)
    _table(doc, [
        ["Judul Pekerjaan", judul],
        ["Nomor Kontrak", _text(data.get("nomor_kontrak"), ph.NOMOR_KONTRAK)],
        ["Tanggal Kontrak", _text(data.get("tanggal_kontrak"), ph.TANGGAL_KONTRAK)],
        ["PERUSAHAAN", "PT Pertamina Patra Niaga"],
        ["Pejabat Berwenang PERUSAHAAN", _text(data.get("pejabat_berwenang"), ph.PEJABAT_BERWENANG)],
        ["KONTRAKTOR (nama penyedia)", _text(data.get("nama_vendor"), ph.NAMA_VENDOR)],
        ["Alamat KONTRAKTOR", _text(data.get("alamat_vendor"), ph.ALAMAT_VENDOR)],
        ["Wakil KONTRAKTOR", _text(data.get("wakil_vendor"), ph.WAKIL_VENDOR)],
        ["Jabatan Wakil KONTRAKTOR", _text(data.get("jabatan_vendor"), ph.JABATAN_VENDOR)],
        ["Jenis Kontrak", _text(data.get("jenis_kontrak"), ph.JENIS_KONTRAK)],
        ["Nilai Kontrak", _text(data.get("nilai_kontrak"), ph.NILAI_KONTRAK)],
        ["Jangka Waktu", "Sebagaimana diatur dalam Lampiran D"],
    ], widths=[5.5, 10.5])
    _para(doc, "Berdasarkan pertimbangan di atas, PARA PIHAK menyepakati hal-hal sebagaimana diatur dalam "
               "Lampiran A sampai dengan G yang merupakan bagian tidak terpisahkan dari KONTRAK ini.", size=9.5, after=10)
    sig = doc.add_table(rows=3, cols=2)
    sig.alignment = WD_TABLE_ALIGNMENT.CENTER
    for col, (head, placeholder) in enumerate([("Untuk dan atas nama PERUSAHAAN", ph.TTD_PERTAMINA),
                                               ("Untuk dan atas nama KONTRAKTOR", ph.TTD_VENDOR)]):
        sig.cell(0, col).paragraphs[0].add_run(head).bold = True
        sig.cell(1, col).paragraphs[0].add_run("\n\n" + placeholder).italic = True
        sig.cell(2, col).paragraphs[0].add_run("[Nama dan jabatan belum diisi]")
        for r in range(3):
            sig.cell(r, col).paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    _para(doc, "", after=4)
    _para(doc, "Autentifikasi: tanda tangan elektronik dibubuhkan melalui penyelenggara sertifikasi elektronik "
               "yang ditetapkan PERUSAHAAN. [Portal autentifikasi belum diisi]", size=9, italic=True)

    # Lampiran A
    _heading(doc, "LAMPIRAN A", page_break=True)
    _heading(doc, "SYARAT-SYARAT DAN KETENTUAN-KETENTUAN UMUM", size=12)
    _para(doc, STANDARD_TEXT_NOTE, size=9, italic=True, after=6)
    for i, pasal in enumerate(LAMPIRAN_A, 1):
        _pasal(doc, i, pasal["judul"])
        _clauses(doc, pasal["isi"])

    # Lampiran B: teks lingkup persis (tanpa LLM, tanpa ringkasan)
    _heading(doc, "LAMPIRAN B", page_break=True)
    _heading(doc, MARK_LINGKUP_TITLE, size=12)
    if lingkup and lingkup.strip():
        if lingkup_sumber and lingkup_sumber != "paket RKS":
            _para(doc, f"Catatan sumber: teks lingkup diambil dari {lingkup_sumber} dan perlu diperiksa terhadap RKS.",
                  size=9, italic=True, after=6)
        for line in _scope_lines(lingkup):
            _para(doc, line, size=10, after=2)
    else:
        _para(doc, ph.LINGKUP_KOSONG, size=10, italic=True)

    # Lampiran C
    _heading(doc, "LAMPIRAN C", page_break=True)
    _heading(doc, "HARGA KONTRAK DAN KETENTUAN PEMBAYARAN", size=12)
    _pasal(doc, 1, "Harga Kontrak")
    _clauses(doc, ["1.1 HARGA KONTRAK ditetapkan setelah negosiasi dan penetapan pemenang; nilainya dituangkan pada Pokok-Pokok Kontrak.",
                   "1.2 Informasi di bawah adalah Harga Perkiraan Sendiri (HPS) dari Owner Estimate sebagai acuan, bukan HARGA KONTRAK."])
    _table(doc, [
        ["Komponen", "Nilai"],
        ["HPS Prime Cost (informasi)", _money(data.get("prime_cost"), ph.HPS_PRIME_COST)],
        ["Total HPS dengan K&R (informasi)", _money(data.get("total_dengan_kr"), ph.HPS_TOTAL)],
        ["HARGA KONTRAK", _text(data.get("nilai_kontrak"), ph.NILAI_KONTRAK)],
    ], widths=[8, 8], header=True)
    items = [i for i in (data.get("boq_items") or []) if isinstance(i, dict)]
    if items:
        _para(doc, "Struktur Item Pekerjaan (dari BoQ; harga satuan dan jumlah diisi setelah penetapan pemenang)",
              size=10, bold=True, after=4)
        rows = [["No", "Uraian Pekerjaan", "Volume", "Satuan", "Harga Satuan", "Jumlah"]]
        for n, item in enumerate(items, 1):
            rows.append([str(item.get("no") or n), str(item.get("uraian") or ""), str(item.get("volume") or ""),
                         str(item.get("satuan") or ""), "[belum diisi]", "[belum diisi]"])
        _table(doc, rows, widths=[1.2, 6.8, 1.8, 1.8, 2.2, 2.2], header=True)
    else:
        _para(doc, "[Struktur item pekerjaan (BoQ) belum tersedia; lengkapi dari BoQ paket pengadaan]",
              size=9.5, italic=True)
    _pasal(doc, 2, "Tata Cara Pembayaran")
    _clauses(doc, ["2.1 Pembayaran dilakukan sesuai jenis kontrak dan kemajuan pekerjaan yang disetujui Direksi Pekerjaan.",
                   "2.2 Tagihan disampaikan bersama berita acara kemajuan atau serah terima, faktur pajak dan dokumen pendukung lain.",
                   "2.3 [Termin dan persentase pembayaran belum diisi]"])
    _pasal(doc, 3, "Pajak dan Pungutan")
    _clauses(doc, ["3.1 HARGA KONTRAK mengikuti ketentuan perpajakan yang berlaku; pajak dipotong dan disetor sesuai peraturan."])
    _pasal(doc, 4, "Sanksi dan Denda")
    _clauses(doc, ["4.1 Keterlambatan penyelesaian PEKERJAAN dikenai denda per hari keterlambatan dengan besaran dan batas maksimum "
                   "sesuai ketentuan PERUSAHAAN. [Besaran denda belum diisi]",
                   f"4.2 Sanksi finansial TKDN berlaku bila komitmen TKDN tidak terpenuhi. Komitmen TKDN: {_tkdn(data.get('tkdn_minimal'))}"])
    for n, (judul_j, isi) in enumerate([
            ("Jaminan Pelaksanaan", "KONTRAKTOR menyerahkan jaminan pelaksanaan sesuai ketentuan dokumen tender. [Nilai dan masa berlaku belum diisi]"),
            ("Jaminan Pemeliharaan", "KONTRAKTOR menyerahkan jaminan pemeliharaan untuk MASA PEMELIHARAAN. [Nilai dan masa berlaku belum diisi]"),
            ("Jaminan TKDN", "KONTRAKTOR menyerahkan jaminan komitmen TKDN bila dipersyaratkan. [Nilai dan masa berlaku belum diisi]")], 5):
        _pasal(doc, n, judul_j)
        _clauses(doc, [f"{n}.1 {isi}"])

    # Lampiran D
    _heading(doc, "LAMPIRAN D", page_break=True)
    _heading(doc, "JANGKA WAKTU DAN JADWAL PELAKSANAAN PEKERJAAN", size=12)
    mpl_text = f"{int(jangka)} hari kalender" if isinstance(jangka, (int, float)) and jangka else ph.JANGKA_WAKTU
    mpa_text = f"{int(mpa)} hari kalender" if isinstance(mpa, (int, float)) and mpa else ph.MPA
    _table(doc, [
        ["Uraian", "Ketentuan"],
        ["Tanggal mulai pekerjaan", "Sejak tanggal yang ditetapkan dalam Surat Perintah Mulai Kerja (SPMK)"],
        ["Masa Penyelesaian Lingkup Pekerjaan (MPL)", mpl_text],
        ["Masa Pemeliharaan (MPA)", mpa_text],
        ["Jadwal rinci", "[Jadwal rinci pelaksanaan (time schedule) diisi dari dokumen penawaran pemenang]"],
    ], widths=[7, 9], header=True)

    # Lampiran E
    _heading(doc, "LAMPIRAN E", page_break=True)
    _heading(doc, "KETENTUAN ASPEK HSSE", size=12)
    for n, (judul_e, isi) in enumerate(HSSE_PASAL, 1):
        _pasal(doc, n, judul_e)
        if judul_e == "Bahaya dan Risiko Pekerjaan":
            _clauses(doc, [f"{n}.1 " + (CSMS_RISK_TEXT[csms] if csms
                                        else "[Tingkat risiko CSMS belum diisi; tentukan dari penilaian risiko pekerjaan]")])
        elif judul_e == "Persyaratan Kualifikasi CSMS":
            _clauses(doc, [f"{n}.1 Kualifikasi CSMS minimal KONTRAKTOR: " + (csms or "[belum diisi]")
                           + ", sesuai tingkat risiko pekerjaan."])
        else:
            _clauses(doc, [f"{n}.1 {isi}"])

    # Lampiran F
    _heading(doc, "LAMPIRAN F", page_break=True)
    _heading(doc, "PASAL ASURANSI", size=12)
    _para(doc, STANDARD_TEXT_NOTE, size=9, italic=True, after=6)
    _clauses(doc, [
        "1. KONTRAKTOR wajib menutup asuransi yang diperlukan selama KONTRAK, antara lain asuransi tenaga kerja dan asuransi tanggung gugat pihak ketiga, "
        "serta asuransi pekerjaan/peralatan bila dipersyaratkan.",
        "2. Polis diterbitkan oleh perusahaan asuransi yang sah dan disampaikan kepada PERUSAHAAN sebelum pekerjaan dimulai.",
        "3. Biaya premi menjadi tanggung jawab KONTRAKTOR dan dianggap termasuk dalam HARGA KONTRAK.",
        "4. [Nilai pertanggungan minimum belum diisi]"])

    # Lampiran G
    _heading(doc, "LAMPIRAN G", page_break=True)
    _heading(doc, "LAIN-LAIN", size=12)
    _para(doc, "Direksi Pekerjaan", size=10.5, bold=True)
    _clauses(doc, ["Direksi Pekerjaan: " + _text(data.get("pengawas_pekerjaan"), ph.DIREKSI_PEKERJAAN),
                   "Direksi Pekerjaan bertindak untuk PERUSAHAAN dalam pengawasan, pemeriksaan dan penerimaan pekerjaan."])
    _para(doc, "Korespondensi", size=10.5, bold=True, before=6)
    _clauses(doc, ["Alamat dan penanggung jawab korespondensi PARA PIHAK dicantumkan saat penandatanganan KONTRAK. [Belum diisi]"])
    _para(doc, "Penilaian Kinerja", size=10.5, bold=True, before=6)
    _clauses(doc, ["Kinerja KONTRAKTOR dinilai pada tahap pelaksanaan pekerjaan dan hasilnya dapat memengaruhi keikutsertaan pada pengadaan berikutnya."])
    _para(doc, "Dokumen Pengadaan", size=10.5, bold=True, before=6)
    _clauses(doc, ["Dokumen tender, berita acara klarifikasi dan negosiasi, serta surat penunjukan penyedia menjadi acuan KONTRAK ini."])

    out = BytesIO()
    doc.save(out)
    return out.getvalue()


def lampiran_b_text(docx_bytes: bytes) -> str:
    """Baca kembali isi Lampiran B dari DOCX RK (paragraf antara judul Lingkup Pekerjaan dan Lampiran C)."""
    doc = Document(BytesIO(docx_bytes))
    paras = [p.text for p in doc.paragraphs]
    start = next(i for i, t in enumerate(paras) if t == MARK_LINGKUP_TITLE) + 1
    end = next(i for i, t in enumerate(paras) if t == "LAMPIRAN C" and i > start)
    body = paras[start:end]
    if body and body[0].startswith("Catatan sumber:"):
        body = body[1:]
    return "\n".join(body)
