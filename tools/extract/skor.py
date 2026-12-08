"""Kunci jawaban contoh klien dan skor akurasi ekstraksi (kontrak-02 §2, §5.7). TERKUNCI.

Dokumen klien dan kunci jawaban berada DI LUAR repo, di folder yang ditunjuk PERTAMINA_SAMPLE_DIR.
Modul ini sengaja mandiri (tidak mengimpor verify/pages) agar skor tidak bergantung pada kode yang diuji.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

ENV_SAMPLE_DIR = "PERTAMINA_SAMPLE_DIR"
STATUS_KOSONG = "tidak ditemukan"

TENDER_DIR = Path("sample_klien") / "dp3"
AMANDEMEN_ND = Path("contoh-dokumen") / "Nota_Dinas_006_PND970000_2026-S7.pdf"
AMANDEMEN_GABUNGAN = Path("contoh-dokumen") / "Amendemen Pompa Kap. 750 GPM_Draft.pdf"
AMANDEMEN_HALAMAN_INDUK = (7, 15)  # inklusif, mulai 1
# Kasus B (Amendemen II, waktu + nilai): kontrak induk scan penuh + dokumen dasar berteks (laporan QA 13).
AMANDEMEN_IKN_DIR = Path("contoh-dokumen") / "103. Amendemen Pembangunan DPPU IKN"
AMANDEMEN_IKN_INDUK = Path("Dokumen Pendukung") / "01. Kontrak.pdf"
AMANDEMEN_IKN_DASAR = (Path("Nota_Dinas_001_PND970000_2026-S7.pdf"),
                       Path("Dokumen Pendukung") / "02a. Amendemen Pembangunan DPPU IKN.pdf",
                       Path("Dokumen Pendukung") / "03. Surat Permohonan Vendor.pdf")

KEY_UANG = frozenset({"prime_cost", "total_dengan_kr", "nilai_pekerjaan_baru", "nilai_kontrak_induk",
                      "total_dengan_kr_tidak_dibulatkan"})
KEY_NAMA = frozenset({"company_rep_name", "contractor_rep_name", "pejabat_procurement_nama"})

_BULAN = {"januari": 1, "februari": 2, "maret": 3, "april": 4, "mei": 5, "juni": 6, "juli": 7,
          "agustus": 8, "september": 9, "oktober": 10, "november": 11, "desember": 12,
          "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "agu": 8, "agt": 8, "ags": 8,
          "sep": 9, "okt": 10, "nov": 11, "des": 12}


# ---------------------------------------------------------------------------
# Lokasi data
# ---------------------------------------------------------------------------

def sample_dir() -> Optional[Path]:
    value = os.environ.get(ENV_SAMPLE_DIR, "").strip()
    if not value:
        return None
    path = Path(value)
    return path if path.is_dir() else None


def muat_kunci(nama: str) -> Optional[dict]:
    """Baca $PERTAMINA_SAMPLE_DIR/kunci/<nama>.json; None bila tidak ada."""
    root = sample_dir()
    if root is None:
        return None
    path = root / "kunci" / f"{nama}.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def muat_masukan(kasus: str) -> Optional[dict]:
    """Masukan uji di memori (tanpa menulis berkas). None bila sampel tidak tersedia.

    "tender-banjarmasin" -> {"dp3_tuples": [(nama, bytes), ...]}
    "amandemen-ikn-ii" -> {"kontrak_file": (induk scan penuh), "dasar_files": [ND 001, 02a, surat vendor]}
    "amandemen-palangkaraya" -> {"kontrak_file": ("kontrak-induk.pdf", bytes hlm 7-15),
                                 "dasar_files": [(nama Nota Dinas, bytes)]}
    """
    root = sample_dir()
    if root is None:
        return None
    if kasus == "tender-banjarmasin":
        folder = root / TENDER_DIR
        if not folder.is_dir():
            return None
        files = sorted((p for p in folder.rglob("*") if p.is_file()), key=lambda p: str(p).lower())
        return {"dp3_tuples": [(p.name, p.read_bytes()) for p in files]}
    if kasus == "amandemen-palangkaraya":
        nd, gabungan = root / AMANDEMEN_ND, root / AMANDEMEN_GABUNGAN
        if not nd.is_file() or not gabungan.is_file():
            return None
        import pymupdf
        awal, akhir = AMANDEMEN_HALAMAN_INDUK
        with pymupdf.open(gabungan) as doc:
            doc.select(list(range(awal - 1, akhir)))
            induk = doc.tobytes()
        return {"kontrak_file": ("kontrak-induk.pdf", induk), "dasar_files": [(nd.name, nd.read_bytes())]}
    if kasus == "amandemen-ikn-ii":
        folder = root / AMANDEMEN_IKN_DIR
        berkas = [folder / n for n in (AMANDEMEN_IKN_INDUK, *AMANDEMEN_IKN_DASAR)]
        if not all(p.is_file() for p in berkas):
            return None
        return {"kontrak_file": (berkas[0].name, berkas[0].read_bytes()),
                "dasar_files": [(p.name, p.read_bytes()) for p in berkas[1:]]}
    raise ValueError(f"Kasus tidak dikenal: {kasus!r}")


# ---------------------------------------------------------------------------
# Pembanding nilai (kontrak §4.3), mandiri
# ---------------------------------------------------------------------------

def _normalisasi(teks: Any) -> str:
    s = unicodedata.normalize("NFKC", str(teks))
    s = s.replace("­", "").replace("​", "").replace(" ", " ")
    s = re.sub(r"[“”]", '"', s)
    s = re.sub(r"[‘’]", "'", s)
    s = re.sub(r"[‐‑‒–—−]", "-", s)
    s = re.sub(r"\s*([/-])\s*", r"\1", s)
    s = re.sub(r"\s+", " ", s.casefold()).strip()
    return s.strip(" .,;:")


def _angka(nilai: Any) -> Optional[float]:
    if isinstance(nilai, bool) or nilai is None:
        return None
    if isinstance(nilai, (int, float)):
        return float(nilai)
    s = re.sub(r"[^\d,.]", "", str(nilai))
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if len(s.rsplit(",", 1)[-1]) in (1, 2) else s.replace(",", "")
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s.rsplit(".", 1)[-1]) == 3):
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def _tanggal(nilai: Any) -> Optional[date]:
    if isinstance(nilai, date):
        return nilai
    if nilai in (None, ""):
        return None
    s = str(nilai).strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\.?\s+(\d{4})", s)
    if m and m.group(2).casefold() in _BULAN:
        try:
            return date(int(m.group(3)), _BULAN[m.group(2).casefold()], int(m.group(1)))
        except ValueError:
            return None
    return None


def _nomor_dokumen(item: Any) -> Optional[str]:
    m = re.search(r"\bNo(?:\.\s*|\s+)([A-Z0-9](?:[\w.]|[/-]\s*)*)", str(item), re.I)
    raw = m.group(1) if m else str(item)
    return re.sub(r"\s+", "", raw).casefold().strip(".,;")


def nilai_sama(tipe: str, harap: Any, dapat: Any, *, cocok: str = "sama") -> bool:
    """Pembanding §4.3 dengan tipe tambahan 'daftar_nomor'. cocok='mengandung' untuk teks."""
    if harap is None or dapat in (None, "", []):
        return False
    if tipe in ("angka", "hari", "persen"):
        a, b = _angka(harap), _angka(dapat)
        return a is not None and b is not None and abs(a - b) <= 0.01
    if tipe == "uang":
        a, b = _angka(harap), _angka(dapat)
        return a is not None and b is not None and abs(a - b) <= 1
    if tipe == "tanggal":
        a, b = _tanggal(harap), _tanggal(dapat)
        return a is not None and a == b
    if tipe == "enum":
        return str(harap).casefold().strip() == str(dapat).casefold().strip()
    if tipe == "daftar":
        if not isinstance(dapat, (list, tuple)):
            return False
        return {_normalisasi(x) for x in harap} == {_normalisasi(x) for x in dapat}
    if tipe == "daftar_nomor":
        if not isinstance(dapat, (list, tuple)):
            return False
        return ({_nomor_dokumen(x) for x in harap} == {_nomor_dokumen(x) for x in dapat}
                and len(dapat) == len(harap))
    a, b = _normalisasi(harap), _normalisasi(dapat)
    return a in b if cocok == "mengandung" else a == b


# ---------------------------------------------------------------------------
# Skor
# ---------------------------------------------------------------------------

def _benar(spec: dict, dapat: Optional[dict]) -> bool:
    status = (dapat or {}).get("status", STATUS_KOSONG)
    if not spec.get("ada_sumber", True):
        return dapat is not None and status == STATUS_KOSONG
    if dapat is None or status == STATUS_KOSONG:
        return False
    if spec.get("status_wajib") and status != spec["status_wajib"]:
        return False
    tipe = spec.get("tipe", "teks")
    cocok = spec.get("cocok", "sama")
    if "nilai_boleh" in spec:
        return any(nilai_sama(tipe, h, dapat.get("value"), cocok=cocok) for h in spec["nilai_boleh"])
    return nilai_sama(tipe, spec.get("nilai"), dapat.get("value"), cocok=cocok)


def _ringkas(benar: int, total: int) -> dict:
    return {"benar": benar, "total": total, "persen": round(100.0 * benar / total, 1) if total else 100.0}


def skor_akurasi(fields: Dict[str, dict], kunci: dict) -> dict:
    """Bandingkan hasil field (bentuk §3.2) dengan kunci jawaban (§2.2).

    Field yang tidak ada di `fields` dihitung salah (keluaran wajib memuat semua key).
    Field `pasti: false` tidak dihitung, hanya dilaporkan di `belum_pasti`.
    """
    hitung = {"ada": [0, 0], "tanpa": [0, 0]}
    salah: List[str] = []
    belum_pasti: Dict[str, bool] = {}
    detail: Dict[str, dict] = {}
    for key, spec in kunci.get("field", {}).items():
        dapat = fields.get(key)
        ok = _benar(spec, dapat)
        detail[key] = {"harap": spec.get("nilai_boleh", spec.get("nilai")),
                       "dapat": (dapat or {}).get("value"),
                       "status": (dapat or {}).get("status"),
                       "metode": (dapat or {}).get("metode"),
                       "benar": ok}
        if not spec.get("pasti", True):
            belum_pasti[key] = ok
            continue
        bucket = hitung["ada" if spec.get("ada_sumber", True) else "tanpa"]
        bucket[1] += 1
        if ok:
            bucket[0] += 1
        else:
            salah.append(key)
    return {"ada_sumber": _ringkas(*hitung["ada"]), "tanpa_sumber": _ringkas(*hitung["tanpa"]),
            "belum_pasti": belum_pasti, "salah": salah, "detail": detail}


def samarkan(key: str, nilai: Any) -> str:
    """Untuk laporan: nilai uang dan nama orang -> '[disamarkan]'; lainnya str(nilai)."""
    if nilai in (None, "", []):
        return "-"
    if key in KEY_UANG or key in KEY_NAMA or key.endswith(("_rep_name", "_nama")):
        return "[disamarkan]"
    return str(nilai)
