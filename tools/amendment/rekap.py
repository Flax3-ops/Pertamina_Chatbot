"""Rekap harga Lampiran C (T-01, Rencana-04; kontrak antarmuka brief-04 §2.1)."""
from __future__ import annotations

import math

KELIPATAN_PEMBULATAN = 100000
AMBANG_SELISIH = 100000
PERINGATAN_SELISIH = "Total rekap berbeda dengan Nilai Pekerjaan Baru"
_ROMAWI = (("M", 1000), ("CM", 900), ("D", 500), ("CD", 400), ("C", 100), ("XC", 90),
           ("L", 50), ("XL", 40), ("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1))


def format_angka(nilai: float) -> str:
    """Format teks dokumen: `1.234.567,89`."""
    bagian = f"{nilai:,.2f}".split(".")
    return f"{bagian[0].replace(',', '.')},{bagian[1]}"


def _romawi(n: int) -> str:
    hasil = ""
    for lambang, nilai in _ROMAWI:
        while n >= nilai:
            hasil += lambang
            n -= nilai
    return hasil


def _angka(v) -> float | None:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _teks(v: float | None) -> str:
    return "-" if v is None else format_angka(v)


def hitung_rekap(baris: list[dict], persen_risiko: float = 8.0,
                 pembulatan: float | None = None, nilai_baru: float | None = None) -> dict:
    """Hitung rekap dari baris isian `[{"uraian", "material", "jasa"}]`; `None` bila semua baris kosong."""
    terisi = []
    for b in baris or []:
        uraian = str((b or {}).get("uraian") or "").strip()
        mat, jasa = _angka((b or {}).get("material")), _angka((b or {}).get("jasa"))
        if uraian or mat is not None or jasa is not None:
            terisi.append((uraian, mat, jasa))
    if not terisi:
        return None
    items = [(_romawi(i), u, _teks(m), _teks(j)) for i, (u, m, j) in enumerate(terisi, 1)]
    sub_mat = sum(m or 0.0 for _, m, _ in terisi)
    sub_jasa = sum(j or 0.0 for _, _, j in terisi)
    total_mj = sub_mat + sub_jasa
    persen = 8.0 if persen_risiko is None else float(persen_risiko)
    risiko = total_mj * persen / 100
    total_sebelum = total_mj + risiko
    if pembulatan is None:
        bulat = float(math.ceil(round(total_sebelum, 2) / KELIPATAN_PEMBULATAN) * KELIPATAN_PEMBULATAN)
    else:
        bulat = float(pembulatan)
    selisih = None
    peringatan: list[str] = []
    if nilai_baru is not None:
        selisih = bulat - float(nilai_baru)
        if abs(selisih) > AMBANG_SELISIH:
            peringatan.append(f"{PERINGATAN_SELISIH} (selisih Rp{format_angka(abs(selisih))}).")
    return {"items": items, "subtotal_material": sub_mat, "subtotal_jasa": sub_jasa,
            "total_material_jasa": total_mj, "risiko": risiko, "persen_risiko": persen,
            "total_sebelum_bulat": total_sebelum, "pembulatan": bulat, "selisih": selisih,
            "peringatan": peringatan}
