"""Baca dokumen per halaman dan tandai halaman scan (kontrak-02 §5.3)."""
from __future__ import annotations

import re
import time
from datetime import date

import pymupdf

import config
from tools.extract import ocr as ocr_mod
from tools.tender import doc_text


def _jam() -> float:
    """Jam monoton untuk batas waktu OCR; dipisah agar test bisa mem-patch tanpa mengganti time.monotonic global."""
    return time.monotonic()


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


def _coba_ocr(hasil: dict, entri: dict, page, mulai: float, percobaan: list) -> None:
    """OCR satu halaman scan; mengubah entri bila diterima. Tidak pernah melempar."""
    no = entri["no"]
    dilewati = hasil["ocr_info"]["dilewati"]

    def lewati(alasan: str) -> None:
        dilewati.append({"halaman": no, "alasan": alasan})

    if percobaan[0] >= config.OCR_MAX_PAGES:
        return lewati("melewati OCR_MAX_PAGES")
    sisa = config.OCR_TOTAL_TIMEOUT - (_jam() - mulai)
    if sisa <= 0:
        return lewati("melewati OCR_TOTAL_TIMEOUT")
    percobaan[0] += 1
    try:
        h = ocr_mod.ocr_halaman(page, dpi=config.OCR_DPI, bahasa=config.OCR_LANG,
                                timeout=min(config.OCR_PAGE_TIMEOUT, sisa))
    except ocr_mod.OcrGagal as exc:
        dilewati.append({"halaman": no, "alasan": f"OCR gagal: {exc}"})
        return
    except Exception as exc:  # noqa: BLE001 - mesin pihak ketiga tidak boleh menjatuhkan pembacaan
        dilewati.append({"halaman": no, "alasan": f"OCR galat: {type(exc).__name__}"})
        return
    teks = doc_text.sanitize_xml_text(h.teks or "")
    if len(re.sub(r"\s+", "", teks)) < MIN_HURUF_HALAMAN:
        dilewati.append({"halaman": no, "alasan": "teks OCR terlalu pendek"})
        return
    if h.keyakinan is not None and h.keyakinan < config.OCR_MIN_KEYAKINAN:
        dilewati.append({"halaman": no, "alasan": "keyakinan OCR rendah"})
        return
    entri.update(teks=teks, scan=False, ocr=True, keyakinan=h.keyakinan)
    hasil["halaman_ocr"].append(no)


def read_pages(filename: str, raw: bytes, *, ocr: bool | None = None) -> dict:
    """{"filename", "format", "halaman": [{"no": int|None, "teks": str, "scan": bool}],
        "halaman_scan": [int], "skip_reason": str|None, "bertanda_tangan": bool,
        "tanggal_dokumen": date|None, "tables": [...]}
    PDF: per halaman (pymupdf). Halaman dengan teks < 20 karakter non-spasi = scan.
    Semua halaman scan -> skip_reason = tools.tender.doc_text.REASON_PDF_SCAN.
    Selain PDF: delegasi ke tools.tender.doc_text.read_document, satu entri halaman no=None.
    ocr (kontrak-03 §2.3): None = ikut config.OCR_ENABLED; halaman scan dibaca OCR bila mesin tersedia dan hasilnya
    diterima (halaman_ocr, ocr_info, entri halaman bertambah "ocr" dan "keyakinan")."""
    hasil = {"filename": filename, "format": "unknown", "halaman": [], "halaman_scan": [], "skip_reason": None,
             "bertanda_tangan": False, "tanggal_dokumen": None, "tables": [], "halaman_ocr": [],
             "ocr_info": {"aktif": False, "mesin": None, "alasan": None, "dilewati": []}}
    pakai_ocr = config.OCR_ENABLED if ocr is None else bool(ocr)
    mesin = ocr_mod.mesin_aktif() if pakai_ocr else None
    if mesin is not None:
        hasil["ocr_info"].update(aktif=True, mesin=getattr(mesin, "nama", None))
    else:
        hasil["ocr_info"]["alasan"] = ocr_mod.status()["alasan"] if pakai_ocr else "OCR dimatikan."
    mulai, percobaan = _jam(), [0]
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
                    entri = {"no": no, "teks": teks, "scan": scan, "ocr": False, "keyakinan": None}
                    if scan and mesin is not None:
                        _coba_ocr(hasil, entri, page, mulai, percobaan)
                        scan = entri["scan"]
                    hasil["halaman"].append(entri)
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
