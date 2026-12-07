"""Isi otomatis field Tender dari paket dokumen (kontrak-02 §5.8, §6).

Alur: hasil `dp3_fields` lama -> kandidat berperingkat, ditambah kandidat baru (nomor tender terhitung, MPA,
centang golongan usaha, jabatan pejabat/pengawas berlabel) -> `engine.ekstrak` (gabung + celah LLM terverifikasi).
Pejabat, pengawas, nomor tender, jadwal, dan pemasukan tidak pernah diisi LLM.
"""
from __future__ import annotations

import dataclasses
import re

from tools.extract import engine
from tools.extract.schema import FieldSpec

_KR = "keuntungan dan risiko"

TENDER_SPECS: tuple = (
    FieldSpec("nama_pengadaan", "Nama Pengadaan", "teks", "Judul atau nama pekerjaan pengadaan.", llm_boleh=True,
              kata_kunci=("judul pekerjaan", "nama pekerjaan", "perihal")),
    FieldSpec("resiko_csms", "Risiko CSMS", "enum", "Kategori risiko pekerjaan aspek CSMS/HSSE.",
              enum=("Tinggi", "Sedang", "Rendah"), llm_boleh=True,
              kata_kunci=("csms", "resiko pekerjaan", "risiko pekerjaan")),
    FieldSpec("golongan_usaha", "Golongan Usaha", "enum", "Golongan usaha penyedia yang disyaratkan.",
              enum=("Kecil", "Menengah", "Besar"), llm_boleh=True, kata_kunci=("golongan usaha",)),
    FieldSpec("prime_cost", "HPS Prime Cost", "uang", "Nilai HPS komponen prime cost (rupiah).", llm_boleh=True,
              kata_kunci=("prime cost", "sub total", "hps")),
    FieldSpec("total_dengan_kr", "Total HPS dengan K&R", "uang",
              "Total HPS termasuk keuntungan dan risiko (rupiah), memakai pembulatan resmi bila ada.",
              llm_boleh=True, kata_kunci=("pembulatan", "k&r", _KR, "total hps")),
    FieldSpec("tkdn_minimal", "TKDN Minimal", "persen", "Persentase minimal TKDN yang disyaratkan.",
              llm_boleh=True, kata_kunci=("tkdn",)),
    FieldSpec("metode_pemenuhan", "Metode Pemenuhan", "teks", "Mekanisme pemilihan penyedia (mis. tender terbatas).",
              llm_boleh=True, kata_kunci=("mekanisme pemilihan", "metode pemilihan", "metode pemenuhan")),
    FieldSpec("jenis_kontrak", "Jenis Kontrak", "teks", "Jenis kontrak pengadaan.", llm_boleh=True,
              kata_kunci=("jenis kontrak",)),
    FieldSpec("jangka_waktu_hari", "Jangka Waktu (hari)", "hari",
              "Masa penyelesaian lingkup pekerjaan (MPL) dalam hari kalender.", llm_boleh=True,
              kata_kunci=("mpl", "masa penyelesaian lingkup", "lama pekerjaan", "jangka waktu")),
    FieldSpec("mpa_hari", "MPA (hari)", "hari", "Masa pelaksanaan administrasi kontrak (MPA) dalam hari kalender.",
              llm_boleh=True, kata_kunci=("mpa", "administrasi kontrak")),
    FieldSpec("nomor_tender", "Nomor Dokumen Tender", "teks", "Dihitung dari pola nomor project request.",
              kata_kunci=("project request",)),
    FieldSpec("pejabat_berwenang", "Pejabat Berwenang (jabatan)", "teks", "Jabatan pejabat berwenang.",
              kata_kunci=("pejabat berwenang",)),
    FieldSpec("pengawas_pekerjaan", "Pengawas Pekerjaan (jabatan)", "teks", "Jabatan pengawas pekerjaan.",
              kata_kunci=("pengawas pekerjaan", "direksi pekerjaan")),
    FieldSpec("pejabat_procurement_nama", "Nama Pejabat Procurement", "teks", "Nama pejabat procurement.",
              kata_kunci=("pejabat procurement",)),
    FieldSpec("pejabat_procurement_jabatan", "Jabatan Pejabat Procurement", "teks", "Jabatan pejabat procurement.",
              kata_kunci=("pejabat procurement",)),
    FieldSpec("tanggal", "Tanggal Dokumen Tender", "teks", "Tanggal dokumen tender (diisi pengguna).",
              sumber_mungkin=False),
    FieldSpec("prebid_tanggal", "Tanggal Pre-Bid", "teks", "Jadwal pre-bid (diisi pengguna).", sumber_mungkin=False),
    FieldSpec("prebid_waktu", "Waktu Pre-Bid", "teks", "Jadwal pre-bid (diisi pengguna).", sumber_mungkin=False),
    FieldSpec("prebid_tempat", "Tempat Pre-Bid", "teks", "Jadwal pre-bid (diisi pengguna).", sumber_mungkin=False),
    FieldSpec("pemasukan_mulai", "Pemasukan Penawaran Mulai", "teks", "Periode pemasukan (diisi pengguna).",
              sumber_mungkin=False),
    FieldSpec("pemasukan_selesai", "Pemasukan Penawaran Selesai", "teks", "Periode pemasukan (diisi pengguna).",
              sumber_mungkin=False),
)
PERINGKAT_PERAN_TENDER = {"rks": 0, "nr": 1, "oe": 2, "boq": 3, "risk": 4, "form": 5, "other": 6}

_SPEC = {s.key: s for s in TENDER_SPECS}
_PERAN_TERBACA = ("rks", "nr", "oe", "boq", "risk", "form", "other")
_SIMBOL_CENTANG = "✔✓√☑"


# ---------------------------------------------------------------------------
# Util
# ---------------------------------------------------------------------------

def _rata(teks: str) -> str:
    return re.sub(r"\s+", " ", (teks or "").replace("\xa0", " ").replace("|", " ")).strip()


def _peran(dok: dict) -> str:
    return dok.get("peran") or dok.get("role") or "other"


def _halaman_dok(dok: dict):
    """(no, teks_rata) untuk halaman yang punya teks."""
    for h in dok.get("halaman") or []:
        if h.get("scan"):
            continue
        teks = _rata(h.get("teks") or "")
        if teks:
            yield h.get("no"), teks


def _kandidat(value, dok_atau_nama, *, halaman=None, kutipan="", location="", metode="regex", peringkat=0,
              perlu_dicek=False, catatan="", peran=None) -> dict:
    filename = dok_atau_nama.get("filename") if isinstance(dok_atau_nama, dict) else dok_atau_nama
    if peran is None and isinstance(dok_atau_nama, dict):
        peran = _peran(dok_atau_nama)
    return {"value": value, "filename": filename or "", "halaman": halaman, "kutipan": (kutipan or "")[:300],
            "location": location, "metode": metode, "peringkat": peringkat, "perlu_dicek": perlu_dicek,
            "catatan": catatan, "peran": peran}


def _potong(teks: str, awal: int, akhir: int, sisi: int = 60) -> str:
    return teks[max(0, awal - sisi): min(len(teks), akhir + sisi)].strip()


def _cari(dokumen: list[dict], perans: tuple, pola: re.Pattern, grup: int = 1):
    """Hasil (dok, no, match, teks) untuk setiap kecocokan pada dokumen berperan tertentu."""
    for dok in dokumen:
        if _peran(dok) not in perans or dok.get("skip_reason"):
            continue
        for no, teks in _halaman_dok(dok):
            for m in pola.finditer(teks):
                yield dok, no, m, teks


# ---------------------------------------------------------------------------
# Kandidat baru
# ---------------------------------------------------------------------------

_POLA_PR_TEKS = re.compile(r"No\.?\s*Project\s*Request\s*:?\s*(\d{6})\b", re.I)
_POLA_PR_NAMA = re.compile(r"\[(\d{6})\]")
_POLA_NOMOR_NR = re.compile(r"\bNR\s*-\s*\d+\s*/\s*(P[A-Z]{2}\d{6})\s*/\s*(\d{4})\s*-\s*S\d\b")
_POLA_HARI_TANGGAL = re.compile(r"Hari\s*/\s*Tanggal\s*:?\s*(?:[A-Za-z]+\s*/\s*)?\d{1,2}\s+[A-Za-z]+\s+(\d{4})")


def nomor_tender_usulan(dokumen: list[dict]) -> dict | None:
    """Kandidat metode 'dihitung' berpola {PR}/DT/{unit}/{tahun}-S7 (§6.1), atau None."""
    for dok in dokumen:
        if _peran(dok) != "nr" or dok.get("skip_reason"):
            continue
        halaman = list(_halaman_dok(dok))
        semua = " ".join(t for _, t in halaman)
        pr = None
        m_pr = _POLA_PR_NAMA.search(dok.get("filename") or "")
        if m_pr:
            pr = m_pr.group(1)
        else:
            m_pr = _POLA_PR_TEKS.search(semua)
            if m_pr:
                pr = m_pr.group(1)
        m_no = _POLA_NOMOR_NR.search(semua)
        if not pr or not m_no:
            continue
        unit = m_no.group(1)
        m_tgl = _POLA_HARI_TANGGAL.search(semua)
        tahun = m_tgl.group(1) if m_tgl else m_no.group(2)
        if not tahun and dok.get("tanggal_dokumen"):
            tahun = str(dok["tanggal_dokumen"].year)
        if not tahun:
            continue
        no_hal = next((no for no, t in halaman if m_no.group(0) in t), None)
        return _kandidat(f"{pr}/DT/{unit}/{tahun}-S7", dok, halaman=no_hal, kutipan=m_no.group(0),
                         location="nomor dokumen NR Pratender dan No. Project Request", metode="dihitung",
                         perlu_dicek=True,
                         catatan="Disusun dari pola {No. Project Request}/DT/{kode unit}/{tahun}-S7; mohon dicek.")
    return None


def golongan_dari_centang(teks: str) -> dict | None:
    """Kandidat metode 'regex' dari centang NR (§6.2), atau None bila ambigu."""
    flat = _rata(teks)
    simbol = re.escape(_SIMBOL_CENTANG)
    for lab in re.finditer(r"Golongan\s+Usaha\s*:?", flat, re.I):
        jendela = flat[lab.end(): lab.end() + 400]
        dipilih = []
        for m in re.finditer(rf"[{simbol}]\s*(Kecil|Menengah|Besar|Tanpa\s+Golongan)\b", jendela, re.I):
            nama = re.sub(r"\s+", " ", m.group(1)).title()
            if nama not in dipilih:
                dipilih.append(nama)
        if not dipilih:
            continue
        pilihan = [n for n in dipilih if n in ("Kecil", "Menengah", "Besar")]
        if len(pilihan) == 1:
            m = re.search(rf"[{simbol}]\s*{pilihan[0]}\b", jendela, re.I)
            return {"value": pilihan[0], "kutipan": _potong(flat, lab.start(), lab.end() + 400)[:300],
                    "metode": "regex"}
        return None
    return None


def _kandidat_golongan(dokumen: list[dict]) -> list[dict]:
    hasil = []
    # NR DOCX (sel tabel) diperiksa lebih dulu daripada PDF.
    urut = sorted((d for d in dokumen if _peran(d) == "nr" and not d.get("skip_reason")),
                  key=lambda d: 0 if d.get("format") == "docx" else 1)
    for dok in urut:
        for no, teks in _halaman_dok(dok):
            k = golongan_dari_centang(teks)
            if k:
                hasil.append(_kandidat(k["value"], dok, halaman=no, kutipan=k["kutipan"],
                                       location="NR Pratender, butir Golongan Usaha (centang)"))
                break
    return hasil


_POLA_MPA = re.compile(r"\(\s*MPA\s*\)\s*(?:\(\s*jika\s+ada\s*\)\s*)?:?\s*(\d{1,4})\s*Hari", re.I)


def _kandidat_mpa(dokumen: list[dict]) -> list[dict]:
    hasil = []
    for dok, no, m, teks in _cari(dokumen, ("nr", "rks", "risk"), _POLA_MPA):
        hasil.append(_kandidat(int(m.group(1)), dok, halaman=no, kutipan=_potong(teks, m.start(), m.end()),
                               location="butir Masa Pelaksanaan Administrasi (MPA)"))
    return hasil


_LABEL_AKHIR_BUTIR = r"(?=\s+\d{1,2}\.\s+[A-Z]|\s*$)"
_POLA_BERWENANG_NR = re.compile(
    r"Pejabat\s+Berwenang\s+Penandatangan\s+Kontrak\s*:?\s*Nama\s+Jabatan\s*:?\s*(?!Keterangan|Nama\b)"
    r"(?P<v>[^:]{3,100}?)\s+(?=Keterangan\s*:)", re.I)
_POLA_PENGAWAS_NR = re.compile(
    r"Nama\s+Jabatan\s+Pengawas\s+Pekerjaan\s*:?\s*(?!Keterangan|Nama\b)"
    r"(?P<v>[^:]{3,100}?)\s+(?=Nama\s+Jabatan\s+Pengawas\s+Lapangan|Keterangan\s*:)", re.I)
_POLA_BERWENANG_RKS = re.compile(r"\d{1,2}\.\s*Pejabat\s+Berwenang\s*:\s*(?P<v>[^:]{3,100}?)" + _LABEL_AKHIR_BUTIR, re.I)
_POLA_PENGAWAS_RKS = re.compile(r"Direksi\s+Pekerjaan\s*\(\s*Jabatan\s*\)\s*:\s*(?P<v>[^:]{3,100}?)"
                                + _LABEL_AKHIR_BUTIR, re.I)


def _bersih_jabatan(v: str) -> str:
    return v.strip(" :;,-–\"“”").strip()


def _kandidat_jabatan(dokumen: list[dict]) -> dict[str, list[dict]]:
    hasil: dict[str, list[dict]] = {"pejabat_berwenang": [], "pengawas_pekerjaan": []}
    plan = (("pejabat_berwenang", _POLA_BERWENANG_NR, ("nr",), "NR Pratender, butir Pejabat Berwenang"),
            ("pengawas_pekerjaan", _POLA_PENGAWAS_NR, ("nr",), "NR Pratender, butir Pengawas Pekerjaan"),
            ("pejabat_berwenang", _POLA_BERWENANG_RKS, ("rks",), "RKS, butir Pejabat Berwenang"),
            ("pengawas_pekerjaan", _POLA_PENGAWAS_RKS, ("rks",), "RKS, butir Direksi Pekerjaan (Jabatan)"))
    for key, pola, perans, lokasi in plan:
        for dok, no, m, teks in _cari(dokumen, perans, pola):
            nilai = _bersih_jabatan(m.group("v"))
            if len(nilai) < 3 or re.search(r"\b(?:adalah|harus|wajib|sesuai|dapat|akan)\b", nilai, re.I):
                continue
            hasil[key].append(_kandidat(nilai, dok, halaman=no, kutipan=_potong(teks, m.start(), m.end()),
                                        location=lokasi))
    return hasil


def _kandidat_officials(officials: dict | None) -> dict[str, list[dict]]:
    """Jabatan/nama dari hasil `extract_officials` RKS (label eksplisit saja)."""
    peta = {("authorized_officer", "position"): "pejabat_berwenang",
            ("work_supervisor", "position"): "pengawas_pekerjaan",
            ("procurement", "name"): "pejabat_procurement_nama",
            ("procurement", "position"): "pejabat_procurement_jabatan"}
    hasil: dict[str, list[dict]] = {k: [] for k in peta.values()}
    for role, data in (officials or {}).items():
        for c in (data or {}).get("candidates", []) if isinstance(data, dict) else []:
            key = peta.get((role, c.get("field")))
            nilai = str(c.get("value") or "").strip(" :;,-")
            src = c.get("source") or {}
            if not key or not nilai:
                continue
            lok = str(src.get("location") or "")
            m = re.match(r"halaman (\d+)", lok)
            hasil[key].append(_kandidat(nilai, src.get("filename") or "", halaman=int(m.group(1)) if m else None,
                                        kutipan=str(src.get("quote") or "")[:300], location=lok or "RKS",
                                        peran="rks"))
    return hasil


# ---------------------------------------------------------------------------
# Hasil lama dp3_fields -> kandidat
# ---------------------------------------------------------------------------

_GOL = {"kecil": "Kecil", "menengah": "Menengah", "besar": "Besar"}


def _nilai_enum_golongan(value) -> str | None:
    kata = [v for k, v in _GOL.items() if re.search(rf"\b{k}\b", str(value), re.I)]
    if len(kata) == 1 and not re.search(r"non|tanpa|mikro", str(value), re.I):
        return kata[0]
    return None


def _cari_kutipan_nilai(value, tipe: str, dokumen: list[dict], filename: str):
    """(halaman, kutipan) untuk nilai hasil pola lama; (None, "") bila tidak ketemu."""
    if value in (None, ""):
        return None, ""
    if tipe in ("teks", "enum"):
        pola = re.compile(re.escape(_rata(str(value))[:80]), re.I)
    elif tipe == "hari":
        pola = re.compile(rf"\b{int(float(value))}\s*(?:\(.{{0,40}}?\)\s*)?Hari", re.I)
    elif tipe == "persen":
        angka = f"{float(value):g}".replace(".", r"[.,]")
        pola = re.compile(rf"\b{angka}\d*\s*%", re.I)
    else:
        bulat = f"{int(round(float(value))):,}".replace(",", ".")
        pola = re.compile(re.escape(bulat))
    for dok in dokumen:
        if dok.get("filename") != filename:
            continue
        for no, teks in _halaman_dok(dok):
            m = pola.search(teks)
            if m:
                return no, _potong(teks, m.start(), m.end())
    return None, ""


def _kandidat_lama(key: str, dp3_fields: dict, dokumen: list[dict]) -> list[dict]:
    entri = (dp3_fields or {}).get(key)
    if not entri:
        return []
    spec = _SPEC[key]
    rantai = [{"value": entri.get("value"), "source": entri.get("source") or {}}] + list(entri.get("alternatives") or [])
    hasil = []
    for urut, c in enumerate(rantai):
        value, src = c.get("value"), c.get("source") or {}
        if key == "golongan_usaha":
            value = _nilai_enum_golongan(value)
        if value in (None, ""):
            continue
        method = str(src.get("method") or "")
        lokasi = str(src.get("location") or "")
        if method == "eksplisit":
            metode = "tabel"
        elif method.startswith("dihitung"):
            metode = "dihitung"
        else:
            metode = "regex"
        m_hal = re.match(r"halaman (\d+)", lokasi)
        halaman = int(m_hal.group(1)) if m_hal else None
        kutipan = ""
        if metode == "regex":
            h2, kutipan = _cari_kutipan_nilai(value, spec.tipe, dokumen, src.get("filename") or "")
            halaman = halaman or h2
            kutipan = kutipan or str(src.get("label") or "") or lokasi
        k = _kandidat(value, src.get("filename") or "", halaman=halaman, kutipan=kutipan, location=lokasi,
                      metode=metode, peringkat=urut,
                      catatan=method if metode == "dihitung" else "")
        k["method"] = method if method else None
        hasil.append(k)
    return hasil


def kandidat_tender(dokumen: list[dict], dp3_fields: dict, officials: dict | None) -> dict[str, list[dict]]:
    """Ubah hasil dp3_fields lama (+ alternatives) menjadi kandidat berperingkat, dan tambah kandidat
    baru: nomor_tender (§6.1), mpa_hari, golongan_usaha (centang §6.2), pejabat_berwenang/pengawas_pekerjaan
    (jabatan, regex berlabel NR + officials RKS)."""
    kand: dict[str, list[dict]] = {s.key: [] for s in TENDER_SPECS}
    for key in ("nama_pengadaan", "resiko_csms", "golongan_usaha", "prime_cost", "total_dengan_kr", "tkdn_minimal",
                "metode_pemenuhan", "jenis_kontrak", "jangka_waktu_hari"):
        kand[key].extend(_kandidat_lama(key, dp3_fields, dokumen))
    kand["golongan_usaha"].extend(_kandidat_golongan(dokumen))
    nomor = nomor_tender_usulan(dokumen)
    if nomor:
        kand["nomor_tender"].append(nomor)
    kand["mpa_hari"].extend(_kandidat_mpa(dokumen))
    extra = (dp3_fields or {}).get("_extra") or {}
    if extra.get("mpa_hari") is not None and extra.get("mpa_sumber"):
        s = extra["mpa_sumber"]
        kand["mpa_hari"].append(_kandidat(int(extra["mpa_hari"]), s.get("filename") or "",
                                          kutipan=str(extra.get("mpa_kutipan") or s.get("location") or ""),
                                          location=str(s.get("location") or "")))
    for key, daftar in _kandidat_jabatan(dokumen).items():
        kand[key].extend(daftar)
    for key, daftar in _kandidat_officials(officials).items():
        kand[key].extend(daftar)
    return kand


def autofill_tender(docs: list[dict], dp3_fields: dict, officials: dict | None,
                    *, pakai_llm: bool = True, sudah_ada: set | frozenset | None = None) -> dict:
    """{"field_status": {key: hasil §3.2 untuk SEMUA key TENDER_SPECS}, "issues": [...], "llm": {...}}

    `sudah_ada`: key yang nilainya sudah diberikan pengguna; tidak dikirim ke LLM."""
    docs = list(docs or [])
    sudah_ada = set(sudah_ada or ())
    specs = tuple(dataclasses.replace(s, llm_boleh=False) if s.key in sudah_ada else s for s in TENDER_SPECS)
    kand = kandidat_tender(docs, dp3_fields or {}, officials)
    hasil = engine.ekstrak(list(specs), docs, kand, pakai_llm=pakai_llm,
                           peringkat_peran=PERINGKAT_PERAN_TENDER,
                           konteks="Paket dokumen pendukung pemilihan pengadaan (RKS, Notulen Pratender, OE, BoQ).")
    return {"field_status": hasil["fields"], "issues": hasil["issues"], "llm": hasil["llm"]}


__all__ = ["FieldSpec", "TENDER_SPECS", "PERINGKAT_PERAN_TENDER", "kandidat_tender", "autofill_tender",
           "nomor_tender_usulan", "golongan_dari_centang"]
