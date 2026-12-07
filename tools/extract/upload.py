"""Validasi unggahan dan ekstraksi ZIP yang aman (kontrak-02 §5.7a).

Dipakai endpoint Tender (Paket T) dan Amandemen (Paket W).
"""
from __future__ import annotations

import io
import re
import stat
import tempfile
import zipfile
from zlib import error as zlib_error
from pathlib import Path, PurePosixPath

MAKS_BERKAS = 10                       # unggahan per permintaan; satu ZIP = 1 berkas
MAKS_BYTES = 20 * 1024 * 1024          # per berkas unggahan (ZIP: ukuran terkompresi)
MAKS_ZIP_ENTRI = 200                   # entri di dalam satu ZIP (termasuk direktori)
MAKS_ZIP_TOTAL = 100 * 1024 * 1024     # total ukuran terurai satu ZIP
MAKS_ZIP_ENTRI_BYTES = 20 * 1024 * 1024
EKSTENSI_ZIP = frozenset({".pdf", ".doc", ".docx", ".xls", ".xlsx"})
PREFIX_TMP = "ekstr-zip-"


class UnggahanDitolak(ValueError):
    """Pesan Bahasa Indonesia; endpoint mengubahnya menjadi HTTP 422 dengan pesan ini."""


def validasi_unggahan(berkas: list[tuple[str, bytes]]) -> None:
    """> MAKS_BERKAS -> 'Maksimal 10 berkas per unggahan.'; berkas > MAKS_BYTES -> '<nama> melebihi 20 MB.'"""
    if len(berkas) > MAKS_BERKAS:
        raise UnggahanDitolak(f"Maksimal {MAKS_BERKAS} berkas per unggahan.")
    for nama, raw in berkas:
        if len(raw) > MAKS_BYTES:
            raise UnggahanDitolak(f"{nama} melebihi {MAKS_BYTES // (1024 * 1024)} MB.")


def _tolak(nama: str, alasan: str) -> UnggahanDitolak:
    return UnggahanDitolak(f"ZIP {nama} ditolak: {alasan}.")


def _periksa_nama(nama: str, entri: str) -> None:
    norm = entri.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm) or ".." in norm.split("/"):
        raise _tolak(nama, "ada entri dengan path berbahaya")


def _alasan_lewati(info: zipfile.ZipInfo) -> str | None:
    entri = info.filename.replace("\\", "/")
    if info.is_dir() or entri.endswith("/"):
        return "direktori"
    bagian = [b for b in entri.split("/") if b]
    dasar = bagian[-1] if bagian else ""
    if "__MACOSX" in bagian[:-1] or bagian[:1] == ["__MACOSX"]:
        return "metadata macOS"
    if dasar.startswith(".") or dasar.startswith("~$"):
        return "berkas tersembunyi atau sementara"
    ext = PurePosixPath(dasar).suffix.lower()
    if ext not in EKSTENSI_ZIP:
        return f"format {ext or 'tanpa ekstensi'} tidak didukung"
    if info.file_size > MAKS_ZIP_ENTRI_BYTES:
        return "ukuran melebihi batas per berkas"
    return None


def _nama_unik(dasar: str, terpakai: set) -> str:
    if dasar not in terpakai:
        return dasar
    p = PurePosixPath(dasar)
    n = 2
    while f"{p.stem} ({n}){p.suffix}" in terpakai:
        n += 1
    return f"{p.stem} ({n}){p.suffix}"


def ekstrak_zip(nama: str, raw: bytes) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """(berkas_hasil, dilewati[{"filename", "reason"}]). Ekstrak ke tempfile.TemporaryDirectory(prefix=PREFIX_TMP),
    baca kembali sebagai bytes, direktori selalu dihapus (juga saat galat). Aturan tolak/lewati: kontrak §5.7a."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except (zipfile.BadZipFile, ValueError, OSError, NotImplementedError):
        raise _tolak(nama, "bukan berkas ZIP yang valid") from None
    with zf, tempfile.TemporaryDirectory(prefix=PREFIX_TMP) as tmp:
        try:
            infos = zf.infolist()
            if len(infos) > MAKS_ZIP_ENTRI:
                raise _tolak(nama, f"berisi lebih dari {MAKS_ZIP_ENTRI} entri")
            if sum(i.file_size for i in infos) > MAKS_ZIP_TOTAL:
                raise _tolak(nama, "ukuran terurai terlalu besar")
            for info in infos:
                _periksa_nama(nama, info.filename)
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise _tolak(nama, "berisi tautan simbolik")
                if info.flag_bits & 0x1:
                    raise _tolak(nama, "terenkripsi")
            berkas, dilewati, terpakai, total = [], [], set(), 0
            for idx, info in enumerate(infos):
                alasan = _alasan_lewati(info)
                if alasan:
                    dilewati.append({"filename": info.filename, "reason": alasan})
                    continue
                tujuan = Path(tmp) / f"{idx}.bin"
                lewat = False
                ukuran = 0
                with zf.open(info) as src, open(tujuan, "wb") as dst:
                    while True:
                        potong = src.read(64 * 1024)
                        if not potong:
                            break
                        total += len(potong)
                        ukuran += len(potong)
                        if total > MAKS_ZIP_TOTAL:
                            raise _tolak(nama, "ukuran terurai terlalu besar")
                        if ukuran > MAKS_ZIP_ENTRI_BYTES:
                            lewat = True
                            break
                        dst.write(potong)
                if lewat:
                    dilewati.append({"filename": info.filename, "reason": "ukuran melebihi batas per berkas"})
                    continue
                dasar = _nama_unik(PurePosixPath(info.filename.replace("\\", "/")).name, terpakai)
                terpakai.add(dasar)
                berkas.append((dasar, tujuan.read_bytes()))
            return berkas, dilewati
        except UnggahanDitolak:
            raise
        except (zipfile.BadZipFile, zlib_error, RuntimeError, NotImplementedError, OSError, EOFError):
            raise _tolak(nama, "isi ZIP rusak atau tidak dapat dibaca") from None


def siapkan_unggahan(berkas: list[tuple[str, bytes]]) -> tuple[list[tuple[str, bytes]], list[dict]]:
    """validasi_unggahan lalu ganti setiap .zip dengan isinya (ekstrak_zip); berkas non-ZIP diteruskan apa adanya."""
    validasi_unggahan(berkas)
    hasil, dilewati = [], []
    for nama, raw in berkas:
        if nama.lower().endswith(".zip"):
            isi, lewat = ekstrak_zip(nama, raw)
            hasil.extend(isi)
            dilewati.extend(lewat)
        else:
            hasil.append((nama, raw))
    return hasil, dilewati
