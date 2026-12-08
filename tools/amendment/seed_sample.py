"""Seed official IKN amendment sample into amendment_drafts table."""
from tools.amendment.archive import AmendmentArchive
from tools.amendment.builder import (
    PLACEHOLDER_WAKIL_KONTRAKTOR,
    PLACEHOLDER_WAKIL_PERUSAHAAN,
    build_amendment_docx,
)

archive = AmendmentArchive()
archive.initialize()

existing = archive.list()
ikn_exists = any("DPPU Nusantara" in item["project_name"] for item in existing)

if not ikn_exists:
    ikn_params = {
        "project_name": "Pembangunan DPPU Nusantara Ibu Kota Negara (IKN) – Penajam Paser Utara",
        "contract_ref": "[Nomor Kontrak]",
        "contract_date": "[Tanggal Kontrak]",
        "amendment_level": "Amendemen II",
        "tanggal_amendemen": "[Tanggal Amendemen]",
        "prev_amendment_date": "[Tanggal Amendemen Sebelumnya]",
        "company_name": "PT Pertamina Patra Niaga",
        "company_office": "Jakarta Selatan dan berkantor pusat di Gedung Wisma Tugu II Lantai 2, Jalan HR. Rasuna Said Kav. C7-9, Kota Administrasi Jakarta Selatan, Provinsi DKI Jakarta",
        "company_rep_name": PLACEHOLDER_WAKIL_PERUSAHAAN,
        "company_rep_title": "Sr. Manager Opt. & Maint. Kalimantan",
        "contractor_name": "PT PGAS Solution",
        "contractor_office": "Jakarta Pusat dan berkantor pusat di Jakarta",
        "contractor_rep_name": PLACEHOLDER_WAKIL_KONTRAKTOR,
        "contractor_rep_title": "Direktur Teknik dan Pengembangan",
        "nilai_pekerjaan_baru": 12345600000,
        "tanggal_sp3mk": "[Tanggal SP3MK]",
        "nomor_sp3mk": "[Nomor SP3MK]",
        "durasi_bulan_pemeliharaan": 6,
        "tanggal_berlaku_amendemen": "[Tanggal Berlaku Amendemen]",
        "klausul_lampiran": (
            "Mengubah beberapa ketetuan dalam Lampiran B KONTRAK, Lampiran C KONTRAK, "
            "Lampiran D KONTRAK, Lampiran G KONTRAK, Lampiran D-I AMENDEMEN dan Lampiran G-I AMENDEMEN "
            "dengan perubahan yang masing-masing terdapat dalam Lampiran B-I AMENDEMEN II, "
            "Lampiran C-I AMENDEMEN II, Lampiran D-II AMENDEMEN II, dan Lampiran G-II AMENDEMEN II."
        ),
        "lingkup_pekerjaan": (
            "2. Pekerjaan yang harus dilaksanakan oleh KONTRAKTOR adalah Pembangunan DPPU Nusantara "
            "Ibu Kota Negara (IKN) – Penajam Paser Utara dengan ruang lingkup sebagaimana diuraikan dalam "
            "Lampiran B-I AMENDEMEN II."
        ),
        "tambahan_pekerjaan": "",
        "dasar_dokumen": [],
        "portal_autentifikasi": "https://tte.komdigi.go.id/verifyPDF"
    }
    docx_bytes = build_amendment_docx(ikn_params)
    aid = archive.save(
        project_name=ikn_params["project_name"],
        amendment_level=ikn_params["amendment_level"],
        amendment_docx=docx_bytes,
        custom_filename="Contoh_Resmi_Amendemen_II_DPPU_IKN.docx",
        metadata=ikn_params
    )
    print("Contoh dokumen resmi IKN berhasil disimpan ke PostgreSQL! ID:", aid)
else:
    print("Contoh dokumen resmi IKN sudah ada di database.")
