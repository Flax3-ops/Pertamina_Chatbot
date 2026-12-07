"""RKS endpoints shared by Streamlit and future React integration."""
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import config

from tools.rks.catalog import public_source
from tools.rks.service import (create_document, get_document, artifact_file,
                               search_sources, list_sources, list_documents)
from tools.rks.retrieval import search_evidence
from tools.rks import compose as rks_compose
from tools.rks.classify import classify_jenis_pengadaan
from tools.rks.kb_match import match_kb
from tools.rks.revise import revise_rks
from api import jobs

router = APIRouter(prefix="/api/rks", tags=["RKS"])


class RKSRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    source_id: str = Field(default="", max_length=24, pattern=r"^(?:[0-9a-f]{24})?$")


class RKSSearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    source_id: str = Field(default="", max_length=24, pattern=r"^(?:[0-9a-f]{24})?$")
    document_type: str = "RKS"
    year: int | None = None
    version: str | None = None
    section: str | None = None
    file_format: str | None = Field(default=None, pattern=r"^(pdf|docx)$")
    top_k: int = Field(default_factory=lambda: config.RKS_SEARCH_TOP_K, ge=1, le=50)
    score_threshold: float = Field(default_factory=lambda: config.RKS_SEARCH_SCORE_THRESHOLD, ge=0, le=1)


@router.get("/sources")
def sources(query: str = Query(min_length=3, max_length=500)):
    return {"sources": [public_source(x) for x in search_sources(query)]}


@router.post("/search")
def search(payload: RKSSearchRequest):
    catalog = list_sources()
    if payload.source_id:
        catalog = [s for s in catalog if s["source_id"] == payload.source_id]
    return search_evidence(payload.query, catalog,
                           filters={"document_type": payload.document_type,
                                    "year": payload.year, "version": payload.version,
                                    "section": payload.section, "file_format": payload.file_format},
                           top_k=payload.top_k, score_threshold=payload.score_threshold)


@router.post("/generate")
def generate(payload: RKSRequest):
    return create_document(payload.query, payload.source_id)


@router.post("/generate/jobs")
def generate_job(payload: RKSRequest):
    """Versi job dari generate: mengembalikan {job_id}; hasil lewat GET /api/jobs/{job_id}."""
    def _run():
        jobs.report_progress("Mencari acuan dan menyusun RKS dengan AI (bisa beberapa menit)", 10)
        return create_document(payload.query, payload.source_id)
    job_id = jobs.submit("rks-generate", _run)
    return {"job_id": job_id, "status": "queued"}


MAX_SUPPORT_FILES = 10
MAX_SUPPORT_BYTES = 20 * 1024 * 1024


class ClassifyRequest(BaseModel):
    judul: str = Field(min_length=3, max_length=300)


class ReviseRequest(BaseModel):
    instruksi: str = Field(min_length=1, max_length=1000)


@router.post("/classify")
def classify(payload: ClassifyRequest):
    """B4: jenis pengadaan (Barang / Jasa / Barang & Jasa) dari judul."""
    return classify_jenis_pengadaan(payload.judul)


class MatchRequest(BaseModel):
    judul: str = Field(min_length=3, max_length=300)


@router.post("/match")
def match(payload: MatchRequest):
    """Kelas kecocokan judul dengan KB (kontrak-01 §6.1) + usulan paket (§5.3). Sinkron."""
    kb_match = match_kb(payload.judul)
    try:
        from tools.rks.usulan import usulan_paket
        usulan = usulan_paket(payload.judul)
    except NotImplementedError:  # TODO(merge C): hapus fallback
        usulan = None
    return {"kb_match": kb_match, "usulan": usulan}


@router.post("/compose/jobs")
async def compose_job(
    judul: str = Form(...),
    kualifikasi_csms: str = Form(...),
    golongan_usaha: str = Form(...),
    use_kb: bool = Form(True),
    files: Optional[List[UploadFile]] = File(None),
):
    """B2-B6: susun RKS per bab sebagai job. Form 3 field wajib + dokumen pendukung opsional (banyak file)."""
    try:
        judul, csms, golongan = rks_compose.validate_form(judul, kualifikasi_csms, golongan_usaha)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    uploads = [f for f in (files or []) if f and f.filename]
    if len(uploads) > MAX_SUPPORT_FILES:
        raise HTTPException(422, f"Maksimal {MAX_SUPPORT_FILES} dokumen pendukung.")
    support = []
    for f in uploads:
        raw = await f.read()
        if len(raw) > MAX_SUPPORT_BYTES:
            raise HTTPException(422, f"Dokumen pendukung {f.filename} melebihi 20 MB.")
        support.append((f.filename, raw))
    job_id = jobs.submit("rks-compose", rks_compose.compose_rks, judul, csms, golongan, support, use_kb=use_kb)
    return {"job_id": job_id, "status": "queued"}


@router.post("/{artifact_id}/revise/jobs")
def revise_job(artifact_id: str, payload: ReviseRequest):
    """B9: revisi lewat chat sebagai job; hasil = manifest versi baru (artifact_id baru, riwayat terisi)."""
    try:
        manifest = get_document(artifact_id)
    except (OSError, ValueError):
        raise HTTPException(404, "Dokumen RKS tidak ditemukan.")
    if manifest.get("status") == "gagal" or "content" not in manifest:
        raise HTTPException(409, "RKS ini dibuat dengan alur lama dan tidak mendukung revisi per bab. Susun ulang lewat form.")
    job_id = jobs.submit("rks-revise", revise_rks, artifact_id, payload.instruksi)
    return {"job_id": job_id, "status": "queued"}


@router.get("/generated")
def generated(limit: int = Query(default=100, ge=1, le=500)):
    return {"documents": list_documents(limit=limit)}


@router.get("/{artifact_id}")
def detail(artifact_id: str):
    try:
        return get_document(artifact_id)
    except (OSError, ValueError):
        raise HTTPException(404, "Dokumen RKS tidak ditemukan.")


def _file(artifact_id: str, kind: str):
    try:
        path = artifact_file(artifact_id, kind)
    except (OSError, ValueError):
        raise HTTPException(404, "File RKS tidak tersedia atau telah berubah.")
    return FileResponse(path, media_type="application/pdf" if kind == "pdf" else
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        filename=f"RKS-{artifact_id[:8]}.{kind}",
                        content_disposition_type="inline" if kind == "pdf" else "attachment")


@router.get("/{artifact_id}/document.docx")
def document(artifact_id: str):
    return _file(artifact_id, "docx")


@router.get("/{artifact_id}/preview.pdf")
def preview(artifact_id: str):
    return _file(artifact_id, "pdf")
