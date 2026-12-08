"""
FastAPI Router for Pertamina Contract Amendment Generation.
Provides RESTful endpoints for the React frontend:
- GET  /api/amendment/contracts                - list available contracts (+ default IKN template)
- GET  /api/amendment/contract-context/{id}    - get pre-filled context parameters
- POST /api/amendment/generate                 - generate complete DOCX with Lampiran B-I, C-I, D-II, G-II
- GET  /api/amendment/download/{filename}      - download generated DOCX file
- GET  /api/amendment/list                     - list recent generated amendments
"""
from __future__ import annotations

import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, field_validator

from api import jobs

from tools.tender.contract_archive import ContractArchive
from tools.amendment.archive import AmendmentArchive, build_amendment_filename
from tools.amendment import rekap
from tools.amendment.autofill import JENIS_ENUM, autofill_amandemen
from tools.amendment.builder import build_amendment_docx, lampiran_untuk
from tools.amendment.extractor import extract_context_from_contract
from tools.amendment.waktu import hitung_waktu
from tools.extract import upload
from tools.extract.pages import parse_tanggal_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/amendment", tags=["amendment"])

OUTPUT_DIR = Path("./output")


class BarisRekap(BaseModel):
    """Satu baris rekap harga Lampiran C (T-01): angka kosong = 0 dan dirender "-"."""
    uraian: str = ""
    material: Optional[float] = Field(default=None, ge=0)
    jasa: Optional[float] = Field(default=None, ge=0)


class AmendmentGenerateRequest(BaseModel):
    """Data proyek tidak punya bawaan IKN: field kosong/None diberi placeholder oleh builder (K§11)."""
    contract_id: Optional[str] = "template_ikn"
    project_name: str = Field(min_length=1)
    contract_ref: Optional[str] = None
    contract_date: Optional[str] = None
    amendment_level: str = "Amendemen I"
    tanggal_amendemen: str = ""
    company_name: str = "PT Pertamina Patra Niaga"
    company_office: str = "Jakarta Selatan dan berkantor pusat di Gedung Wisma Tugu II Lantai 2, Jalan HR. Rasuna Said Kav. C7-9, Kota Administrasi Jakarta Selatan, Provinsi DKI Jakarta"
    company_rep_name: Optional[str] = None
    company_rep_title: Optional[str] = None
    contractor_name: Optional[str] = None
    contractor_office: Optional[str] = None
    contractor_rep_name: Optional[str] = None
    contractor_rep_title: Optional[str] = None
    nilai_pekerjaan_baru: Optional[float] = Field(default=None, ge=0)
    tanggal_sp3mk: Optional[str] = None
    nomor_sp3mk: Optional[str] = None
    durasi_bulan_pemeliharaan: Optional[int] = None
    tanggal_berlaku_amendemen: Optional[str] = None
    mpp_hari: Optional[int] = None
    mpl_hari: Optional[int] = None
    mpa_hari: Optional[int] = None
    mpl_tanggal: Optional[str] = None
    mpa_tanggal: Optional[str] = None
    durasi_kontrak_hari: Optional[int] = None
    tanggal_akhir_kontrak: Optional[str] = None
    lingkup_pekerjaan: Optional[str] = None
    tambahan_pekerjaan: Optional[str] = None
    dasar_dokumen: Optional[List[str]] = None
    dokumen_pengadaan: Optional[List[str]] = None
    portal_autentifikasi: str = "https://tte.komdigi.go.id/verifyPDF"
    # Tambahan kontrak-02 §9.3 (bawaan = perilaku lama)
    jenis_amandemen: List[str] = []
    tanggal_mulai_pekerjaan: Optional[str] = None
    mpl_awal_hari: Optional[int] = Field(default=None, ge=0)
    tambahan_hari: Optional[int] = Field(default=None, ge=0)
    masa_pemeliharaan_hari: Optional[int] = Field(default=None, ge=0)
    huruf_awal_dasar: Optional[str] = Field(default=None, pattern=r"^[a-z]$")
    field_status: Optional[Dict[str, Any]] = None
    # T-01 rekap Lampiran C (brief-04 §2.2)
    rekap_harga: Optional[List[BarisRekap]] = None
    persen_risiko: float = Field(default=8.0, ge=0, le=100)
    pembulatan_rekap: Optional[float] = Field(default=None, ge=0)
    # Lampiran B-II (rincian lingkup): [{title, sub_items: [str | {title, bullets}]}]
    scope_items: Optional[List[Any]] = None

    @field_validator("scope_items")
    @classmethod
    def _scope_valid(cls, nilai: Optional[List[Any]]) -> Optional[List[Any]]:
        if nilai is None:
            return None
        for butir in nilai:
            if isinstance(butir, str):
                continue
            if not isinstance(butir, dict) or not isinstance(butir.get("title", ""), str):
                raise ValueError("scope_items harus berupa daftar {title, sub_items}.")
            if not isinstance(butir.get("sub_items", []), list):
                raise ValueError("sub_items pada scope_items harus berupa daftar.")
        return nilai

    @field_validator("jenis_amandemen")
    @classmethod
    def _jenis_valid(cls, nilai: List[str]) -> List[str]:
        salah = [j for j in nilai if j not in JENIS_ENUM]
        if salah:
            raise ValueError(f"Jenis amandemen tidak dikenal: {', '.join(salah)}. Pilih waktu, nilai, atau lingkup.")
        return list(dict.fromkeys(nilai))


class HitungWaktuRequest(BaseModel):
    tanggal_mulai: str
    mpl_awal_hari: int
    tambahan_hari: int
    mpa_hari: int
    masa_pemeliharaan_hari: int
    durasi_kontrak_hari: int


KETERANGAN_LAMPIRAN = {
    "B": "Lingkup Pekerjaan",
    "C": "Harga Kontrak dan Ketentuan Pembayaran",
    "D": "Jangka Waktu dan Jadwal Pelaksanaan Pekerjaan",
    "G": "Dokumen Pengadaan dan Berita Acara",
}


def _peringatan_generate(params: Dict[str, Any], bernilai: bool) -> Optional[str]:
    """Peringatan respons generate: hanya selisih total rekap vs Nilai Pekerjaan Baru (bukan blokir)."""
    hasil = rekap.hitung_rekap(params.get("rekap_harga") or [], params.get("persen_risiko", 8.0),
                               params.get("pembulatan_rekap"), params.get("nilai_pekerjaan_baru"))
    pesan = []
    if hasil:
        pesan += hasil["peringatan"]
    return " ".join(pesan) or None


@router.get("/contracts")
def list_available_contracts():
    """
    Returns contracts available in Gudang Kontrak plus the official DPPU IKN template.
    """
    items = [
        {
            "id": "template_ikn",
            "project_name": "Pembangunan DPPU Nusantara Ibu Kota Negara (IKN) – Penajam Paser Utara",
            "contract_ref": "SP-068/PND900000/2024-S0",
            "contract_date": "25 April 2024",
            "contractor_name": "PT PGAS Solution",
            "is_default_template": True,
        }
    ]
    try:
        archive = ContractArchive()
        db_contracts = archive.list()
        for c in db_contracts:
            items.append({
                "id": c["id"],
                "project_name": c["project_name"],
                "contract_ref": c.get("contract_filename", ""),
                "contract_date": c.get("created_at", "")[:10] if c.get("created_at") else "",
                "contractor_name": "Kontraktor Terdaftar",
                "is_default_template": False,
            })
    except Exception:
        pass
    return {"contracts": items}


@router.get("/contract-context/{contract_id}")
def get_contract_context(contract_id: str):
    """
    Returns initial extracted parameters and default annex data for the selected contract.
    """
    if contract_id == "template_ikn":
        contract_data = {
            "id": "template_ikn",
            "project_name": "Pembangunan DPPU Nusantara Ibu Kota Negara (IKN) – Penajam Paser Utara",
            "contract_ref": "SP-068/PND900000/2024-S0",
            "docx": b"",
        }
    else:
        try:
            archive = ContractArchive()
            contract_data = archive.get(contract_id)
        except Exception as e:
            raise HTTPException(status_code=404, detail=f"Kontrak tidak ditemukan: {e}")

    extracted = extract_context_from_contract(contract_data)
    return {"context": extracted}


@router.post("/generate")
def generate_amendment(payload: AmendmentGenerateRequest):
    """
    Generates complete DOCX amendment package (Pokok-Pokok Kontrak + Lampiran B-I, C-I, D-II, G-II & Divider).
    """
    try:
        params = payload.model_dump()
        docx_bytes = build_amendment_docx(params)

        amend_id = None
        filename = ""
        peringatan_arsip = None
        try:
            archive = AmendmentArchive()
            amend_id, filename = archive.save(
                project_name=payload.project_name,
                amendment_level=payload.amendment_level,
                amendment_docx=docx_bytes,
                contract_draft_id=payload.contract_id if payload.contract_id != "template_ikn" else None,
                metadata=params,
            )
        except Exception as exc:
            # DB tidak tersedia: dokumen tetap dibuat dan disimpan ke disk; ID tidak dipalsukan.
            # Hanya nama kelas galat yang dicatat agar connection string/secret tidak ikut tercetak.
            logger.warning("Penyimpanan arsip amandemen gagal (%s); dokumen tetap dibuat.", type(exc).__name__)
            from uuid import uuid4
            amend_id = None
            filename = build_amendment_filename(payload.project_name, payload.amendment_level, uuid4().hex)
            peringatan_arsip = "Draf tidak tersimpan di arsip."

        # Ensure saved to ./output directory
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        out_file = OUTPUT_DIR / filename
        out_file.write_bytes(docx_bytes)

        if payload.jenis_amandemen:
            lampiran = lampiran_untuk(params)
            annexes = ["Pokok-Pokok Kontrak (3 Halaman & Tabel Tanda Tangan)"]
            annexes += [f"Lampiran {nama} ({KETERANGAN_LAMPIRAN.get(nama[:1], 'Lampiran')})" for nama in lampiran]
            annexes.append("Lembar Pembatas Resmi (LAMPIRAN AMENDEMEN)")
            message = ("Dokumen Amandemen berhasil digenerate lengkap dengan "
                       f"Lampiran {', '.join(lampiran)}, dan Lembar Pembatas!")
        else:
            annexes = None
            message = "Dokumen Amandemen berhasil digenerate lengkap dengan Lampiran B-I, C-I, D-II, G-II, dan Lembar Pembatas!"
        return {
            "status": "success",
            "message": message,
            "peringatan": " ".join(p for p in (_peringatan_generate(params, "nilai" in payload.jenis_amandemen),
                                               peringatan_arsip) if p) or None,
            "filename": filename,
            "download_url": f"/api/amendment/download/{filename}",
            "amendment_id": amend_id,
            "project_name": payload.project_name,
            "amendment_level": payload.amendment_level,
            "annexes": annexes if annexes is not None else [
                "Pokok-Pokok Kontrak (3 Halaman & Tabel Tanda Tangan)",
                "Lampiran B-I (Lingkup Pekerjaan Persiapan, Sipil, Mekanikal, Elektrikal, HSE)",
                "Lampiran C-I (Tabel Rekapitulasi Harga 15 Baris & Margin 8%)",
                f"Lampiran D-II (Jadwal MPP {payload.mpp_hari or '[..]'} Hari, MPL {payload.mpl_hari or '[..]'} Hari, MPA {payload.mpa_hari or '[..]'} Hari)",
                "Lampiran G-II (4 Dokumen Pengadaan & Berita Acara)",
                "Lembar Pembatas Resmi (LAMPIRAN AMENDEMEN)"
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Gagal menyusun dokumen amandemen: {e}") from e


@router.get("/download/{filename}")
def download_amendment_docx(filename: str):
    """
    Serves the generated amendment DOCX file for download.
    """
    safe_filename = os.path.basename(filename)
    file_path = OUTPUT_DIR / safe_filename

    if not file_path.exists():
        candidates = list(OUTPUT_DIR.glob(f"**/{safe_filename}"))
        if candidates:
            file_path = candidates[0]
        else:
            try:
                record = AmendmentArchive().get_by_filename(safe_filename)
            except Exception:
                record = None
            if record and record.get("docx"):
                return Response(
                    content=record["docx"],
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'},
                )
            raise HTTPException(status_code=404, detail=f"File amandemen {safe_filename} tidak ditemukan.")

    return FileResponse(
        path=str(file_path),
        filename=safe_filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        content_disposition_type="attachment",
    )


@router.get("/list")
def list_amendments():
    """
    Returns list of recently generated amendments.
    """
    try:
        archive = AmendmentArchive()
        return {"amendments": archive.list()}
    except Exception:
        return {"amendments": []}


# ---------------------------------------------------------------------------
# Isi otomatis (kontrak-02 §9.2)
# ---------------------------------------------------------------------------

@router.post("/hitung-waktu")
def hitung_waktu_endpoint(payload: HitungWaktuRequest):
    """Satu-satunya tempat rumus tanggal amandemen (§8); frontend tidak menghitung sendiri."""
    mulai = parse_tanggal_id(payload.tanggal_mulai)
    if mulai is None:
        raise HTTPException(status_code=422, detail="Tanggal mulai tidak valid. Gunakan format 2025-01-10 atau 10 Januari 2025.")
    try:
        return hitung_waktu(mulai, payload.mpl_awal_hari, payload.tambahan_hari, payload.mpa_hari,
                            payload.masa_pemeliharaan_hari, payload.durasi_kontrak_hari)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _form_bool(value: Optional[str], default: bool = True) -> bool:
    """Bool dari field form teks (sama dengan api.main._form_bool). `bool = Form(True)` tidak dipakai: FastAPI 0.157
    membaca field yang tidak dikirim sebagai False, sehingga bawaan True hilang dan LLM mati diam-diam."""
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() not in {"0", "false", "no", "off", "tidak"}


def _autofill_sync(*, contract_id, contract_file, dasar_files, use_llm: bool, dilewati=None) -> Dict[str, Any]:
    record = None
    jumlah = 0
    if contract_id and not contract_file:
        try:
            record = ContractArchive().get(contract_id)
        except KeyError:
            raise HTTPException(status_code=404, detail="Kontrak induk tidak ditemukan di Gudang Kontrak.")
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc))
    if contract_id and contract_id != "template_ikn":
        try:
            jumlah = AmendmentArchive().hitung_per_kontrak(contract_id)
        except Exception:
            jumlah = 0
    hasil = autofill_amandemen(record, contract_file, dasar_files, jumlah_amandemen_arsip=jumlah,
                               pakai_llm=use_llm, progres=jobs.report_progress)
    for item in dilewati or []:
        hasil["issues"].append(f"{item['filename']} dilewati: {item['reason']}.")
    return hasil


@router.post("/autofill/jobs")
async def autofill_amendment_job(
    contract_id: Optional[str] = Form(None),
    contract_file: Optional[UploadFile] = File(None),
    files: Optional[List[UploadFile]] = File(None),
    use_llm: Optional[str] = Form(None),
):
    """Mulai job isi otomatis; hasil lewat GET /api/jobs/{job_id}."""
    ada_file = bool(contract_file and contract_file.filename)
    if contract_id == "template_ikn":
        raise HTTPException(status_code=422, detail="Isi otomatis tidak berlaku untuk template IKN.")
    if not contract_id and not ada_file:
        raise HTTPException(status_code=422, detail="Pilih kontrak induk dari Gudang Kontrak atau unggah DOCX/PDF kontrak induk.")
    induk = None
    if ada_file:
        if not contract_file.filename.lower().endswith((".docx", ".pdf")):
            raise HTTPException(status_code=422, detail="Kontrak induk harus DOCX atau PDF.")
        induk = (contract_file.filename, await contract_file.read())
    dasar = [(f.filename, await f.read()) for f in (files or []) if f and f.filename]
    try:
        upload.validasi_unggahan(([induk] if induk else []) + dasar)
        dasar, dilewati = upload.siapkan_unggahan(dasar)
    except upload.UnggahanDitolak as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    job_id = jobs.submit("amendment-autofill", _autofill_sync, contract_id=contract_id, contract_file=induk,
                         dasar_files=dasar, use_llm=_form_bool(use_llm, True), dilewati=dilewati)
    return {"job_id": job_id, "status": "queued"}
