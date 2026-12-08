"""Isi otomatis Amandemen (kontrak-02 §11.2 baris W). Data sepenuhnya sintetis; tanpa jaringan/LLM."""
from __future__ import annotations

import io
import tempfile
import time
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

import pymupdf
from fastapi.testclient import TestClient

from api import jobs
from api.main import app
from tools.amendment import autofill
from tools.amendment.autofill import (AMANDEMEN_SPECS, autofill_amandemen, deteksi_jenis, deteksi_tingkat,
                                      huruf_lanjutan)
from tools.amendment.waktu import hitung_waktu
from tools.extract.schema import STATUS_DITEMUKAN, STATUS_DIHITUNG, STATUS_KOSONG

JUDUL = "Pengadaan Alat Contoh di Lokasi Contoh"


def pdf_bytes(halaman: list) -> bytes:
    doc = pymupdf.open()
    for teks in halaman:
        page = doc.new_page()
        if teks is None:  # halaman gambar saja = scan
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), False)
            pix.set_rect(pix.irect, (200, 200, 200))
            page.insert_image(pymupdf.Rect(50, 50, 200, 200), pixmap=pix)
        else:
            page.insert_textbox(pymupdf.Rect(40, 40, 555, 800), teks, fontsize=9)
    data = doc.tobytes()
    doc.close()
    return data


def daftar_dasar(awal="a", akhir="k") -> str:
    huruf = [chr(c) for c in range(ord(awal), ord(akhir) + 1)]
    return "\n".join(f"{h}. Dokumen Contoh No.D{i}/PXX000000/2030-S7 tanggal 01 Januari 2030;"
                     for i, h in enumerate(huruf, 1))


def induk_pdf(extra_g: str | None = None, signed: bool = True) -> bytes:
    p1 = (f"POKOK-POKOK KONTRAK\n{JUDUL.upper()}\nNo. Kontrak : SP- 999/PZZ00000/2030-S0\n"
          "I. PT Pertamina Contoh, suatu perusahaan, berkedudukan di Jakarta, dalam hal ini diwakili oleh "
          "Budi Contoh selaku Manajer Contoh Area, dengan demikian berwenang.\n"
          "II. PT Contoh Jaya, suatu perusahaan yang didirikan berdasarkan hukum Indonesia, berkedudukan dan "
          "berkantor pusat di Kota Contoh, dalam hal ini diwakili oleh Siti Contoh selaku Direktur Contoh, "
          "dengan demikian berwenang.\n"
          "3. Nilai PEKERJAAN yang harus dibayar adalah sebesar Rp 123.456.000,-(seratus juta rupiah) belum PPN.\n"
          "4. KONTRAK berlaku sampai dengan maksimum 180 (seratus delapan puluh) HARI KALENDER setelah "
          "berakhirnya MASA PENYELESAIAN PEKERJAAN (MPP) dan MASA PEMELIHARAAN (MP).\n"
          + ("Ditandatangani oleh SITI CONTOH\nDitandatangani pada 3 Januari 2030 10:00:00\n" if signed else ""))
    p2 = ("JANGKA WAKTU DAN JADWAL PELAKSANAAN PEKERJAAN\n"
          "2. TANGGAL DIMULAINYA PEKERJAAN adalah terhitung sejak TANGGAL KONTRAK.\n"
          "3. MASA PENYELESAIAN PEKERJAAN (MPP) adalah selama 360 (tiga ratus enam puluh) HARI KALENDER:\n"
          "a. Masa Penyelesaian Lingkup (MPL) adalah selama 300 (tiga ratus) HARI KALENDER.\n"
          "b. Masa Penyelesaian Administrasi (MPA) adalah selama 60 (enam puluh) HARI KALENDER.\n"
          "4. MASA PEMELIHARAAN (MP) adalah selama 180 (seratus delapan puluh) HARI KALENDER.\n")
    p3 = ("LAIN-LAIN\n5. DOKUMEN PENGADAAN\na). Dasar pelaksanaan PEKERJAAN dalam KONTRAK ini adalah:\n"
          + (extra_g or daftar_dasar("a", "k")))
    return pdf_bytes([p1, p2, p3])


def nd_teks(perihal="Permohonan Penandatanganan Elektronik Amendemen Pengadaan Alat Contoh",
            tabel="1 Masa Penyelesaian Lingkup (MPL) 300 Hari Kalender Penambahan MPL sebanyak 45 Hari "
                  "Kalender menjadi 345 Hari Kalender",
            butir_c="Notulen Rapat No. 22/PXX000000/2030-S5 tanggal 7 Januari 2030 perihal Amendemen I "
                    "Pekerjaan Pengadaan Alat Contoh;") -> str:
    return ("NOTA DINAS\nJakarta, 10 Januari 2030\nNo. 123456/PXX000000/2030-S7\n"
            "Kepada : Manajer Contoh Wilayah\nDari : Manajer Procurement Contoh\n"
            f"Perihal : {perihal}\n"
            "Menindaklanjuti permohonan dengan korespondensi sebagai berikut:\n"
            f"a) Pokok-Pokok Kontrak {JUDUL} No. SP-999/PZZ00000/2030-S0 tanggal 3 Januari 2030; (Kontrak)\n"
            "b) Surat Kontraktor No. 11/CJ/I/2030 tanggal 5 Januari 2030 perihal Pengajuan Perpanjangan Waktu;\n"
            f"c) {butir_c}\n"
            "d) Berita Acara Klarifikasi dan Negosiasi Harga & Waktu No. 33/PXX000000/2030-S5 tanggal "
            "9 Januari 2030 (BAKN)\n"
            "Sehubungan dengan korespondensi tersebut, kami sampaikan uraian berikut:\n"
            f"No Item Perubahan Kontrak Awal Kesepakatan Amendemen\n{tabel}\n"
            "Demikian disampaikan.")


def nd_pdf(**kw) -> bytes:
    return pdf_bytes([nd_teks(**kw)])


def jalankan(induk=None, dasar=None, **kw):
    induk = induk if induk is not None else ("kontrak-induk.pdf", induk_pdf())
    dasar = dasar if dasar is not None else [("Nota_Dinas_contoh.pdf", nd_pdf())]
    with mock.patch("tools.extract.llm.complete_json", return_value=None):
        return autofill_amandemen(None, induk, dasar, pakai_llm=False, **kw)


def dok(filename, halaman, peran):
    return {"filename": filename, "format": "pdf", "halaman": [{"no": i + 1, "teks": t, "scan": False}
                                                                for i, t in enumerate(halaman)],
            "halaman_scan": [], "skip_reason": None, "bertanda_tangan": False, "tanggal_dokumen": None,
            "tables": [], "peran": peran}


class FieldTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hasil = jalankan()
        cls.f = cls.hasil["field_status"]

    def test_semua_key_ada(self):
        self.assertEqual(set(self.f), {s.key for s in AMANDEMEN_SPECS})

    def test_identitas(self):
        self.assertEqual(self.f["contract_ref"]["value"], "SP-999/PZZ00000/2030-S0")
        self.assertEqual(self.f["contract_date"]["value"], "03 Januari 2030")
        self.assertEqual(self.f["contract_date"]["status"], STATUS_DITEMUKAN)
        self.assertEqual(self.f["tanggal_mulai_pekerjaan"]["value"], "03 Januari 2030")
        self.assertEqual(self.f["contractor_name"]["value"], "PT Contoh Jaya")
        self.assertEqual(self.f["contractor_office"]["value"], "Kota Contoh")
        self.assertEqual(self.f["contractor_rep_title"]["value"], "Direktur Contoh")
        self.assertTrue(self.f["contractor_rep_name"]["perlu_dicek"])

    def test_hari_dari_tabel_dan_induk(self):
        f = self.f
        self.assertEqual((f["mpl_awal_hari"]["value"], f["tambahan_hari"]["value"], f["mpl_hari"]["value"]),
                         (300, 45, 345))
        self.assertEqual((f["mpa_hari"]["value"], f["masa_pemeliharaan_hari"]["value"],
                          f["durasi_kontrak_hari"]["value"]), (60, 180, 180))
        self.assertEqual(f["durasi_bulan_pemeliharaan"]["value"], 6)
        self.assertEqual(f["mpl_hari"]["status"], STATUS_DITEMUKAN)  # sama dengan hitungan

    def test_enam_field_waktu_dihitung(self):
        h = hitung_waktu(date(2030, 1, 3), 300, 45, 60, 180, 180)
        for key in ("mpl_hari", "mpp_hari", "mpl_tanggal", "mpa_tanggal", "tanggal_berlaku_amendemen",
                    "tanggal_akhir_kontrak"):
            self.assertEqual(self.f[key]["value"], h[key], key)
        self.assertEqual(self.f["mpl_tanggal"]["value"], "13 Desember 2030")
        self.assertEqual(self.f["tanggal_akhir_kontrak"]["value"], "06 Februari 2032")
        for key in ("mpp_hari", "mpl_tanggal", "mpa_tanggal", "tanggal_berlaku_amendemen", "tanggal_akhir_kontrak"):
            self.assertEqual(self.f[key]["status"], STATUS_DIHITUNG, key)
            self.assertTrue(self.f[key]["perlu_dicek"])
            self.assertTrue(self.f[key]["catatan"])

    def test_dasar_dokumen_tanpa_kontrak_sendiri(self):
        dasar = self.f["dasar_dokumen"]["value"]
        self.assertEqual(len(dasar), 3)
        self.assertFalse(any("SP-999" in x for x in dasar))
        self.assertTrue(dasar[0].startswith("Surat Kontraktor"))
        self.assertEqual(self.f["huruf_awal_dasar"]["value"], "l")
        self.assertEqual([x[:2] for x in self.f["dokumen_pengadaan"]["value"]], ["l.", "m.", "n."])

    def test_jenis_dan_tingkat_hasil(self):
        self.assertEqual(self.hasil["jenis_amandemen"]["nilai"], ["waktu"])
        self.assertEqual(self.f["jenis_amandemen"]["value"], ["waktu"])
        self.assertEqual(self.hasil["amendment_level"]["label"], "Amendemen I")
        self.assertEqual(self.f["amendment_level"]["value"], "Amendemen I")
        self.assertIsNone(self.hasil["peringatan"])

    def test_tanpa_sumber_kosong(self):
        for key in ("tanggal_amendemen", "nilai_pekerjaan_baru", "tanggal_sp3mk", "nomor_sp3mk",
                    "tambahan_pekerjaan", "company_rep_name"):
            self.assertEqual(self.f[key]["status"], STATUS_KOSONG, key)

    def test_company_rep_title_dari_kepada_perlu_dicek(self):
        t = self.f["company_rep_title"]
        self.assertEqual(t["value"], "Manajer Contoh Wilayah")
        self.assertTrue(t["perlu_dicek"])

    def test_company_rep_title_hanya_bila_perihal_penandatanganan(self):
        h = jalankan(dasar=[("Nota_Dinas_contoh.pdf", nd_pdf(perihal="Penyampaian Amendemen Pengadaan Alat Contoh"))])
        self.assertEqual(h["field_status"]["company_rep_title"]["status"], STATUS_KOSONG)

    def test_company_rep_name_tidak_dari_llm_atau_induk(self):
        jawaban = {"fields": {"company_rep_name": {"nilai": "Budi Contoh", "kutipan": "diwakili oleh Budi Contoh",
                                                   "berkas": "kontrak-induk.pdf", "halaman": 1}}}
        with mock.patch("tools.extract.llm.complete_json", return_value=jawaban) as llm:
            h = autofill_amandemen(None, ("kontrak-induk.pdf", induk_pdf()), [("Nota_Dinas_contoh.pdf", nd_pdf())],
                                   pakai_llm=True)
        self.assertTrue(llm.called)
        prompt = llm.call_args.args[0] if llm.call_args.args else llm.call_args.kwargs["prompt"]
        self.assertNotIn("company_rep_name", prompt)
        self.assertEqual(h["field_status"]["company_rep_name"]["status"], STATUS_KOSONG)
        self.assertIsNone(h["field_status"]["company_rep_name"]["value"])

    def test_company_rep_name_dari_amandemen_sebelumnya_bukan_penandatangan_induk(self):
        sebelumnya = pdf_bytes(["AMENDEMEN I\nI. PT Pertamina Contoh, berkedudukan di Jakarta, dalam hal ini "
                                "diwakili oleh Dewi Contoh selaku Manajer Baru Contoh, dengan demikian berwenang."])
        h = jalankan(dasar=[("Nota_Dinas_contoh.pdf", nd_pdf()), ("Amendemen_I_draf.pdf", sebelumnya)])
        f = h["field_status"]
        self.assertEqual(f["company_rep_name"]["value"], "Dewi Contoh")
        self.assertEqual(f["company_rep_title"]["metode"], "regex")
        # induk menyebut Budi Contoh: tidak boleh dipakai
        sama = pdf_bytes(["AMENDEMEN I\nI. PT Pertamina Contoh, dalam hal ini diwakili oleh Budi Contoh selaku "
                          "Manajer Contoh Area, dengan demikian berwenang."])
        h2 = jalankan(dasar=[("Nota_Dinas_contoh.pdf", nd_pdf()), ("Amendemen_I_draf.pdf", sama)])
        self.assertEqual(h2["field_status"]["company_rep_name"]["status"], STATUS_KOSONG)

    def test_nilai_kontrak_induk(self):
        self.assertEqual(self.f["nilai_kontrak_induk"]["value"], 123456000)

    def test_tabel_beda_menjadi_konflik_dengan_hitungan(self):
        nd = nd_pdf(tabel="1 Masa Penyelesaian Lingkup (MPL) 300 Hari Kalender Penambahan MPL sebanyak 45 Hari "
                          "Kalender menjadi 350 Hari Kalender")
        h = jalankan(dasar=[("Nota_Dinas_contoh.pdf", nd)])
        mpl = h["field_status"]["mpl_hari"]
        self.assertEqual((mpl["status"], mpl["value"]), ("konflik", 345))
        self.assertEqual(mpl["konflik"][0]["value"], 350)


class DeteksiTest(unittest.TestCase):
    def test_jenis_waktu_walau_daftar_dasar_memuat_kata_waktu(self):
        nd = dok("nd.pdf", [nd_teks()], "nota_dinas")
        self.assertEqual(deteksi_jenis([nd])["nilai"], ["waktu"])
        self.assertTrue(deteksi_jenis([nd])["otomatis"])

    def test_daftar_dasar_dibuang(self):
        teks = nd_teks(perihal="Penandatanganan Dokumen Contoh",
                       tabel="1 Nilai Kontrak Rp 100.000 menjadi Rp 200.000")
        j = deteksi_jenis([dok("nd.pdf", [teks], "nota_dinas")])
        self.assertEqual(j["nilai"], ["nilai"])  # "Perpanjangan Waktu" hanya ada di butir dasar

    def test_jenis_nilai(self):
        teks = nd_teks(tabel="1 Nilai Kontrak Rp 100.000 menjadi Rp 200.000")
        h = jalankan(dasar=[("Nota_Dinas_contoh.pdf", pdf_bytes([teks]))])
        self.assertEqual(h["jenis_amandemen"]["nilai"], ["nilai"])
        self.assertIsNone(h["peringatan"])
        self.assertFalse(hasattr(autofill, "PERINGATAN_NILAI"))
        self.assertEqual(h["field_status"]["nilai_pekerjaan_baru"]["value"], 200000)

    def test_jenis_kosong(self):
        j = deteksi_jenis([dok("nd.pdf", ["Nota Dinas. Hal lain tanpa kata kunci."], "nota_dinas")])
        self.assertEqual(j, {"nilai": [], "otomatis": False, "sumber": None})

    def test_tingkat(self):
        induk = [dok("induk.pdf", ["Kontrak tanpa amandemen."], "kontrak_induk")]
        kosong = [dok("nd.pdf", ["Nota dinas biasa."], "nota_dinas")]
        t = deteksi_tingkat(induk, kosong, 1)
        self.assertEqual((t["tingkat"], t["label"], t["bisa_otomatis"]), (2, "Amendemen II", True))
        self.assertIn("arsip", t["sumber"])
        dasar = [dok("nd.pdf", ["Notulen perihal Amendemen I Pekerjaan."], "nota_dinas")]
        self.assertEqual(deteksi_tingkat(induk, dasar, 0)["label"], "Amendemen I")
        kosong_hasil = deteksi_tingkat(induk, kosong, 0)
        self.assertFalse(kosong_hasil["bisa_otomatis"])
        self.assertIsNone(kosong_hasil["tingkat"])

    def test_tingkat_max_tiga_sumber(self):
        induk = [dok("induk.pdf", ["Telah ada Amandemen II atas kontrak ini."], "kontrak_induk")]
        dasar = [dok("nd.pdf", ["Perihal Amendemen I."], "nota_dinas")]
        self.assertEqual(deteksi_tingkat(induk, dasar, 0)["tingkat"], 3)
        self.assertEqual(deteksi_tingkat(induk, dasar, 5)["tingkat"], 6)

    def test_huruf_lanjutan(self):
        induk = dok("induk.pdf", ["DOKUMEN PENGADAAN\nDasar pelaksanaan PEKERJAAN adalah:\n" + daftar_dasar("a", "k")],
                    "kontrak_induk")
        self.assertEqual(huruf_lanjutan([induk]), "l")
        self.assertIsNone(huruf_lanjutan([dok("x.pdf", ["tanpa daftar"], "kontrak_induk")]))


class DokumenTest(unittest.TestCase):
    def test_halaman_scan_menjadi_issue(self):
        induk = pdf_bytes(["POKOK-POKOK KONTRAK Contoh No. Kontrak : SP-999/PZZ00000/2030-S0", None, None])
        h = jalankan(induk=("kontrak-induk.pdf", induk))
        self.assertTrue(any("halaman 2–3 berupa scan; perlu dibaca manual." in i for i in h["issues"]), h["issues"])
        self.assertEqual(h["dokumen"][0]["halaman_scan"], [2, 3])

    def test_kontrak_arsip_dari_docx(self):
        import docx
        d = docx.Document()
        d.add_paragraph("PERJANJIAN Nomor : SP-999/PZZ00000/2030-S0")
        d.add_paragraph("II. PT Contoh Jaya, suatu perusahaan, berkedudukan di Kota Contoh, dalam hal ini "
                        "diwakili oleh Siti Contoh selaku Direktur Contoh, dengan demikian berwenang.")
        bio = io.BytesIO()
        d.save(bio)
        with mock.patch("tools.extract.llm.complete_json", return_value=None):
            h = autofill_amandemen({"docx": bio.getvalue(), "contract_filename": "arsip.docx"}, None, [],
                                   pakai_llm=False)
        self.assertEqual(h["field_status"]["contract_ref"]["value"], "SP-999/PZZ00000/2030-S0")
        self.assertEqual(h["field_status"]["contractor_name"]["value"], "PT Contoh Jaya")

    def test_peran(self):
        self.assertEqual(autofill.peran_dokumen("Nota_Dinas_1.pdf", ""), "nota_dinas")
        self.assertEqual(autofill.peran_dokumen("x.pdf", "BERITA ACARA Klarifikasi"), "ba_negosiasi")
        self.assertEqual(autofill.peran_dokumen("Notulen rapat.pdf", ""), "notulen")
        self.assertEqual(autofill.peran_dokumen("hitung.xls", ""), "perhitungan")
        self.assertEqual(autofill.peran_dokumen("Draft Amendemen.pdf", ""), "amandemen_sebelumnya")
        self.assertEqual(autofill.peran_dokumen("foto.pdf", "lain-lain"), "lain")


def tunggu_job(job_id, timeout=20):
    akhir = time.time() + timeout
    while time.time() < akhir:
        job = jobs.get_job.__globals__["store"].get(job_id)
        if job and job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError("job tidak selesai")


class EndpointTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def post(self, data=None, files=None):
        return self.client.post("/api/amendment/autofill/jobs", data=data or {"use_llm": "false"}, files=files)

    def test_tanpa_kontrak_422(self):
        self.assertEqual(self.post(files=[("files", ("nd.pdf", nd_pdf(), "application/pdf"))]).status_code, 422)

    def test_template_ikn_422(self):
        r = self.post(data={"contract_id": "template_ikn"})
        self.assertEqual(r.status_code, 422)
        self.assertIn("template IKN", r.json()["detail"])

    def test_sebelas_berkas_422(self):
        files = [("files", (f"nd{i}.pdf", b"%PDF-1.4", "application/pdf")) for i in range(11)]
        files.append(("contract_file", ("induk.pdf", induk_pdf(), "application/pdf")))
        r = self.post(files=files)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Maksimal 10 berkas", r.json()["detail"])

    def test_contract_file_zip_422(self):
        bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as z:
            z.writestr("induk.pdf", induk_pdf())
        r = self.post(files=[("contract_file", ("induk.zip", bio.getvalue(), "application/zip"))])
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"], "Kontrak induk harus DOCX atau PDF.")

    def test_zip_entri_berbahaya_422(self):
        bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as z:
            z.writestr("../x.pdf", b"x")
        r = self.post(files=[("contract_file", ("induk.pdf", induk_pdf(), "application/pdf")),
                             ("files", ("dasar.zip", bio.getvalue(), "application/zip"))])
        self.assertEqual(r.status_code, 422)

    def test_job_dengan_zip_dasar_selesai(self):
        bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w") as z:
            z.writestr("Nota_Dinas_contoh.pdf", nd_pdf())
            z.writestr("catatan.txt", b"abaikan")
        with mock.patch("tools.extract.llm.complete_json", return_value=None):
            r = self.post(files=[("contract_file", ("induk.pdf", induk_pdf(), "application/pdf")),
                                 ("files", ("dasar.zip", bio.getvalue(), "application/zip"))])
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["status"], "queued")
            job = tunggu_job(r.json()["job_id"])
        self.assertEqual(job["status"], "done", job.get("error"))
        hasil = job["result"]
        self.assertEqual(set(hasil), {"status", "context", "field_status", "jenis_amandemen", "amendment_level",
                                      "dokumen", "issues", "peringatan", "llm"})
        self.assertEqual(hasil["context"]["mpl_hari"], 345)
        self.assertEqual(hasil["jenis_amandemen"]["nilai"], ["waktu"])
        self.assertEqual({d["peran"] for d in hasil["dokumen"]}, {"kontrak_induk", "nota_dinas"})
        self.assertTrue(any("catatan.txt" in i for i in hasil["issues"]))

    def test_hitung_waktu(self):
        body = {"tanggal_mulai": "2025-01-10", "mpl_awal_hari": 300, "tambahan_hari": 45, "mpa_hari": 60,
                "masa_pemeliharaan_hari": 180, "durasi_kontrak_hari": 180}
        r = self.client.post("/api/amendment/hitung-waktu", json=body)
        self.assertEqual(r.status_code, 200)
        j = r.json()
        self.assertEqual((j["mpl_hari"], j["mpp_hari"], j["mpl_tanggal"], j["tanggal_akhir_kontrak"]),
                         (345, 405, "20 Desember 2025", "13 Februari 2027"))
        self.assertEqual(self.client.post("/api/amendment/hitung-waktu", json={**body, "mpa_hari": -1}).status_code, 422)
        self.assertEqual(self.client.post("/api/amendment/hitung-waktu",
                                          json={**body, "tanggal_mulai": "bukan tanggal"}).status_code, 422)

    def test_generate_field_baru_dan_peringatan(self):
        body = {"project_name": "Pekerjaan Contoh", "jenis_amandemen": ["nilai"], "mpl_awal_hari": 300,
                "tambahan_hari": 45, "masa_pemeliharaan_hari": 180, "tanggal_mulai_pekerjaan": "03 Januari 2030",
                "huruf_awal_dasar": "l", "field_status": {"mpl_hari": {"status": "dihitung"}}}
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("api.amendment.OUTPUT_DIR", Path(tmp)), \
                mock.patch("api.amendment.build_amendment_docx", return_value=b"docx") as build, \
                mock.patch("api.amendment.lampiran_untuk", return_value=["C-I", "G-I"]), \
                mock.patch("api.amendment.AmendmentArchive.save", side_effect=RuntimeError("tanpa db")):
            r = self.client.post("/api/amendment/generate", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        j = r.json()
        self.assertNotIn("kontrak sungguhan", (j["peringatan"] or "").lower())
        self.assertNotIn("tervalidasi", (j["peringatan"] or "").lower())
        self.assertTrue(any("Lampiran C-I" in a for a in j["annexes"]))
        self.assertIn("C-I, G-I", j["message"])
        self.assertEqual(build.call_args.args[0]["huruf_awal_dasar"], "l")

    def test_generate_validasi(self):
        r = self.client.post("/api/amendment/generate", json={"project_name": "X", "jenis_amandemen": ["lain"]})
        self.assertEqual(r.status_code, 422)
        r = self.client.post("/api/amendment/generate", json={"project_name": "X", "huruf_awal_dasar": "AB"})
        self.assertEqual(r.status_code, 422)

    def test_generate_lama_tanpa_jenis_tidak_berubah(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch("api.amendment.OUTPUT_DIR", Path(tmp)), \
                mock.patch("api.amendment.build_amendment_docx", return_value=b"docx"), \
                mock.patch("api.amendment.AmendmentArchive.save", side_effect=RuntimeError("tanpa db")):
            r = self.client.post("/api/amendment/generate", json={"project_name": "Pekerjaan Contoh"})
        j = r.json()
        self.assertIsNone(j["peringatan"])
        self.assertIn("B-I, C-I, D-II, G-II", j["message"])


class PerbaikanQaAmandemenTest(unittest.TestCase):
    """Bug QA 8 Des 2026: tingkat salah, jenis nilai, MPL awal pada amandemen kedua, use_llm bawaan."""

    def test_nomor_butir_bukan_tingkat(self):
        from tools.amendment.waktu import tingkat_dari_label
        self.assertIsNone(tingkat_dari_label("Lampiran G-I AMENDEMEN. II. Mengubah butir 4"))
        self.assertEqual(tingkat_dari_label("Amendemen II"), 2)
        self.assertEqual(tingkat_dari_label("Amandemen Kedua"), 2)
        self.assertEqual(tingkat_dari_label("AMD. 3"), 3)
        induk = [dok("induk.pdf", ["Kontrak tanpa amandemen."], "kontrak_induk")]
        sebelumnya = [dok("Amendemen.pdf", ["Lampiran D-I AMENDEMEN. II. Mengubah butir 4 Pokok-Pokok"],
                          "amandemen_sebelumnya")]
        self.assertFalse(deteksi_tingkat(induk, sebelumnya, 0)["bisa_otomatis"])

    def test_salinan_amendemen_sebelumnya_dihitung_plus_satu(self):
        induk = [dok("induk.pdf", ["Kontrak tanpa amandemen."], "kontrak_induk")]
        salinan = [dok("Amendemen I.pdf", ["AMENDEMEN I atas Pokok-Pokok Kontrak"], "amandemen_sebelumnya")]
        self.assertEqual(deteksi_tingkat(induk, salinan, 0)["label"], "Amendemen II")
        nota = [dok("nd.pdf", ["Perihal Amendemen I Pekerjaan."], "nota_dinas")]
        self.assertEqual(deteksi_tingkat(induk, nota, 0)["label"], "Amendemen I")

    def test_jenis_nilai_dari_frasa_biaya(self):
        for frasa in ("perubahan waktu MPL serta perubahan biaya", "perubahan waktu dan biaya", "penambahan nilai kontrak",
                      "perubahan harga"):
            nd = dok("nd.pdf", [f"Nota Dinas. Sehubungan dengan {frasa} dengan uraian berikut. MPL 300 Hari."],
                     "nota_dinas")
            self.assertIn("nilai", deteksi_jenis([nd])["nilai"], frasa)
        waktu_saja = dok("nd.pdf", ["Nota Dinas. Perubahan waktu MPL sebanyak 45 Hari."], "nota_dinas")
        self.assertEqual(deteksi_jenis([waktu_saja])["nilai"], ["waktu"])

    def test_mpl_awal_dari_kolom_amendemen_sebelumnya(self):
        tabel = ("1 Masa Penyelesaian Lingkup (MPL) 300 Hari Kalender 345 Hari Kalender Penambahan MPL sebanyak "
                 "45 Hari Kalender menjadi 390 Hari Kalender")
        teks = nd_teks(tabel=tabel).replace("Kontrak Awal Kesepakatan Amendemen",
                                            "Kontrak Awal Amendemen I Kesepakatan Amendemen II")
        h = jalankan(dasar=[("Nota_Dinas_contoh.pdf", pdf_bytes([teks]))])
        fs = h["field_status"]
        self.assertEqual((fs["mpl_awal_hari"]["value"], fs["tambahan_hari"]["value"], fs["mpl_hari"]["value"]),
                         (345, 45, 390))
        self.assertEqual(fs["mpl_hari"]["status"], STATUS_DITEMUKAN)

    def test_use_llm_tidak_dikirim_bernilai_true(self):
        client = TestClient(app)
        for data, harap in (({}, True), ({"use_llm": "false"}, False), ({"use_llm": "true"}, True)):
            with mock.patch("api.amendment.jobs.submit", return_value="x") as submit:
                r = client.post("/api/amendment/autofill/jobs", data=data,
                                files=[("contract_file", ("induk.pdf", induk_pdf(), "application/pdf"))])
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIs(submit.call_args.kwargs["use_llm"], harap, data)


AMD_I_TEKS = (
    "AMENDEMEN I KONTRAK PEKERJAAN CONTOH ANTARA PT Pertamina Contoh DENGAN PT Contoh Abadi Sejahtera\n"
    "I. PT Pertamina Contoh, berkedudukan di Jakarta, dalam hal ini diwakili oleh Andi Contoh selaku Manajer, "
    "untuk selanjutnya disebut PERTAMINA, dan\n"
    "II. PT. Contoh Abadi Sejahtera, suatu perusahaan, berkedudukan di Bandung, dalam hal ini diwakili oleh "
    "Rina Contoh selaku Direktur, untuk selanjutnya disebut KONTRAKTOR.\n"
    "II. Mengubah butir 4 sebagai berikut: 4. KONTRAK ini mulai berlaku pada tanggal 14 Maret 2030 TANGGAL SP3MK "
    "No.SP3MK-007/PXX/2030-S0 dan akan tetap berlaku sampai dengan 6 (enam) BULAN setelah berakhirnya MASA "
    "PENYELESAIAN PEKERJAAN (MPP) sebagaimana diuraikan dalam Lampiran D-I AMENDEMEN.\n"
    "IV. AMENDEMEN ini berlaku sejak 20 Agustus 2031.\n"
    "3. MASA PENYELESAIAN PEKERJAAN (MPP) adalah selama 400 (empat ratus) HARI KALENDER dengan rincian:\n"
    "a. Masa Penyelesaian Lingkup (MPL) adalah selama 340 (tiga ratus empat puluh) HARI KALENDER sejak TANGGAL "
    "DIMULAINYA PEKERJAAN.\n"
    "b. Masa Penyelesaian Administrasi (MPA) adalah selama 60 (enam puluh) HARI KALENDER setelah MPL.\n"
    "6. Tanggal berakhirnya JANGKA WAKTU KONTRAK adalah 120 (seratus dua puluh) HARI KALENDER setelah "
    "berakhirnya MASA PENYELESAIAN PEKERJAAN (MPP) dan MASA PEMELIHARAAN (MP).")
ND_TABEL_II = ("1 Masa Penyelesaian Lingkup (MPL) 300 Hari Kalender 340 Hari Kalender Penambahan MPL sebanyak "
               "20 Hari Kalender menjadi 360 Hari Kalender")

def jalankan_scan(amd_teks=AMD_I_TEKS, extra=None):
    nd = nd_teks(tabel=ND_TABEL_II).replace("Kontrak Awal Kesepakatan Amendemen",
                                            "Kontrak Awal Amendemen I Kesepakatan Amendemen II")
    dasar = [("Nota_Dinas_contoh.pdf", pdf_bytes([nd])), ("Amendemen_I_contoh.pdf", pdf_bytes([amd_teks]))]
    dasar += extra or []
    return jalankan(induk=("kontrak-induk.pdf", pdf_bytes([None])), dasar=dasar)["field_status"]


class PerbaikanQa2Test(unittest.TestCase):
    """Kekurangan QA ulang 8 Des 2026: tanggal mulai dari SP3MK, hari tanpa LLM, kontraktor, tanggal berlaku."""

    @classmethod
    def setUpClass(cls):
        cls.fs = jalankan_scan()

    def test_tanggal_sp3mk_dan_mulai_dari_sp3mk_perlu_dicek(self):
        fs = self.fs
        self.assertEqual(fs["tanggal_sp3mk"]["value"], "14 Maret 2030")
        self.assertEqual(fs["tanggal_sp3mk"]["status"], STATUS_DITEMUKAN)
        self.assertEqual(fs["tanggal_mulai_pekerjaan"]["value"], "14 Maret 2030")
        self.assertTrue(fs["tanggal_mulai_pekerjaan"]["perlu_dicek"])

    def test_tanggal_dihitung_dari_mulai_sp3mk(self):
        fs = self.fs  # mulai 14 Mar 2030, MPL 340 + 20 = 360, MPA 60, MP 180, durasi 120
        h = hitung_waktu(date(2030, 3, 14), 340, 20, 60, 180, 120)
        for key in ("mpl_tanggal", "mpa_tanggal", "tanggal_berlaku_amendemen", "tanggal_akhir_kontrak", "mpp_hari"):
            self.assertEqual(fs[key]["value"], h[key], key)
            self.assertEqual(fs[key]["status"], STATUS_DIHITUNG, key)

    def test_hari_dari_teks_tanpa_llm(self):
        fs = self.fs
        self.assertEqual(fs["mpa_hari"]["value"], 60)
        self.assertTrue(fs["mpa_hari"]["perlu_dicek"])
        self.assertEqual(fs["durasi_kontrak_hari"]["value"], 120)
        self.assertEqual(fs["masa_pemeliharaan_hari"]["value"], 180)  # 6 bulan x 30
        self.assertEqual(fs["masa_pemeliharaan_hari"]["status"], STATUS_DIHITUNG)
        self.assertEqual(fs["mpp_hari"]["value"], 420)  # MPL 360 + MPA 60, bukan MPP amendemen sebelumnya (400)

    def test_mpa_dari_selisih_mpp_dan_mpl(self):
        teks = AMD_I_TEKS.replace("b. Masa Penyelesaian Administrasi (MPA) adalah selama 60 (enam puluh) HARI "
                                  "KALENDER setelah MPL.", "")
        teks = teks.replace("sejak TANGGAL DIMULAINYA PEKERJAAN.", "(MPL) adalah selama 340 HARI KALENDER.")
        fs = jalankan_scan(teks)
        self.assertEqual(fs["mpa_hari"]["value"], 60)
        self.assertEqual(fs["mpa_hari"]["status"], STATUS_DIHITUNG)

    def test_kontraktor_dari_amendemen_sebelumnya_walau_pt_bertitik(self):
        fs = self.fs
        self.assertEqual(fs["contractor_name"]["value"], "PT. Contoh Abadi Sejahtera")
        self.assertTrue(fs["contractor_name"]["perlu_dicek"])
        self.assertEqual(fs["contractor_rep_name"]["status"], STATUS_KOSONG)

    def test_kontraktor_dari_kalimat_disebut_kontraktor(self):
        teks = ("Para pihak. PT Pertamina Contoh, berkedudukan di Jakarta, untuk selanjutnya disebut PERTAMINA. "
                "PT Contoh Baru Mandiri, berkedudukan di Surabaya, untuk selanjutnya disebut “KONTRAKTOR”.")
        fs = jalankan(induk=("kontrak-induk.pdf", pdf_bytes([None])),
                      dasar=[("Surat_kontraktor.pdf", pdf_bytes([teks]))])["field_status"]
        self.assertEqual(fs["contractor_name"]["value"], "PT Contoh Baru Mandiri")

    def test_tanggal_berlaku_amendemen_tidak_dari_amendemen_sebelumnya(self):
        self.assertNotEqual(self.fs["tanggal_berlaku_amendemen"]["value"], "20 Agustus 2031")
        nd = nd_teks() + " Amendemen II ini berlaku sejak tanggal 5 Mei 2031."
        fs = jalankan(induk=("kontrak-induk.pdf", pdf_bytes([None])),
                      dasar=[("Nota_Dinas_contoh.pdf", pdf_bytes([nd]))])["field_status"]
        self.assertEqual(fs["tanggal_berlaku_amendemen"]["value"], "05 Mei 2031")
        self.assertEqual(fs["tanggal_berlaku_amendemen"]["status"], STATUS_DITEMUKAN)

    def test_tanggal_mulai_dari_label_dimulainya_pekerjaan(self):
        nd = nd_teks() + " TANGGAL DIMULAINYA PEKERJAAN : 2 Februari 2031."
        fs = jalankan(induk=("kontrak-induk.pdf", pdf_bytes([None])),
                      dasar=[("Nota_Dinas_contoh.pdf", pdf_bytes([nd]))])["field_status"]
        self.assertEqual(fs["tanggal_mulai_pekerjaan"]["value"], "02 Februari 2031")
        self.assertEqual(fs["tanggal_mulai_pekerjaan"]["status"], STATUS_DITEMUKAN)

    def test_kutipan_longgar_tanda_baca_tapi_karangan_ditolak(self):
        from tools.extract import verify
        d = dok("a.pdf", ["II. PT. Contoh Abadi Sejahtera, �KONTRAKTOR� berkedudukan di Bandung"], "lain")
        ok = verify.cari_kutipan("PT Contoh Abadi Sejahtera, \"KONTRAKTOR\" berkedudukan", [d], "a.pdf", 1)
        self.assertEqual(ok["halaman"], 1)
        self.assertIsNone(verify.cari_kutipan("PT Contoh Karangan Sejahtera berkedudukan", [d], "a.pdf", 1))


class NilaiBaruTanpaLlmTest(unittest.TestCase):
    """QA putaran 3: nilai_pekerjaan_baru tidak boleh diisi LLM maupun angka usulan vendor."""

    SURAT = ("SURAT\nPermohonan Penambahan Pekerjaan\nTotal Material dan Jasa Rp 999.000.000,-\n"
             "Usulan nilai pekerjaan menjadi Rp 999.000.000 belum PPN.")
    ND_NILAI = nd_teks(perihal="Perubahan Waktu dan Biaya Amendemen Pengadaan Alat Contoh")

    def _dasar(self, extra=None):
        return [("Nota_Dinas_contoh.pdf", pdf_bytes([self.ND_NILAI])),
                ("Surat_Vendor_contoh.pdf", pdf_bytes([self.SURAT]))] + (extra or [])

    def test_spec_tidak_llm(self):
        self.assertFalse(next(s for s in AMANDEMEN_SPECS if s.key == "nilai_pekerjaan_baru").llm_boleh)

    def test_llm_nilai_dibuang(self):
        jawaban = {"fields": {"nilai_pekerjaan_baru": {
            "nilai": 999000000, "kutipan": "Total Material dan Jasa Rp 999.000.000", "berkas": "Surat_Vendor_contoh.pdf",
            "halaman": 1}}}
        with mock.patch("tools.extract.llm.complete_json", return_value=jawaban) as llm:
            h = autofill_amandemen(None, ("kontrak-induk.pdf", induk_pdf()), self._dasar(), pakai_llm=True)
        self.assertIn("nilai", h["jenis_amandemen"]["nilai"])
        nb = h["field_status"]["nilai_pekerjaan_baru"]
        self.assertEqual(nb["status"], STATUS_KOSONG)
        self.assertNotIn("nilai_pekerjaan_baru", h["llm"]["diterima"])
        for c in llm.call_args_list:
            self.assertNotIn("nilai_pekerjaan_baru", c.kwargs.get("prompt") or c.args[0])

    def test_engine_membuang_jawaban_field_terlarang(self):
        from tools.extract.engine import ekstrak
        from tools.extract.schema import FieldSpec
        spec = FieldSpec("nilai_pekerjaan_baru", "Nilai", "uang", "-", llm_boleh=False)
        d = dok("a.pdf", ["Total Material dan Jasa Rp 999.000"], "surat_kontraktor")
        jawaban = {"fields": {"nilai_pekerjaan_baru": {"nilai": 999000, "kutipan": "Total Material dan Jasa Rp 999.000",
                                                       "berkas": "a.pdf", "halaman": 1}}}
        with mock.patch("tools.extract.llm.complete_json", return_value=jawaban):
            hasil = ekstrak([spec], [d], {}, pakai_llm=True)
        self.assertEqual(hasil["fields"]["nilai_pekerjaan_baru"]["status"], STATUS_KOSONG)

    def test_total_material_jasa_surat_vendor_bukan_kandidat(self):
        h = jalankan(dasar=self._dasar())
        nb = h["field_status"]["nilai_pekerjaan_baru"]
        self.assertEqual(nb["status"], STATUS_KOSONG)
        self.assertFalse(nb.get("kandidat"))

    def test_label_ba_negosiasi_diterima_perlu_dicek(self):
        ba = ("BERITA ACARA\nKlarifikasi dan Negosiasi Harga\n"
              "Disepakati nilai pekerjaan setelah amendemen menjadi Rp 555.000.000,- belum PPN.")
        h = jalankan(dasar=self._dasar([("BA_Negosiasi_contoh.pdf", pdf_bytes([ba]))]))
        nb = h["field_status"]["nilai_pekerjaan_baru"]
        self.assertEqual((nb["status"], nb["value"]), (STATUS_DITEMUKAN, 555000000))
        self.assertTrue(nb["perlu_dicek"])


if __name__ == "__main__":
    unittest.main()
