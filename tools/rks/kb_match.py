"""Pencocokan judul dengan knowledge base RKS (kontrak-01 §4, §5.2, §6.1).

Deterministik: tanpa LLM dan tanpa PGVector. Seluruh daftar kata ada di ``taxonomy``.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pymupdf

from . import taxonomy as tx
from .catalog import DATA_DIR, list_sources, public_source

METADATA_PATH = Path(__file__).with_name("kb_metadata.json")

ALASAN = {
    0: "Kode aset sama dengan RKS acuan.",
    1: "Jenis kegiatan dan objek sama dengan RKS acuan.",
    2: "Jenis kegiatan sama, objek berbeda; RKS dipakai sebagai contoh.",
    3: "Objek dan kelompok pekerjaan sama; RKS dipakai sebagai contoh.",
    4: "Kelompok pekerjaan sama; RKS dipakai sebagai contoh.",
    5: "Objek sama, kelompok pekerjaan berbeda; RKS dipakai sebagai contoh.",
}
ALASAN_TURUN = "RKS acuan terlalu spesifik untuk disalin; dipakai sebagai contoh."
ALASAN_TIDAK_ADA = "Belum ada RKS di knowledge base yang sesuai."


def _metadata() -> dict:
    try:
        return json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def source_profile(source: dict) -> dict:
    """{"jenis": [...], "objek": [...], "sub_jenis": str|None, "teks_tersedia": bool,
        "dapat_disalin": bool, "lokasi": [...], "judul": str, "dari_metadata": bool}"""
    filename = source.get("filename", "")
    meta = _metadata().get(filename)
    if meta:
        return {
            "jenis": list(meta.get("jenis", [])), "objek": list(meta.get("objek", [])),
            "sub_jenis": meta.get("sub_jenis"), "teks_tersedia": bool(meta.get("teks_tersedia", True)),
            "dapat_disalin": bool(meta.get("dapat_disalin", True)), "lokasi": list(meta.get("lokasi", [])),
            "judul": meta.get("judul") or Path(filename).stem, "dari_metadata": True,
        }
    text = source.get("search_text", "") or ""
    by_name = tx.profile_text(filename)
    by_text = tx.profile_text(text) if (not by_name["jenis"] or not by_name["objek"]) else {"jenis": [], "objek": []}
    profil = {"jenis": by_name["jenis"] or by_text["jenis"], "objek": by_name["objek"] or by_text["objek"]}
    return {
        "jenis": profil["jenis"], "objek": profil["objek"], "sub_jenis": tx.sub_jenis_dari_profil(profil),
        "teks_tersedia": bool(text.strip()), "dapat_disalin": True, "lokasi": [],
        "judul": Path(filename).stem, "dari_metadata": False,
    }


def _awal_teks(source: dict, pages: int = 3) -> str:
    """Nama berkas + teks beberapa halaman awal (untuk kode aset, tingkat 0)."""
    text = source.get("search_text", "") or ""
    path = source.get("path")
    if path and str(path).lower().endswith(".pdf"):
        try:
            with pymupdf.open(path) as doc:
                text = "\n".join(doc[i].get_text() for i in range(min(pages, len(doc))))
        except Exception:
            pass
    return f"{source.get('filename', '')}\n{text}"


def _rank(judul: str, data_dir: Path) -> dict:
    """Hitung peringkat seluruh sumber. Mengembalikan profil judul, daftar sumber penuh
    (urut terbaik dulu) dan sumber yang ditolak."""
    profil = tx.profile_text(judul)
    hasil = {"profil": {"jenis": profil["jenis"], "objek": profil["objek"],
                        "kode_aset": profil["kode_aset"], "sub_jenis": None},
             "ranked": [], "ditolak": []}
    if not (profil["jenis"] or profil["objek"] or profil["kode_aset"]):
        return hasil
    sub_judul = tx.sub_jenis_dari_profil(profil)
    hasil["profil"]["sub_jenis"] = sub_judul
    jenis, objek, kode = set(profil["jenis"]), set(profil["objek"]), set(profil["kode_aset"])
    ranked = []
    for source in list_sources(data_dir):
        sp = source_profile(source)
        if not sp["teks_tersedia"]:
            hasil["ditolak"].append({"filename": source["filename"], "alasan": "tanpa lapisan teks"})
            continue
        s_jenis, s_objek = set(sp["jenis"]), set(sp["objek"])
        sama_sub = sub_judul is not None and sub_judul == sp["sub_jenis"]
        if kode and kode <= set(tx.profile_text(_awal_teks(source))["kode_aset"]):
            tingkat = 0
        elif jenis & s_jenis and (objek & s_objek or not objek):
            tingkat = 1
        elif jenis & s_jenis:
            tingkat = 2
        elif objek & s_objek and sama_sub:
            tingkat = 3
        elif sama_sub and not objek:
            tingkat = 4
        elif objek & s_objek:
            tingkat = 5
        else:
            continue
        turun = False
        if tingkat in (0, 1) and not sp["dapat_disalin"]:
            tingkat, turun = 2, True
        irisan = sorted(jenis & s_jenis) + sorted(objek & s_objek)
        ranked.append({"tingkat": tingkat, "irisan": irisan, "turun": turun, "source": source, "profil": sp})
    ranked.sort(key=lambda r: (r["tingkat"], -len(r["irisan"]), r["source"]["filename"]))
    hasil["ranked"] = ranked
    return hasil


def _sumber_publik(entry: dict) -> dict:
    sp = entry["profil"]
    return {**public_source(entry["source"]), "judul": sp["judul"], "jenis": sp["jenis"],
            "objek": sp["objek"], "sub_jenis": sp["sub_jenis"]}


def match_kb(judul: str, data_dir: Path = DATA_DIR) -> dict:
    """Skema hasil di §6.1. Deterministik; tanpa LLM/PGVector."""
    r = _rank(judul, data_dir)
    base = {"judul_terbaca": r["profil"], "ditolak": r["ditolak"]}
    if not r["ranked"]:
        return {"kelas": "tidak_ada", "tingkat": None, "sumber": None, "kandidat": [],
                "alasan": ALASAN_TIDAK_ADA, **base}
    best = r["ranked"][0]
    if best["tingkat"] <= 1:
        kandidat = [{"source_id": e["source"]["source_id"], "filename": e["source"]["filename"],
                     "tingkat": e["tingkat"]} for e in r["ranked"][1:] if e["tingkat"] <= 1]
        kelas = "cocok_penuh"
    else:
        kandidat, kelas = [], "mirip_sebagian"
    return {"kelas": kelas, "tingkat": best["tingkat"], "sumber": _sumber_publik(best),
            "kandidat": kandidat, "alasan": ALASAN_TURUN if best["turun"] else ALASAN[best["tingkat"]], **base}


def cocok_penuh_sources(judul: str, data_dir: Path = DATA_DIR) -> list[dict]:
    """Sumber penuh (dengan path) tingkat 0-1, terbaik dulu, dengan kolom skor format lama."""
    out = []
    for e in _rank(judul, data_dir)["ranked"]:
        if e["tingkat"] > 1:
            continue
        out.append({**e["source"], "score": len(e["irisan"]) + (10 if e["tingkat"] == 0 else 0),
                    "match_score": 1.0, "matched_terms": e["irisan"]})
    return out


_KUNCI = {
    "lingkup": r"ruang lingkup|lingkup|scope",
    "evaluasi": r"evaluasi|kualifikasi|persyaratan",
    "ketentuan": r"ketentuan|syarat|administrasi",
}


def _jendela(text: str, pola: str, max_chars: int) -> str:
    """Jendela teks sepanjang max_chars mulai dari kata kunci; lewati baris daftar isi (titik-titik)."""
    kena = list(re.finditer(pola, text, re.I))
    if not kena:
        return ""
    pilih = next((m for m in kena if "...." not in text[m.start():m.start() + 200]), kena[0])
    return text[pilih.start():pilih.start() + max_chars].strip()


def contoh_refs(source: dict, max_chars: int = 3500) -> dict[str, str]:
    """Teks contoh per bab dari SATU sumber KB: kunci "umum", "lingkup", "evaluasi", "ketentuan".
    Baca berkas dengan tools.tender.doc_text.read_document(nama, bytes). Pilih jendela teks di sekitar
    kata kunci bab (lingkup: "lingkup|ruang lingkup|scope"; evaluasi: "evaluasi|kualifikasi|persyaratan";
    ketentuan: "ketentuan|syarat|administrasi"; umum: 2 halaman awal). String kosong bila tidak ada."""
    from tools.tender.doc_text import read_document

    kosong = {"umum": "", "lingkup": "", "evaluasi": "", "ketentuan": ""}
    try:
        name = Path(source.get("filename", "")).name
        path = Path(source["path"]) if source.get("path") else Path(DATA_DIR) / name
        raw = path.read_bytes()
        text = (read_document(name, raw).get("text") or "")
    except Exception:
        return kosong
    if not text.strip():
        return kosong
    umum = text
    if name.lower().endswith(".pdf"):
        try:
            with pymupdf.open(stream=raw, filetype="pdf") as doc:
                umum = "\n".join(doc[i].get_text() for i in range(min(2, len(doc)))) or text
        except Exception:
            pass
    hasil = {"umum": umum.strip()[:max_chars]}
    for key, pola in _KUNCI.items():
        hasil[key] = _jendela(text, pola, max_chars)
    return hasil
