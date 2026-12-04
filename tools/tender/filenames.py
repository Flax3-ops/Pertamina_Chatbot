"""Pembentuk nama file aman untuk Dokumen Tender (DT) dan Rancangan Kontrak (RK)."""
from __future__ import annotations

import re

MAX_TITLE_LEN = 80
_THOUSANDS = re.compile(r"(?<=\d)[.,](?=\d{3}(?!\d))")
_UNSAFE = re.compile(r"[^\w\s\-()&]", re.UNICODE)


def safe_title(title: str, max_len: int = MAX_TITLE_LEN, default: str = "Dokumen") -> str:
    """Judul -> potongan nama file: aman untuk Windows/Linux, "5.000" menjadi "5000", dipotong di batas kata."""
    text = _THOUSANDS.sub("", str(title or ""))
    text = _UNSAFE.sub(" ", text.replace("_", " "))
    text = re.sub(r"\s+", " ", text).strip(" -.")
    if len(text) > max_len:
        head = text[:max_len]
        # potong di batas kata bila karakter berikutnya bukan spasi
        if text[max_len] != " " and " " in head:
            head = head[:head.rfind(" ")]
        text = head.strip(" -.")
    return text or default


def build_docx_name(prefix: str, title: str) -> str:
    """``{prefix}_{judul aman}.docx`` (tanpa spasi/titik di ujung judul)."""
    return f"{prefix}_{safe_title(title)}.docx"
