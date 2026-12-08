"""Antarmuka OCR lokal (kontrak-03 §2.2). STUB P0: tanda tangan terkunci, badan diisi paket O.

Hanya Tesseract lokal. Dilarang mengimpor modul jaringan/cloud di berkas ini (dijaga test).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class HasilOcr:
    teks: str
    keyakinan: float | None        # rata-rata 0-100; None bila mesin tidak melaporkan


class OcrGagal(RuntimeError):
    """Timeout, proses galat, atau keluaran tidak terbaca."""


class MesinOcr(Protocol):
    nama: str

    def tersedia(self) -> bool: ...

    def baca_gambar(self, png: bytes, *, bahasa: str, timeout: float) -> HasilOcr: ...   # raise OcrGagal


class TesseractMesin:
    nama = "tesseract"

    def tersedia(self) -> bool:
        raise NotImplementedError

    def baca_gambar(self, png: bytes, *, bahasa: str, timeout: float) -> HasilOcr:
        raise NotImplementedError


def pasang_mesin(mesin: MesinOcr | None) -> None:
    """Untuk test/plugin; None = kembali ke mesin bawaan."""
    raise NotImplementedError


def mesin_aktif() -> MesinOcr | None:
    """None bila OCR_ENABLED false atau mesin.tersedia() False. Tidak pernah melempar."""
    raise NotImplementedError


def status() -> dict:
    """{"aktif": bool, "mesin": str|None, "alasan": str|None}; alasan Bahasa Indonesia."""
    raise NotImplementedError


def ocr_halaman(page, *, dpi: int, bahasa: str, timeout: float) -> HasilOcr:
    """Render halaman pymupdf ke PNG di memori lalu mesin_aktif().baca_gambar."""
    raise NotImplementedError
