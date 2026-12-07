"""Gelombang 3b: penyusunan RKS per bab (B2-B7) dari 3 field wajib + dokumen pendukung opsional.

Alur: validasi form -> klasifikasi jenis pengadaan (B4) -> kumpulkan referensi (dokumen pendukung + KB bila ada)
-> susun 6 bab satu per satu dengan progres (B6) -> DOCX + preview + manifest berisi ``paket`` (B7/B11).
Setiap bab selalu berisi teks: bila LLM/KB tidak tersedia dipakai isi dasar ``structure.py``.
"""
from __future__ import annotations

import hashlib
import inspect
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from api import jobs

from . import archive, chapters
from .classify import classify_jenis_pengadaan
from .preview import finalize_and_preview
from .render import render_rks
from .structure import CHAPTERS, CSMS_LEVELS, GOLONGAN, Ctx, baseline_cover, lingkup_teks, subbab_plan, normalize_text

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
OUTPUT_DIR = ROOT / "output" / "rks"
PIPELINE_VERSION = "rks-compose-v1"
PAKET_VERSION = 1
SUPPORT_CHARS_PER_FILE = 6000
SUPPORT_CHARS_TOTAL = 18000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_form(judul: str, kualifikasi_csms: str, golongan_usaha: str) -> tuple[str, str, str]:
    judul = re.sub(r"\s+", " ", judul or "").strip()
    if len(judul) < 8:
        raise ValueError("Judul pengadaan wajib diisi (minimal 8 karakter).")
    if len(judul) > 300:
        raise ValueError("Judul pengadaan terlalu panjang (maksimal 300 karakter).")
    if kualifikasi_csms not in CSMS_LEVELS:
        raise ValueError("Kualifikasi CSMS harus Tinggi, Sedang, atau Rendah.")
    if golongan_usaha not in GOLONGAN:
        raise ValueError("Golongan usaha harus Kecil, Menengah, atau Besar.")
    return judul, kualifikasi_csms, golongan_usaha


# --- referensi ---------------------------------------------------------------------------------
def read_support(files: list[tuple[str, bytes]]) -> tuple[list[dict], str]:
    """Baca dokumen pendukung. Mengembalikan (ringkasan per file, teks gabungan berlabel)."""
    from tools.tender.doc_text import read_document
    info, parts, budget = [], [], SUPPORT_CHARS_TOTAL
    for name, raw in files:
        try:
            doc = read_document(name, raw)
        except Exception as exc:  # noqa: BLE001
            info.append({"filename": name, "status": "dilewati", "alasan": f"Gagal dibaca: {exc}"[:200]})
            continue
        text = (doc.get("text") or "").strip()
        if doc.get("skip_reason") or not text:
            info.append({"filename": name, "status": "dilewati",
                         "alasan": doc.get("skip_reason") or "Tidak ada teks yang dapat dibaca."})
            continue
        take = text[:min(SUPPORT_CHARS_PER_FILE, max(budget, 0))]
        if take:
            parts.append(f"[Dokumen pendukung: {name}]\n{take}")
            budget -= len(take)
        info.append({"filename": name, "status": "dibaca", "karakter": len(text),
                     "dipakai": len(take), "alasan": None})
    return info, "\n\n".join(parts)


def _kb_search(query: str, top_k: int = 3) -> list[dict]:
    """Cari potongan KB relevan; [] bila KB/DB tidak tersedia. Hanya membaca."""
    try:
        from rag.vector_store import fetch_relevant_documents
        return list(fetch_relevant_documents.invoke({"query": query, "top_k": top_k}) or [])
    except Exception as exc:  # noqa: BLE001
        log.info("KB tidak tersedia untuk RKS: %s", exc)
        return []


def collect_refs(judul: str, support_text: str, use_kb: bool) -> tuple[dict, list[dict]]:
    queries = {"umum": judul, "lingkup": f"lingkup pekerjaan {judul}",
               "evaluasi": f"persyaratan kualifikasi dan evaluasi teknis {judul}",
               "ketentuan": f"ketentuan pengadaan RKS {judul}"}
    refs, evidence = {}, []
    for key, query in queries.items():
        hits = _kb_search(query) if use_kb else []
        kb_text = "\n\n".join(f"[KB: {h.get('title', 'dokumen')}]\n{str(h.get('content', ''))[:1200]}" for h in hits)
        refs[key] = "\n\n".join(x for x in (support_text, kb_text) if x)
        evidence.append({"section": key, "status": "ada referensi KB" if hits else "tanpa referensi KB",
                         "sources": [{"filename": h.get("title"), "page": h.get("page"),
                                      "score": h.get("relevance_score")} for h in hits]})
    return refs, evidence


def parse_jangka_hari(*texts: str) -> int | None:
    judul, support = (texts + ("", ""))[:2]
    for text, pattern in ((judul, r"(\d{2,4})\s*\(?[a-z ]{0,20}\)?\s*hari"),
                          (support, r"jangka waktu[^.\n]{0,60}?(\d{2,4})\s*(?:\([^)\n]{0,30}\)\s*)?hari")):
        m = re.search(pattern, text or "", re.I)
        if m:
            return int(m.group(1))
    return None


# --- paket + artifact --------------------------------------------------------------------------
def build_paket(content: dict, meta: dict) -> dict:
    subbab = [{"nomor": s["nomor"], "judul": s["judul"], "isi": normalize_text(s["isi"])}
              for s in content["lampiran_ii"]["subbab"]]
    return {
        "paket_version": PAKET_VERSION,
        "judul": meta["judul"],
        "kualifikasi_csms": meta["kualifikasi_csms"],
        "golongan_usaha": meta["golongan_usaha"],
        "jenis_pengadaan": meta["jenis_pengadaan"],
        "ruang_lingkup": {"judul_bagian": "LINGKUP PEKERJAAN", "subbab": subbab, "teks": lingkup_teks(subbab)},
        "jangka_waktu_hari": meta.get("jangka_waktu_hari"),
        "sumber": "rks-generator",
    }


def write_artifact(content: dict, meta: dict, folder: Path, artifact_id: str, *, render_preview: bool,
                   extra: dict | None = None) -> dict:
    """Tulis DOCX, preview, dan manifest (termasuk ``paket``) ke ``folder``."""
    docx = folder / "RKS.docx"
    extra_data = extra or {}
    params = inspect.signature(render_rks).parameters
    if "versi" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
        render_rks(content, docx, versi=int(extra_data.get("versi", 1)), riwayat=extra_data.get("riwayat"))
    else:
        render_rks(content, docx)
    preview = (finalize_and_preview(docx, 0) if render_preview
               else {"available": False, "message": "Preview belum dirender."})
    issues = [{"page": None, "message": "Nilai dalam kurung siku ([...]) belum diketahui dan wajib dilengkapi sebelum dokumen dipakai."},
              {"page": None, "message": "KBUP dan KBLI pada cover adalah usulan otomatis dan perlu dicek."}]
    if not preview.get("available"):
        issues.append({"page": None, "message": preview.get("message", "Preview PDF belum tersedia; tinjau isi per bab.")})
    manifest = {
        "artifact_id": artifact_id, "pipeline_version": PIPELINE_VERSION, "created_at": _now(),
        "request_query": meta["judul"], "status": "perlu pemeriksaan", "mode": "susun per bab",
        "source": None, "source_pages": 0, "evidence": meta.get("evidence", []), "section_provenance": [],
        "preview": preview, "issues": issues,
        "docx_sha256": hashlib.sha256(docx.read_bytes()).hexdigest(),
        "docx_url": f"/api/rks/{artifact_id}/document.docx",
        "preview_url": f"/api/rks/{artifact_id}/preview.pdf" if preview.get("available") else None,
        "boq_status": "struktur tersedia (tanpa harga)",
        "boq_note": "Struktur Unpriced BoQ tersedia pada Lampiran III; harga satuan diisi pada tahap penawaran/tender.",
        "message": "Draf RKS tersusun per bab. Periksa nilai dalam kurung siku dan usulan KBUP/KBLI.",
        "compose": {k: meta.get(k) for k in ("judul", "kualifikasi_csms", "golongan_usaha", "jenis_pengadaan",
                                              "jenis_metode", "jangka_waktu_hari", "pendukung", "use_kb")},
        "content": content, "paket": build_paket(content, meta),
        **extra_data,
    }
    if preview.get("available"):
        manifest["pdf_sha256"] = hashlib.sha256(docx.with_suffix(".pdf").read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    archive.save_folder(folder)
    return manifest


# --- orkestrasi --------------------------------------------------------------------------------
def compose_rks(judul: str, kualifikasi_csms: str, golongan_usaha: str,
                support_files: list[tuple[str, bytes]] | None = None, *, use_kb: bool = True,
                output_dir: Path = OUTPUT_DIR, render_preview: bool = True) -> dict:
    judul, csms, golongan = validate_form(judul, kualifikasi_csms, golongan_usaha)
    n = len(CHAPTERS)
    jobs.report_progress("Mengklasifikasi jenis pengadaan dan membaca dokumen pendukung", 3)
    klas = classify_jenis_pengadaan(judul)
    pendukung, support_text = read_support(support_files or [])
    jobs.report_progress("Mengumpulkan referensi (knowledge base dan dokumen pendukung)", 8)
    refs, evidence = collect_refs(judul, support_text, use_kb)
    ctx = Ctx(judul, csms, golongan, klas["jenis"], parse_jangka_hari(judul, support_text), refs)

    content: dict = {}
    bab_status: list[dict] = []

    def step(i: int, key: str, title: str, fn):
        jobs.report_progress(f"Menyusun bab {i}/{n}: {title}", 10 + (i - 1) * 80 / n)
        t0 = time.monotonic()
        value, source = fn()
        content[key] = value
        bab_status.append({"id": key, "judul": title, "sumber": source, "durasi_detik": round(time.monotonic() - t0, 1)})

    titles = dict(CHAPTERS)
    step(1, "cover", titles["cover"], lambda: gen_cover_with_judul(ctx))
    step(2, "ketentuan", titles["ketentuan"], lambda: chapters.gen_ketentuan(ctx))
    step(3, "kualifikasi", titles["kualifikasi"], lambda: chapters.gen_kualifikasi(ctx))
    step(4, "evaluasi", titles["evaluasi"], lambda: chapters.gen_evaluasi(ctx))
    step(5, "lampiran_i", titles["lampiran_i"], lambda: chapters.gen_lampiran_i(ctx))

    def lampiran_ii():
        plan = subbab_plan(ctx)
        done = [0]

        def one(item):
            text, source = chapters.gen_subbab(ctx, item["key"], item["nomor"], item["judul"])
            return {"nomor": item["nomor"], "judul": item["judul"], "isi": text, "sumber": source}

        results = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            tt_future = pool.submit(chapters.gen_tabel_teknis, ctx)
            futures = [pool.submit(one, item) for item in plan]
            for fut in futures:
                results.append(fut.result())
                done[0] += 1
                jobs.report_progress(f"Menyusun bab 6/{n}: Lampiran II ({done[0]}/{len(plan)} subbab)",
                                     10 + (6 - 1) * 80 / n + 80 / n * done[0] / len(plan))
            tabel_teknis, tt_source = tt_future.result()
        source = "llm" if (any(r["sumber"] == "llm" for r in results) or tt_source == "llm") else "baseline"
        return {"judul_bagian": "LINGKUP PEKERJAAN", "subbab": results, "tabel_teknis": tabel_teknis}, source

    step(6, "lampiran_ii", titles["lampiran_ii"], lampiran_ii)
    step(7, "lampiran_iii", titles["lampiran_iii"], lambda: chapters.gen_lampiran_iii(ctx))

    jobs.report_progress("Membuat DOCX dan preview", 93)
    artifact_id = uuid4().hex
    folder = output_dir / artifact_id
    folder.mkdir(parents=True)
    meta = {"judul": judul, "kualifikasi_csms": csms, "golongan_usaha": golongan, "jenis_pengadaan": ctx.jenis,
            "jenis_metode": klas, "jangka_waktu_hari": ctx.jangka_waktu_hari, "pendukung": pendukung,
            "use_kb": use_kb, "evidence": evidence}
    (folder / "context.json").write_text(json.dumps({"refs": refs}, ensure_ascii=False), encoding="utf-8")
    manifest = write_artifact(content, meta, folder, artifact_id, render_preview=render_preview, extra={
        "versi": 1, "parent_artifact_id": None, "root_artifact_id": artifact_id,
        "riwayat": [{"versi": 1, "artifact_id": artifact_id, "dibuat": _now(), "instruksi": None,
                     "bagian_diubah": ["semua"]}],
        "bab_status": bab_status})
    jobs.report_progress("Selesai", 100)
    return manifest


def gen_cover_with_judul(ctx: Ctx):
    cover, source = chapters.gen_cover(ctx)
    cover["judul"] = ctx.judul  # judul dari form adalah sumber kebenaran
    cover["nomor_rks"] = "[Nomor RKS]"
    return cover, source
