"""Rumus jangka waktu amandemen (kontrak-02 §5.9, §8)."""
from __future__ import annotations

import re
from datetime import date, timedelta

from tools.extract.pages import format_tanggal_id

_ROMAWI = (("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1))

_KATA_TINGKAT = {
    "pertama": 1, "kesatu": 1, "kedua": 2, "ketiga": 3, "keempat": 4, "kelima": 5, "keenam": 6, "ketujuh": 7,
    "kedelapan": 8, "kesembilan": 9, "kesepuluh": 10,
}
_ROMAWI_NILAI = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}

# Kata kunci amandemen lalu angka/romawi/kata tingkat. Kata kunci tidak peka huruf besar;
# angka romawi harus huruf besar agar "Amendemen Ini" tidak terbaca sebagai tingkat.
POLA_TINGKAT = re.compile(
    r"(?i:amendemen|amandemen|addendum|amd)(?:(?<=[dD])\.)?\s*(?:(?i:ke)\s*-?\s*)?"
    r"(?:(?P<romawi>\b[IVXLC]{1,6}\b)|(?P<angka>\b\d{1,2}\b)|(?P<kata>(?i:pertama|kesatu|kedua|ketiga|keempat|"
    r"kelima|keenam|ketujuh|kedelapan|kesembilan|kesepuluh)\b))"
)


def _romawi_ke_int(teks: str) -> int | None:
    total = 0
    sebelumnya = 0
    for huruf in reversed(teks):
        nilai = _ROMAWI_NILAI.get(huruf)
        if nilai is None:
            return None
        total += -nilai if nilai < sebelumnya else nilai
        sebelumnya = max(sebelumnya, nilai)
    return total if total > 0 else None


def tingkat_dari_kecocokan(m: re.Match) -> int | None:
    if m.group("romawi"):
        return _romawi_ke_int(m.group("romawi"))
    if m.group("angka"):
        n = int(m.group("angka"))
        return n if n > 0 else None
    if m.group("kata"):
        return _KATA_TINGKAT.get(m.group("kata").casefold())
    return None


def _cek_bulat(nama: str, nilai) -> int:
    if isinstance(nilai, bool) or not isinstance(nilai, int):
        raise ValueError(f"{nama} harus berupa bilangan bulat.")
    if nilai < 0:
        raise ValueError(f"{nama} tidak boleh negatif.")
    return nilai


def hitung_waktu(tanggal_mulai: date, mpl_awal_hari: int, tambahan_hari: int, mpa_hari: int,
                 masa_pemeliharaan_hari: int, durasi_kontrak_hari: int) -> dict:
    """Kunci: mpl_hari, mpp_hari, mpl_tanggal, mpa_tanggal, tanggal_berlaku_amendemen, tanggal_akhir_kontrak,
    jaminan_pelaksanaan_min_hari, dan <nama>_iso untuk setiap tanggal. Kontrak §8."""
    if not isinstance(tanggal_mulai, date):
        raise ValueError("Tanggal mulai pekerjaan tidak valid.")
    awal = _cek_bulat("MPL awal", mpl_awal_hari)
    tambah = _cek_bulat("Tambahan hari", tambahan_hari)
    mpa = _cek_bulat("MPA", mpa_hari)
    mp = _cek_bulat("Masa pemeliharaan", masa_pemeliharaan_hari)
    durasi = _cek_bulat("Durasi kontrak", durasi_kontrak_hari)
    if awal + tambah < 1:
        raise ValueError("MPL awal ditambah tambahan hari minimal 1 hari.")
    mpl = awal + tambah
    mpp = mpl + mpa
    try:
        mpl_tgl = tanggal_mulai + timedelta(days=mpl - 1)
        mpa_tgl = mpl_tgl + timedelta(days=mpa)
        berlaku = tanggal_mulai + timedelta(days=awal)
        akhir = tanggal_mulai + timedelta(days=mpp + mp + durasi - 1)
    except OverflowError:
        raise ValueError("Tanggal hasil hitung di luar rentang yang didukung.") from None
    hasil = {"mpl_hari": mpl, "mpp_hari": mpp, "jaminan_pelaksanaan_min_hari": mpp + 30}
    for nama, tgl in (("mpl_tanggal", mpl_tgl), ("mpa_tanggal", mpa_tgl),
                      ("tanggal_berlaku_amendemen", berlaku), ("tanggal_akhir_kontrak", akhir)):
        hasil[nama] = format_tanggal_id(tgl)
        hasil[f"{nama}_iso"] = tgl.isoformat()
    return hasil


def romawi(n: int) -> str:
    """1..30 -> 'I'..'XXX'; lainnya ValueError."""
    if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 30:
        raise ValueError("Angka romawi hanya didukung untuk 1 sampai 30.")
    hasil = ""
    for simbol, nilai in _ROMAWI:
        while n >= nilai:
            hasil += simbol
            n -= nilai
    return hasil


def tingkat_dari_label(label: str) -> int | None:
    """'Amendemen II' / 'Amandemen Kedua' / 'AMD 2' -> 2; tidak dikenali -> None."""
    m = POLA_TINGKAT.search(label or "")
    return tingkat_dari_kecocokan(m) if m else None
