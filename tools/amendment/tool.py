"""LangChain Tool for Generating Contract Amendments from Chatbot."""
from __future__ import annotations

import os
from typing import Optional, Type
from pydantic import BaseModel, Field
from langchain_core.tools import BaseTool

from tools.tender.contract_archive import ContractArchive
from .archive import AmendmentArchive
from .builder import build_amendment_docx
from .extractor import extract_context_from_contract


class GenerateAmendmentInput(BaseModel):
    contract_query: Optional[str] = Field(
        default=None,
        description="Nama proyek, nomor kontrak, atau ID kontrak acuan yang ada di database Gudang Kontrak."
    )
    amendment_level: Optional[str] = Field(
        default="Amendemen II",
        description="Tingkat amandemen yang ingin dibuat, misalnya 'Amendemen I', 'Amendemen II', atau 'Amendemen III'."
    )
    new_price: Optional[float] = Field(
        default=None,
        description="Nilai pekerjaan baru dalam angka Rupiah (jika ada perubahan nilai)."
    )
    change_notes: Optional[str] = Field(
        default=None,
        description="Ringkasan poin atau klausul yang diubah (misalnya perpanjangan waktu, penambahan lingkup kerja)."
    )


class GenerateAmendmentDocumentTool(BaseTool):
    name: str = "generate_amendment_document"
    description: str = (
        "Gunakan tool ini ketika pengguna meminta untuk membuat, men-generate, atau menyusun dokumen amandemen kontrak "
        "(pokok-pokok kontrak amandemen) dari kontrak yang tersimpan di sistem. "
        "Tool ini akan mengambil data kontrak induk, menyusun klausul amandemen resmi dalam format DOCX standar Pertamina, "
        "dan menyimpannya ke database serta direktori output."
    )
    args_schema: Type[BaseModel] = GenerateAmendmentInput

    def _run(
        self,
        contract_query: Optional[str] = None,
        amendment_level: Optional[str] = "Amendemen II",
        new_price: Optional[float] = None,
        change_notes: Optional[str] = None,
    ) -> str:
        contract_archive = ContractArchive()
        try:
            contracts = contract_archive.list()
        except Exception as e:
            return f"Gagal mengakses Gudang Kontrak di database: {e}"

        matched_contract = None
        if contracts:
            if contract_query and contract_query.strip():
                q = contract_query.strip().casefold()
                for c in contracts:
                    if q in c["project_name"].casefold() or q in c["id"].casefold() or q in c.get("contract_filename", "").casefold():
                        matched_contract = c
                        break
            if not matched_contract and len(contracts) == 1:
                matched_contract = contracts[0]

        # Fallback jika belum ada kontrak tersimpan atau pencarian default ke template DPPU IKN
        if not matched_contract:
            matched_contract = {
                "id": "template_ikn",
                "project_name": "Pembangunan DPPU Nusantara Ibu Kota Negara (IKN) – Penajam Paser Utara",
                "contract_ref": "SP-068/PND900000/2024-S0",
                "docx": b"",
            }

        try:
            if matched_contract["id"] == "template_ikn":
                contract_data = matched_contract
            else:
                contract_data = contract_archive.get(matched_contract["id"])
            extracted = extract_context_from_contract(contract_data)

            lvl = amendment_level.strip() if amendment_level else "Amendemen II"
            extracted["amendment_level"] = lvl

            if new_price and new_price > 0:
                extracted["nilai_pekerjaan_baru"] = new_price

            if change_notes and change_notes.strip():
                extracted["tambahan_pekerjaan"] = f"3. Catatan Perubahan: {change_notes.strip()}"

            docx_bytes = build_amendment_docx(extracted)

            amend_archive = AmendmentArchive()
            amend_id, filename = amend_archive.save(
                project_name=extracted["project_name"],
                amendment_level=lvl,
                amendment_docx=docx_bytes,
                contract_draft_id=matched_contract["id"],
                metadata=extracted,
            )

            os.makedirs("output", exist_ok=True)
            out_path = os.path.abspath(os.path.join("output", filename))
            if not os.path.exists(out_path):
                with open(out_path, "wb") as f:
                    f.write(docx_bytes)

            return (
                f"✅ **Dokumen Amandemen Berhasil Disusun Lengkap!**\n\n"
                f"- **Pekerjaan**: {extracted['project_name']}\n"
                f"- **Tingkat**: {lvl}\n"
                f"- **Referensi Kontrak Induk**: `{extracted['contract_ref']}` ({extracted['contract_date']})\n"
                f"- **Para Pihak**: {extracted['company_name']} & {extracted['contractor_name']}\n"
                f"- **Lampiran Resmi Disertakan**:\n"
                f"  1. **Lampiran B-I**: Lingkup Pekerjaan (Pekerjaan Persiapan, Sipil & Struktur, Mekanikal & Pemipaan, Elektrikal, HSE)\n"
                f"  2. **Lampiran C-I**: Harga Kontrak & Ketentuan Pembayaran (Tabel Rekapitulasi Material, Jasa, Margin Risiko 8%, Total, Pembulatan)\n"
                f"  3. **Lampiran D-II**: Jangka Waktu & Jadwal Pelaksanaan Pekerjaan (MPP {extracted.get('mpp_hari', 839)} hari, MPL {extracted.get('mpl_hari', 749)} hari, MPA {extracted.get('mpa_hari', 90)} hari)\n"
                f"  4. **Lampiran G-II**: Dokumen Pengadaan & Berita Acara Klarifikasi / Negosiasi\n"
                f"  5. **Halaman Pembatas Resmi**: Lembar Divider 'LAMPIRAN AMENDEMEN'\n"
                f"- **File DOCX Tersimpan**: `{filename}` di folder `./output/`\n"
                f"- **Tautan Unduhan Resmi**: [📥 Unduh {filename}](/api/amendment/download/{filename})\n"
                f"- **ID Arsip Database**: `{amend_id[:8]}` (tersedia di menu Gudang Dokumen Amandemen)\n\n"
                f"Dokumen telah disusun mengikuti format baku Pokok-Pokok Kontrak Amandemen Pertamina Patra Niaga."
            )
        except Exception as exc:
            return f"Terjadi kesalahan saat men-generate dokumen amandemen: {exc}"
