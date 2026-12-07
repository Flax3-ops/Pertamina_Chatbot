"""Penggabungan kandidat dan pengisian celah oleh LLM (kontrak-02 §3.3, §5.6). STUB P0, diimplementasikan Paket A."""
from __future__ import annotations

from .schema import FieldSpec

SYSTEM_PROMPT = (
    'Kamu mengekstrak nilai field dari dokumen pengadaan. Jawab HANYA JSON {"fields": {"<key>": '
    '{"nilai": ..., "kutipan": "...", "berkas": "...", "halaman": <int|null>}}}. Kutipan wajib disalin '
    "persis dari teks dokumen (8-300 karakter) dan harus memuat nilainya. Bila nilai tidak ada di dokumen, "
    "isi null. Jangan menebak, jangan menghitung."
)


def gabung_kandidat(spec: FieldSpec, kandidat: list[dict], dokumen: list[dict],
                    peringkat_peran: dict[str, int] | None = None) -> dict:
    """Kontrak §3.3."""
    raise NotImplementedError


def isi_celah_llm(specs: list[FieldSpec], hasil: dict[str, dict], dokumen: list[dict],
                  *, konteks: str = "") -> tuple[dict[str, dict], list[str]]:
    """Hanya field dengan status 'tidak ditemukan', llm_boleh=True, sumber_mungkin=True.
    Satu panggilan complete_json per pemanggilan (maks EXTRACT_LLM_MAX_CHARS karakter teks dokumen;
    halaman dipilih menurut kata_kunci spec, halaman scan tidak dikirim). Jawaban diverifikasi §4;
    kunci jawaban yang tidak diminta diabaikan. Kembalikan (hasil_baru, issues)."""
    raise NotImplementedError


def ekstrak(specs: list[FieldSpec], dokumen: list[dict], kandidat: dict[str, list[dict]],
            *, pakai_llm: bool = True, peringkat_peran: dict[str, int] | None = None,
            konteks: str = "") -> dict:
    """{"fields": {key: hasil §3.2}, "issues": [str], "llm": {"dipanggil": bool, "diterima": [key], "ditolak": [key]}}
    Urutan: gabung_kandidat per spec -> (pakai_llm) isi_celah_llm. Field sumber_mungkin=False selalu kosong."""
    raise NotImplementedError
