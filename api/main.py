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
from tools.tender.filenames import safe_title
from tools.tender.contract import render_rancangan_kontrak_docx
from tools.tender.docx_preview import docx_blocks
from tools.tender.paket import load_paket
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
    # Gelombang 3c (opsional; klien lama tidak perlu mengirim)
    golongan_usaha: str = Field(default="", pattern="^(|Kecil|Menengah|Besar)$")
    jangka_waktu_hari: Optional[int] = Field(default=None, ge=0)
    # True: Dokumen Tender tanpa Bagian B; Rancangan Kontrak dibuat terpisah lewat /api/tender/contract/jobs.
    separate_contract: bool = False


class ContractRequest(BaseModel):
    """Data untuk Rancangan Kontrak (DOCX terpisah). Semua field opsional kecuali judul; kosong = placeholder."""
    nama_pengadaan: str = Field(min_length=1)
    nomor_tender: str = ""
    nomor_kontrak: str = ""
    resiko_csms: str = Field(default="", pattern="^(|Tinggi|Sedang|Rendah)$")
    golongan_usaha: str = Field(default="", pattern="^(|Kecil|Menengah|Besar)$")
    jenis_kontrak: str = ""
    prime_cost: Optional[float] = Field(default=None, ge=0)
    total_dengan_kr: Optional[float] = Field(default=None, ge=0)
    tkdn_minimal: Optional[float] = Field(default=None, ge=0, le=100)
    jangka_waktu_hari: Optional[int] = Field(default=None, ge=0)
    mpa_hari: Optional[int] = Field(default=None, ge=0)
    pejabat_berwenang: str = ""
    pengawas_pekerjaan: str = ""
    boq_items: Optional[List[Dict[str, Any]]] = None
    rks_artifact_id: Optional[str] = None
    # Dipakai hanya bila artifact RKS tidak menyediakan teks lingkup (paket/ekstraksi DOCX).
    lingkup_teks: Optional[str] = None
    lingkup_sumber: str = ""
    tender_filename: str = ""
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
        if not f.name.startswith(("Dokumen_Tender", "Rancangan_Kontrak")):
            docx_files.append({
                "filename": f.name,
                "filepath": str(f.resolve()),
                "size_kb": round(f.stat().st_size / 1024, 1),
                "modified": f.stat().st_mtime
            })
    return {"files": docx_files[:10]}


def _form_bool(value: Optional[str], default: bool = True) -> bool:
    """Bool dari field form teks. `bool = Form(True)` tidak dipakai: FastAPI 0.157 membaca field yang tidak
    dikirim sebagai False (semantik checkbox), sehingga bawaan True hilang dan LLM mati diam-diam."""
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() not in {"0", "false", "no", "off", "tidak"}


async def _read_extract_uploads(rks_file, boq_file, dp3_files) -> Dict[str, Any]:
    """Baca semua upload menjadi bytes (UploadFile tidak boleh dipakai setelah request selesai).

    Semua berkas divalidasi (maks 10 berkas, 20 MB per berkas; ZIP = 1 berkas) dan ZIP di dp3_files
    diekstrak aman (K§5.7a). `UnggahanDitolak` -> HTTP 422."""
    from tools.extract import upload
    rks_name = rks_file.filename if rks_file and rks_file.filename else None
    rks_bytes = await rks_file.read() if rks_name else None
    boq_name = boq_file.filename if boq_file and boq_file.filename else None
    boq_bytes = await boq_file.read() if boq_name else None
    dp3_raw = [(f.filename, await f.read()) for f in (dp3_files or []) if f and f.filename]
    try:
        semua = list(dp3_raw)
        if rks_name:
            semua.append((rks_name, rks_bytes))
        if boq_name:
            semua.append((boq_name, boq_bytes))
        upload.validasi_unggahan(semua)
        dp3_tuples, dilewati = upload.siapkan_unggahan(dp3_raw)
    except upload.UnggahanDitolak as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return {"rks_name": rks_name, "rks_bytes": rks_bytes, "boq_name": boq_name, "boq_bytes": boq_bytes,
            "dp3_tuples": dp3_tuples, "dp3_dilewati": dilewati}


@app.post("/api/tender/extract-context")
async def extract_context(
    rks_file: Optional[UploadFile] = File(None),
    rks_filepath: Optional[str] = Form(None),
    boq_file: Optional[UploadFile] = File(None),
    rks_artifact_id: Optional[str] = Form(None),
    dp3_files: Optional[List[UploadFile]] = File(None),
    use_llm: Optional[str] = Form(None),
):
    """
    Extracts project metadata, CSMS risk, scope of work, HPS, and DP3 supporting documents from uploaded files.
    """
    uploads = await _read_extract_uploads(rks_file, boq_file, dp3_files)
    return await run_in_threadpool(_extract_context_sync, rks_filepath=rks_filepath,
                                   rks_artifact_id=rks_artifact_id, use_llm=_form_bool(use_llm, True), **uploads)


@app.post("/api/tender/extract-context/jobs")
async def extract_context_job(
    rks_file: Optional[UploadFile] = File(None),
    rks_filepath: Optional[str] = Form(None),
    boq_file: Optional[UploadFile] = File(None),
    rks_artifact_id: Optional[str] = Form(None),
    dp3_files: Optional[List[UploadFile]] = File(None),
    use_llm: Optional[str] = Form(None),
):
    """Versi job dari extract-context: mengembalikan {job_id}; hasil lewat GET /api/jobs/{job_id}."""
    uploads = await _read_extract_uploads(rks_file, boq_file, dp3_files)
    job_id = jobs.submit("extract-context", _extract_context_sync, rks_filepath=rks_filepath,
                         rks_artifact_id=rks_artifact_id, use_llm=_form_bool(use_llm, True), **uploads)
    return {"job_id": job_id, "status": "queued"}


def _baca_berkas(path) -> Optional[bytes]:
    try:
        return Path(path).read_bytes() if path and os.path.exists(path) else None
    except OSError:
        return None


def _gabung_autofill_tender(field_status, dp3_data, rks_data, *, use_llm, extra_docs):
    """Jalankan autofill_tender (K§6.3). Nilai pengguna (`asal`) tetap menang dan tidak dikirim ke LLM;
    key lama FIELD_LABELS dipertahankan dan key baru §6 ditambahkan. Mengembalikan (field_status, issues)."""
    from tools.extract.pages import read_pages
    from tools.tender.autofill import autofill_tender
    docs = list(dp3_data.get("dp3_docs") or [])
    for name, raw, peran in extra_docs:
        if name and raw:
            try:
                dok = read_pages(name, raw)
            except Exception:
                continue
            dok["peran"] = peran
            docs.append(dok)
    pengguna = {k for k, v in field_status.items() if v.get("asal")}
    hasil = autofill_tender(docs, dp3_data.get("dp3_fields") or {}, rks_data.get("officials"),
                            pakai_llm=use_llm, sudah_ada=pengguna)
    gabung = dict(hasil["field_status"])
    for key in pengguna:
        lama = field_status[key]
        gabung[key] = {**lama, "metode": "pengguna", "perlu_dicek": False, "alternatif": [], "konflik": [],
                       "catatan": "", "source": lama.get("source") or {
                           "filename": "", "halaman": None, "location": "berkas yang diunggah", "kutipan": ""}}
    return gabung, hasil["issues"]


def _extract_context_sync(*, rks_name=None, rks_bytes=None, rks_filepath=None, boq_name=None,
                          boq_bytes=None, rks_artifact_id=None, dp3_tuples=None, use_llm: bool = True,
                          dp3_dilewati=None) -> Dict[str, Any]:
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

    # Paket pengadaan dari artifact RKS (?rks=<id>): judul, CSMS, golongan usaha, jangka waktu, lingkup.
    paket = None
    if rks_artifact_id and rks_bytes is None and not rks_filepath:
        try:
            paket = load_paket(rks_artifact_id)
        except (OSError, ValueError, KeyError):
            rks_data.setdefault("issues", []).append("Artifact RKS tidak ditemukan; isi data paket manual.")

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

    user_values = {
        "nama_pengadaan": _user("nama_pengadaan", rks_data, user_rks_given),
        "resiko_csms": _user("resiko_csms", rks_data, user_rks_given),
        "prime_cost": _user("prime_cost", boq_data, user_boq_given),
        "total_dengan_kr": _user("total_dengan_kr", boq_data, user_boq_given),
    }
    if paket:
        user_rks_given = True
        where = "paket RKS" if paket["sumber"] == "paket" else "ekstraksi DOCX RKS (artifact tanpa paket)"
        for field, key in (("nama_pengadaan", "judul"), ("resiko_csms", "kualifikasi_csms"),
                           ("golongan_usaha", "golongan_usaha"), ("jangka_waktu_hari", "jangka_waktu_hari")):
            if user_values.get(field, (None, None))[0] in (None, "") and paket.get(key) not in (None, ""):
                user_values[field] = (paket[key], {"filename": f"RKS-{rks_artifact_id[:8]}", "location": where})
    field_status = build_field_status(user_values, dp3_data.get("dp3_fields") or {})
    field_status, autofill_issues = _gabung_autofill_tender(
        field_status, dp3_data, rks_data, use_llm=use_llm,
        extra_docs=[(rks_name, rks_bytes, "rks"), (os.path.basename(rks_filepath) if rks_filepath else None,
                                                     _baca_berkas(rks_filepath), "rks"),
                    (boq_name, boq_bytes, "boq")])
    value_of = lambda field: field_status[field]["value"]
    field_sources = {f: v["source"] for f, v in field_status.items() if v.get("source")}
    # DP3 sudah mengisi HPS dari OE: pesan "tidak ditemukan di BOQ" tidak lagi relevan untuk nilai yang terisi.
    boq_issues = [i for i in boq_data.get("issues", [])
                  if not ("Prime Cost tidak ditemukan" in i and value_of("prime_cost") is not None)
                  and not ("Total HPS termasuk" in i and value_of("total_dengan_kr") is not None)]
    from tools.tender.autofill import TENDER_SPECS
    sumber_mungkin = {sp.key for sp in TENDER_SPECS if sp.sumber_mungkin}
    missing_issues = [f"{v['label']} tidak ditemukan di dokumen; isi manual."
                      for k, v in field_status.items() if v["status"] == "tidak ditemukan"
                      and k in sumber_mungkin and (dp3_tuples or user_rks_given or user_boq_given)]

    # Teks lingkup untuk Lampiran B RK: paket RKS (persis) > hasil ekstraksi DP3; selalu dengan sumbernya.
    lingkup = None
    if paket and paket["ruang_lingkup"]["teks"]:
        lingkup = {"teks": paket["ruang_lingkup"]["teks"], "sumber": paket["ruang_lingkup"]["sumber"]}
    elif dp3_data.get("dp3_lingkup"):
        lingkup = dp3_data["dp3_lingkup"]

    return {
        "status": "success",
        "rks_artifact_id": rks_artifact_id if paket else None,
        "paket": ({k: paket[k] for k in ("sumber", "judul", "kualifikasi_csms", "golongan_usaha", "jenis_pengadaan",
                                         "jangka_waktu_hari", "tidak_ditemukan")} if paket else None),
        "lingkup_pekerjaan": lingkup,
        "mpa_hari": value_of("mpa_hari"),
        "nomor_tender": value_of("nomor_tender"),
        "pejabat_berwenang": value_of("pejabat_berwenang"),
        "pengawas_pekerjaan": value_of("pengawas_pekerjaan"),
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
        "issues": rks_data.get("issues", []) + boq_issues + dp3_issues + autofill_issues + missing_issues
                  + (dp3_data.get("dp3_fields") or {}).get("_issues", []),
        "dp3_summary": dp3_data.get("dp3_summary", ""),
        "dp3_summary_source": dp3_data.get("dp3_summary_source"),
        "dp3_file_summaries": dp3_data.get("dp3_file_summaries", []),
        "dp3_files_processed": dp3_data.get("files_processed", []),
        "dp3_files_skipped": list(dp3_dilewati or []) + dp3_data.get("files_skipped", []),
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


class _SkipArchive(Exception):
    pass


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
            export_msg = export_tender_to_docx.invoke({
                "output_filename": output_filename,
                "include_rancangan_kontrak": not payload.separate_contract})

            if "Error" in export_msg:
                raise HTTPException(status_code=500, detail=export_msg)

        # Extract file path
        file_path = export_msg.replace("📄 File: ", "").strip()
        filename = os.path.basename(file_path)
        contract_id = None
        contract_archive_warning = None
        try:
            if payload.separate_contract:
                # RK dibuat dan diarsipkan oleh job /api/tender/contract/jobs.
                raise _SkipArchive()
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
        except _SkipArchive:
            pass
        except Exception as exc:
            contract_archive_warning = f"Tender berhasil dibuat, tetapi rancangan kontrak belum tersimpan di gudang: {exc}"

        return {
            "status": "success",
            "message": ("Draft Dokumen Tender berhasil dibuat dengan placeholder."
                        if missing_fields else "Dokumen Tender berhasil dibuat!"),
            "filename": filename,
            "filepath": file_path,
            "download_url": f"/api/tender/download/{filename}",
            "preview_url": f"/api/tender/preview/{filename}",
            "contract_separate": payload.separate_contract,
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


# ---------------------------------------------------------------------------
# Gelombang 3c: info paket RKS, Rancangan Kontrak (DOCX terpisah), pratinjau, unduh
# ---------------------------------------------------------------------------

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@app.get("/api/tender/rks-info/{artifact_id}")
def rks_info(artifact_id: str):
    """Paket pengadaan dari artifact RKS (judul, CSMS, golongan usaha, lingkup).

    Memakai objek `paket` di manifest bila ada; artifact lama dibaca dari DOCX RKS (field yang tidak
    ditemukan terdaftar di `tidak_ditemukan`). Respons memuat `ruang_lingkup.teks` lengkap.
    """
    try:
        return load_paket(artifact_id)
    except (OSError, ValueError, KeyError):
        raise HTTPException(status_code=404, detail="Dokumen RKS tidak ditemukan.")


def _safe_docx_name(requested: str, default_stem: str, prefix: str) -> str:
    name = (requested or "").strip()
    if name in {".", ".."} or "/" in name or "\\" in name:
        raise HTTPException(status_code=422, detail="output_filename harus berupa nama file tanpa path.")
    if not name:
        name = f"{prefix}_{safe_title(default_stem)}"
    if not name.lower().endswith(".docx"):
        name += ".docx"
    return name


def _generate_contract_sync(payload: ContractRequest) -> Dict[str, Any]:
    name = _safe_docx_name(payload.output_filename, payload.nama_pengadaan, "Rancangan_Kontrak")
    if not name.startswith("Rancangan_Kontrak"):
        name = f"Rancangan_Kontrak_{name}"
    jobs.report_progress("Menyusun Rancangan Kontrak", 20)

    data = payload.model_dump()
    # Lampiran B: teks lingkup RKS persis. Paket RKS menang; payload hanya cadangan; tidak pernah diringkas.
    paket = None
    if payload.rks_artifact_id:
        try:
            paket = load_paket(payload.rks_artifact_id)
        except (OSError, ValueError, KeyError):
            paket = None
    if paket:
        if paket["ruang_lingkup"]["teks"]:
            data["lingkup_teks"] = paket["ruang_lingkup"]["teks"]
            data["lingkup_sumber"] = paket["ruang_lingkup"]["sumber"]
        if not data.get("jangka_waktu_hari") and paket.get("jangka_waktu_hari"):
            data["jangka_waktu_hari"] = paket["jangka_waktu_hari"]
    if not (data.get("lingkup_teks") or "").strip():
        data["lingkup_teks"], data["lingkup_sumber"] = None, ""
    elif not data.get("lingkup_sumber"):
        data["lingkup_sumber"] = "input pengguna"

    contract_docx = render_rancangan_kontrak_docx(data)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / name).write_bytes(contract_docx)

    jobs.report_progress("Menyimpan arsip Rancangan Kontrak", 80)
    contract_id = None
    archive_warning = None
    try:
        rks_artifact_id = payload.rks_artifact_id
        if rks_artifact_id:
            from tools.rks.service import artifact_file
            artifact_file(rks_artifact_id, "docx")
        tender_name = os.path.basename(payload.tender_filename or "")
        tender_path = OUTPUT_DIR / tender_name if tender_name else None
        tender_hash = hashlib.sha256(
            tender_path.read_bytes() if tender_path and tender_path.is_file() else contract_docx).hexdigest()
        contract_id = ContractArchive().save(
            project_name=payload.nama_pengadaan, tender_filename=tender_name, tender_sha256=tender_hash,
            contract_docx=contract_docx, rks_artifact_id=rks_artifact_id)
    except Exception as exc:  # arsip gagal tidak boleh menggagalkan unduhan
        archive_warning = f"Rancangan Kontrak berhasil dibuat, tetapi belum tersimpan di gudang: {exc}"

    missing = []
    if not payload.prime_cost:
        missing.append("HPS Prime Cost")
    if not payload.total_dengan_kr:
        missing.append("Total HPS")
    if not data.get("jangka_waktu_hari"):
        missing.append("Jangka waktu (MPL)")
    if not payload.mpa_hari:
        missing.append("Masa pemeliharaan (MPA)")
    if not data["lingkup_teks"]:
        missing.append("Lingkup pekerjaan (Lampiran B)")
    if not payload.boq_items:
        missing.append("Item BoQ (Lampiran C)")
    return {
        "status": "success",
        "message": "Rancangan Kontrak berhasil dibuat; data yang kosong ditandai placeholder.",
        "filename": name,
        "download_url": f"/api/tender/contract/download/{name}",
        "preview_url": f"/api/tender/preview/{name}",
        "contract_id": contract_id,
        "contract_archive_warning": archive_warning,
        "lingkup_sumber": data["lingkup_sumber"] or None,
        "missing_fields": missing,
    }


@app.post("/api/tender/contract")
def generate_contract(payload: ContractRequest):
    """Buat Rancangan Kontrak (DOCX terpisah dari Dokumen Tender), sinkron."""
    return _generate_contract_sync(payload)


@app.post("/api/tender/contract/jobs")
def generate_contract_job(payload: ContractRequest):
    """Versi job: mengembalikan {job_id}; hasil lewat GET /api/jobs/{job_id}."""
    _safe_docx_name(payload.output_filename, payload.nama_pengadaan, "Rancangan_Kontrak")  # validasi awal
    job_id = jobs.submit("tender-contract", _generate_contract_sync, payload)
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/tender/contract/download/{filename}")
def download_contract_docx(filename: str):
    """Unduh Rancangan Kontrak (.docx) hasil /api/tender/contract."""
    safe_filename = os.path.basename(filename)
    file_path = OUTPUT_DIR / safe_filename
    if not safe_filename.startswith("Rancangan_Kontrak") or not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"File {safe_filename} tidak ditemukan.")
    return FileResponse(path=str(file_path), filename=safe_filename, media_type=DOCX_MEDIA_TYPE,
                        content_disposition_type="attachment")


@app.get("/api/tender/preview/{filename}")
def preview_tender_docx(filename: str, max_blocks: int = 3000, offset: int = 0):
    """Pratinjau ringkas DOCX (Dokumen Tender atau Rancangan Kontrak) sebagai blok paragraf/tabel.

    Dokumen panjang dibaca per halaman: `offset` = indeks blok awal, `next_offset` di respons untuk halaman
    berikutnya, `sections` = daftar bagian (judul + indeks blok) untuk lompat langsung."""
    safe_filename = os.path.basename(filename)
    file_path = OUTPUT_DIR / safe_filename
    if not safe_filename.lower().endswith(".docx") or not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"File {safe_filename} tidak ditemukan.")
    try:
        preview = docx_blocks(file_path, max_blocks=max(1, min(max_blocks, 10000)), offset=max(0, offset))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Pratinjau gagal dibuat: {exc}") from exc
    return {"filename": safe_filename, **preview}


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
        # Check output/amendments explicitly, then search output directory recursively
        amend_path = OUTPUT_DIR / "amendments" / safe_filename
        if amend_path.exists():
            file_path = amend_path
        else:
            candidates = list(OUTPUT_DIR.glob(f"**/{safe_filename}"))
            if candidates:
                file_path = candidates[0]
            elif safe_filename.startswith("Amendemen_"):
                try:
                    from fastapi.responses import Response
                    from tools.amendment.archive import AmendmentArchive
                    record = AmendmentArchive().get_by_filename(safe_filename)
                    if record and record.get("docx"):
                        return Response(
                            content=record["docx"],
                            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'},
                        )
                except Exception:
                    pass
            if not file_path.exists():
                from fastapi.responses import Response
                from tools import generated_files
                stored = generated_files.ambil(safe_filename)
                if stored:
                    return Response(
                        content=stored[0],
                        media_type=stored[1],
                        headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'},
                    )
                raise HTTPException(
                    status_code=404,
                    detail=(
                        f"File {safe_filename} tidak ditemukan. Hasil konversi disimpan sementara di server "
                        "dan bisa hilang setelah server dimulai ulang. Minta asisten mengonversi dokumennya "
                        "lagi, lalu unduh dengan tautan yang baru."
                    ),
                )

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

