"""B4: klasifikasi jenis pengadaan (Barang / Jasa / Barang & Jasa) dari judul."""
from __future__ import annotations

import re

from . import llm

JENIS = ("Barang", "Jasa", "Barang & Jasa")

_JASA = (r"jasa|perbaikan|pemeliharaan|overhaul|konstruksi|pembangunan|instalasi|inspeksi|sewa|survey|survei|"
         r"restorasi|rehabilitasi|revitalisasi|pengerjaan|pekerjaan|konsultan|pengawasan|pelatihan|katering|"
         r"kebersihan|pengamanan|pembersihan|pengecatan|pengelasan|penggantian|perawatan|pengujian|kalibrasi|"
         r"transportasi|pengangkutan|penyelenggaraan|layanan|maintenance|service|pemasangan|pemasangan|"
         r"penggalian|pengerukan|pengeboran|demolisi|relokasi|upgrade|peningkatan")
_BARANG = (r"pembelian|suplai|supply|penyediaan|pasokan|pompa|valve|katup|pipa|material|peralatan|alat|"
           r"mesin|kendaraan|genset|trafo|kabel|tangki|flowmeter|meter|dispenser|apd|seragam|bahan|"
           r"spare ?part|suku cadang|komputer|laptop|server|perangkat|unit|hose|selang|filter|baut|pelumas")
_GABUNG = r"(?:pengadaan|suplai|supply|penyediaan|pembelian)\b.{0,80}?\b(?:dan|&|serta|and|beserta)\b.{0,30}?\b(?:pemasangan|instalasi|jasa|install|installation|commissioning|pemeliharaan|konstruksi|pembangunan)"


def _rule(judul: str) -> tuple[str | None, str]:
    t = judul.casefold()
    if re.search(_GABUNG, t) or re.search(r"supply\s*(?:&|and)\s*install|epc\b|turnkey|lumpsum.*pengadaan", t):
        return "Barang & Jasa", "judul memuat pengadaan sekaligus pemasangan/jasa"
    # "Pengadaan Jasa ..." dan kata kerja jasa menang atas kata benda barang (mis. "Perbaikan Tangki").
    jasa = bool(re.search(rf"\b(?:{_JASA})\b", t))
    barang = bool(re.search(rf"\b(?:{_BARANG})\b", t))
    if re.search(r"\bjasa\b", t):
        return "Jasa", "judul memuat kata jasa"
    if jasa and not barang:
        return "Jasa", "judul memuat kegiatan jasa"
    if barang and not jasa:
        return "Barang", "judul memuat objek barang"
    if jasa and barang:
        head = re.match(r"\s*(?:pengadaan\s+)?(\w+)", t)
        if head and re.fullmatch(_JASA, head.group(1)):
            return "Jasa", "kegiatan jasa mendahului objek barang"
        return None, "judul memuat unsur barang dan jasa; perlu penilaian"
    return None, "judul tidak memuat kata penentu"


def classify_jenis_pengadaan(judul: str) -> dict:
    """Kembalikan {jenis, metode, alasan}. Aturan dahulu; LLM hanya untuk judul yang ambigu."""
    jenis, alasan = _rule(judul or "")
    if jenis:
        return {"jenis": jenis, "metode": "aturan", "alasan": alasan}
    answer = llm.complete(
        "Klasifikasikan jenis pengadaan dari judul berikut menjadi tepat satu dari: Barang, Jasa, Barang & Jasa.\n"
        "Barang = hanya membeli/menyediakan benda; Jasa = hanya pekerjaan/layanan; "
        "Barang & Jasa = menyediakan benda sekaligus memasang/mengerjakannya.\n"
        f"Judul: {judul}\nJawab hanya satu frasa.", temperature=0, timeout=30)
    if answer:
        low = answer.casefold()
        if "&" in low or ("barang" in low and "jasa" in low):
            return {"jenis": "Barang & Jasa", "metode": "llm", "alasan": alasan}
        for name in ("Barang", "Jasa"):
            if name.casefold() in low:
                return {"jenis": name, "metode": "llm", "alasan": alasan}
    return {"jenis": "Jasa", "metode": "default", "alasan": alasan + "; dipilih Jasa sebagai nilai awal, mohon periksa"}


_SUB_JENIS_DESKRIPSI = (
    "konstruksi = membangun/memasang fasilitas baru; pemeliharaan = overhaul, perbaikan, restorasi, pengecatan, inspeksi aset yang sudah ada; "
    "konsultansi = kajian, desain, survei, pengawasan; layanan_lokasi = layanan berulang di lokasi (kebersihan, katering, pengamanan); "
    "angkutan_sewa = sewa atau angkutan armada/kendaraan/kapal; ti = pengembangan sistem informasi atau perangkat TI; "
    "barang = pembelian/penyediaan benda."
)


def classify_sub_jenis(judul: str) -> dict:
    """{"sub_jenis": <enum kontrak 3.3>, "metode": "aturan"|"llm"|"default", "alasan": str}
    Urutan: taxonomy.sub_jenis_dari_profil -> classify_jenis_pengadaan()=="Barang" -> "barang"
    -> LLM (llm.complete, pilih tepat satu enum) -> default "konstruksi" (metode "default")."""
    from . import taxonomy

    judul = judul or ""
    sub = taxonomy.sub_jenis_dari_profil(taxonomy.profile_text(judul))
    if sub:
        return {"sub_jenis": sub, "metode": "aturan", "alasan": "kata penentu pada judul sesuai taksonomi pekerjaan"}
    if classify_jenis_pengadaan(judul)["jenis"] == "Barang":
        return {"sub_jenis": "barang", "metode": "aturan", "alasan": "judul memuat objek barang tanpa kegiatan jasa"}
    answer = llm.complete(
        "Tentukan kelompok pekerjaan dari judul pengadaan berikut. Pilih tepat satu dari: "
        + ", ".join(taxonomy.SUB_JENIS) + ".\n" + _SUB_JENIS_DESKRIPSI + f"\nJudul: {judul}\nJawab hanya satu kata.",
        temperature=0, timeout=30)
    if answer:
        low = answer.casefold()
        for name in sorted(taxonomy.SUB_JENIS, key=len, reverse=True):
            if re.search(rf"\b{name}\b", low):
                return {"sub_jenis": name, "metode": "llm", "alasan": "dinilai AI dari judul karena aturan tidak menentukan"}
    return {"sub_jenis": "konstruksi", "metode": "default",
            "alasan": "judul tidak memuat kata penentu; dipilih konstruksi sebagai nilai awal, mohon periksa"}
