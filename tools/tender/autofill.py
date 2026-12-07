"""Isi otomatis field Tender (kontrak-02 §5.8, §6). STUB P0, diimplementasikan Paket T."""
from __future__ import annotations

from tools.extract.schema import FieldSpec

TENDER_SPECS: tuple = ()   # Paket T: semua key kontrak §6
PERINGKAT_PERAN_TENDER = {"rks": 0, "nr": 1, "oe": 2, "boq": 3, "risk": 4, "form": 5, "other": 6}


def kandidat_tender(dokumen: list[dict], dp3_fields: dict, officials: dict | None) -> dict[str, list[dict]]:
    """Ubah hasil dp3_fields lama (+ alternatives) menjadi kandidat berperingkat, dan tambah kandidat
    baru: nomor_tender (§6.1), mpa_hari, golongan_usaha (centang §6.2), pejabat_berwenang/pengawas_pekerjaan
    (jabatan, regex berlabel NR + officials RKS)."""
    raise NotImplementedError


def autofill_tender(docs: list[dict], dp3_fields: dict, officials: dict | None,
                    *, pakai_llm: bool = True) -> dict:
    """{"field_status": {key: hasil §3.2 untuk SEMUA key TENDER_SPECS}, "issues": [...], "llm": {...}}"""
    raise NotImplementedError


def nomor_tender_usulan(dokumen: list[dict]) -> dict | None:
    """Kandidat metode 'dihitung' berpola {PR}/DT/{unit}/{tahun}-S7 (§6.1), atau None."""
    raise NotImplementedError


def golongan_dari_centang(teks: str) -> dict | None:
    """Kandidat metode 'regex' dari centang NR (§6.2), atau None bila ambigu."""
    raise NotImplementedError


__all__ = ["FieldSpec", "TENDER_SPECS", "PERINGKAT_PERAN_TENDER", "kandidat_tender", "autofill_tender",
           "nomor_tender_usulan", "golongan_dari_centang"]
