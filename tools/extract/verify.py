"""Normalisasi teks dan verifikasi kutipan (kontrak-02 §4, §5.4)."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime

from .pages import parse_tanggal_id
from .schema import FieldSpec

KUTIPAN_MIN = 8
KUTIPAN_MAKS = 300

_ZERO_WIDTH = dict.fromkeys(map(ord, "­​‌‍⁠﻿"), None)
_KUTIP = {ord("“"): '"', ord("”"): '"', ord("‘"): "'", ord("’"): "'"}
_DASBOR = {ord(c): "-" for c in "‐‑‒–—−"}
_SPASI_SEKITAR = re.compile(r"\s*([/-])\s*")
_ANGKA_RE = re.compile(r"\d[\d.,]*")
_NOMOR_RE = re.compile(r"\bNo(?:\.\s*|\s+)([A-Z0-9](?:[\w.]|[/-]\s*)*)", re.I)


def normalisasi(teks: str) -> str:
    """Kontrak §4.1."""
    t = unicodedata.normalize("NFKC", str(teks or ""))
    t = t.translate(_ZERO_WIDTH).replace(" ", " ")
    t = t.translate(_KUTIP).translate(_DASBOR)
    t = _SPASI_SEKITAR.sub(r"\1", t)
    return re.sub(r"\s+", " ", t.casefold()).strip()


def _kunci_longgar(teks: str) -> str:
    """Hanya huruf dan angka (tanpa spasi/tanda baca): kutipan tetap harus berupa salinan teks dokumen."""
    return re.sub(r"[\W_]+", "", normalisasi(teks))


def cari_kutipan(kutipan: str, dokumen: list[dict], filename: str, halaman: int | None) -> dict | None:
    """{"filename", "halaman"} (halaman terkoreksi) atau None. Kontrak §4.2 butir 1-2."""
    q = normalisasi(kutipan)
    if not (KUTIPAN_MIN <= len(q) <= KUTIPAN_MAKS):
        return None
    dok = next((d for d in dokumen if d.get("filename") == filename), None)
    if dok is None:
        return None
    daftar = dok.get("halaman") or []
    urut = [h for h in daftar if h.get("no") == halaman] + [h for h in daftar if h.get("no") != halaman]
    for h in urut:
        if q in normalisasi(h.get("teks", "")):
            return {"filename": filename, "halaman": h.get("no")}
    # Cadangan: beda tanda baca ("PT." vs "PT"), tanda kutip rusak (U+FFFD), atau pemisah baris/spasi.
    ql = _kunci_longgar(kutipan)
    if len(ql) >= KUTIPAN_MIN:
        for h in urut:
            if ql in _kunci_longgar(h.get("teks", "")):
                return {"filename": filename, "halaman": h.get("no")}
    return None


# ---------------------------------------------------------------------------
# Nilai didukung kutipan
# ---------------------------------------------------------------------------

def _interpretasi_angka(token: str) -> list[float]:
    """Semua tafsiran numerik wajar dari token seperti '1.500,50' atau '35,10'."""
    token = token.strip(".,")
    hasil = []
    if "." in token and "," in token:
        desimal = "," if token.rfind(",") > token.rfind(".") else "."
        ribuan = "." if desimal == "," else ","
        hasil.append(token.replace(ribuan, "").replace(desimal, "."))
    else:
        hasil.append(re.sub(r"[.,]", "", token))
        if re.search(r"[.,]", token):
            hasil.append(token.replace(",", "."))
    angka = []
    for h in hasil:
        try:
            angka.append(float(h))
        except ValueError:
            continue
    return angka


def _ke_float(nilai) -> float | None:
    if isinstance(nilai, bool):
        return None
    if isinstance(nilai, (int, float)):
        return float(nilai)
    m = re.search(r"-?\d[\d.,]*", str(nilai or ""))
    if not m:
        return None
    teks = m.group(0).strip(".,")
    kandidat = _interpretasi_angka(teks)
    if not kandidat:
        return None
    desimal_pendek = re.search(r"[.,]\d{1,2}$", teks) is not None
    nilai = kandidat[-1] if desimal_pendek else kandidat[0]
    return -nilai if m.group(0).startswith("-") else nilai


def _angka_didukung(nilai, kutipan: str) -> bool:
    target = _ke_float(nilai)
    if target is None:
        return False
    for token in _ANGKA_RE.findall(kutipan):
        if any(abs(a - target) <= 0.01 for a in _interpretasi_angka(token)):
            return True
    return False


def _digit_uang(nilai) -> str | None:
    if isinstance(nilai, bool):
        return None
    if isinstance(nilai, (int, float)):
        return str(int(round(nilai)))
    teks = str(nilai or "")
    teks = re.sub(r"[.,]\d{1,2}(?!\d)\s*$", "", teks.strip()) if re.search(r"[.,]\d{2}\s*$", teks) else teks
    digit = re.sub(r"\D", "", teks)
    return digit or None


def _uang_didukung(nilai, kutipan: str) -> bool:
    target = _digit_uang(nilai)
    if not target:
        return False
    for token in _ANGKA_RE.findall(kutipan):
        token = token.strip(".,")
        for varian in (token, re.sub(r"[.,]\d{1,2}$", "", token)):
            if re.sub(r"\D", "", varian).lstrip("0") == target.lstrip("0"):
                return True
    return False


def _ke_tanggal(nilai) -> date | None:
    if isinstance(nilai, datetime):
        return nilai.date()
    if isinstance(nilai, date):
        return nilai
    return parse_tanggal_id(str(nilai or ""))


def _tanggal_didukung(nilai, kutipan: str) -> bool:
    target = _ke_tanggal(nilai)
    if target is None:
        return False
    if parse_tanggal_id(kutipan) == target:
        return True
    for m in re.finditer(r"\d{1,2}\s+[A-Za-z]+\s+\d{4}|\d{4}-\d{2}-\d{2}", kutipan):
        if parse_tanggal_id(m.group(0)) == target:
            return True
    return False


def _teks_didukung(nilai, kutipan: str) -> bool:
    n = normalisasi(nilai)
    k = normalisasi(kutipan)
    if not n:
        return False
    if n in k:
        return True
    token = re.findall(r"\w+", n)
    if not token:
        return False
    kt = set(re.findall(r"\w+", k))
    return sum(1 for t in token if t in kt) / len(token) >= 0.8


def _enum_didukung(nilai, kutipan: str) -> bool:
    n = normalisasi(nilai)
    return bool(n) and re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", normalisasi(kutipan)) is not None


def nilai_didukung(spec: FieldSpec, nilai, kutipan: str) -> bool:
    """Kontrak §4.2 butir 3."""
    if nilai is None or not kutipan:
        return False
    tipe = spec.tipe
    if tipe in ("angka", "hari", "persen"):
        return _angka_didukung(nilai, kutipan)
    if tipe == "uang":
        return _uang_didukung(nilai, kutipan)
    if tipe == "tanggal":
        return _tanggal_didukung(nilai, kutipan)
    if tipe == "enum":
        return _enum_didukung(nilai, kutipan)
    if tipe == "teks":
        return _teks_didukung(nilai, kutipan)
    if tipe == "daftar":
        if not isinstance(nilai, (list, tuple)) or not nilai:
            return False
        for item in nilai:
            if not isinstance(item, dict):
                return False
            isi = item.get("nilai", item.get("value"))
            if isi is None or not _teks_didukung(isi, item.get("kutipan") or ""):
                return False
        return True
    return False


# ---------------------------------------------------------------------------
# Pembanding nilai
# ---------------------------------------------------------------------------

def _nomor_dokumen(x) -> list[str]:
    items = x if isinstance(x, (list, tuple)) else [x]
    hasil = []
    for item in items:
        if isinstance(item, dict):
            item = item.get("nilai", item.get("value", ""))
        for m in _NOMOR_RE.finditer(str(item or "")):
            hasil.append(re.sub(r"\s+", "", m.group(1)).casefold().rstrip(".,;"))
    return hasil


def _daftar_sama(a, b) -> bool:
    na, nb = _nomor_dokumen(a), _nomor_dokumen(b)
    if na or nb:
        return len(na) == len(nb) and set(na) == set(nb)
    la = [a] if not isinstance(a, (list, tuple)) else list(a)
    lb = [b] if not isinstance(b, (list, tuple)) else list(b)
    return len(la) == len(lb) and {_teks_banding(x) for x in la} == {_teks_banding(x) for x in lb}


def _teks_banding(x) -> str:
    return normalisasi(x).rstrip(".,;:!? ")


def sama(spec_tipe: str, a, b) -> bool:
    """Kontrak §4.3."""
    if a is None or b is None:
        return a is None and b is None
    if spec_tipe in ("daftar", "daftar_nomor"):
        return _daftar_sama(a, b)
    if spec_tipe == "teks":
        return _teks_banding(a) == _teks_banding(b)
    if spec_tipe in ("angka", "hari", "persen", "uang"):
        fa, fb = _ke_float(a), _ke_float(b)
        if fa is None or fb is None:
            return False
        return abs(fa - fb) <= (1 if spec_tipe == "uang" else 0.01)
    if spec_tipe == "tanggal":
        ta, tb = _ke_tanggal(a), _ke_tanggal(b)
        return ta is not None and ta == tb
    if spec_tipe == "enum":
        return str(a).casefold().strip() == str(b).casefold().strip()
    return a == b
