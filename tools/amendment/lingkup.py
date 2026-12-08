"""Ekstraksi lingkup (scope_items) dari bagian/tabel 'pekerjaan tambah' surat vendor (brief-04 §2.3).

Sumber hanya dokumen peran `surat_kontraktor` dan `ba_negosiasi`. Baris diambil dari tabel pymupdf bila ada,
selain itu dari baris teks halaman. Tanpa LLM; hasil selalu `perlu_dicek`.
"""
from __future__ import annotations

import re

PERAN_SUMBER = ("surat_kontraktor", "ba_negosiasi")  # urutan = prioritas

_P_JUDUL_BAGIAN = re.compile(r"pekerjaan\s+tambah|penambahan\s+pekerjaan|lingkup", re.I)
_P_ROMAWI = re.compile(r"^([IVX]{1,6})\s*[.)]\s*(\S.*)$")
_P_ROMAWI_SENDIRI = re.compile(r"^([IVX]{1,6})\s*[.)]$")
_P_SUB = re.compile(r"^([a-z])\s*[.)]\s*(\S.*)$")
_P_SUB_SENDIRI = re.compile(r"^([a-z])\s*[.)]$")
_P_POIN = re.compile(r"^[-–—•*]\s*(\S.*)$")
_P_POIN_SENDIRI = re.compile(r"^[-–—•*]$")
_P_NOISE = re.compile(r"^(?:halaman\s+)?\d+(?:\s*(?:/|dari)\s*\d+)?$", re.I)


def _rapat(teks: str) -> str:
    return re.sub(r"\s+", " ", teks or "").strip()


def _baris_halaman(d: dict, no, tabel_per_halaman: dict) -> list[list[str]]:
    """Baris sebuah halaman sebagai daftar sel: dari tabel bila ada, jika tidak dari baris teks."""
    rows = [[_rapat(c) for c in row if _rapat(c)] for row in tabel_per_halaman.get(no, [])]
    rows = [r for r in rows if r]
    if rows:
        return rows
    for h in d.get("halaman") or []:
        if h.get("no") == no:
            return [[_rapat(b)] for b in (h.get("teks") or "").splitlines() if _rapat(b)]
    return []


def _klasifikasi(sel: list[str]):
    """(jenis, teks) untuk satu baris: 'romawi' | 'sub' | 'poin' | 'lanjut'. Hanya kolom uraian yang dipakai."""
    pertama = sel[0]
    sisa = sel[1] if len(sel) > 1 else ""
    for sendiri, penuh, jenis in ((_P_ROMAWI_SENDIRI, _P_ROMAWI, "romawi"), (_P_SUB_SENDIRI, _P_SUB, "sub"),
                                  (_P_POIN_SENDIRI, _P_POIN, "poin")):
        m = sendiri.match(pertama)
        if m and sisa:
            if jenis == "poin":
                return jenis, sisa
            return jenis, f"{m.group(1)}. {sisa}"
        m = penuh.match(pertama)
        if m:
            if jenis == "poin":
                return jenis, m.group(1)
            return jenis, f"{m.group(1)}. {m.group(2)}"
    return "lanjut", pertama


def _tambah(items: list[dict], jenis: str, teks: str) -> bool:
    """Tambahkan butir ke struktur; kembalikan True bila baris diterima sebagai butir bermarker."""
    if jenis == "romawi":
        items.append({"title": teks, "sub_items": []})
    elif not items:
        return False
    elif jenis == "sub":
        items[-1]["sub_items"].append({"title": teks, "bullets": []})
    elif jenis == "poin":
        if not items[-1]["sub_items"]:
            items[-1]["sub_items"].append({"title": "", "bullets": []})
        items[-1]["sub_items"][-1]["bullets"].append(teks)
    return True


def _sambung(items: list[dict], terakhir: str | None, teks: str) -> None:
    """Teks lanjutan (baris terpotong) digabung ke butir terakhir."""
    if not items or terakhir is None:
        return
    item = items[-1]
    if terakhir == "romawi" or not item["sub_items"]:
        item["title"] = f"{item['title']} {teks}"
    else:
        sub = item["sub_items"][-1]
        if terakhir == "poin" and sub["bullets"]:
            sub["bullets"][-1] = f"{sub['bullets'][-1]} {teks}"
        else:
            sub["title"] = f"{sub['title']} {teks}".strip()


# --- tabel rincian harga (BoQ): No | Uraian | Volume | Satuan | harga ... -------------------------------------
_P_ANGKA = re.compile(r"^[\d.,\-–\s]*$")
_P_KODE_BAGIAN = re.compile(r"^(?:[A-Z]{1,4}|[IVX]{1,6})\.?$")
_P_KODE_ITEM = re.compile(r"^(?:\d+(?:\.[a-z])?|[A-Z]{1,4}\s?[a-z]?(?:\.\d+)?)\.?$")
_P_KEPALA_TABEL = re.compile(r"\b(?:uraian|volume|satuan|harga|jumlah|total|sub\s?total|no)\b", re.I)
_BAGIAN_BAWAAN = "Pekerjaan Tambah"
_MIN_ANGKA_DETAIL = 4  # volume + >=3 kolom harga = baris detail, bukan butir lingkup


def _huruf_urut(n: int) -> str:
    """0 -> a, 25 -> z, 26 -> aa, ..."""
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(ord("a") + r) + s
    return s


def _kepala_tabel(sel: list[str]) -> bool:
    """Baris kepala kolom: >= 2 sel berisi kata kolom (uraian/volume/satuan/harga/jumlah/no)."""
    return sum(1 for c in sel if _P_KEPALA_TABEL.search(c) and len(c) < 25) >= 2 and not any(len(c) > 40 for c in sel)


def _baris_boq(sel: list[str]):
    """(jenis, teks) untuk baris tabel rincian: 'bagian' | 'item' | 'lanjut' | None (diabaikan). Harga dibuang."""
    if _kepala_tabel(sel):
        return None
    pertama = sel[0]
    teks_sel = [c for c in sel if not _P_ANGKA.match(c)]
    if not teks_sel:
        return None
    if len(sel) > 1 and not _P_ANGKA.match(sel[1]) and (_P_KODE_BAGIAN.match(pertama) or _P_KODE_ITEM.match(pertama)):
        nama = sel[1]
        if _P_KODE_BAGIAN.match(pertama) and nama.isupper():
            return "bagian", f"{pertama.rstrip('.')}. {nama}"
        return "item", nama
    if len(sel) > 1 and _P_ANGKA.match(sel[1]) and _P_KODE_ITEM.match(pertama):
        return None  # hanya nomor dan angka
    nama = teks_sel[0]
    if len(nama) < 3 or not re.search(r"[A-Za-z]{3}", nama):
        return None
    if nama[0].islower() or nama[0] in "(,":
        return "lanjut", nama
    return "item", nama


def _dari_dokumen_boq(d: dict, tabel: dict):
    """Fallback: tabel rincian pekerjaan tambah berformat daftar harga. Hanya uraian yang diambil (tanpa harga);
    bagian = baris berkode huruf kapital, butir = baris uraian bernomor atau tanpa nomor."""
    items: list[dict] = []
    halaman: list[int] = []
    mulai = False
    sudah: set[str] = set()
    for h in d.get("halaman") or []:
        no = h.get("no")
        if h.get("scan") or not (h.get("teks") or "").strip():
            continue
        if not _P_JUDUL_BAGIAN.search(h.get("teks") or ""):
            continue
        butir = 0
        terakhir = None
        baris = _baris_halaman(d, no, tabel)
        # halaman tabel harga: minimal 3 baris yang memuat angka di luar kolom nomor
        if sum(1 for sel in baris if any(re.search(r"\d", c) and _P_ANGKA.match(c) for c in sel[1:])) < 3:
            continue
        # judul/keterangan sebelum baris kepala tabel bukan butir
        awal = next((i + 1 for i, sel in enumerate(baris) if _kepala_tabel(sel)), 0)
        for sel in baris[awal:]:
            hasil = _baris_boq(sel)
            if hasil is None:
                continue
            jenis, teks = hasil
            if jenis == "bagian":
                items.append({"title": teks, "sub_items": []})
            elif jenis == "lanjut":
                if terakhir is not None:
                    terakhir["title"] = f"{terakhir['title']} {teks}"
                continue
            else:
                angka = sum(1 for c in sel[1:] if re.search(r"\d", c) and _P_ANGKA.match(c))
                kunci = re.sub(r"\W+", " ", teks).casefold().strip()
                if angka >= _MIN_ANGKA_DETAIL or kunci in sudah:
                    terakhir = None  # baris detail (volume + harga lengkap) atau duplikat: bukan level butir
                    continue
                sudah.add(kunci)
                if not items:
                    items.append({"title": _BAGIAN_BAWAAN, "sub_items": []})
                terakhir = {"title": teks, "bullets": []}
                items[-1]["sub_items"].append(terakhir)
            butir += 1
        if butir:
            mulai = True
            halaman.append(no)
    for it in items:
        for i, sub in enumerate(it["sub_items"]):
            sub["title"] = f"{_huruf_urut(i)}. {_rapat(sub['title'])}"
    items = [it for it in items if it["sub_items"]]
    return (items, halaman) if items else None


_ROMAWI_NILAI = (("M", 1000), ("CM", 900), ("D", 500), ("CD", 400), ("C", 100), ("XC", 90), ("L", 50), ("XL", 40),
                 ("X", 10), ("IX", 9), ("V", 5), ("IV", 4), ("I", 1))
_P_AWAL_ROMAWI = re.compile(r"^\s*([IVXLC]{1,7})\s*[.)]\s*(.*)$")


def _ke_romawi(n: int) -> str:
    hasil = ""
    for lambang, nilai in _ROMAWI_NILAI:
        while n >= nilai:
            hasil += lambang
            n -= nilai
    return hasil


def _dari_romawi(r: str) -> int:
    total, sebelum = 0, 0
    nilai = dict(_ROMAWI_NILAI)
    for ch in reversed(r):
        n = nilai.get(ch, 0)
        total += -n if n < sebelum else n
        sebelum = max(sebelum, n)
    return total


def rapikan_seksi(items: list[dict]) -> list[dict]:
    """Gabungkan seksi berjudul sama (mis. 'Pekerjaan Tambah' ganda) dan pastikan nomor romawi tidak berulang.
    Nomor dari dokumen sumber dipakai; seksi tanpa nomor atau bernomor ganda memperoleh nomor kosong terkecil."""
    gabung: list[dict] = []
    kunci_ada: dict[str, dict] = {}
    for it in items or []:
        m = _P_AWAL_ROMAWI.match(it.get("title", ""))
        nomor, judul = (m.group(1), m.group(2)) if m else (None, _rapat(it.get("title", "")))
        kunci = re.sub(r"\W+", " ", judul).casefold().strip()
        if kunci in kunci_ada:
            kunci_ada[kunci]["sub_items"].extend(it.get("sub_items", []))
            continue
        baru = {"title": judul, "sub_items": list(it.get("sub_items", [])), "nomor": nomor}
        kunci_ada[kunci] = baru
        gabung.append(baru)
    dipakai: set[int] = set()
    for it in gabung:
        n = _dari_romawi(it["nomor"]) if it["nomor"] else 0
        if n and n not in dipakai:
            dipakai.add(n)
            it["_n"] = n
    for it in gabung:
        if "_n" not in it:
            n = 1
            while n in dipakai:
                n += 1
            dipakai.add(n)
            it["_n"] = n
    gabung.sort(key=lambda it: it["_n"])  # urut menurut nomor romawi final (sort stabil)
    return [{"title": f"{_ke_romawi(it['_n'])}. {it['title']}".strip(), "sub_items": it["sub_items"]}
            for it in gabung]


def _dari_dokumen(d: dict):
    """(items, [halaman]) dari satu dokumen, atau None."""
    if d.get("skip_reason"):
        return None
    tabel: dict = {}
    for label, rows in d.get("tables") or []:
        m = re.search(r"(\d+)\s*$", str(label))
        if m:
            tabel.setdefault(int(m.group(1)), []).extend(rows)
    hasil = _dari_dokumen_marker(d, tabel)
    if not (hasil and any(it["sub_items"] for it in hasil[0])):
        hasil = _dari_dokumen_boq(d, tabel)
    if hasil:
        hasil = (rapikan_seksi(hasil[0]), hasil[1])
    return hasil


def _dari_dokumen_marker(d: dict, tabel: dict):
    """Daftar berpenanda romawi / huruf / '-' (surat bertabel uraian)."""
    items: list[dict] = []
    halaman: list[int] = []
    aktif = False
    for h in d.get("halaman") or []:
        no = h.get("no")
        if h.get("scan") or not (h.get("teks") or "").strip():
            if aktif and items:
                break
            continue
        butir_halaman = 0
        terakhir = None
        for sel in _baris_halaman(d, no, tabel):
            baris = " ".join(sel)
            if not aktif:
                if _P_JUDUL_BAGIAN.search(baris):
                    aktif = True
                continue
            if _P_NOISE.match(baris):
                continue
            jenis, teks = _klasifikasi(sel)
            if jenis == "lanjut":
                if _P_JUDUL_BAGIAN.search(baris):
                    continue  # judul bagian diulang di halaman lanjutan
                _sambung(items, terakhir, teks)
                continue
            if _tambah(items, jenis, teks):
                terakhir = jenis
                butir_halaman += 1
        if butir_halaman:
            halaman.append(no)
        elif aktif and items:
            break
        elif aktif:
            aktif = False  # penyebutan 'lingkup' biasa (mis. surat pengantar); lanjut cari
    items = [{"title": _rapat(it["title"]),
              "sub_items": [{"title": _rapat(s["title"]), "bullets": [_rapat(b) for b in s["bullets"]]}
                            for s in it["sub_items"]]} for it in items]
    if not items:
        return None
    return items, halaman


def ekstrak_scope_items(dokumen: list[dict]) -> dict | None:
    """Kembalikan `{"nilai": scope_items, "sumber": filename, "halaman": [int], "perlu_dicek": True}` atau None."""
    for peran in PERAN_SUMBER:
        for d in dokumen or []:
            if d.get("peran") != peran:
                continue
            hasil = _dari_dokumen(d)
            if hasil:
                items, halaman = hasil
                return {"nilai": items, "sumber": d.get("filename") or "", "halaman": halaman,
                        "perlu_dicek": True}
    return None


def ringkas_judul(scope_items: list[dict]) -> str:
    """Ringkasan judul bagian (tanpa awalan romawi) untuk 'tambahan_pekerjaan'."""
    judul = [re.sub(r"^[IVX]+\s*[.)]\s*", "", it.get("title", "")).strip() for it in scope_items or []]
    judul = [j[:1].upper() + j[1:] for j in judul if j]
    if not judul:
        return ""
    if len(judul) == 1:
        return judul[0]
    return ", ".join(judul[:-1]) + " dan " + judul[-1]
