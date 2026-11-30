"""
FastAPI Backend for Pertamina Dokumen Tender Generation.
Provides RESTful endpoints to extract context from RKS/BOQ and generate formal Dokumen Tender DOCX files.
"""

import os
import io
import hashlib
import threading
from pathlib import Path
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from dotenv import load_dotenv

from tools.tender.generator import generate_tender_document, export_tender_to_docx, _active_tender_store
from tools.tender.extractor import extract_rks_info, extract_boq_info, extract_dp3_info
from tools.tender.dp3_fields import build_field_status
from tools.tender.docx import OUTPUT_DIR
from tools.tender.docx import render_contract_to_docx_bytes
from tools.tender.contract_archive import ContractArchive
from api.rks import router as rks_router
from api.chat import router as chat_router
from api.gdrive import router as gdrive_router
from api.amendment import router as amendment_router
from api import jobs
from api.jobs import router as jobs_router

load_dotenv()

HOST = os.getenv("FASTAPI_HOST", "127.0.0.1")
PORT = int(os.getenv("FASTAPI_PORT", "8000"))

# Comma-separated list of allowed browser origins, e.g.
# "https://pertamina-chatbot.vercel.app,http://localhost:5173". Default "*".
CORS_ORIGINS = [o.strip().rstrip("/") for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()] or ["*"]
# Optional regex for Vercel preview deployments, e.g. r"https://.*\.vercel\.app".
CORS_ORIGIN_REGEX = os.getenv("CORS_ORIGIN_REGEX") or None

app = FastAPI(
    title="Pertamina Tender Generator API",
    description="Dedicated API service to generate formal Dokumen Tender and Contract Amendments based on Pertamina Procurement Guidelines.",
    version="1.0.0",
)
app.include_router(rks_router)
app.include_router(chat_router)
app.include_router(gdrive_router)
app.include_router(amendment_router)
app.include_router(jobs_router)

# Enable CORS for Streamlit / Frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_origin_regex=CORS_ORIGIN_REGEX,
    # This API does not use cookie-based authentication. Browsers reject
    # wildcard origins when credentialed requests are enabled.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TenderGenerateRequest(BaseModel):
    nama_pengadaan: str = Field(min_length=1)
    nomor_tender: str = ""
    tanggal: str = ""
    prime_cost: Optional[float] = Field(default=None, ge=0)
    total_dengan_kr: Optional[float] = Field(default=None, ge=0)
    resiko_csms: str = Field(default="", pattern="^(|Tinggi|Sedang|Rendah)$")
    tkdn_minimal: float = Field(ge=0, le=100)
    pejabat_procurement_nama: str = ""
    pejabat_procurement_jabatan: str = ""
    pejabat_berwenang: str = ""
    pengawas_pekerjaan: str = ""
    officials: Optional[Dict[str, Dict[str, Any]]] = None
    metode_pemenuhan: str = ""
    jenis_kontrak: str = ""
    prebid_tanggal: str = ""
    prebid_waktu: str = ""
    prebid_tempat: str = ""
    pemasukan_mulai: str = ""
    pemasukan_selesai: str = ""
    context_summary: Optional[str] = ""
    boq_items: Optional[List[Dict[str, Any]]] = None
    rks_artifact_id: Optional[str] = None
    output_filename: Optional[str] = ""


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "Pertamina Tender Generator API",
        "version": "1.0.0",
        "features": {"contract_archive": True},
    }


@app.get("/api/tender/recent-rks")
def get_recent_rks():
    """Lists recently converted DOCX files in the output directory that can be used as RKS context."""
    if not OUTPUT_DIR.exists():
        return {"files": []}

    docx_files = []
    for f in sorted(OUTPUT_DIR.glob("*.docx"), key=os.path.getmtime, reverse=True):
        if not f.name.startswith("Dokumen_Tender"):
            docx_files.append({
                "filename": f.name,
                "filepath": str(f.resolve()),
                "size_kb": round(f.stat().st_size / 1024, 1),
                "modified": f.stat().st_mtime
            })
    return {"files": docx_files[:10]}


async def _read_extract_uploads(rks_file, boq_file, dp3_files) -> Dict[str, Any]:
    """Baca semua upload menjadi bytes (UploadFile tidak boleh dipakai setelah request selesai)."""
    return {
        "rks_name": rks_file.filename if rks_file and rks_file.filename else None,
        "rks_bytes": await rks_file.read() if rks_file and rks_file.filename else None,
        "boq_name": boq_file.filename if boq_file and boq_file.filename else None,
        "boq_bytes": await boq_file.read() if boq_file and boq_file.filename else None,
        "dp3_tuples": [(f.filename, await f.read()) for f in (dp3_files or []) if f and f.filename],
    }


@app.post("/api/tender/extract-context")
async def extract_context(
    rks_file: Optional[UploadFile] = File(None),
    rks_filepath: Optional[str] = Form(None),
    boq_file: Optional[UploadFile] = File(None),
    rks_artifact_id: Optional[str] = Form(None),
    dp3_files: Optional[List[UploadFile]] = File(None),
):
    """
    Extracts project metadata, CSMS risk, scope of work, HPS, and DP3 supporting documents from uploaded files.
    """
    uploads = await _read_extract_uploads(rks_file, boq_file, dp3_files)
    return await run_in_threadpool(_extract_context_sync, rks_filepath=rks_filepath,
                                   rks_artifact_id=rks_artifact_id, **uploads)


@app.post("/api/tender/extract-context/jobs")
async def extract_context_job(
    rks_file: Optional[UploadFile] = File(None),
    rks_filepath: Optional[str] = Form(None),
    boq_file: Optional[UploadFile] = File(None),
    rks_artifact_id: Optional[str] = Form(None),
    dp3_files: Optional[List[UploadFile]] = File(None),
):
    """Versi job dari extract-context: mengembalikan {job_id}; hasil lewat GET /api/jobs/{job_id}."""
    uploads = await _read_extract_uploads(rks_file, boq_file, dp3_files)
    job_id = jobs.submit("extract-context", _extract_context_sync, rks_filepath=rks_filepath,
                         rks_artifact_id=rks_artifact_id, **uploads)
    return {"job_id": job_id, "status": "queued"}


def _extract_context_sync(*, rks_name=None, rks_bytes=None, rks_filepath=None, boq_name=None,
                          boq_bytes=None, rks_artifact_id=None, dp3_tuples=None) -> Dict[str, Any]:
    """Logika ekstraksi sinkron (dipakai endpoint lama lewat threadpool dan versi job)."""
    content = rks_bytes
    dp3_tuples = list(dp3_tuples or [])
    rks_data: Dict[str, Any] = {}
    boq_data: Dict[str, Any] = {}
    dp3_data: Dict[str, Any] = {
        "files_processed": [],
        "files_skipped": [],
        "dp3_summary": "",
        "dp3_file_summaries": [],
    }

    # 1. Process RKS
    jobs.report_progress("Membaca dokumen RKS", 10)
    if rks_bytes is not None:
        rks_data = extract_rks_info(rks_bytes, filename=rks_name)
    elif rks_filepath and os.path.exists(rks_filepath):
        rks_data = extract_rks_info(rks_filepath)
    if rks_artifact_id and rks_data:
        from tools.rks.service import artifact_file, get_document
        try:
            manifest = get_document(rks_artifact_id)
            artifact_docx = artifact_file(rks_artifact_id, "docx")
            if rks_bytes is None or hashlib.sha256(content).hexdigest() != hashlib.sha256(artifact_docx.read_bytes()).hexdigest():
                rks_data.setdefault("issues", []).append("Berkas RKS tidak cocok dengan artifact; CSMS manifest diabaikan.")
            else:
                rks_data["officials_project_key"] = f"rks:{rks_artifact_id}"
                category = (manifest.get("csms_assessment") or {}).get("category")
                if category in {"HIGH", "MIDDLE", "LOW"}:
                    rks_data["resiko_csms"] = {"HIGH": "Tinggi", "MIDDLE": "Sedang", "LOW": "Rendah"}[category]
                    rks_data.setdefault("sources", {})["resiko_csms"] = {
                        "filename": f"RKS-{rks_artifact_id[:8]}", "location": "manifest RKS, penilaian CSMS"}
                else:
                    rks_data["resiko_csms"] = None
                    rks_data.setdefault("sources", {}).pop("resiko_csms", None)
                    rks_data.setdefault("issues", []).append("Penilaian CSMS artifact belum pasti; isi manual.")
        except (OSError, ValueError, KeyError):
            rks_data.setdefault("issues", []).append("Manifest RKS tidak tersedia untuk verifikasi CSMS.")

    # 2. Process BOQ
    if boq_bytes is not None:
        jobs.report_progress("Membaca BoQ", 25)
        boq_data = extract_boq_info(boq_bytes, filename=boq_name)

    user_rks_given, user_boq_given = bool(rks_data), bool(boq_data)

    # 3. Process DP3 (Dokumen Pendukung Pemilihan Pengadaan)
    if dp3_tuples:
        jobs.report_progress("Menganalisis dokumen pendukung (DP3), tahap ini bisa beberapa menit", 40)
        dp3_data = extract_dp3_info(dp3_tuples)
        # Berkas RKS/BoQ yang diunggah pengguna tetap menang; DP3 hanya mengisi yang belum ada.
        if not rks_data and dp3_data.get("rks_info"):
            rks_data = dp3_data["rks_info"]
        if not boq_data and dp3_data.get("boq_info"):
            boq_data = dp3_data["boq_info"]
    jobs.report_progress("Menyusun hasil", 90)

    # Merge context summaries
    context_parts = []
    if rks_data.get("context_summary"):
        context_parts.append(rks_data["context_summary"])
    if boq_data.get("summary"):
        context_parts.append(boq_data["summary"])
    base_summary = "\n\n".join(context_parts)

    full_context_parts = list(context_parts)
    if dp3_data.get("dp3_summary"):
        full_context_parts.append(f"--- DOKUMEN PENDUKUNG (DP3) ---\n{dp3_data['dp3_summary']}")

    dp3_issues = [f"{s['filename']}: {s['reason']}" for s in dp3_data.get("files_skipped", [])]

    def _user(field, data, given):
        value = data.get(field) if given else None
        return value, (data.get("sources", {}).get(field) if value not in (None, "") else None)

    field_status = build_field_status({
        "nama_pengadaan": _user("nama_pengadaan", rks_data, user_rks_given),
        "resiko_csms": _user("resiko_csms", rks_data, user_rks_given),
        "prime_cost": _user("prime_cost", boq_data, user_boq_given),
        "total_dengan_kr": _user("total_dengan_kr", boq_data, user_boq_given),
    }, dp3_data.get("dp3_fields") or {})
    value_of = lambda field: field_status[field]["value"]
    field_sources = {f: v["source"] for f, v in field_status.items() if v.get("source")}
    # DP3 sudah mengisi HPS dari OE: pesan "tidak ditemukan di BOQ" tidak lagi relevan untuk nilai yang terisi.
    boq_issues = [i for i in boq_data.get("issues", [])
                  if not ("Prime Cost tidak ditemukan" in i and value_of("prime_cost") is not None)
                  and not ("Total HPS termasuk" in i and value_of("total_dengan_kr") is not None)]
    missing_issues = [f"{v['label']} tidak ditemukan di dokumen; isi manual."
                      for v in field_status.values() if v["status"] == "tidak ditemukan"
                      and (dp3_tuples or user_rks_given or user_boq_given)]

    return {
        "status": "success",
        "nama_pengadaan": value_of("nama_pengadaan") or "",
        "resiko_csms": value_of("resiko_csms"),
        "officials": rks_data.get("officials", {}),
        "officials_project_key": rks_data.get("officials_project_key"),
        "prime_cost": value_of("prime_cost"),
        "total_dengan_kr": value_of("total_dengan_kr"),
        "total_dengan_kr_tidak_dibulatkan": (dp3_data.get("dp3_fields") or {}).get("_extra", {}).get(
            "total_dengan_kr_tidak_dibulatkan"),
        "tkdn_minimal": value_of("tkdn_minimal"),
        "metode_pemenuhan": value_of("metode_pemenuhan"),
        "jenis_kontrak": value_of("jenis_kontrak"),
        "golongan_usaha": value_of("golongan_usaha"),
        "jangka_waktu_hari": value_of("jangka_waktu_hari"),
        "field_status": field_status,
        "field_sources": field_sources,
        "boq_items": boq_data.get("items", []),
        "base_context_summary": base_summary,
        "combined_context_summary": "\n\n".join(full_context_parts),
        "sources": {**rks_data.get("sources", {}), **boq_data.get("sources", {}), **field_sources},
        "issues": rks_data.get("issues", []) + boq_issues + dp3_issues + missing_issues
                  + (dp3_data.get("dp3_fields") or {}).get("_issues", []),
        "dp3_summary": dp3_data.get("dp3_summary", ""),
        "dp3_summary_source": dp3_data.get("dp3_summary_source"),
        "dp3_file_summaries": dp3_data.get("dp3_file_summaries", []),
        "dp3_files_processed": dp3_data.get("files_processed", []),
        "dp3_files_skipped": dp3_data.get("files_skipped", []),
        "dp3_documents": dp3_data.get("dp3_documents", []),
    }


@app.post("/api/tender/generate")
def generate_tender(payload: TenderGenerateRequest):
    """
    Generates Dokumen Tender JSON via LLM and renders it into a formal Pertamina DOCX file.
    """
    return _generate_tender_sync(payload)


@app.post("/api/tender/generate/jobs")
def generate_tender_job(payload: TenderGenerateRequest):
    """Versi job dari generate: mengembalikan {job_id}; hasil lewat GET /api/jobs/{job_id}."""
    job_id = jobs.submit("tender-generate", _generate_tender_sync, payload)
    return {"job_id": job_id, "status": "queued"}


# Generator memakai state global (_active_tender_store["current_draft"]) antara generate lalu export,
# jadi dua proses tender tidak boleh berjalan bersamaan.
_TENDER_LOCK = threading.Lock()


def _generate_tender_sync(payload: TenderGenerateRequest):
    try:
        requested_filename = (payload.output_filename or "").strip()
        if (
            requested_filename in {".", ".."}
            or "/" in requested_filename
            or "\\" in requested_filename
        ):
            raise HTTPException(
                status_code=422,
                detail="output_filename harus berupa nama file tanpa path.",
            )

        # Convert request model to kwargs dictionary
        kwargs = payload.model_dump()
        optional_fields = {
            "HPS Prime Cost": payload.prime_cost,
            "Total HPS": payload.total_dengan_kr,
            "Nomor tender": payload.nomor_tender,
            "Tanggal dokumen": payload.tanggal,
            "Metode pemenuhan": payload.metode_pemenuhan,
            "Jenis kontrak": payload.jenis_kontrak,
            "Risiko CSMS": payload.resiko_csms,
        }
        missing_fields = [name for name, value in optional_fields.items()
                          if not value or not str(value).strip()]

        with _TENDER_LOCK:
            jobs.report_progress("Menyusun draft dokumen tender dengan AI (bisa beberapa menit)", 15)
            # 1. Generate tender document draft via LLM
            msg = generate_tender_document.invoke(kwargs)
            if "Error" in msg:
                raise HTTPException(status_code=500, detail=msg)

            # 2. Inject BOQ items into Lampiran 5B if provided
            draft = _active_tender_store.get("current_draft")
            if draft and payload.boq_items:
                draft["lampiran_5b_boq_items"] = payload.boq_items

            # 3. Export to DOCX
            jobs.report_progress("Membuat berkas DOCX", 75)
            output_filename = payload.output_filename or ""
            export_msg = export_tender_to_docx.invoke({"output_filename": output_filename})

            if "Error" in export_msg:
                raise HTTPException(status_code=500, detail=export_msg)

        # Extract file path
        file_path = export_msg.replace("📄 File: ", "").strip()
        filename = os.path.basename(file_path)
        contract_id = None
        contract_archive_warning = None
        try:
            rks_artifact_id = payload.rks_artifact_id
            if rks_artifact_id:
                from tools.rks.service import artifact_file
                artifact_file(rks_artifact_id, "docx")
            contract_id = ContractArchive().save(
                project_name=payload.nama_pengadaan,
                tender_filename=filename,
                tender_sha256=hashlib.sha256(Path(file_path).read_bytes()).hexdigest(),
                contract_docx=render_contract_to_docx_bytes(draft),
                rks_artifact_id=rks_artifact_id,
            )
        except Exception as exc:
            contract_archive_warning = f"Tender berhasil dibuat, tetapi rancangan kontrak belum tersimpan di gudang: {exc}"

        return {
            "status": "success",
            "message": ("Draft Dokumen Tender berhasil dibuat dengan placeholder."
                        if missing_fields else "Dokumen Tender berhasil dibuat!"),
            "filename": filename,
            "filepath": file_path,
            "download_url": f"/api/tender/download/{filename}",
            "contract_id": contract_id,
            "contract_archive_warning": contract_archive_warning,
            "details": {
                "nama_pengadaan": payload.nama_pengadaan,
                "nomor_tender": payload.nomor_tender,
                "resiko_csms": payload.resiko_csms,
                "missing_fields": missing_fields,
                "kriteria_teknis_count": len(draft.get("lampiran_2a_evaluasi_teknis", [])) if draft else 0
            }
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/tender/download/{filename}")
def download_tender_docx(filename: str):
    """
    Serves the generated DOCX file for download.
    """
    safe_filename = os.path.basename(filename)
    file_path = OUTPUT_DIR / safe_filename

    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"File {safe_filename} tidak ditemukan.")

    return FileResponse(
        path=str(file_path),
        filename=safe_filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


@app.get("/api/download/{filename}")
def download_file(filename: str):
    """
    General file download endpoint for any converted or generated DOCX/PDF files.
    """
    safe_filename = os.path.basename(filename)
    file_path = OUTPUT_DIR / safe_filename

    if not file_path.exists():
        # Search output directory recursively
        candidates = list(OUTPUT_DIR.glob(f"**/{safe_filename}"))
        if candidates:
            file_path = candidates[0]
        else:
            raise HTTPException(status_code=404, detail=f"File {safe_filename} tidak ditemukan.")

    media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if safe_filename.lower().endswith(".pdf"):
        media_type = "application/pdf"

    return FileResponse(
        path=str(file_path),
        filename=safe_filename,
        media_type=media_type,
        content_disposition_type="attachment",
    )


if __name__ == "__main__":
    import uvicorn
    # Plain ASCII: Windows consoles using cp1252 crash on emoji output.
    print(f"Starting Pertamina Tender Generator API on http://{HOST}:{PORT}")
    uvicorn.run(
        "api.main:app",
        host=HOST,
        port=PORT,
        reload=True,
        reload_dirs=["api", "tools", "rag"],
        reload_includes=["*.py"],
        reload_excludes=[".venv", "Frontend", "node_modules", "dist", "output", ".git", "__pycache__"],
    )

