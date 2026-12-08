"""Antarmuka OCR lokal (kontrak-03 §2.2). STUB P0: tanda tangan terkunci, badan diisi paket O.

Hanya Tesseract lokal. Dilarang mengimpor modul jaringan/cloud di berkas ini (dijaga test).
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Protocol

import config

logger = logging.getLogger(__name__)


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

    def __init__(self) -> None:
        self._cache: dict[tuple[str, str], bool] = {}

    @staticmethod
    def _cmd() -> str | None:
        return (config.TESSERACT_CMD or "").strip() or shutil.which("tesseract")

    def tersedia(self) -> bool:
        cmd = self._cmd()
        if not cmd:
            return False
        kunci = (cmd, config.OCR_LANG)
        if kunci not in self._cache:
            self._cache[kunci] = self._cek_bahasa(cmd)
        return self._cache[kunci]

    @staticmethod
    def _cek_bahasa(cmd: str) -> bool:
        try:
            r = subprocess.run([cmd, "--list-langs"], capture_output=True, timeout=20, shell=False)
        except (OSError, subprocess.SubprocessError):
            return False
        if r.returncode != 0:
            return False
        ada = {b.strip() for b in (r.stdout + b"\n" + r.stderr).decode("utf-8", "replace").splitlines()}
        perlu = [b for b in config.OCR_LANG.split("+") if b]
        return bool(perlu) and all(b in ada for b in perlu)

    def baca_gambar(self, png: bytes, *, bahasa: str, timeout: float) -> HasilOcr:
        cmd = self._cmd()
        if not cmd:
            raise OcrGagal("Tesseract tidak ditemukan.")
        try:
            r = subprocess.run([cmd, "stdin", "stdout", "-l", bahasa, "--psm", "3", "tsv"], input=png,
                               capture_output=True, timeout=timeout, shell=False,
                               env={**os.environ, "OMP_THREAD_LIMIT": "1"})
        except subprocess.TimeoutExpired as exc:
            raise OcrGagal("Tesseract melewati batas waktu.") from exc
        except OSError as exc:
            raise OcrGagal(f"Tesseract tidak dapat dijalankan: {exc}") from exc
        if r.returncode != 0:
            raise OcrGagal(f"Tesseract berhenti dengan kode {r.returncode}.")
        return _parse_tsv(r.stdout)


def _parse_tsv(data: bytes) -> HasilOcr:
    try:
        baris = data.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise OcrGagal("Keluaran Tesseract tidak terbaca.") from exc
    if not baris or not baris[0].startswith("level"):
        raise OcrGagal("Keluaran Tesseract tidak terbaca.")
    urut: list[tuple] = []
    per_baris: dict[tuple, list[str]] = {}
    conf: list[float] = []
    for b in baris[1:]:
        kolom = b.split("\t", 11)
        if len(kolom) < 12 or kolom[0] != "5":
            continue
        kata = kolom[11].strip()
        if not kata:
            continue
        try:
            c = float(kolom[10])
        except ValueError:
            continue
        kunci = tuple(kolom[2:5])
        if kunci not in per_baris:
            per_baris[kunci] = []
            urut.append(kunci)
        per_baris[kunci].append(kata)
        if c >= 0:
            conf.append(c)
    teks = "\n".join(" ".join(per_baris[k]) for k in urut)
    return HasilOcr(teks, sum(conf) / len(conf) if conf else None)


_bawaan = TesseractMesin()
_terpasang: MesinOcr | None = None


def pasang_mesin(mesin: MesinOcr | None) -> None:
    """Untuk test/plugin; None = kembali ke mesin bawaan."""
    global _terpasang
    _terpasang = mesin


def _mesin() -> MesinOcr:
    return _terpasang or _bawaan


def mesin_aktif() -> MesinOcr | None:
    """None bila OCR_ENABLED false atau mesin.tersedia() False. Tidak pernah melempar."""
    if not config.OCR_ENABLED:
        return None
    try:
        m = _mesin()
        return m if m.tersedia() else None
    except Exception:  # noqa: BLE001 - kontrak: tidak pernah melempar
        logger.warning("Pemeriksaan mesin OCR gagal.")
        return None


def status() -> dict:
    """{"aktif": bool, "mesin": str|None, "alasan": str|None}; alasan Bahasa Indonesia."""
    if not config.OCR_ENABLED:
        return {"aktif": False, "mesin": None, "alasan": "OCR dimatikan (OCR_ENABLED=false)."}
    m = mesin_aktif()
    if m is None:
        return {"aktif": False, "mesin": None, "alasan": "Tesseract tidak terpasang di server ini."}
    return {"aktif": True, "mesin": getattr(m, "nama", None), "alasan": None}


def ocr_halaman(page, *, dpi: int, bahasa: str, timeout: float) -> HasilOcr:
    """Render halaman pymupdf ke PNG di memori lalu mesin_aktif().baca_gambar."""
    m = mesin_aktif()
    if m is None:
        raise OcrGagal("Mesin OCR tidak tersedia.")
    try:
        png = page.get_pixmap(dpi=dpi).tobytes("png")
    except Exception as exc:  # noqa: BLE001
        raise OcrGagal(f"Halaman tidak dapat dirender: {exc}") from exc
    return m.baca_gambar(png, bahasa=bahasa, timeout=timeout)
