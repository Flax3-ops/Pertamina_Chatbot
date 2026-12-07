"""Baca dokumen per halaman dan tandai halaman scan (kontrak-02 §5.3)."""
from __future__ import annotations

import re
from datetime import date

import pymupdf

from tools.tender import doc_text

MIN_HURUF_HALAMAN = 20
MAKS_HALAMAN_TABEL = 25

_BULAN = {
    "januari": 1, "februari": 2, "pebruari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7,
    "agustus": 8, "september": 9, "oktober": 10, "november": 11, "nopember": 11, "desember": 12,
}
_NAMA_BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
               "Oktober", "November", "Desember"]
_BULAN_RE = "|".join(sorted(_BULAN, key=len, reverse=True))
_TGL_RE = rf"(\d{{1,2}})\s+({_BULAN_RE})\s+(\d{{4}})"
_POLA_KOTA = re.compile(rf"[A-Za-z][A-Za-z.\- ]{{1,40}},\s*{_TGL_RE}", re.I)
_POLA_TANGGAL = re.compile(rf"\btanggal\s+{_TGL_RE}", re.I)
_POLA_TGL_BEBAS = re.compile(_TGL_RE, re.I)
_POLA_LABEL = re.compile(rf"\b(?:hari\s*/\s*)?tanggal\s*[:\-]\s*(?:[A-Za-z]+\s*[,/]?\s*)?{_TGL_RE}", re.I)
_POLA_ISO = re.compile(r"^\s*(\d{4})-(\d{2})-(\d{2})\s*$")


def _buat_tanggal(hari, bulan, tahun) -> date | None:
    try:
        return date(int(tahun), int(bulan), int(hari))
    except ValueError:
        return None


def parse_tanggal_id(s: str) -> date | None:
    """'3 Desember 2024', '03 Desember 2024', '2024-12-03' -> date; selain itu None."""
    if not s:
        return None
    iso = _POLA_ISO.match(s)
    if iso:
        return _buat_tanggal(iso.group(3), iso.group(2), iso.group(1))
    m = _POLA_TGL_BEBAS.search(s)
    if not m:
        return None
    return _buat_tanggal(m.group(1), _BULAN[m.group(2).lower()], m.group(3))


def format_tanggal_id(d: date) -> str:
    """Selalu dua digit hari: '07 Maret 2026'."""
    return f"{d.day:02d} {_NAMA_BULAN[d.month - 1]} {d.year}"


def tanggal_dokumen(teks: str) -> date | None:
    """Label Hari/Tanggal atau Tanggal di kepala dokumen diutamakan; lalu tanggal pertama di 1500 karakter awal berpola '<Kota>, dd Bulan yyyy' atau 'tanggal dd Bulan yyyy'."""
    awal = (teks or "")[:1500]
    lab = _POLA_LABEL.search(awal)
    if lab:
        tgl = _buat_tanggal(lab.group(1), _BULAN[lab.group(2).lower()], lab.group(3))
        if tgl:
            return tgl
    kandidat = []
    for pola in (_POLA_KOTA, _POLA_TANGGAL):
        for m in pola.finditer(awal):
            tgl = _buat_tanggal(m.group(1), _BULAN[m.group(2).lower()], m.group(3))
            if tgl:
                kandidat.append((m.start(), tgl))
                break
    if not kandidat:
        return None
    return min(kandidat, key=lambda x: x[0])[1]


def is_signed(filename: str, teks: str) -> bool:
    """'fully signed' di nama berkas, atau 'Ditandatangani oleh' / 'ditandatangani secara elektronik' di teks."""
    if "fully signed" in (filename or "").lower().replace("_", " ").replace("-", " "):
        return True
    rendah = re.sub(r"\s+", " ", (teks or "").lower())
    return "ditandatangani oleh" in rendah or "ditandatangani secara elektronik" in rendah


def read_pages(filename: str, raw: bytes) -> dict:
    """{"filename", "format", "halaman": [{"no": int|None, "teks": str, "scan": bool}],
        "halaman_scan": [int], "skip_reason": str|None, "bertanda_tangan": bool,
        "tanggal_dokumen": date|None, "tables": [...]}
    PDF: per halaman (pymupdf). Halaman dengan teks < 20 karakter non-spasi = scan.
    Semua halaman scan -> skip_reason = tools.tender.doc_text.REASON_PDF_SCAN.
    Selain PDF: delegasi ke tools.tender.doc_text.read_document, satu entri halaman no=None."""
    hasil = {"filename": filename, "format": "unknown", "halaman": [], "halaman_scan": [], "skip_reason": None,
             "bertanda_tangan": False, "tanggal_dokumen": None, "tables": []}
    fmt = doc_text.detect_format(filename, raw)
    if fmt == "pdf" and not doc_text.encrypted_office_reason(raw):
        hasil["format"] = "pdf"
        try:
            with pymupdf.open(stream=raw, filetype="pdf") as pdf:
                if pdf.needs_pass and not pdf.authenticate(""):
                    hasil["skip_reason"] = doc_text.REASON_PDF_LOCKED
                    return hasil
                for no, page in enumerate(pdf, 1):
                    teks = doc_text.sanitize_xml_text(page.get_text())
                    scan = len(re.sub(r"\s+", "", teks)) < MIN_HURUF_HALAMAN
                    hasil["halaman"].append({"no": no, "teks": teks, "scan": scan})
                    if scan:
                        hasil["halaman_scan"].append(no)
                    elif no <= MAKS_HALAMAN_TABEL:
                        hasil["tables"].append((f"halaman {no}", [
                            [doc_text.sanitize_xml_text(c) for c in row] for row in doc_text._pdf_rows(page)]))
        except Exception as exc:  # noqa: BLE001 - PDF rusak dilaporkan sebagai skip_reason
            hasil["halaman"], hasil["halaman_scan"], hasil["tables"] = [], [], []
            hasil["skip_reason"] = f"Gagal membaca teks: {exc}"
            return hasil
        if hasil["halaman"] and len(hasil["halaman_scan"]) == len(hasil["halaman"]):
            hasil["skip_reason"] = doc_text.REASON_PDF_SCAN
        elif not hasil["halaman"]:
            hasil["skip_reason"] = doc_text.REASON_PDF_SCAN
    else:
        dok = doc_text.read_document(filename, raw)
        hasil["format"] = dok.get("format", "unknown")
        hasil["skip_reason"] = dok.get("skip_reason")
        hasil["tables"] = dok.get("tables") or []
        if not hasil["skip_reason"]:
            hasil["halaman"] = [{"no": None, "teks": dok.get("text") or "", "scan": False}]
    semua = "\n".join(h["teks"] for h in hasil["halaman"])
    hasil["bertanda_tangan"] = is_signed(filename, semua)
    hasil["tanggal_dokumen"] = tanggal_dokumen(semua)
    return hasil
