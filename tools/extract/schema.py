"""Skema bersama ekstraksi field (kontrak-02 §3.1, §3.2, §5.2). TERKUNCI: hanya koordinator yang mengubah."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict

TIPE = ("teks", "angka", "uang", "persen", "hari", "tanggal", "enum", "daftar")

STATUS_DITEMUKAN = "ditemukan"
STATUS_DIHITUNG = "dihitung"
STATUS_KONFLIK = "konflik"
STATUS_KOSONG = "tidak ditemukan"  # sama dengan tools.tender.dp3_fields.NOT_FOUND
STATUS_SEMUA = (STATUS_DITEMUKAN, STATUS_DIHITUNG, STATUS_KONFLIK, STATUS_KOSONG)
TEKS_STATUS_KOSONG = "Perlu diisi"

METODE = ("regex", "tabel", "dihitung", "arsip", "pengguna", "llm")
METODE_WAJIB_KUTIPAN = ("regex", "llm")
MAKS_KUTIPAN = 300

# Kandidat: satu nilai calon dari satu sumber, sebelum digabung.
# {"value", "filename", "halaman", "kutipan", "location", "metode", "peringkat"=0,
#  "perlu_dicek"=False, "catatan"=""}
Kandidat = Dict[str, Any]


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    tipe: str
    deskripsi: str
    enum: tuple = ()
    llm_boleh: bool = False
    sumber_mungkin: bool = True
    kata_kunci: tuple = ()

    def __post_init__(self):
        if self.tipe not in TIPE:
            raise ValueError(f"Tipe field {self.key!r} tidak dikenal: {self.tipe!r}")
        if self.tipe == "enum" and not self.enum:
            raise ValueError(f"Field enum {self.key!r} wajib punya daftar enum")


def _nilai_kosong(spec: FieldSpec):
    return [] if spec.tipe == "daftar" else None


def hasil_kosong(spec: FieldSpec) -> dict:
    """Hasil field berstatus 'tidak ditemukan' (tampil sebagai 'Perlu diisi')."""
    return {
        "label": spec.label,
        "status": STATUS_KOSONG,
        "value": _nilai_kosong(spec),
        "metode": None,
        "perlu_dicek": False,
        "source": None,
        "alternatif": [],
        "konflik": [],
        "catatan": "",
    }


def hasil_dari(spec: FieldSpec, kandidat: Kandidat, *, status: str = STATUS_DITEMUKAN) -> dict:
    """Bentuk hasil field (§3.2) dari satu kandidat terpilih."""
    if status not in (STATUS_DITEMUKAN, STATUS_DIHITUNG, STATUS_KONFLIK):
        raise ValueError(f"Status tidak valid untuk hasil bernilai: {status!r}")
    metode = kandidat.get("metode")
    if metode not in METODE:
        raise ValueError(f"Metode tidak dikenal: {metode!r}")
    kutipan = (kandidat.get("kutipan") or "")[:MAKS_KUTIPAN]
    source = {
        "filename": kandidat.get("filename") or "",
        "halaman": kandidat.get("halaman"),
        "location": kandidat.get("location") or "",
        "kutipan": kutipan,
    }
    if kandidat.get("method"):
        source["method"] = kandidat["method"]
    perlu_dicek = bool(kandidat.get("perlu_dicek")) or metode == "llm" or status == STATUS_DIHITUNG
    return {
        "label": spec.label,
        "status": status,
        "value": kandidat.get("value"),
        "metode": metode,
        "perlu_dicek": perlu_dicek,
        "source": source,
        "alternatif": [],
        "konflik": [],
        "catatan": kandidat.get("catatan") or "",
    }
