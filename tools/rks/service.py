"""Immutable per-request artifacts and public RKS service contract."""
from __future__ import annotations

import hashlib
import json
import re
import logging
import config
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .catalog import DATA_DIR, ROOT, list_sources, search_sources, public_source
from .kb_match import match_kb
from .text_extraction import extract_text_document
from .document import render_document
from .preview import finalize_and_preview
from .validation import validate_docx
from .retrieval import search_evidence
from .template import render_general_template
from .csms import assess_csms
from . import archive

OUTPUT_DIR = ROOT / "output" / "rks"
PIPELINE_VERSION = "rks-editable-layout-v18-docx"


def _created_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _general_template(query: str, output_dir: Path, render_preview: bool) -> dict:
    artifact_id = uuid4().hex
    folder = output_dir / artifact_id
    folder.mkdir(parents=True)
    docx = folder / "RKS.docx"
    try:
        render_general_template(query, docx)
        preview = finalize_and_preview(docx, 8) if render_preview else {
            "available": False, "message": "Preview belum dirender."}
        manifest = {"artifact_id": artifact_id, "pipeline_version": PIPELINE_VERSION,
                    "created_at": _created_at(), "request_query": query,
                    "status": "perlu pemeriksaan", "mode": "template umum", "source": None,
                    "source_pages": 0, "evidence": [], "section_provenance": [], "preview": preview,
                    "issues": [{"page": None, "message": "Sumber knowledge base yang cukup relevan tidak ditemukan. Semua placeholder harus dilengkapi dan diperiksa."}],
                    "docx_sha256": hashlib.sha256(docx.read_bytes()).hexdigest(),
                    "docx_url": f"/api/rks/{artifact_id}/document.docx",
                    "preview_url": f"/api/rks/{artifact_id}/preview.pdf" if preview.get("available") else None,
                    "boq_status": "belum tersedia", "boq_note": "BOQ belum tersedia; isi oleh pengguna pada tahap tender.",
                    "message": "Template umum tanpa fakta proyek atau sitasi knowledge base. Isi bagian bertanda kurung siku sebelum digunakan."}
        if preview.get("available"):
            manifest["pdf_sha256"] = hashlib.sha256(docx.with_suffix(".pdf").read_bytes()).hexdigest()
        (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        archive.save_folder(folder)
        return manifest
    except Exception:
        logging.getLogger(__name__).exception("General RKS template creation failed")
        failure = {"artifact_id": artifact_id, "status": "gagal", "mode": "template umum",
                   "created_at": _created_at(), "request_query": query,
                   "message": "Template umum RKS gagal dibuat. Periksa log layanan."}
        (folder / "manifest.json").write_text(json.dumps(failure, ensure_ascii=False, indent=2), encoding="utf-8")
        return failure


def _perlu_konfirmasi(query: str, kb_match: dict) -> dict:
    """Payload kontrak-01 §6.2: tidak ada folder/artifact; penyusunan lewat halaman Penyusunan RKS."""
    try:
        from .usulan import usulan_paket
        usulan = usulan_paket(query)
    except NotImplementedError:  # TODO(merge C): hapus fallback
        usulan = None
    return {"status": "perlu_konfirmasi", "mode": "perlu konfirmasi", "request_query": query,
            "kb_match": kb_match, "usulan": usulan,
            "message": ("Belum ada RKS acuan yang sama persis di knowledge base. Konfirmasi kualifikasi CSMS "
                        "dan golongan usaha, lalu susun RKS dengan AI di halaman Penyusunan RKS "
                        "(unggah KAK/TOR bila ada).")}


def create_document(query: str, source_id: str = "", *, data_dir: Path = DATA_DIR,
                    output_dir: Path = OUTPUT_DIR, render_preview: bool = True) -> dict:
    kb_match = None
    if source_id:
        # Explicit selection must still be a catalog source, never an arbitrary
        # client-supplied path or a fuzzy fallback to an unrelated PDF.
        source = next((x for x in list_sources(data_dir) if x["source_id"] == source_id), None)
        if source is None:
            return {"status": "gagal", "message": "Sumber tidak ditemukan atau telah berubah. Cari ulang RKS acuan."}
        candidates = search_sources(query, data_dir)
        alternatives = [public_source(x) for x in candidates if x["source_id"] != source["source_id"]]
        kb_match = match_kb(query, data_dir)
    else:
        kb_match = match_kb(query, data_dir)
        if kb_match["kelas"] != "cocok_penuh":
            return _perlu_konfirmasi(query, kb_match)
        catalog = {x["source_id"]: x for x in list_sources(data_dir)}
        source = catalog.get(kb_match["sumber"]["source_id"])
        if source is None:
            return {"status": "gagal", "message": "Sumber tidak ditemukan atau telah berubah. Cari ulang RKS acuan."}
        candidates = [catalog[c["source_id"]] for c in kb_match["kandidat"] if c["source_id"] in catalog]
        alternatives = [public_source(x) for x in candidates]
    artifact_id = uuid4().hex
    folder = output_dir / artifact_id
    folder.mkdir(parents=True)
    try:
        extracted = extract_text_document(source)
        if hashlib.sha256(Path(source["path"]).read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Sumber berubah saat dibaca. Cari ulang RKS acuan.")
        (folder / "extraction.json").write_text(json.dumps(extracted, ensure_ascii=False, indent=2), encoding="utf-8")
        if not any(p["elements"] for p in extracted["pages"]):
            raise ValueError("Tidak ada isi yang dapat dipindahkan.")
        csms_assessment = assess_csms(query, extracted)
        headings = []
        section_provenance = []
        for page in extracted["pages"]:
            for element in page["elements"]:
                if element["kind"] == "heading" and element["text"] not in headings:
                    headings.append(element["text"])
                    section_provenance.append({"section": element["text"],
                                               "filename": source["filename"],
                                               "source_id": source["source_id"],
                                               "page": page["page"], "location": element.get("location")})
        section_queries = headings[:max(1, config.RKS_SEARCH_MAX_SECTIONS)] if headings else [query]
        evidence = []
        semantic_available = config.RKS_SEARCH_SEMANTIC_ENABLED
        for heading in section_queries:
            retrieved = search_evidence(heading, [source], top_k=config.RKS_SEARCH_TOP_K,
                                        use_semantic=semantic_available)
            if retrieved["semantic_status"] == "tidak tersedia":
                semantic_available = False
            evidence.append({"section": heading, "status": retrieved["status"],
                             "semantic_status": retrieved["semantic_status"],
                             "sources": retrieved["results"]})
        docx = folder / "RKS.docx"
        render_document(extracted, docx, csms_assessment=csms_assessment)
        preview = finalize_and_preview(docx, extracted["heading_count"]) if render_preview else {
            "available": False, "message": "Preview belum dirender."}
        issues = list(extracted["issues"])
        verification = validate_docx(extracted, docx)
        if not verification["passed"]:
            issues.append({"page": None, "message": "Pemeriksaan DOCX mendeteksi selisih teks atau jumlah gambar; hasil perlu diperiksa terhadap sumber."})
        if not preview.get("available"):
            issues.append({"page": None, "message": preview.get("message", "Preview belum tersedia.")})
        elif not preview.get("toc_verified"):
            issues.append({"page": None, "message": "Daftar isi pada DOCX dan preview perlu pemeriksaan."})
        boq_pages = []
        mentions_boq = False
        for page in extracted["pages"]:
            mentions_boq |= bool(re.search(r"\bBOQ\b|bill of quantit", page["source_text"], re.I))
            for element in page["elements"]:
                if element["kind"] in {"table", "image"} and not element.get("page_fallback"):
                    headers = re.findall(r"\b(?:uraian|volume|satuan|qty|harga)\b", element.get("text", ""), re.I)
                    if len(set(x.lower() for x in headers)) >= 3:
                        boq_pages.append(page["page"])
        boq_status = "tabel terdeteksi; perlu konfirmasi" if boq_pages else "rujukan saja" if mentions_boq else "tidak ditemukan"
        selection_note = ("Beberapa sumber cocok; sumber pertama dipilih berdasarkan kecocokan lalu nama berkas. "
                          "Periksa kecocokan proyek sebelum digunakan." if alternatives else
                          "Sumber dengan peringkat tertinggi dipilih otomatis.")
        manifest = {"artifact_id": artifact_id, "pipeline_version": PIPELINE_VERSION,
                    "created_at": _created_at(), "request_query": query,
                    "mode": "sumber knowledge base", "selection": {"method": "peringkat otomatis",
                    "match_score": source.get("match_score"), "alternatives": alternatives,
                    "note": selection_note}, "evidence": evidence,
                    "section_provenance": section_provenance,
                    "csms_assessment": csms_assessment,
                    "status": "perlu pemeriksaan" if issues else "lengkap",
                    "source": public_source(source), "source_pages": source.get("pages", len(extracted["pages"])),
                    "issues": issues, "preview": preview, "verification": verification,
                    "heading_count": extracted["heading_count"],
                    "docx_sha256": hashlib.sha256(docx.read_bytes()).hexdigest(),
                    "docx_url": f"/api/rks/{artifact_id}/document.docx",
                    "preview_url": f"/api/rks/{artifact_id}/preview.pdf" if preview.get("available") else None,
                    "boq_status": boq_status, "boq_source_pages": sorted(set(boq_pages)),
                    "boq_source_locations": [e.get("location") for p in extracted["pages"] for e in p["elements"]
                                             if e["kind"] == "table" and re.search(r"\b(?:boq|volume|qty)\b", e.get("text", ""), re.I)],
                    "boq_note": f"BOQ: {boq_status}. Isi mengikuti sumber; tidak ada item, volume, atau harga yang ditambahkan.",
                    "label_sumber": f"Disalin dari: {source['filename']}",
                    "message": "Draf tertata dari RKS referensi. Data proyek asal tetap tercantum."}
        if kb_match is not None:
            manifest["kb_match"] = kb_match
        if preview.get("available"):
            manifest["pdf_sha256"] = hashlib.sha256(docx.with_suffix(".pdf").read_bytes()).hexdigest()
        (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        archive.save_folder(folder)
        return manifest
    except Exception as exc:
        logging.getLogger(__name__).exception("RKS generation failed for %s", source["filename"])
        failure = {"artifact_id": artifact_id, "status": "gagal", "source": public_source(source),
                   "created_at": _created_at(), "request_query": query,
                   "message": "Pembuatan RKS gagal. Sumber belum dapat diproses; pilih RKS acuan lain atau periksa log layanan."}
        (folder / "manifest.json").write_text(json.dumps(failure, ensure_ascii=False, indent=2), encoding="utf-8")
        return failure


def get_document(artifact_id: str, output_dir: Path = OUTPUT_DIR) -> dict:
    if not re.fullmatch(r"[0-9a-f]{32}", artifact_id):
        raise FileNotFoundError("Identitas dokumen tidak valid.")
    manifest_path = output_dir / artifact_id / "manifest.json"
    if not manifest_path.is_file():
        # Disk container hanya cache: pulihkan dari arsip database bila folder lokal hilang.
        archive.restore_folder(artifact_id, output_dir)
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def list_documents(output_dir: Path = OUTPUT_DIR, limit: int = 100) -> list[dict]:
    """List generated RKS artifacts without opening document bytes or indexing them as KB."""
    manifests = [] if not output_dir.is_dir() else sorted(output_dir.glob("*/manifest.json"),
                       key=lambda path: path.stat().st_mtime, reverse=True)
    documents = []
    for path in manifests:
        try:
            artifact_id = path.parent.name
            if not re.fullmatch(r"[0-9a-f]{32}", artifact_id):
                continue
            manifest = json.loads(path.read_text(encoding="utf-8"))
            if manifest.get("artifact_id") != artifact_id:
                continue
            source = manifest.get("source") or {}
            related_documents = _related_documents(artifact_id, output_dir)
            documents.append({
                "artifact_id": artifact_id,
                "created_at": manifest.get("created_at") or datetime.fromtimestamp(
                    path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
                "title": manifest.get("request_query") or source.get("filename") or "Template umum RKS",
                "status": manifest.get("status", "tidak diketahui"),
                "mode": manifest.get("mode") or ("sumber knowledge base" if source else "template umum"),
                "source": {"source_id": source.get("source_id"),
                           "filename": source.get("filename")} if source else None,
                "preview_available": bool(manifest.get("preview", {}).get("available")),
                "related_documents": related_documents,
            })
            if len(documents) >= max(1, min(limit, 500)):
                break
        except (OSError, ValueError, TypeError, AttributeError):
            logging.getLogger(__name__).warning("Skipping unreadable RKS manifest: %s", path)
    limit = max(1, min(limit, 500))
    if len(documents) < limit:
        # Lengkapi dengan artifact yang hanya ada di arsip database (metadata saja).
        known = {d["artifact_id"] for d in documents}
        for entry in archive.list_archived(output_dir, limit):
            if entry["artifact_id"] not in known and len(documents) < limit:
                documents.append({**entry, "created_at": entry.get("created_at") or "",
                                  "title": entry.get("title") or "Template umum RKS",
                                  "mode": entry.get("mode") or ("sumber knowledge base" if entry.get("source") else "template umum")})
    return documents


def _related_documents(artifact_id: str, output_dir: Path) -> list[dict]:
    """Read only tender files that still match the recorded content hash."""
    sidecar = output_dir / artifact_id / "related_documents.json"
    if not sidecar.is_file():
        return []
    tender_dir = output_dir.parent.resolve()
    try:
        entries = json.loads(sidecar.read_text(encoding="utf-8"))
        if not isinstance(entries, list):
            return []
        result = []
        for entry in entries:
            filename = entry.get("filename") if isinstance(entry, dict) else None
            if not isinstance(filename, str) or Path(filename).name != filename or not filename.lower().endswith(".docx"):
                continue
            path = tender_dir / filename
            if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == entry.get("sha256"):
                result.append({"filename": filename, "created_at": entry.get("created_at"), "path": path})
        return result
    except (OSError, ValueError, TypeError):
        logging.getLogger(__name__).warning("Cannot read related documents for RKS %s", artifact_id)
        return []


def record_related_tender(artifact_id: str, filename: str, output_dir: Path = OUTPUT_DIR) -> None:
    """Link a completed tender to the RKS without changing its finalized manifest."""
    manifest = get_document(artifact_id, output_dir)
    if manifest.get("status") == "gagal" or Path(filename).name != filename or not filename.lower().endswith(".docx"):
        raise ValueError("Identitas RKS atau nama dokumen tender tidak valid.")
    path = output_dir.parent / filename
    if not path.is_file():
        raise FileNotFoundError("Dokumen tender belum tersedia di folder output.")
    sidecar = output_dir / artifact_id / "related_documents.json"
    entries = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.is_file() else []
    if not isinstance(entries, list):
        entries = []
    entries = [entry for entry in entries if isinstance(entry, dict) and entry.get("filename") != filename]
    entries.append({"filename": filename, "created_at": _created_at(),
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
    temp = sidecar.with_name(f"related_documents.{uuid4().hex}.tmp")
    try:
        temp.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(sidecar)
    finally:
        temp.unlink(missing_ok=True)


def artifact_file(artifact_id: str, kind: str, output_dir: Path = OUTPUT_DIR) -> Path:
    manifest = get_document(artifact_id, output_dir)
    if manifest["status"] == "gagal" or kind not in {"docx", "pdf"}:
        raise FileNotFoundError("File tidak tersedia.")
    if kind == "pdf" and not manifest.get("preview", {}).get("available"):
        raise FileNotFoundError("Preview belum tersedia.")
    path = output_dir / artifact_id / f"RKS.{kind}"
    expected = manifest.get(f"{kind}_sha256")
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise FileNotFoundError("File berubah setelah finalisasi. Buat ulang dokumen.")
    return path


def latest_document(source_id: str, output_dir: Path = OUTPUT_DIR):
    """Reuse only a verified preview produced from this exact source/version."""
    paths = sorted(output_dir.glob("*/manifest.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in paths:
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
            if ((manifest.get("source") or {}).get("source_id") != source_id or
                    manifest.get("pipeline_version") != PIPELINE_VERSION or
                    not manifest.get("preview", {}).get("available")):
                continue
            for kind in ("docx", "pdf"):
                artifact_file(manifest["artifact_id"], kind, output_dir)
            return manifest
        except (OSError, ValueError, KeyError):
            continue
    return None
