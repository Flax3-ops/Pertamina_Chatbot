"""Baca dokumen per halaman dan tandai halaman scan (kontrak-02 §5.3). STUB P0, diimplementasikan Paket A."""
from __future__ import annotations

from datetime import date


def read_pages(filename: str, raw: bytes) -> dict:
    """{"filename", "format", "halaman": [{"no": int|None, "teks": str, "scan": bool}],
        "halaman_scan": [int], "skip_reason": str|None, "bertanda_tangan": bool,
        "tanggal_dokumen": date|None, "tables": [...]}
    PDF: per halaman (pymupdf). Halaman dengan teks < 20 karakter non-spasi = scan.
    Semua halaman scan -> skip_reason = tools.tender.doc_text.REASON_PDF_SCAN.
    Selain PDF: delegasi ke tools.tender.doc_text.read_document, satu entri halaman no=None."""
    raise NotImplementedError


def is_signed(filename: str, teks: str) -> bool:
    """'fully signed' di nama berkas, atau 'Ditandatangani oleh' / 'ditandatangani secara elektronik' di teks."""
    raise NotImplementedError


def tanggal_dokumen(teks: str) -> date | None:
    """Tanggal pertama di 1500 karakter awal berpola '<Kota>, dd Bulan yyyy' atau 'tanggal dd Bulan yyyy'."""
    raise NotImplementedError


def parse_tanggal_id(s: str) -> date | None:
    """'3 Desember 2024', '03 Desember 2024', '2024-12-03' -> date; selain itu None."""
    raise NotImplementedError


def format_tanggal_id(d: date) -> str:
    """Selalu dua digit hari: '07 Maret 2026'."""
    raise NotImplementedError
