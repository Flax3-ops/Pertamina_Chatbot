"""Isi otomatis field Amandemen dari kontrak induk + dokumen dasar (kontrak-02 §5.10, §7, §8).

Tanpa database. LLM hanya dipakai lewat tools.extract.engine (hanya field llm_boleh yang masih kosong).
Perwakilan para pihak (`*_rep_*`) tidak pernah dari LLM (§7.1).
"""
from __future__ import annotations

import dataclasses
import re
from datetime import date

from tools.amendment import lingkup, waktu
from tools.extract import engine, pages, verify
from tools.extract.schema import STATUS_KOSONG, FieldSpec, hasil_kosong

JENIS_ENUM = ("waktu", "nilai", "lingkup")

PERINGATAN_NILAI = ("Amandemen bernilai: rekap harga Lampiran C belum tervalidasi (T-01). "
                    "Jangan dipakai untuk kontrak sungguhan.")


def _s(key, label, tipe, deskripsi, *, llm=False, kata=(), enum=(), sumber=True) -> FieldSpec:
    return FieldSpec(key=key, label=label, tipe=tipe, deskripsi=deskripsi, enum=tuple(enum), llm_boleh=llm,
                     sumber_mungkin=sumber, kata_kunci=tuple(kata))


AMANDEMEN_SPECS: tuple = (
    _s("project_name", "Nama Pekerjaan", "teks", "Judul pekerjaan pada kontrak induk.", llm=True,
       kata=("Pokok-Pokok Kontrak", "Perihal", "Pekerjaan")),
    _s("contract_ref", "Nomor Kontrak Induk", "teks", "Nomor kontrak yang diamandemen.", llm=True,
       kata=("No. Kontrak", "Nomor", "Pokok-Pokok Kontrak")),
    _s("contract_date", "Tanggal Kontrak Induk", "tanggal", "Tanggal kontrak induk (penandatanganan terakhir).",
       llm=True, kata=("tanggal", "Ditandatangani pada", "Pokok-Pokok Kontrak")),
    _s("tanggal_mulai_pekerjaan", "Tanggal Dimulainya Pekerjaan", "tanggal",
       "Tanggal dimulainya pekerjaan (tanggal kontrak atau SP3MK)."),
    _s("amendment_level", "Tingkat Amandemen", "teks", "Tingkat amandemen, mis. Amendemen I."),
    _s("jenis_amandemen", "Jenis Amandemen", "daftar", "Jenis perubahan: waktu, nilai, lingkup.",
       enum=JENIS_ENUM),
    _s("company_rep_name", "Nama Perwakilan Perusahaan", "teks", "Nama penandatangan perusahaan."),
    _s("company_rep_title", "Jabatan Perwakilan Perusahaan", "teks", "Jabatan penandatangan perusahaan."),
    _s("contractor_name", "Nama Kontraktor", "teks", "Nama badan usaha kontraktor (pihak II).", llm=True,
       kata=("diwakili oleh", "KONTRAKTOR", "PT")),
    _s("contractor_office", "Kedudukan Kontraktor", "teks", "Kota kedudukan kontraktor.", llm=True,
       kata=("berkedudukan", "KONTRAKTOR")),
    _s("contractor_rep_name", "Nama Perwakilan Kontraktor", "teks", "Nama penandatangan kontraktor."),
    _s("contractor_rep_title", "Jabatan Perwakilan Kontraktor", "teks", "Jabatan penandatangan kontraktor."),
    _s("nilai_pekerjaan_baru", "Nilai Pekerjaan Baru", "uang", "Nilai pekerjaan setelah amandemen (jenis nilai).",
       llm=False, kata=("nilai", "menjadi Rp", "harga kontrak")),
    _s("nilai_kontrak_induk", "Nilai Kontrak Induk", "uang", "Nilai pekerjaan pada kontrak induk.", llm=True,
       kata=("Nilai PEKERJAAN", "sebesar Rp")),
    _s("tanggal_sp3mk", "Tanggal SP3MK", "teks", "Tanggal SP3MK bila ada.", llm=True, kata=("SP3MK",)),
    _s("nomor_sp3mk", "Nomor SP3MK", "teks", "Nomor SP3MK bila ada.", llm=True, kata=("SP3MK",)),
    _s("mpl_awal_hari", "MPL Awal (hari)", "hari", "Masa penyelesaian lingkup sebelum amandemen.", llm=True,
       kata=("MPL", "Masa Penyelesaian Lingkup", "Kontrak Awal")),
    _s("tambahan_hari", "Tambahan Hari", "hari", "Tambahan hari MPL pada amandemen.", llm=True,
       kata=("sebanyak", "Penambahan", "MPL")),
    _s("mpl_hari", "Masa Penyelesaian Lingkup (hari)", "hari", "MPL setelah amandemen.", llm=True,
       kata=("MPL", "menjadi", "Masa Penyelesaian Lingkup")),
    _s("mpa_hari", "Masa Penyelesaian Administrasi (hari)", "hari", "Masa penyelesaian administrasi.", llm=True,
       kata=("MPA", "Masa Penyelesaian Administrasi")),
    _s("masa_pemeliharaan_hari", "Masa Pemeliharaan (hari)", "hari", "Masa pemeliharaan dalam hari.", llm=True,
       kata=("MASA PEMELIHARAAN", "(MP)")),
    _s("durasi_bulan_pemeliharaan", "Durasi Pemeliharaan (bulan)", "angka", "Masa pemeliharaan dalam bulan."),
    _s("durasi_kontrak_hari", "Durasi Kontrak setelah MPP dan MP (hari)", "hari",
       "Jangka waktu kontrak setelah berakhirnya MPP dan MP.", llm=True,
       kata=("JANGKA WAKTU KONTRAK", "setelah berakhirnya")),
    _s("mpp_hari", "Masa Penyelesaian Pekerjaan (hari)", "hari", "MPL + MPA."),
    _s("mpl_tanggal", "Tanggal Akhir MPL", "tanggal", "Tanggal berakhirnya MPL."),
    _s("mpa_tanggal", "Tanggal Akhir MPA", "tanggal", "Tanggal berakhirnya MPA."),
    _s("tanggal_berlaku_amendemen", "Tanggal Berlaku Amendemen", "tanggal", "Sehari setelah MPL awal berakhir."),
    _s("tanggal_akhir_kontrak", "Tanggal Akhir Kontrak", "tanggal", "Tanggal berakhirnya jangka waktu kontrak."),
    _s("dasar_dokumen", "Dasar Dokumen Amandemen", "daftar",
       "Dokumen dasar amandemen (butir berhuruf pada Nota Dinas), selain kontrak itu sendiri.", llm=True,
       kata=("Menindaklanjuti", "Notulen", "Berita Acara", "Surat")),
    _s("huruf_awal_dasar", "Huruf Awal Dasar Dokumen", "teks", "Huruf pertama daftar dasar dokumen amandemen."),
    _s("dokumen_pengadaan", "Dokumen Pengadaan", "daftar", "Daftar dasar dokumen dengan awalan huruf."),
    _s("lingkup_pekerjaan", "Lingkup Pekerjaan", "teks", "Perubahan lingkup pekerjaan (jenis lingkup).", llm=True,
       kata=("lingkup", "volume")),
    _s("tambahan_pekerjaan", "Tambahan Pekerjaan", "teks", "Pekerjaan tambahan (jenis lingkup).", llm=True,
       kata=("pekerjaan tambah", "penambahan pekerjaan")),
    _s("scope_items", "Rincian Lingkup Pekerjaan (Lampiran B)", "daftar",
       "Rincian lingkup pekerjaan tambah dari tabel surat kontraktor (jenis lingkup).", kata=("pekerjaan tambah",)),
    _s("tanggal_amendemen", "Tanggal Amendemen", "tanggal", "Tanggal tanda tangan terakhir amandemen.",
       sumber=False),
)
_SPEC = {s.key: s for s in AMANDEMEN_SPECS}

PERINGKAT_PERAN_AMANDEMEN = {"ba_negosiasi": 0, "nota_dinas": 1, "notulen": 2, "surat_kontraktor": 3,
                             "amandemen_sebelumnya": 4, "perhitungan": 5, "kontrak_induk": 6, "lain": 7}
PERAN_NILAI_SAH = ("ba_negosiasi", "nota_dinas", "notulen")
PERAN_DASAR_JENIS = ("nota_dinas", "ba_negosiasi")

# ---------------------------------------------------------------------------
# Utilitas teks
# ---------------------------------------------------------------------------

_BULAN_RE = ("januari|februari|pebruari|maret|april|mei|juni|juli|agustus|september|oktober|november|nopember|"
             "desember")
_TGL = rf"\d{{1,2}}\s+(?:{_BULAN_RE})\s+\d{{4}}"
_NOMOR_RE = re.compile(r"\bNo(?:\.\s*|\s+)([A-Z0-9](?:[\w.]|[/-]\s*)*)")
_SENTINEL = "\x00"
_AKHIR_BUTIR = re.compile(r"\s(?:Sehubungan|Demikian|Dengan demikian|Berdasarkan|Mohon|Oleh karena|Atas dasar|"
                          r"Sesuai dengan)\b")


def _rapat(teks: str) -> str:
    return re.sub(r"\s+", " ", teks or "").strip()


def _halaman(d: dict):
    """(no, teks_rapat) untuk halaman yang terbaca (halaman scan dilewati)."""
    if d.get("skip_reason"):
        return
    for h in d.get("halaman") or []:
        if h.get("scan") or not (h.get("teks") or "").strip():
            continue
        yield h.get("no"), _rapat(h["teks"])


def _potong(teks: str, mulai: int, akhir: int, lebar: int = 40) -> str:
    s, e = max(0, mulai - lebar), min(len(teks), akhir + lebar)
    for pos in range(mulai - 1, s - 1, -1):
        if teks[pos] == _SENTINEL:
            s = pos + 1
            break
    for pos in range(akhir, e):
        if teks[pos] == _SENTINEL:
            e = pos
            break
    return teks[s:e].strip()[:300]


def _tgl(s: str) -> str | None:
    d = pages.parse_tanggal_id(s)
    return pages.format_tanggal_id(d) if d else None


def _int(s: str) -> int:
    return int(re.sub(r"\D", "", s))


def _uang(s: str) -> int | None:
    s = re.sub(r",\d{1,2}$", "", s.strip().rstrip(".,-"))
    digit = re.sub(r"\D", "", s)
    return int(digit) if digit else None


def _norm_nomor(s: str) -> str:
    return re.sub(r"\s+", "", s or "").casefold().rstrip(".,;")


def _kand(value, d: dict, no, kutipan: str = "", *, metode: str = "regex", location: str = "",
          peringkat: int = 0, perlu_dicek: bool = False, catatan: str = "") -> dict:
    return {"value": value, "filename": d.get("filename") or "", "halaman": no, "kutipan": (kutipan or "")[:300],
            "location": location, "metode": metode, "peringkat": peringkat, "perlu_dicek": perlu_dicek,
            "catatan": catatan, "peran": d.get("peran")}


def _temu(dokumen: list[dict], pola: re.Pattern, *peran: str):
    """(dokumen, no, teks_rapat, match) untuk setiap kecocokan di dokumen berperan tertentu (kosong = semua)."""
    for d in dokumen:
        if peran and d.get("peran") not in peran:
            continue
        for no, teks in _halaman(d):
            for m in pola.finditer(teks):
                yield d, no, teks, m


def _pertama(dokumen, pola, *peran):
    for hasil in _temu(dokumen, pola, *peran):
        return hasil
    return None


# ---------------------------------------------------------------------------
# Peran dokumen
# ---------------------------------------------------------------------------

def peran_dokumen(filename: str, teks: str) -> str:
    nama = re.sub(r"[_\-.]+", " ", (filename or "").lower())
    ekstensi = (filename or "").lower().rsplit(".", 1)[-1] if "." in (filename or "") else ""
    kepala = _rapat(teks)[:200].lower()
    if ekstensi in ("xls", "xlsx", "xlsm") or "perhitungan" in nama:
        return "perhitungan"
    if "nota dinas" in nama or "nota dinas" in kepala[:120]:
        return "nota_dinas"
    if re.search(r"klarifikasi|negosiasi|\bbakn\b|berita acara", nama) or kepala.startswith("berita acara"):
        return "ba_negosiasi"
    if "notulen" in nama or "notulen" in kepala[:120] or "risalah rapat" in kepala[:120]:
        return "notulen"
    if "surat" in nama or kepala.startswith("surat"):
        return "surat_kontraktor"
    if re.search(r"amend?emen|amandemen|addendum", nama) or re.search(r"amend?emen|amandemen", kepala[:150]):
        return "amandemen_sebelumnya"
    return "lain"


def _siapkan(filename: str, raw: bytes, peran: str | None = None) -> dict:
    d = pages.read_pages(filename, raw)
    teks_awal = "\n".join(h["teks"] for h in d["halaman"][:2])
    d["peran"] = peran or peran_dokumen(filename, teks_awal)
    return d


# ---------------------------------------------------------------------------
# Butir berhuruf "a) ... b) ..." dan "a. ... b. ..."
# ---------------------------------------------------------------------------

def _butir_huruf(t: str) -> list[dict]:
    """Daftar butir `a)`, `b)`, ... berurutan pada teks rapat. Tiap butir: huruf, awal, akhir, teks."""
    penanda = []
    pos, harap = 0, "a"
    while harap <= "z":
        m = re.compile(rf"(?<!\S){harap}\)\s").search(t, pos)
        if not m:
            break
        penanda.append((harap, m.start(), m.end()))
        pos, harap = m.end(), chr(ord(harap) + 1)
    butir = []
    for i, (huruf, awal, mulai) in enumerate(penanda):
        akhir = penanda[i + 1][1] if i + 1 < len(penanda) else len(t)
        teks = t[mulai:akhir]
        if i + 1 == len(penanda):
            potong = _AKHIR_BUTIR.search(teks)
            if potong:
                teks = teks[:potong.start()]
            teks = teks[:600]
            akhir = mulai + len(teks)
        butir.append({"huruf": huruf, "awal": awal, "akhir": akhir, "teks": teks.strip()})
    return butir


def _item_kontrak(teks: str) -> bool:
    n = teks.strip().casefold()
    return n.startswith("pokok-pokok kontrak") or bool(re.search(r"\(kontrak\)\W*$", n))


def _butir_dasar(dokumen: list[dict], contract_ref: str | None = None) -> list[tuple[dict, int | None, str]]:
    """Butir berhuruf Nota Dinas yang memuat 'No.' dan 'tanggal', tanpa butir kontrak itu sendiri."""
    hasil = []
    ref = _norm_nomor(contract_ref) if contract_ref else None
    for d in dokumen:
        if d.get("peran") != "nota_dinas":
            continue
        for no, t in _halaman(d):
            for b in _butir_huruf(t):
                nomor = _NOMOR_RE.search(b["teks"])
                if not nomor or not re.search(r"\btanggal\b", b["teks"], re.I):
                    continue
                if _item_kontrak(b["teks"]) or (ref and _norm_nomor(nomor.group(1)) == ref):
                    continue
                hasil.append((d, no, b["teks"].rstrip(" ;")))
    return hasil


# ---------------------------------------------------------------------------
# Deteksi jenis, tingkat, huruf
# ---------------------------------------------------------------------------

_KW_WAKTU = re.compile(r"\b(?:MPL|MPA|MPP)\b|jangka waktu|perpanjangan waktu|penambahan waktu|hari kalender", re.I)
_KW_NILAI = re.compile(r"nilai (?:kontrak|pekerjaan)|harga kontrak|penambahan biaya|pekerjaan tambah kurang", re.I)
_KW_LINGKUP = re.compile(r"lingkup|pekerjaan tambah|penambahan pekerjaan|volume", re.I)
# Frasa yang jelas menyatakan perubahan nilai/biaya, tanpa perlu "Rp" di dekatnya (tabel biaya bisa di halaman lain).
_KW_NILAI_TEGAS = re.compile(
    r"perubahan\s+(?:waktu\s+(?:dan|serta)\s+)?(?:biaya|nilai|harga)|waktu\s+(?:dan|serta)\s+(?:biaya|nilai|harga)"
    r"|(?:biaya|harga)\s+(?:dan|serta)\s+waktu|penambahan\s+(?:nilai|harga)|biaya\s+tambah(?:/|\s+)kurang"
    r"|tambah(?:/|\s+)kurang\s+biaya", re.I)
_MASA_LINGKUP =re.compile(r"masa penyelesai\w*\s+lingkup", re.I)


def _bersih_jenis(t: str) -> str:
    """Buang butir dasar dokumen (butir berhuruf ber-'No.') dan netralkan 'Masa Penyelesaian Lingkup'."""
    for b in reversed(_butir_huruf(t)):
        if _NOMOR_RE.search(b["teks"]):
            t = t[:b["awal"]] + _SENTINEL + t[b["akhir"]:]
    return _MASA_LINGKUP.sub(" MPL", t)


def deteksi_jenis(dokumen_dasar: list[dict]) -> dict:
    """Kontrak §7.2."""
    kosong = {"nilai": [], "otomatis": False, "sumber": None}
    urut = [d for peran in PERAN_DASAR_JENIS for d in dokumen_dasar if d.get("peran") == peran]
    if not urut:
        urut = [d for d in dokumen_dasar if d.get("peran") != "kontrak_induk"]
    for d in urut:
        temuan: dict[str, tuple] = {}
        for no, teks in _halaman(d):
            t = _bersih_jenis(teks)
            if "waktu" not in temuan:
                m = _KW_WAKTU.search(t)
                if m:
                    temuan["waktu"] = (no, t, m)
            if "nilai" not in temuan:
                m = _KW_NILAI_TEGAS.search(t)
                if m:
                    temuan["nilai"] = (no, t, m)
                else:
                    for m in _KW_NILAI.finditer(t):
                        if "rp" in t[m.start(): m.end() + 150].lower():
                            temuan["nilai"] = (no, t, m)
                            break
            if "lingkup" not in temuan:
                m = _KW_LINGKUP.search(t)
                if m:
                    temuan["lingkup"] = (no, t, m)
        if temuan:
            nilai = [j for j in JENIS_ENUM if j in temuan]
            no, t, m = temuan[nilai[0]]
            return {"nilai": nilai, "otomatis": True,
                    "sumber": {"filename": d.get("filename"), "halaman": no,
                               "kutipan": _potong(t, m.start(), m.end())}}
    return kosong


def _sumber_dok(filename, no) -> str:
    return f"dari {filename} hal. {no}" if no else f"dari {filename}"


def _tingkat_tertinggi(dokumen: list[dict]):
    """(tingkat, dokumen, no, kutipan) tertinggi yang disebut, atau None."""
    terbaik = None
    for d in dokumen:
        for no, teks in _halaman(d):
            for m in waktu.POLA_TINGKAT.finditer(teks):
                n = waktu.tingkat_dari_kecocokan(m)
                if n and (terbaik is None or n > terbaik[0]):
                    terbaik = (n, d, no, _potong(teks, m.start(), m.end()))
    return terbaik


def _info_tingkat(dokumen_induk: list[dict], dokumen_dasar: list[dict], jumlah_arsip: int) -> dict:
    sebelumnya = [d for d in dokumen_dasar if d.get("peran") == "amandemen_sebelumnya"]
    dasar = [d for d in dokumen_dasar if d.get("peran") != "amandemen_sebelumnya"]
    b_induk = _tingkat_tertinggi(list(dokumen_induk) + sebelumnya)
    b_dasar = _tingkat_tertinggi(dasar)
    calon = []
    if jumlah_arsip and jumlah_arsip > 0:
        calon.append((jumlah_arsip + 1, f"dari arsip: {jumlah_arsip} amandemen sebelumnya", "", None, ""))
    if b_induk:
        calon.append((b_induk[0] + 1, _sumber_dok(b_induk[1].get("filename"), b_induk[2]),
                      b_induk[1].get("filename") or "", b_induk[2], b_induk[3]))
    if b_dasar:
        calon.append((b_dasar[0], _sumber_dok(b_dasar[1].get("filename"), b_dasar[2]),
                      b_dasar[1].get("filename") or "", b_dasar[2], b_dasar[3]))
    if not calon:
        return {"tingkat": None, "label": None, "sumber": None, "bisa_otomatis": False,
                "filename": "", "halaman": None, "kutipan": ""}
    terpilih = calon[0]
    for c in calon[1:]:
        if c[0] > terpilih[0]:
            terpilih = c
    tingkat, sumber, filename, no, kutipan = terpilih
    try:
        label = f"Amendemen {waktu.romawi(tingkat)}"
    except ValueError:
        return {"tingkat": None, "label": None, "sumber": None, "bisa_otomatis": False,
                "filename": "", "halaman": None, "kutipan": ""}
    return {"tingkat": tingkat, "label": label, "sumber": sumber, "bisa_otomatis": True,
            "filename": filename, "halaman": no, "kutipan": kutipan}


def deteksi_tingkat(dokumen_induk: list[dict], dokumen_dasar: list[dict], jumlah_arsip: int) -> dict:
    """Kontrak §7.3: max(A + 1, B_induk + 1, B_dasar)."""
    info = _info_tingkat(dokumen_induk, dokumen_dasar, jumlah_arsip)
    return {k: info[k] for k in ("tingkat", "label", "sumber", "bisa_otomatis")}


_JUDUL_DASAR = re.compile(r"Dasar\s+pelaksanaan\s+PEKERJAAN|DOKUMEN\s+PENGADAAN")
_MARKER_TITIK = re.compile(r"(?<!\S)([a-z])\.\s+(?=[A-Z0-9])")


def _huruf_terakhir(dokumen: list[dict]):
    """(huruf, dokumen, halaman, kutipan) terakhir pada daftar berhuruf di bawah judul dasar dokumen."""
    terbaik = None
    for d in dokumen:
        awal_halaman, utuh = [], ""
        for no, teks in _halaman(d):
            awal_halaman.append((len(utuh), no))
            utuh += teks + " "
        judul = list(re.finditer(r"Dasar\s+pelaksanaan\s+PEKERJAAN", utuh, re.I)) or list(_JUDUL_DASAR.finditer(utuh))
        for j in judul:
            pos, harap, terakhir = j.end(), None, None
            while True:
                m = _MARKER_TITIK.search(utuh, pos)
                if not m:
                    break
                pos = m.end()
                if harap is None or m.group(1) == harap:
                    terakhir = m
                    harap = chr(ord(m.group(1)) + 1)
                    if harap > "z":
                        break
            if terakhir is None:
                continue
            huruf = terakhir.group(1)
            no = [n for mulai, n in awal_halaman if mulai <= terakhir.start()][-1:] or [None]
            kutipan = utuh[terakhir.start(): terakhir.start() + 200].strip()
            if terbaik is None or huruf > terbaik[0]:
                terbaik = (huruf, d, no[0], kutipan)
            break
    return terbaik


def huruf_lanjutan(dokumen_induk: list[dict]) -> str | None:
    """Kontrak §7.4."""
    t = _huruf_terakhir(dokumen_induk)
    if not t or t[0] >= "z":
        return None
    return chr(ord(t[0]) + 1)


# ---------------------------------------------------------------------------
# Regex per field (kontrak §7)
# ---------------------------------------------------------------------------

_P_NOMOR_LABEL = re.compile(r"(?:No\.?\s*Kontrak|Nomor(?:\s+Kontrak)?)\s*:\s*([A-Z]{1,6}\s*-\s*\d[\w./-]*)", re.I)
_P_NOMOR_BUTIR = re.compile(r"\bNo\.?\s*([A-Z]{1,6}\s*-\s*\d[\w./-]*)")
_P_JUDUL_INDUK = re.compile(r"POKOK-POKOK\s+KONTRAK\s+(.+?)\s+No\.?\s*Kontrak", re.I)
_P_JUDUL_BUTIR = re.compile(r"^Pokok-Pokok Kontrak\s+(.+?)\s+No\.?\s*[A-Z]{1,6}\s*-", re.I)
_P_TTD = re.compile(rf"Ditandatangani\s+pada\s+({_TGL})", re.I)
_P_PIHAK2 = re.compile(r"\bII\.?\s+((?:PT|CV|Koperasi|Konsorsium|UD|Firma|Perum|Yayasan)\.?\s+[^,]{2,120}?)\s*,"
                       r"\s*(.{0,700})", re.I)
_P_KANTOR = re.compile(r"berkedudukan(?:\s+dan\s+berkantor\s+pusat)?\s+di\s+([^,]{2,80}),", re.I)
_P_WAKIL = re.compile(r"diwakili\s+oleh\s+(.+?)\s+selaku\s+([^,]+?)\s*,", re.I)
_P_KEPADA = re.compile(r"Kepada\s*:\s*(.+?)\s+Dari\s*:", re.I)
_P_PERIHAL = re.compile(r"Perihal\s*:\s*(.{0,400})", re.I)
_P_NILAI_INDUK = re.compile(r"Nilai\s+PEKERJAAN[^.]{0,150}?sebesar\s+Rp\.?\s*([\d.,]+)", re.I)
# Angka rupiah dengan noise OCR: pemisah spasi tunggal antar 3 digit, atau titik/koma (boleh diikuti spasi)
_ANGKA_RUPIAH = (r"(\d{1,3}(?:[ \t ]\d{3})+(?!\d)[.,\-]*"
                 r"|\d{1,3}(?:[.,]\s?\d{3})+(?!\d)[.,\-\d]*|[\d.,]+)")
_P_NILAI_BARU = re.compile(r"nilai\s+(?:pekerjaan|kontrak)(?:[^.]|\.(?=\d)){0,120}?menjadi\s+Rp\.?\s*"
                           + _ANGKA_RUPIAH, re.I)
# Tabel "NILAI KONTRAK | awal | amendemen sebelumnya | amendemen ini": nilai baru = angka Rp ketiga pada baris itu
_P_NILAI_TABEL = re.compile(r"NILAI\s+KONTRAK\b(.{0,500})")
_P_RP_TABEL = re.compile(r"Rp[^\d|]{0,8}(\d[\d.,]*(?: \d{3}[\d.,]*)*)", re.I)
_P_AMD_KATA = re.compile(r"\bam[ae]ndemen\b", re.I)
_P_USULAN_VENDOR = re.compile(r"usul|penawaran|permohonan|Total\s+Material", re.I)
# nomor boleh terpecah spasi di sekitar "/" atau "-" (noise OCR/pindah baris): "SP3MK-007 / PND900000 / 2024-S0"
_P_SP3MK_NOMOR = re.compile(r"SP3MK\s*(?:No\.?|Nomor)\s*:?\s*([A-Z0-9](?:[\w.]|\s?[/-]\s?(?=[A-Z0-9]))*)", re.I)
_P_SP3MK_TGL = re.compile(rf"(?:SP3MK(?:[^.]|\.(?=\S)){{0,120}}?tanggal|tanggal\s+SP3MK)\s*:?\s*({_TGL})", re.I)
# "... sejak 14 Maret 2024 TANGGAL SP3MK" (tanggal mendahului labelnya)
_P_SP3MK_TGL_DEPAN = re.compile(rf"({_TGL})\s+TANGGAL\s+SP3MK", re.I)
# "TANGGAL DIMULAINYA PEKERJAAN : 14 Maret 2024" atau "14 Maret 2024 TANGGAL DIMULAINYA PEKERJAAN"
_P_MULAI_TEKS = re.compile(rf"TANGGAL\s+DIMULAINYA\s+PEKERJAAN\s*(?:adalah|:|yaitu)?\s*(?:pada\s+tanggal\s+|tanggal\s+)?"
                           rf"({_TGL})|({_TGL})\s+TANGGAL\s+DIMULAINYA\s+PEKERJAAN", re.I)
# Amendemen ini berlaku sejak <tanggal> (bukan untuk salinan amendemen sebelumnya: itu tanggalnya sendiri)
_P_BERLAKU_AMD = re.compile(rf"(?:amend?emen|amandemen)\s+(?:ini\s+)?(?:\w+\s+){{0,3}}?(?:berlaku|efektif)\s+"
                            rf"(?:sejak|mulai|terhitung)\s+(?:tanggal\s+)?({_TGL})", re.I)
_HARI = r"\s*(?:\([^)]*\)\s*)?Hari"
_P_MPL_AWAL_DASAR = re.compile(rf"\(MPL\)\s+(\d+){_HARI}", re.I)
_P_KOLOM_TENGAH = re.compile(r"Kontrak\s+Awal\s+((?:Amend?emen|Amandemen|Addendum)\s+(?:[IVXL]{1,6}|\d{1,2}))\b"
                             r"(?=\s+Kesepakatan)", re.I)
_P_NILAI_HARI = re.compile(rf"\s*(?:Kalender\s+)?(\d+){_HARI}", re.I)
_P_MPL_AWAL_INDUK =re.compile(r"\(MPL\)\s+adalah\s+selama\s+(\d+)", re.I)
_P_TAMBAHAN = re.compile(rf"(?:Penambahan|Perpanjangan)[^.]{{0,200}}?sebanyak\s+(\d+){_HARI}", re.I)
_P_MPL_MENJADI = re.compile(rf"\(MPL\)[^.]{{0,250}}?menjadi\s+(\d+){_HARI}", re.I)
_P_MPA_DASAR = re.compile(rf"\(MPA\)[^.]{{0,250}}?menjadi\s+(\d+){_HARI}", re.I)
_P_MPA_INDUK = re.compile(r"\(MPA\)\s+adalah\s+selama\s+(\d+)", re.I)
_P_MPP_ADALAH = re.compile(r"\(MPP\)\s+adalah\s+selama\s+(\d+)", re.I)
_P_MPL_ADALAH = re.compile(r"\(MPL\)\s+adalah\s+selama\s+(\d+)", re.I)
_P_MPP_MENJADI = re.compile(rf"\(MPP\)[^.]{{0,250}}?menjadi\s+(\d+){_HARI}", re.I)
# "... BERLAKU sampai dengan 6 (enam) BULAN setelah berakhirnya MPP": masa setelah MPP = masa pemeliharaan
_P_MP_BULAN = re.compile(r"(\d+)\s*(?:\([^)]*\)\s*)?BULAN\s+setelah\s+berakhirnya\s+MASA\s+PENYELESAIAN\s+PEKERJAAN",
                         re.I)
_P_KONTRAKTOR_LABEL = re.compile(r"((?:PT|CV|Koperasi|Konsorsium|UD|Firma|Perum|Yayasan)\.?\s+[^,;()]{2,80}?)\s*,"
                                 r"(?:(?!disebut)[^.]){0,300}?disebut\s+\W{0,3}\s*KONTRAKTOR", re.I)
_P_MP = re.compile(r"MASA\s+PEMELIHARAAN\s*\(MP\)\s*adalah\s+selama\s+(\d+)\s*(?:\([^)]*\)\s*)?(HARI|BULAN)", re.I)
_P_DURASI = re.compile(r"(\d+)\s*\([^)]*\)\s*HARI\s+KALENDER\s+setelah\s+berakhirnya\s+MASA\s+PENYELESAIAN", re.I)
_P_TAMBAHAN_KERJA = re.compile(r"(?:tambahan pekerjaan|penambahan pekerjaan)\s*(?:berupa|yaitu|:)\s*([^.;]{10,300})",
                               re.I)
_P_LINGKUP = re.compile(r"(?:perubahan lingkup(?: pekerjaan)?|lingkup pekerjaan)\s*(?:berupa|yaitu|:)\s*"
                        r"([^.;]{10,300})", re.I)
_P_TGL_MULAI = re.compile(r"TANGGAL\s+KONTRAK|TANGGAL\s+DIMULAINYA\s+PEKERJAAN")


def _bersih_jabatan(s: str) -> str:
    return re.sub(r"^(?:Bapak|Bpk\.?|Ibu|Sdr\.?|Yth\.?)\s+", "", s.strip(), flags=re.I).strip(" .,;:")


def _pihak2(dokumen_induk: list[dict]):
    """(dokumen, no, teks, m_pihak2) pertama pada kontrak induk."""
    return _pertama(dokumen_induk, _P_PIHAK2, "kontrak_induk")


def _wakil_perusahaan_induk(dokumen_induk: list[dict]) -> str | None:
    h = _pertama(dokumen_induk, _P_WAKIL, "kontrak_induk")
    return _norm_nomor(h[3].group(1)) if h else None


def _kumpulkan(induk: list[dict], dasar: list[dict], jenis: list[str], tingkat: dict, jumlah_arsip: int) -> dict:
    """Kandidat per field dari regex (sebelum penggabungan dan perhitungan §8)."""
    semua = list(induk) + list(dasar)
    k: dict[str, list[dict]] = {s.key: [] for s in AMANDEMEN_SPECS}

    # --- identitas kontrak
    for d, no, t, m in _temu(induk, _P_NOMOR_LABEL, "kontrak_induk"):
        k["contract_ref"].append(_kand(re.sub(r"\s+", "", m.group(1)).rstrip(".,;"), d, no, _potong(t, m.start(), m.end()),
                                       location="nomor kontrak induk"))
    for d, no, t, m in _temu(induk, _P_JUDUL_INDUK, "kontrak_induk"):
        k["project_name"].append(_kand(m.group(1).strip(), d, no, _potong(t, m.start(), m.end()),
                                       location="judul pokok-pokok kontrak"))
    for d, no, t, m in _temu(induk, _P_TTD, "kontrak_induk"):
        k["contract_date"].append((_tgl(m.group(1)), d, no, _potong(t, m.start(), m.end())))
    if k["contract_date"]:  # TANGGAL KONTRAK = penandatangan terakhir: ambil tanggal terbaru per dokumen
        per_dok: dict = {}
        for tgl, d, no, kutipan in k["contract_date"]:
            lama = per_dok.get(d["filename"])
            if tgl and (lama is None or pages.parse_tanggal_id(tgl) > pages.parse_tanggal_id(lama[0])):
                per_dok[d["filename"]] = (tgl, d, no, kutipan)
        k["contract_date"] = [_kand(tgl, d, no, kutipan, location="tanda tangan elektronik terakhir")
                              for tgl, d, no, kutipan in per_dok.values()]
    for d in dasar:
        if d.get("peran") != "nota_dinas":
            continue
        for no, t in _halaman(d):
            for b in _butir_huruf(t):
                if not _item_kontrak(b["teks"]):
                    continue
                nomor = _P_NOMOR_BUTIR.search(b["teks"])
                if nomor:
                    k["contract_ref"].append(_kand(re.sub(r"\s+", "", nomor.group(1)).rstrip(".,;"), d, no,
                                                   b["teks"][:300], location="butir kontrak pada Nota Dinas"))
                judul = _P_JUDUL_BUTIR.search(b["teks"])
                if judul:
                    k["project_name"].append(_kand(judul.group(1).strip(), d, no, b["teks"][:300], peringkat=-1,
                                                   location="butir kontrak pada Nota Dinas"))
                tgl = re.search(rf"\btanggal\s+({_TGL})", b["teks"], re.I)
                if tgl:
                    k["contract_date"].append(_kand(_tgl(tgl.group(1)), d, no, b["teks"][:300],
                                                    location="butir kontrak pada Nota Dinas"))

    # --- kontraktor (pihak II kontrak induk; cadangan: salinan amendemen sebelumnya atau label KONTRAKTOR)
    p2 = _pihak2(induk)
    if not p2:
        h2 = _pertama(dasar, _P_PIHAK2, "amandemen_sebelumnya")
        if h2:
            d, no, t, m = h2
            k["contractor_name"].append(_kand(m.group(1).strip(), d, no, _potong(t, m.start(), m.end(), 0)[:200],
                                              perlu_dicek=True, location="pihak II amendemen sebelumnya",
                                              catatan="Dari salinan amendemen sebelumnya; periksa nama kontraktor."))
        else:
            hl = _pertama(semua, _P_KONTRAKTOR_LABEL)
            if hl:
                d, no, t, m = hl
                k["contractor_name"].append(_kand(m.group(1).strip(), d, no, _potong(t, m.start(), m.end(), 0)[:300],
                                                  perlu_dicek=True, location="pihak yang disebut KONTRAKTOR",
                                                  catatan="Dari kalimat 'disebut KONTRAKTOR'; periksa nama."))
    if p2:
        d, no, t, m = p2
        k["contractor_name"].append(_kand(m.group(1).strip(), d, no, _potong(t, m.start(), m.end(), 0)[:200],
                                          location="pihak II kontrak"))
        sisa = m.group(2)
        mk = _P_KANTOR.search(sisa)
        if mk:
            k["contractor_office"].append(_kand(mk.group(1).strip(), d, no, mk.group(0), location="pihak II kontrak"))
        mw = _P_WAKIL.search(sisa)
        if mw:
            kutipan = mw.group(0)
            k["contractor_rep_name"].append(_kand(mw.group(1).strip(), d, no, kutipan, perlu_dicek=True,
                                                  location="pihak II kontrak"))
            k["contractor_rep_title"].append(_kand(mw.group(2).strip(), d, no, kutipan, perlu_dicek=True,
                                                   location="pihak II kontrak"))

    # --- perwakilan perusahaan: hanya dari amandemen sebelumnya/draf yang diunggah (bukan kontrak induk)
    induk_wakil = _wakil_perusahaan_induk(induk)
    h = _pertama(dasar, _P_WAKIL, "amandemen_sebelumnya")
    if h:
        d, no, t, m = h
        nama = m.group(1).strip()
        if _norm_nomor(nama) != induk_wakil:
            k["company_rep_name"].append(_kand(nama, d, no, _potong(t, m.start(), m.end()), perlu_dicek=True,
                                               location="amandemen sebelumnya"))
        k["company_rep_title"].append(_kand(m.group(2).strip(), d, no, _potong(t, m.start(), m.end()),
                                            perlu_dicek=True, location="amandemen sebelumnya"))
    for d in dasar:  # ND "Kepada" bila perihal = permohonan penandatanganan (keputusan pemilik)
        if d.get("peran") != "nota_dinas":
            continue
        for no, t in _halaman(d):
            perihal = _P_PERIHAL.search(t)
            kepada = _P_KEPADA.search(t)
            if not (perihal and kepada):
                continue
            isi = re.split(r"\b(?:Menindaklanjuti|Sehubungan|Dengan hormat)\b", perihal.group(1))[0]
            jabatan = _bersih_jabatan(kepada.group(1))
            if "penandatanganan" in isi.lower() and jabatan:
                k["company_rep_title"].append(_kand(jabatan, d, no, _potong(t, kepada.start(), kepada.end()),
                                                    peringkat=5, perlu_dicek=True,
                                                    location="baris Kepada Nota Dinas",
                                                    catatan="Jabatan dari baris Kepada Nota Dinas; periksa penandatangan."))

    # --- nilai dan SP3MK
    for d, no, t, m in _temu(induk, _P_NILAI_INDUK, "kontrak_induk"):
        nilai = _uang(m.group(1))
        if nilai:
            k["nilai_kontrak_induk"].append(_kand(nilai, d, no, _potong(t, m.start(), m.end()),
                                                  location="butir 3 kontrak induk"))
    if "nilai" in jenis:
        # hanya dokumen kesepakatan/final; surat permohonan/penawaran vendor bukan sumber nilai amandemen
        for d, no, t, m in _temu(dasar, _P_NILAI_BARU, *PERAN_NILAI_SAH):
            if _P_USULAN_VENDOR.search(m.group(0)):
                continue
            nilai = _uang(m.group(1))
            if nilai:
                k["nilai_pekerjaan_baru"].append(_kand(nilai, d, no, _potong(t, m.start(), m.end()), perlu_dicek=True))
        if not k["nilai_pekerjaan_baru"]:
            for d, no, t, m in _temu(dasar, _P_NILAI_TABEL, *PERAN_NILAI_SAH):
                if not _P_AMD_KATA.search(t[max(0, m.start() - 300): m.end()]):
                    continue
                angka = _P_RP_TABEL.findall(m.group(1))
                nilai = _uang(angka[2]) if len(angka) >= 3 else None
                if nilai:
                    k["nilai_pekerjaan_baru"].append(_kand(nilai, d, no, _potong(t, m.start(), m.end()),
                                                           perlu_dicek=True, location="tabel nilai kontrak",
                                                           catatan="Kolom ketiga tabel nilai kontrak; periksa."))
    for d, no, t, m in _temu(semua, _P_SP3MK_NOMOR):
        k["nomor_sp3mk"].append(_kand(re.sub(r"\s+", "", m.group(1)).rstrip(".,;"), d, no, _potong(t, m.start(), m.end())))
    for pola in (_P_SP3MK_TGL, _P_SP3MK_TGL_DEPAN):
        for d, no, t, m in _temu(semua, pola):
            k["tanggal_sp3mk"].append(_kand(_tgl(m.group(1)), d, no, _potong(t, m.start(), m.end())))
    for d, no, t, m in _temu(semua, _P_MULAI_TEKS):
        k["tanggal_mulai_pekerjaan"].append(_kand(_tgl(m.group(1) or m.group(2)), d, no,
                                                  _potong(t, m.start(), m.end()), location="tanggal dimulainya pekerjaan"))
    for d, no, t, m in _temu([x for x in dasar if x.get("peran") != "amandemen_sebelumnya"], _P_BERLAKU_AMD):
        k["tanggal_berlaku_amendemen"].append(_kand(_tgl(m.group(1)), d, no, _potong(t, m.start(), m.end()),
                                                    location="pernyataan berlaku amendemen"))

    # --- hari
    for d, no, t, m in _temu(dasar, _P_MPL_AWAL_DASAR):
        nilai, catatan, akhir = _int(m.group(1)), "", m.end()
        # Tabel tiga kolom "Kontrak Awal | Amendemen I | Kesepakatan Amendemen II": MPL sebelum amandemen ini ada
        # di kolom tengah (kondisi terakhir), bukan "Kontrak Awal".
        tengah = _P_KOLOM_TENGAH.search(t[max(0, m.start() - 400): m.start()])
        sesudah = _P_NILAI_HARI.match(t, m.end())
        if tengah and sesudah:
            nilai, akhir = _int(sesudah.group(1)), sesudah.end()
            catatan = f"kolom {tengah.group(1).strip()} (kondisi sebelum amandemen ini)"
        k["mpl_awal_hari"].append(_kand(nilai, d, no, _potong(t, m.start(), akhir), peringkat=-1,
                                        location="tabel perubahan", catatan=catatan))
        break
    for d, no, t, m in _temu(induk, _P_MPL_AWAL_INDUK, "kontrak_induk"):
        k["mpl_awal_hari"].append(_kand(_int(m.group(1)), d, no, _potong(t, m.start(), m.end()),
                                        location="Lampiran D kontrak induk"))
        break
    for d, no, t, m in _temu(dasar, _P_TAMBAHAN):
        k["tambahan_hari"].append(_kand(_int(m.group(1)), d, no, _potong(t, m.start(), m.end()),
                                        location="tabel perubahan"))
        break
    for d, no, t, m in _temu(dasar, _P_MPL_MENJADI):
        k["mpl_hari"].append(_kand(_int(m.group(1)), d, no, _potong(t, m.start(), m.end()),
                                   location="tabel perubahan"))
        break
    for d, no, t, m in _temu(dasar, _P_MPA_DASAR):
        k["mpa_hari"].append(_kand(_int(m.group(1)), d, no, _potong(t, m.start(), m.end()),
                                   location="tabel perubahan"))
        break
    if not k["mpa_hari"]:  # salinan amendemen sebelumnya memuat kondisi terakhir (bisa berubah: periksa)
        for d, no, t, m in _temu(dasar, _P_MPA_INDUK, "amandemen_sebelumnya"):
            k["mpa_hari"].append(_kand(_int(m.group(1)), d, no, _potong(t, m.start(), m.end()), perlu_dicek=True,
                                       location="amendemen sebelumnya",
                                       catatan="Dari amendemen sebelumnya; periksa apakah berubah."))
            break
    if not k["mpa_hari"]:  # MPA = MPP - MPL bila amendemen sebelumnya memuat keduanya
        for d in dasar:
            if d.get("peran") != "amandemen_sebelumnya":
                continue
            for no, t in _halaman(d):
                mp_, ml_ = _P_MPP_ADALAH.search(t), _P_MPL_ADALAH.search(t)
                if mp_ and ml_ and _int(mp_.group(1)) > _int(ml_.group(1)):
                    k["mpa_hari"].append(_kand(_int(mp_.group(1)) - _int(ml_.group(1)), d, no,
                                               _potong(t, mp_.start(), mp_.end()), metode="dihitung", perlu_dicek=True,
                                               location="amendemen sebelumnya",
                                               catatan=f"MPP {mp_.group(1)} - MPL {ml_.group(1)} (amendemen sebelumnya)"))
                    break
            if k["mpa_hari"]:
                break
    for d, no, t, m in _temu(dasar, _P_MPP_MENJADI):
        k["mpp_hari"].append(_kand(_int(m.group(1)), d, no, _potong(t, m.start(), m.end()), location="tabel perubahan"))
        break
    if not k["mpa_hari"]:
        for d, no, t, m in _temu(induk, _P_MPA_INDUK, "kontrak_induk"):
            k["mpa_hari"].append(_kand(_int(m.group(1)), d, no, _potong(t, m.start(), m.end()),
                                       location="Lampiran D kontrak induk"))
            break
    for d, no, t, m in _temu(induk, _P_MP, "kontrak_induk"):
        n = _int(m.group(1))
        bulan = m.group(2).upper() == "BULAN"
        k["masa_pemeliharaan_hari"].append(_kand(
            n * 30 if bulan else n, d, no, _potong(t, m.start(), m.end()), location="Lampiran D kontrak induk",
            metode="regex", catatan=f"{n} bulan x 30 hari" if bulan else ""))
        break
    if not k["masa_pemeliharaan_hari"]:
        for d, no, t, m in _temu(induk + [x for x in dasar if x.get("peran") == "amandemen_sebelumnya"], _P_MP_BULAN):
            n = _int(m.group(1))
            k["masa_pemeliharaan_hari"].append(_kand(
                n * 30, d, no, _potong(t, m.start(), m.end()), metode="dihitung", perlu_dicek=True,
                location="masa berlaku setelah MPP", catatan=f"{n} bulan x 30 hari; masa setelah MPP diasumsikan MP."))
            break
    for d, no, t, m in _temu(induk + [x for x in dasar if x.get("peran") == "amandemen_sebelumnya"], _P_DURASI):
        k["durasi_kontrak_hari"].append(_kand(_int(m.group(1)), d, no, _potong(t, m.start(), m.end()),
                                              location="jangka waktu kontrak"))
        break

    # --- dasar dokumen dan huruf
    ref = k["contract_ref"][0]["value"] if k["contract_ref"] else None
    butir = _butir_dasar(dasar, ref)
    if butir:
        d, no, _ = butir[0]
        k["dasar_dokumen"].append(_kand([teks for _, _, teks in butir], d, no,
                                        " | ".join(teks for _, _, teks in butir)[:300],
                                        location="butir berhuruf Nota Dinas"))
    terakhir = _huruf_terakhir(list(induk) + [d for d in dasar if d.get("peran") == "amandemen_sebelumnya"])
    if terakhir and terakhir[0] < "z":
        huruf, d, no, kutipan = terakhir
        k["huruf_awal_dasar"].append(_kand(chr(ord(huruf) + 1), d, no, kutipan, location="daftar dokumen pengadaan",
                                           catatan=f"huruf terakhir daftar sebelumnya: {huruf}"))

    # --- lingkup
    if "lingkup" in jenis:
        for d, no, t, m in _temu(dasar, _P_LINGKUP):
            k["lingkup_pekerjaan"].append(_kand(m.group(1).strip(), d, no, _potong(t, m.start(), m.end())))
            break
        for d, no, t, m in _temu(dasar, _P_TAMBAHAN_KERJA):
            k["tambahan_pekerjaan"].append(_kand(m.group(1).strip(), d, no, _potong(t, m.start(), m.end())))
            break
        rincian = lingkup.ekstrak_scope_items(dasar)
        if rincian:
            hal = rincian["halaman"][0] if rincian["halaman"] else None
            k["scope_items"].append(_kand(rincian["nilai"], {"filename": rincian["sumber"], "peran": None}, hal,
                                          location="tabel pekerjaan tambah", metode="tabel", perlu_dicek=True,
                                          catatan="Usulan lingkup dari dokumen kontraktor; mohon ditinjau."))
            if not k["tambahan_pekerjaan"]:
                ringkas = lingkup.ringkas_judul(rincian["nilai"])
                if ringkas:
                    k["tambahan_pekerjaan"].append(_kand(
                        ringkas, {"filename": rincian["sumber"], "peran": None}, hal,
                        location="judul bagian pekerjaan tambah", metode="tabel", perlu_dicek=True))
    return k


def _pilih(spec_key: str, kandidat: dict, dokumen: list[dict]) -> dict:
    return engine.gabung_kandidat(_SPEC[spec_key], kandidat.get(spec_key, []), dokumen, PERINGKAT_PERAN_AMANDEMEN)


def _ke_date(nilai) -> date | None:
    return pages.parse_tanggal_id(str(nilai)) if nilai else None


def _tambah_hitungan(kand: dict, induk: list[dict], dokumen: list[dict]) -> dict:
    """Tanggal mulai, turunan tambahan_hari/mpl_hari, hari pemeliharaan, dan enam field waktu §8."""
    # tanggal mulai pekerjaan: SP3MK bila ada, selain itu tanggal kontrak bila induk memuat istilahnya
    tgl_sp3mk = _pilih("tanggal_sp3mk", kand, dokumen)
    contract_date = _pilih("contract_date", kand, dokumen)
    h_mulai = _pertama(induk, _P_TGL_MULAI, "kontrak_induk")
    if tgl_sp3mk["status"] != STATUS_KOSONG and _ke_date(tgl_sp3mk["value"]):
        kand["tanggal_mulai_pekerjaan"].append({
            "value": tgl_sp3mk["value"], "filename": tgl_sp3mk["source"]["filename"],
            "halaman": tgl_sp3mk["source"]["halaman"], "kutipan": tgl_sp3mk["source"]["kutipan"],
            "location": "SP3MK", "metode": "dihitung", "catatan": "Sama dengan tanggal SP3MK."})
    elif contract_date["status"] != STATUS_KOSONG and h_mulai:
        d, no, t, m = h_mulai
        kand["tanggal_mulai_pekerjaan"].append(_kand(
            contract_date["value"], d, no, _potong(t, m.start(), m.end()), metode="dihitung",
            location="Lampiran D kontrak induk",
            catatan="Tanggal dimulainya pekerjaan = tanggal kontrak (Lampiran D butir 2)."))

    # turunan hari
    awal = _pilih("mpl_awal_hari", kand, dokumen)["value"]
    mpl_dok = kand["mpl_hari"][0]["value"] if kand["mpl_hari"] else None
    if not kand["tambahan_hari"] and awal is not None and mpl_dok is not None and mpl_dok >= awal:
        kand["tambahan_hari"].append({"value": mpl_dok - awal, "filename": "", "halaman": None, "kutipan": "",
                                      "location": "perhitungan", "metode": "dihitung", "peringkat": 5,
                                      "catatan": f"MPL {mpl_dok} - MPL awal {awal}"})
    tambah = _pilih("tambahan_hari", kand, dokumen)["value"]
    mp = _pilih("masa_pemeliharaan_hari", kand, dokumen)["value"]
    if mp is not None and mp % 30 == 0:
        kand["durasi_bulan_pemeliharaan"].append({
            "value": mp // 30, "filename": "", "halaman": None, "kutipan": "", "location": "perhitungan",
            "metode": "dihitung", "catatan": f"Masa pemeliharaan {mp} hari / 30"})

    mulai = _ke_date(_pilih("tanggal_mulai_pekerjaan", kand, dokumen)["value"])
    mpa = _pilih("mpa_hari", kand, dokumen)["value"]
    durasi = _pilih("durasi_kontrak_hari", kand, dokumen)["value"]
    if awal is None or tambah is None:
        return kand
    try:
        h = waktu.hitung_waktu(mulai or date(2000, 1, 1), awal, tambah, mpa or 0, mp or 0, durasi or 0)
    except ValueError:
        return kand
    mulai_txt = pages.format_tanggal_id(mulai) if mulai else ""
    layak = {
        "mpl_hari": (True, f"MPL awal {awal} + tambahan {tambah}"),
        "mpp_hari": (mpa is not None, f"MPL {h['mpl_hari']} + MPA {mpa}"),
        "mpl_tanggal": (mulai is not None, f"tanggal mulai {mulai_txt} + MPL {h['mpl_hari']} - 1"),
        "mpa_tanggal": (mulai is not None and mpa is not None, f"tanggal akhir MPL + MPA {mpa} hari"),
        "tanggal_berlaku_amendemen": (mulai is not None, f"tanggal mulai {mulai_txt} + MPL awal {awal} hari"),
        "tanggal_akhir_kontrak": (None not in (mulai, mpa, mp, durasi),
                                  f"tanggal mulai {mulai_txt} + (MPP {h['mpp_hari']} + MP {mp} + durasi {durasi}) - 1"),
    }
    for key, (ada, catatan) in layak.items():
        if not ada:
            continue
        hit = {"value": h[key], "filename": "", "halaman": None, "kutipan": "", "location": "perhitungan §8",
               "metode": "dihitung", "peringkat": -1, "catatan": catatan}
        dok_k = kand[key]
        tipe = _SPEC[key].tipe
        sama = [c for c in dok_k if verify.sama(tipe, c["value"], h[key])]
        kand[key] = sama if dok_k and len(sama) == len(dok_k) else [hit] + dok_k
    return kand


# ---------------------------------------------------------------------------
# Hasil akhir
# ---------------------------------------------------------------------------

def _nilai_konteks(spec: FieldSpec, hasil: dict):
    nilai = hasil.get("value")
    if nilai in (None, "", []):
        if spec.tipe == "daftar":
            return []
        return "" if spec.tipe in ("teks", "tanggal", "enum") else None
    return nilai


def _rentang(nomor: list[int]) -> list[tuple[int, int]]:
    hasil: list[tuple[int, int]] = []
    for n in sorted(nomor):
        if hasil and n == hasil[-1][1] + 1:
            hasil[-1] = (hasil[-1][0], n)
        else:
            hasil.append((n, n))
    return hasil


def _isu_dokumen(dokumen: list[dict]) -> list[str]:
    isu = []
    for d in dokumen:
        if d.get("skip_reason") and not d.get("halaman_scan"):
            isu.append(f"{d['filename']} tidak dapat dibaca: {d['skip_reason']}")
            continue
        for a, b in _rentang([n for n in d.get("halaman_scan") or [] if n]):
            rentang = f"halaman {a}" if a == b else f"halaman {a}–{b}"
            isu.append(f"{d['filename']} {rentang} berupa scan; perlu dibaca manual.")
        for a, b in _rentang([n for n in d.get("halaman_ocr") or [] if n]):
            rentang = f"halaman {a}" if a == b else f"halaman {a}–{b}"
            isu.append(f"{d['filename']} {rentang} dibaca dengan OCR; mohon dicek.")
    return isu


def _lapor(progres, teks: str, pct: float) -> None:
    if progres:
        progres(teks, pct)


def autofill_amandemen(kontrak_record: dict | None, kontrak_file: tuple[str, bytes] | None,
                       dasar_files: list[tuple[str, bytes]], *, jumlah_amandemen_arsip: int = 0,
                       pakai_llm: bool = True, progres=None) -> dict:
    """Skema kontrak §9.2 bagian hasil job. `progres(teks, persen)` opsional untuk pelaporan job."""
    _lapor(progres, "Membaca dokumen", 10)
    induk: list[dict] = []
    if kontrak_file and kontrak_file[1]:
        induk.append(_siapkan(kontrak_file[0], kontrak_file[1], "kontrak_induk"))
    elif kontrak_record and kontrak_record.get("docx"):
        induk.append(_siapkan(kontrak_record.get("contract_filename") or "kontrak-induk.docx",
                              bytes(kontrak_record["docx"]), "kontrak_induk"))
    dasar = [_siapkan(nama, raw) for nama, raw in (dasar_files or [])]
    dokumen = induk + dasar

    _lapor(progres, "Mengekstrak field", 40)
    jenis = deteksi_jenis(dasar)
    info_tingkat = _info_tingkat(induk, dasar, jumlah_amandemen_arsip)
    kand = _kumpulkan(induk, dasar, jenis["nilai"], info_tingkat, jumlah_amandemen_arsip)
    if jenis["nilai"]:
        s = jenis["sumber"]
        kand["jenis_amandemen"].append({
            "value": list(jenis["nilai"]), "filename": s["filename"] or "", "halaman": s["halaman"],
            "kutipan": s["kutipan"], "location": "deteksi jenis", "metode": "regex"})
    if info_tingkat["bisa_otomatis"]:
        kand["amendment_level"].append({
            "value": info_tingkat["label"], "filename": info_tingkat["filename"], "halaman": info_tingkat["halaman"],
            "kutipan": info_tingkat["kutipan"], "location": "deteksi tingkat", "metode": "dihitung",
            "catatan": info_tingkat["sumber"]})
    kand = _tambah_hitungan(kand, induk, dokumen)
    dasar_hasil = _pilih("dasar_dokumen", kand, dokumen)
    if dasar_hasil["status"] != STATUS_KOSONG:
        huruf = _pilih("huruf_awal_dasar", kand, dokumen)["value"] or "a"
        kand["dokumen_pengadaan"].append({
            "value": [f"{chr(ord(huruf) + i)}. {item}" for i, item in enumerate(dasar_hasil["value"])
                      if ord(huruf) + i <= ord("z")],
            "filename": "", "halaman": None, "kutipan": "", "location": "perhitungan", "metode": "dihitung",
            "catatan": f"Dasar dokumen dengan awalan huruf mulai {huruf}."})

    # LLM hanya untuk field yang relevan dengan jenis amandemen (§7)
    gated = {"nilai_pekerjaan_baru": "nilai", "lingkup_pekerjaan": "lingkup", "tambahan_pekerjaan": "lingkup",
             "scope_items": "lingkup"}
    specs = tuple(dataclasses.replace(s, llm_boleh=False) if gated.get(s.key) and gated[s.key] not in jenis["nilai"]
                  else s for s in AMANDEMEN_SPECS)
    _lapor(progres, "Melengkapi dengan AI", 70)
    konteks = "Amandemen kontrak pengadaan. Jenis: " + (", ".join(jenis["nilai"]) or "belum diketahui") + "."
    hasil = engine.ekstrak(list(specs), dokumen, kand, pakai_llm=pakai_llm,
                           peringkat_peran=PERINGKAT_PERAN_AMANDEMEN, konteks=konteks)
    fields = hasil["fields"]

    # larangan §7.1: nama perwakilan perusahaan tidak boleh sama dengan penandatangan kontrak induk
    induk_wakil = _wakil_perusahaan_induk(induk)
    nama_perusahaan = fields["company_rep_name"]
    if induk_wakil and nama_perusahaan["status"] != STATUS_KOSONG and _norm_nomor(nama_perusahaan["value"]) == induk_wakil:
        fields["company_rep_name"] = hasil_kosong(_SPEC["company_rep_name"])

    _lapor(progres, "Menyusun hasil", 90)
    context = {s.key: _nilai_konteks(s, fields[s.key]) for s in AMANDEMEN_SPECS
               if s.key not in ("nilai_kontrak_induk",)}
    jenis_nilai = fields["jenis_amandemen"]["value"] or []
    peringatan = PERINGATAN_NILAI if "nilai" in jenis_nilai else None
    isu = list(hasil["issues"]) + _isu_dokumen(dokumen)
    return {
        "status": "success",
        "context": context,
        "field_status": fields,
        "jenis_amandemen": jenis,
        "amendment_level": {k: info_tingkat[k] for k in ("tingkat", "label", "sumber", "bisa_otomatis")},
        "dokumen": [{"filename": d["filename"], "peran": d["peran"],
                     "halaman": len(d["halaman"]),
                     "halaman_scan": list(d.get("halaman_scan") or []),
                     "halaman_ocr": list(d.get("halaman_ocr") or []),
                     "terbaca": not d.get("skip_reason"), "skip_reason": d.get("skip_reason")}
                    for d in dokumen],
        "issues": isu,
        "peringatan": peringatan,
        "llm": hasil["llm"],
    }
