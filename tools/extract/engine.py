"""Penggabungan kandidat dan pengisian celah oleh LLM (kontrak-02 §3.3, §5.6)."""
from __future__ import annotations



import re

import config

from . import llm, verify
from .schema import (STATUS_DIHITUNG, STATUS_DITEMUKAN, STATUS_KONFLIK, STATUS_KOSONG, FieldSpec, hasil_dari,
                     hasil_kosong)

SYSTEM_PROMPT = (
    'Kamu mengekstrak nilai field dari dokumen pengadaan. Jawab HANYA JSON {"fields": {"<key>": '
    '{"nilai": ..., "kutipan": "...", "berkas": "...", "halaman": <int|null>}}}. Kutipan wajib disalin '
    "persis dari teks dokumen (8-300 karakter) dan harus memuat nilainya. Bila nilai tidak ada di dokumen, "
    "isi null. Jangan menebak, jangan menghitung."
)

_PERINGKAT_TERAKHIR = 10 ** 6


def _dok_menurut_nama(dokumen: list[dict]) -> dict[str, dict]:
    hasil: dict[str, dict] = {}
    for d in dokumen:
        hasil.setdefault(d.get("filename"), d)
    return hasil


def _kosong(nilai) -> bool:
    return nilai is None or nilai == "" or nilai == []


def _longgar(x) -> str:
    """Perbandingan longgar untuk teks: abaikan titik/koma/kapital/spasi ('Sr.' = 'Sr'). Hanya untuk banding."""
    return " ".join(re.sub(r"[.,;]", " ", verify.normalisasi(x)).split())


def _sama(tipe: str, a, b) -> bool:
    if verify.sama(tipe, a, b):
        return True
    return tipe == "teks" and isinstance(a, str) and isinstance(b, str) and _longgar(a) == _longgar(b)


def _prefiks_terpotong(a, b) -> bool:
    """True bila salah satu teks adalah prefiks terpotong (>= 20 huruf, >= 80% panjang) dari yang lain."""
    if not (isinstance(a, str) and isinstance(b, str)):
        return False
    x, y = _longgar(a), _longgar(b)
    if len(x) > len(y):
        x, y = y, x
    return len(x) >= 20 and len(x) >= 0.8 * len(y) and x != y and y.startswith(x)


def _halaman_ocr(dok: dict[str, dict], kandidat: dict):
    """Nomor halaman bila kandidat bersumber halaman hasil OCR (kontrak-03 §2.4); selain itu None."""
    no = kandidat.get("halaman")
    d = dok.get(kandidat.get("filename")) or {}
    return no if no is not None and no in (d.get("halaman_ocr") or []) else None


def gabung_kandidat(spec: FieldSpec, kandidat: list[dict], dokumen: list[dict],
                    peringkat_peran: dict[str, int] | None = None) -> dict:
    """Kontrak §3.3."""
    peringkat_peran = peringkat_peran or {}
    daftar = [k for k in (kandidat or []) if not _kosong(k.get("value"))]
    if not daftar:
        return hasil_kosong(spec)
    dok = _dok_menurut_nama(dokumen)

    def kunci(k: dict):
        d = dok.get(k.get("filename")) or {}
        tgl = d.get("tanggal_dokumen")
        peran = k.get("peran") or d.get("peran")
        return (
            k.get("peringkat", 0) or 0,
            0 if d.get("bertanda_tangan") else 1,
            (0, -tgl.toordinal()) if tgl else (1, 0),
            peringkat_peran.get(peran, _PERINGKAT_TERAKHIR),
            k.get("filename") or "",
        )

    urut = sorted(daftar, key=kunci)
    terpilih = urut[0]
    sama_ = [k for k in urut[1:] if _sama(spec.tipe, terpilih["value"], k["value"])
             or (spec.tipe == "teks" and _prefiks_terpotong(terpilih["value"], k["value"]))]
    if spec.tipe == "teks":
        # nilai terpotong bukan konflik: pilih yang paling lengkap (panjang terbesar) dari kelompok yang sama
        terlengkap = max([terpilih] + sama_, key=lambda k: len(_longgar(k["value"])))
        if terlengkap is not terpilih:
            sama_ = [terpilih] + [k for k in sama_ if k is not terlengkap]
            terpilih = terlengkap
    beda = [k for k in urut if k is not terpilih and k not in sama_]
    status = STATUS_KONFLIK if beda else (STATUS_DIHITUNG if terpilih.get("metode") == "dihitung"
                                          else STATUS_DITEMUKAN)
    hasil = hasil_dari(spec, terpilih, status=status)
    no_ocr = _halaman_ocr(dok, terpilih)
    if no_ocr is not None:
        hasil["perlu_dicek"] = True
        catatan = f"Dibaca dari hasil OCR halaman {no_ocr}; mohon dicek."
        hasil["catatan"] = f"{hasil['catatan']} {catatan}".strip()
    hasil["alternatif"] = [{"value": k["value"], "source": hasil_dari(spec, k)["source"]} for k in sama_]
    hasil["konflik"] = [{"value": k["value"], "source": hasil_dari(spec, k)["source"]} for k in beda]
    return hasil


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------

def _deskripsi_field(spec: FieldSpec) -> str:
    baris = f"- key: {spec.key} | label: {spec.label} | tipe: {spec.tipe} | deskripsi: {spec.deskripsi}"
    if spec.enum:
        baris += f" | enum: {', '.join(spec.enum)}"
    return baris


def _pilih_halaman(specs: list[FieldSpec], dokumen: list[dict]) -> list[tuple[str, int | None, str]]:
    kata = [n for s in specs for n in map(verify.normalisasi, s.kata_kunci) if n]
    semua_punya = all(s.kata_kunci for s in specs)
    terpilih = []
    urutan = 0
    for d in dokumen:
        if d.get("skip_reason"):
            continue
        for h in d.get("halaman") or []:
            if h.get("scan") or not (h.get("teks") or "").strip():
                continue
            teks_n = verify.normalisasi(h["teks"])
            skor = sum(teks_n.count(k) for k in kata)
            if skor or not semua_punya:
                terpilih.append((-skor, urutan, d.get("filename") or "", h.get("no"), h["teks"]))
            urutan += 1
    terpilih.sort(key=lambda x: (x[0], x[1]))
    return [(f, no, teks) for _, _, f, no, teks in terpilih]


def _susun_prompt(specs: list[FieldSpec], dokumen: list[dict], konteks: str) -> str:
    kepala = "FIELD YANG DICARI:\n" + "\n".join(_deskripsi_field(s) for s in specs) + "\n"
    if konteks:
        kepala += f"\nKONTEKS: {konteks}\n"
    kepala += "\nDOKUMEN:\n"
    sisa = int(config.EXTRACT_LLM_MAX_CHARS) - len(kepala)
    bagian = []
    for filename, no, teks in _pilih_halaman(specs, dokumen):
        blok = f"=== BERKAS: {filename} | HALAMAN {no if no is not None else '-'} ===\n"
        if sisa <= len(blok) + 1:
            break
        teks = teks.strip()[: sisa - len(blok) - 1]
        bagian.append(blok + teks + "\n")
        sisa -= len(bagian[-1])
    return kepala + "".join(bagian)


def _angka_bersih(spec: FieldSpec, nilai):
    if spec.tipe in ("angka", "hari", "persen", "uang") and isinstance(nilai, str):
        f = verify._ke_float(nilai)
        if f is not None:
            return int(f) if f == int(f) else f
    return nilai


def _enum_kanonik(spec: FieldSpec, nilai) -> str | None:
    for e in spec.enum:
        if str(nilai).casefold().strip() == e.casefold():
            return e
    return None


def _terima_jawaban(spec: FieldSpec, jawab: dict, dokumen: list[dict]) -> tuple[dict | None, str]:
    """(kandidat, "") bila lolos; (None, alasan) bila ditolak. Alasan: 'ada' atau 'mendukung'."""
    nilai = jawab.get("nilai")
    berkas = str(jawab.get("berkas") or "")
    halaman = jawab.get("halaman") if isinstance(jawab.get("halaman"), int) else None
    if spec.tipe == "daftar":
        if not isinstance(nilai, list) or not nilai:
            return None, "mendukung"
        butir, kutipan_semua, lokasi = [], [], None
        for item in nilai:
            if not isinstance(item, dict) or not isinstance(item.get("kutipan"), str):
                return None, "mendukung"
            ik = item.get("berkas") or berkas
            temu = verify.cari_kutipan(item["kutipan"], dokumen, str(ik), item.get("halaman", halaman))
            if temu is None:
                return None, "ada"
            if not verify.nilai_didukung(spec, [item], item["kutipan"]):
                return None, "mendukung"
            lokasi = lokasi or temu
            butir.append(item.get("nilai", item.get("value")))
            kutipan_semua.append(item["kutipan"].strip())
        return {"value": butir, "filename": lokasi["filename"], "halaman": lokasi["halaman"],
                "kutipan": " | ".join(kutipan_semua)[:300], "location": "llm", "metode": "llm"}, ""
    kutipan = jawab.get("kutipan")
    if not isinstance(kutipan, str):
        return None, "ada"
    temu = verify.cari_kutipan(kutipan, dokumen, berkas, halaman)
    if temu is None:
        return None, "ada"
    if spec.tipe == "enum":
        nilai = _enum_kanonik(spec, nilai)
        if nilai is None:
            return None, "mendukung"
    if not verify.nilai_didukung(spec, nilai, kutipan):
        return None, "mendukung"
    return {"value": _angka_bersih(spec, nilai), "filename": temu["filename"], "halaman": temu["halaman"],
            "kutipan": kutipan.strip()[:300], "location": "llm", "metode": "llm"}, ""


def _jalankan_llm(specs, hasil, dokumen, konteks):
    """(hasil_baru, issues, ditolak, dipanggil)."""
    layak = [s for s in specs if s.llm_boleh and s.sumber_mungkin
             and (hasil.get(s.key) or {}).get("status", STATUS_KOSONG) == STATUS_KOSONG]
    if not layak:
        return {}, [], [], False
    jawaban = llm.complete_json(_susun_prompt(layak, dokumen, konteks), system=SYSTEM_PROMPT)
    if not isinstance(jawaban, dict) or not isinstance(jawaban.get("fields"), dict):
        return {}, [], [], True
    baru, issues, ditolak = {}, [], []
    for spec in layak:  # kunci yang tidak diminta diabaikan
        jawab = jawaban["fields"].get(spec.key)
        if not isinstance(jawab, dict) or _kosong(jawab.get("nilai")):
            continue
        kand, alasan = _terima_jawaban(spec, jawab, dokumen)
        if kand is None:
            ditolak.append(spec.key)
            berkas = jawab.get("berkas") or "dokumen"
            issues.append(f"Nilai AI untuk {spec.label} ditolak: kutipan tidak ditemukan di {berkas}."
                          if alasan == "ada" else
                          f"Nilai AI untuk {spec.label} ditolak: kutipan tidak mendukung nilai.")
            continue
        baru[spec.key] = hasil_dari(spec, kand)
    return baru, issues, ditolak, True


def isi_celah_llm(specs: list[FieldSpec], hasil: dict[str, dict], dokumen: list[dict],
                  *, konteks: str = "") -> tuple[dict[str, dict], list[str]]:
    """Hanya field dengan status 'tidak ditemukan', llm_boleh=True, sumber_mungkin=True.
    Satu panggilan complete_json per pemanggilan (maks EXTRACT_LLM_MAX_CHARS karakter teks dokumen;
    halaman dipilih menurut kata_kunci spec, halaman scan tidak dikirim). Jawaban diverifikasi §4;
    kunci jawaban yang tidak diminta diabaikan. Kembalikan (hasil_baru, issues)."""
    baru, issues, _, _ = _jalankan_llm(specs, hasil, dokumen, konteks)
    return baru, issues


def ekstrak(specs: list[FieldSpec], dokumen: list[dict], kandidat: dict[str, list[dict]],
            *, pakai_llm: bool = True, peringkat_peran: dict[str, int] | None = None,
            konteks: str = "") -> dict:
    """{"fields": {key: hasil §3.2}, "issues": [str], "llm": {"dipanggil": bool, "diterima": [key], "ditolak": [key]}}
    Urutan: gabung_kandidat per spec -> (pakai_llm) isi_celah_llm. Field sumber_mungkin=False selalu kosong."""
    fields = {}
    for spec in specs:
        if not spec.sumber_mungkin:
            fields[spec.key] = hasil_kosong(spec)
        else:
            fields[spec.key] = gabung_kandidat(spec, (kandidat or {}).get(spec.key, []), dokumen, peringkat_peran)
    issues: list[str] = []
    info = {"dipanggil": False, "diterima": [], "ditolak": []}
    if pakai_llm:
        baru, isu, ditolak, dipanggil = _jalankan_llm(specs, fields, dokumen, konteks)
        fields.update(baru)
        issues.extend(isu)
        info = {"dipanggil": dipanggil, "diterima": list(baru), "ditolak": ditolak}
    return {"fields": fields, "issues": issues, "llm": info}
