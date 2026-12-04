"""Gelombang 3c: info paket RKS, Rancangan Kontrak (DOCX terpisah), unduh dua berkas.

Semua fixture sintetis; LLM, arsip kontrak (Supabase) dan jaringan di-mock. Direktori output sementara.
"""
from __future__ import annotations

import hashlib
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import docx
from fastapi.testclient import TestClient

from api import jobs
from api.main import app
from tools.tender import generator, placeholders as ph
from tools.tender import paket as paket_mod
from tools.tender.contract import lampiran_b_text, render_rancangan_kontrak_docx
from tools.tender.lingkup import extract_lingkup_text

ART = "a" * 32
ART_OLD = "b" * 32

LINGKUP = "\n".join([
    "II.1 Persiapan",
    "Penyedia wajib menyiapkan rencana kerja dan gambar kerja sebelum pekerjaan dimulai.",
    "",
    "   - butir dengan indentasi\tdan tab",
    "II.2 Pelaksanaan",
    "Pekerjaan dilaksanakan sesuai spesifikasi sintetis nomor 123 dan standar uji yang berlaku, termasuk "
    "pemeriksaan visual, uji tekan, dan dokumentasi hasil pemeriksaan sebelum serah terima.",
    "II.3 Serah terima  (dua spasi) ",
])

PAKET = {
    "paket_version": 1, "judul": "Pengadaan Sistem Uji Sintetis", "kualifikasi_csms": "Sedang",
    "golongan_usaha": "Menengah", "jenis_pengadaan": "Jasa",
    "ruang_lingkup": {"judul_bagian": "LINGKUP PEKERJAAN", "subbab": [], "teks": LINGKUP},
    "jangka_waktu_hari": 120, "sumber": "rks-generator",
}


def make_artifact(root: Path, artifact_id: str, *, paket=None, docx_builder=None, category="MIDDLE"):
    folder = root / artifact_id
    folder.mkdir(parents=True)
    d = docx.Document()
    if docx_builder:
        docx_builder(d)
    else:
        d.add_paragraph("RENCANA KERJA DAN SYARAT")
    path = folder / "RKS.docx"
    d.save(str(path))
    manifest = {"artifact_id": artifact_id, "status": "lengkap", "request_query": "judul permintaan sintetis",
                "docx_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "csms_assessment": {"category": category}, "preview": {"available": False}}
    if paket is not None:
        manifest["paket"] = paket
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return folder


def old_rks_docx(d):
    d.add_paragraph("MELAKSANAKAN PEKERJAAN PENGADAAN SISTEM UJI SINTETIS LAMA")
    d.add_paragraph("LAMPIRAN")
    d.add_paragraph("Syarat Golongan Usaha: Besar")
    d.add_paragraph("LAMPIRAN II LINGKUP PEKERJAAN")
    for line in LINGKUP.split("\n"):
        d.add_paragraph(line)
    d.add_paragraph("LAMPIRAN III RINCIAN BIAYA")
    d.add_paragraph("tidak termasuk lingkup")


def docx_text(data: bytes) -> str:
    d = docx.Document(io.BytesIO(data))
    parts = [p.text for p in d.paragraphs]
    for t in d.tables:
        for row in t.rows:
            parts.extend(c.text for c in row.cells)
    return "\n".join(parts)


def wait_job(job_id: str, timeout: float = 20.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        job = jobs.store.get(job_id)
        if job and job["status"] in ("done", "error"):
            return job
        time.sleep(0.05)
    raise AssertionError("job tidak selesai")


class PaketTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_paket_dibaca_apa_adanya(self):
        make_artifact(self.root, ART, paket=PAKET)
        info = paket_mod.load_paket(ART, output_dir=self.root)
        self.assertEqual("paket", info["sumber"])
        self.assertEqual("Pengadaan Sistem Uji Sintetis", info["judul"])
        self.assertEqual("Sedang", info["kualifikasi_csms"])
        self.assertEqual("Menengah", info["golongan_usaha"])
        self.assertEqual(LINGKUP, info["ruang_lingkup"]["teks"])  # tidak di-strip/diubah
        self.assertEqual([], info["tidak_ditemukan"])

    def test_field_null_ditandai_tidak_ditemukan(self):
        partial = {**PAKET, "judul": None, "golongan_usaha": None, "jangka_waktu_hari": None,
                   "ruang_lingkup": {"teks": None}}
        make_artifact(self.root, ART, paket=partial)
        info = paket_mod.load_paket(ART, output_dir=self.root)
        self.assertEqual({"judul", "golongan_usaha", "jangka_waktu_hari", "ruang_lingkup"},
                         set(info["tidak_ditemukan"]))
        self.assertIsNone(info["judul"])

    def test_artifact_lama_tanpa_paket_fallback_ke_docx(self):
        make_artifact(self.root, ART_OLD, docx_builder=old_rks_docx, category="HIGH")
        info = paket_mod.load_paket(ART_OLD, output_dir=self.root)
        self.assertEqual("fallback", info["sumber"])
        self.assertEqual("Tinggi", info["kualifikasi_csms"])  # dari manifest
        self.assertEqual("Besar", info["golongan_usaha"])
        self.assertIn("SISTEM UJI SINTETIS LAMA", info["judul"])
        self.assertIn("II.2 Pelaksanaan", info["ruang_lingkup"]["teks"])
        self.assertNotIn("tidak termasuk lingkup", info["ruang_lingkup"]["teks"])
        self.assertIn("ekstraksi DOCX", info["ruang_lingkup"]["sumber"])
        self.assertIn("jangka_waktu_hari", info["tidak_ditemukan"])  # tidak diketahui: ditandai, bukan diisi

    def test_artifact_tidak_ada(self):
        with self.assertRaises(FileNotFoundError):
            paket_mod.load_paket("c" * 32, output_dir=self.root)

    def test_lingkup_memilih_isi_bukan_daftar_isi(self):
        text = "\n".join(["DAFTAR ISI", "LAMPIRAN II LINGKUP PEKERJAAN", "LAMPIRAN III RINCIAN BIAYA",
                          "LAMPIRAN II", "LINGKUP PEKERJAAN", LINGKUP, "LAMPIRAN III"])
        self.assertEqual(LINGKUP.strip("\n").rstrip(), extract_lingkup_text(text).rstrip())
        self.assertIsNone(extract_lingkup_text("tidak ada bagian lingkup di sini"))


class ContractRenderTest(unittest.TestCase):
    def test_lampiran_b_sama_persis_dengan_teks_paket(self):
        data = render_rancangan_kontrak_docx({"nama_pengadaan": "Pengadaan Uji", "lingkup_teks": LINGKUP,
                                              "lingkup_sumber": "paket RKS"})
        self.assertEqual(LINGKUP, lampiran_b_text(data))

    def test_lampiran_b_fallback_menandai_sumber(self):
        data = render_rancangan_kontrak_docx({"nama_pengadaan": "Pengadaan Uji", "lingkup_teks": LINGKUP,
                                              "lingkup_sumber": "DP3: berkas.docx"})
        self.assertEqual(LINGKUP, lampiran_b_text(data))
        self.assertIn("Catatan sumber: teks lingkup diambil dari DP3: berkas.docx", docx_text(data))

    def test_pokok_kontrak_berisi_placeholder(self):
        data = render_rancangan_kontrak_docx({"nama_pengadaan": "Pengadaan Uji"})
        d = docx.Document(io.BytesIO(data))
        pokok = {row.cells[0].text: row.cells[1].text for row in d.tables[0].rows}
        self.assertEqual(ph.NOMOR_KONTRAK, pokok["Nomor Kontrak"])
        self.assertEqual(ph.TANGGAL_KONTRAK, pokok["Tanggal Kontrak"])
        self.assertEqual(ph.NAMA_VENDOR, pokok["KONTRAKTOR (nama penyedia)"])
        self.assertEqual(ph.ALAMAT_VENDOR, pokok["Alamat KONTRAKTOR"])
        self.assertEqual(ph.WAKIL_VENDOR, pokok["Wakil KONTRAKTOR"])
        self.assertEqual(ph.NILAI_KONTRAK, pokok["Nilai Kontrak"])
        text = docx_text(data)
        self.assertIn(ph.TTD_PERTAMINA, text)
        self.assertIn(ph.TTD_VENDOR, text)

    def test_field_kosong_ditandai_bukan_angka_contoh(self):
        text = docx_text(render_rancangan_kontrak_docx({"nama_pengadaan": "Pengadaan Uji"}))
        for marker in (ph.HPS_PRIME_COST, ph.HPS_TOTAL, ph.JANGKA_WAKTU, ph.MPA, ph.LINGKUP_KOSONG,
                       ph.TKDN, ph.DIREKSI_PEKERJAAN, ph.JENIS_KONTRAK):
            self.assertIn(marker, text)
        self.assertNotIn("Rp", text)  # tidak ada nominal rupiah sama sekali

    def test_semua_lampiran_ada_dan_data_masuk(self):
        data = render_rancangan_kontrak_docx({
            "nama_pengadaan": "Pengadaan Uji", "resiko_csms": "Tinggi", "jangka_waktu_hari": 90, "mpa_hari": 30,
            "prime_cost": 1500000000, "total_dengan_kr": 1650000000, "tkdn_minimal": 25.5,
            "pengawas_pekerjaan": "Pengawas Sintetis", "jenis_kontrak": "Lump Sum",
            "boq_items": [{"no": 1, "uraian": "Item sintetis satu", "volume": "2", "satuan": "unit"}]})
        text = docx_text(data)
        for title in ("POKOK-POKOK KONTRAK", "LAMPIRAN A", "SYARAT-SYARAT DAN KETENTUAN-KETENTUAN UMUM",
                      "LAMPIRAN B", "LAMPIRAN C", "LAMPIRAN D", "LAMPIRAN E", "LAMPIRAN F", "LAMPIRAN G"):
            self.assertIn(title, text)
        self.assertIn("Rp1.500.000.000,00", text)
        self.assertIn("Rp1.650.000.000,00", text)
        self.assertIn("90 hari kalender", text)
        self.assertIn("30 hari kalender", text)
        self.assertIn("TINGGI (high risk)", text)
        self.assertIn("minimal 25.5%", text)
        self.assertIn("Item sintetis satu", text)
        self.assertIn("Pengawas Sintetis", text)
        # Harga kontrak tetap dikosongkan walau HPS ada.
        self.assertIn(ph.NILAI_KONTRAK, text)


class ContractPerformanceTest(unittest.TestCase):
    def test_render_besar_cepat_dan_isi_tetap(self):
        lines = []
        for n in range(1, 700):
            if n % 15 == 1:
                lines.append(f"II.{n // 15 + 1} Subbab sintetis {n}")
            lines.append(f"Penyedia wajib melaksanakan pekerjaan sintetis nomor {n} sesuai standar. " * 2)
        lingkup = "\n".join(lines)
        self.assertGreater(len(lingkup), 70000)
        items = [{"no": i, "uraian": f"Item sintetis {i}", "volume": i, "satuan": "m2"} for i in range(1, 651)]
        started = time.perf_counter()
        data = render_rancangan_kontrak_docx({"nama_pengadaan": "Sintetis", "lingkup_teks": lingkup,
                                              "lingkup_sumber": "paket RKS", "boq_items": items})
        self.assertLess(time.perf_counter() - started, 30)  # sebelumnya kuadratik (ratusan detik)
        self.assertEqual(lingkup, lampiran_b_text(data))
        boq = max(docx.Document(io.BytesIO(data)).tables, key=lambda t: len(t.rows))
        self.assertEqual(651, len(boq.rows))
        self.assertEqual(["1", "Item sintetis 1", "1", "m2", "[belum diisi]", "[belum diisi]"],
                         [c.text for c in boq.rows[1].cells])
        self.assertEqual("Uraian Pekerjaan", boq.rows[0].cells[1].text)
        self.assertTrue(boq.rows[0].cells[1].paragraphs[0].runs[0].bold)
        self.assertFalse(boq.rows[1].cells[1].paragraphs[0].runs[0].bold)


class _TenderApiBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.out = self.root / "out"
        self.rks = self.root / "rks"
        self.rks.mkdir()
        self.client = TestClient(app)
        real_load = paket_mod.load_paket
        patches = [
            mock.patch("api.main.OUTPUT_DIR", self.out),
            mock.patch("tools.tender.docx.OUTPUT_DIR", self.out),
            mock.patch("api.main.load_paket", lambda aid: real_load(aid, output_dir=self.rks)),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        archive_patch = mock.patch("api.main.ContractArchive")
        self.archive_cls = archive_patch.start()
        self.addCleanup(archive_patch.stop)
        self.archive_cls.return_value.save.return_value = "f" * 32


class RksInfoEndpointTest(_TenderApiBase):
    def test_rks_info_paket_dan_404(self):
        make_artifact(self.rks, ART, paket=PAKET)
        r = self.client.get(f"/api/tender/rks-info/{ART}")
        self.assertEqual(200, r.status_code)
        self.assertEqual(LINGKUP, r.json()["ruang_lingkup"]["teks"])
        self.assertEqual(404, self.client.get(f"/api/tender/rks-info/{'d' * 32}").status_code)
        self.assertEqual(404, self.client.get("/api/tender/rks-info/bukan-id").status_code)

    def test_extract_context_prefill_dari_paket(self):
        make_artifact(self.rks, ART, paket=PAKET)
        r = self.client.post("/api/tender/extract-context", data={"rks_artifact_id": ART})
        self.assertEqual(200, r.status_code)
        d = r.json()
        self.assertEqual("Pengadaan Sistem Uji Sintetis", d["nama_pengadaan"])
        self.assertEqual("Sedang", d["resiko_csms"])
        self.assertEqual("Menengah", d["golongan_usaha"])
        self.assertEqual(120, d["jangka_waktu_hari"])
        self.assertEqual(ART, d["rks_artifact_id"])
        self.assertEqual(LINGKUP, d["lingkup_pekerjaan"]["teks"])
        self.assertEqual("paket RKS", d["lingkup_pekerjaan"]["sumber"])
        fs = d["field_status"]
        for field in ("nama_pengadaan", "resiko_csms", "golongan_usaha"):
            self.assertEqual("ditemukan", fs[field]["status"])
            self.assertEqual("paket RKS", fs[field]["source"]["location"])
        # HPS tidak ada di paket maupun DP3: ditandai, tidak diisi angka.
        self.assertEqual("tidak ditemukan", fs["prime_cost"]["status"])
        self.assertIsNone(d["prime_cost"])

    def test_extract_context_artifact_lama_fallback(self):
        make_artifact(self.rks, ART_OLD, docx_builder=old_rks_docx, category="LOW")
        d = self.client.post("/api/tender/extract-context", data={"rks_artifact_id": ART_OLD}).json()
        self.assertEqual("fallback", d["paket"]["sumber"])
        self.assertEqual("Rendah", d["resiko_csms"])
        self.assertIn("ekstraksi DOCX", d["field_status"]["resiko_csms"]["source"]["location"])
        self.assertIn("jangka_waktu_hari", d["paket"]["tidak_ditemukan"])
        self.assertIn("ekstraksi DOCX", d["lingkup_pekerjaan"]["sumber"])

    def test_extract_context_tanpa_rks_judul_manual_dan_dp3(self):
        d = docx.Document()
        d.add_paragraph("LAMPIRAN II LINGKUP PEKERJAAN")
        for line in LINGKUP.split("\n"):
            d.add_paragraph(line)
        d.add_paragraph("LAMPIRAN III")
        buf = io.BytesIO()
        d.save(buf)
        with mock.patch("tools.tender.extractor._summarize_dp3", return_value=("ringkasan uji", "heuristik")):
            r = self.client.post("/api/tender/extract-context", files=[
                ("dp3_files", ("Lampiran RKS Aspek Teknis sintetis.docx", buf.getvalue(), "application/octet-stream"))])
        self.assertEqual(200, r.status_code)
        data = r.json()
        self.assertIsNone(data["paket"])
        self.assertIsNone(data["rks_artifact_id"])
        self.assertEqual("DP3: Lampiran RKS Aspek Teknis sintetis.docx", data["lingkup_pekerjaan"]["sumber"])
        self.assertIn("II.2 Pelaksanaan", data["lingkup_pekerjaan"]["teks"])
        self.assertEqual("tidak ditemukan", data["field_status"]["prime_cost"]["status"])


class ContractEndpointTest(_TenderApiBase):
    def _post(self, **payload):
        body = {"nama_pengadaan": "Pengadaan Sistem Uji Sintetis", **payload}
        r = self.client.post("/api/tender/contract", json=body)
        self.assertEqual(200, r.status_code, r.text)
        return r.json()

    def test_lampiran_b_dari_paket_menang_atas_payload(self):
        make_artifact(self.rks, ART, paket=PAKET)
        res = self._post(rks_artifact_id=ART, lingkup_teks="teks lain dari DP3", lingkup_sumber="DP3: x")
        self.assertEqual("paket RKS", res["lingkup_sumber"])
        data = (self.out / res["filename"]).read_bytes()
        self.assertEqual(LINGKUP, lampiran_b_text(data))
        self.assertIn("120 hari kalender", docx_text(data))  # jangka waktu dari paket

    def test_lampiran_b_fallback_payload_dan_kosong(self):
        res = self._post(lingkup_teks=LINGKUP, lingkup_sumber="DP3: berkas.docx")
        self.assertEqual("DP3: berkas.docx", res["lingkup_sumber"])
        self.assertEqual(LINGKUP, lampiran_b_text((self.out / res["filename"]).read_bytes()))
        res = self._post(output_filename="RK_kosong")
        self.assertIsNone(res["lingkup_sumber"])
        self.assertIn("Lingkup pekerjaan (Lampiran B)", res["missing_fields"])
        self.assertIn(ph.LINGKUP_KOSONG, docx_text((self.out / res["filename"]).read_bytes()))

    def test_arsip_gagal_tidak_menggagalkan_unduhan(self):
        self.archive_cls.return_value.save.side_effect = RuntimeError("db mati")
        res = self._post()
        self.assertIsNone(res["contract_id"])
        self.assertIn("belum tersimpan di gudang", res["contract_archive_warning"])
        dl = self.client.get(res["download_url"])
        self.assertEqual(200, dl.status_code)
        self.assertIn("wordprocessingml", dl.headers["content-type"])

    def test_arsip_tersimpan(self):
        res = self._post()
        self.assertEqual("f" * 32, res["contract_id"])
        self.assertIsNone(res["contract_archive_warning"])
        kwargs = self.archive_cls.return_value.save.call_args.kwargs
        self.assertEqual("Pengadaan Sistem Uji Sintetis", kwargs["project_name"])
        self.assertTrue(kwargs["contract_docx"])

    def test_job_dan_validasi_nama_berkas(self):
        r = self.client.post("/api/tender/contract/jobs", json={"nama_pengadaan": "Pengadaan Uji"})
        job = wait_job(r.json()["job_id"])
        self.assertEqual("done", job["status"], job.get("error"))
        self.assertEqual("success", job["result"]["status"])
        bad = self.client.post("/api/tender/contract/jobs",
                               json={"nama_pengadaan": "x", "output_filename": "../evil"})
        self.assertEqual(422, bad.status_code)

    def test_unduh_hanya_rancangan_kontrak_dan_tanpa_traversal(self):
        (self.out).mkdir(parents=True, exist_ok=True)
        (self.out / "rahasia.docx").write_bytes(b"x")
        self.assertEqual(404, self.client.get("/api/tender/contract/download/rahasia.docx").status_code)
        self.assertEqual(404, self.client.get("/api/tender/contract/download/..%2Frahasia.docx").status_code)
        self.assertEqual(404, self.client.get("/api/tender/contract/download/Rancangan_Kontrak_tidak_ada.docx").status_code)


class TwoFilesFlowTest(_TenderApiBase):
    """Alur C7-C9: DT dan RK terunduh sebagai dua berkas terpisah."""

    class _FakeLLM:
        def __init__(self, *a, **k):
            pass

        def invoke(self, messages):
            return mock.Mock(content="{}")

    def _generate_dt(self, **extra):
        body = {"nama_pengadaan": "Pengadaan Sistem Uji Sintetis", "tkdn_minimal": 30, "resiko_csms": "Sedang",
                "golongan_usaha": "Menengah", **extra}
        with mock.patch.object(generator, "ChatOpenRouter", return_value=self._FakeLLM()):
            r = self.client.post("/api/tender/generate", json=body)
        self.assertEqual(200, r.status_code, r.text)
        return r.json()

    def test_dua_berkas_terpisah(self):
        dt = self._generate_dt(separate_contract=True)
        self.assertTrue(dt["contract_separate"])
        self.archive_cls.return_value.save.assert_not_called()  # arsip dilakukan job RK
        dt_bytes = self.client.get(dt["download_url"]).content
        self.assertNotIn("PERJANJIAN PELAKSANAAN PEKERJAAN", docx_text(dt_bytes))
        self.assertNotIn("BAGIAN B - RANCANGAN KONTRAK", docx_text(dt_bytes))
        # Info yang divalidasi pengguna menimpa tebakan LLM di DT.
        draft = generator._active_tender_store["current_draft"]["ketentuan_khusus_ikpp"]
        self.assertEqual("Menengah", draft["syarat_golongan_usaha"])
        self.assertEqual("Sedang", draft["syarat_kualifikasi_csms"]["kualifikasi_minimal"])

        rk = self.client.post("/api/tender/contract", json={
            "nama_pengadaan": "Pengadaan Sistem Uji Sintetis", "tender_filename": dt["filename"],
            "lingkup_teks": LINGKUP, "lingkup_sumber": "paket RKS"}).json()
        rk_resp = self.client.get(rk["download_url"])
        self.assertEqual(200, rk_resp.status_code)
        self.assertNotEqual(dt["filename"], rk["filename"])
        self.assertTrue(rk["filename"].startswith("Rancangan_Kontrak"))
        self.assertEqual(LINGKUP, lampiran_b_text(rk_resp.content))
        self.assertNotIn("PERJANJIAN PELAKSANAAN PEKERJAAN", docx_text(rk_resp.content))  # bukan salinan Bagian B lama
        self.archive_cls.return_value.save.assert_called_once()
        self.assertEqual(dt["filename"], self.archive_cls.return_value.save.call_args.kwargs["tender_filename"])

        # Pratinjau kedua berkas.
        pv_dt = self.client.get(dt["preview_url"]).json()
        pv_rk = self.client.get(rk["preview_url"]).json()
        self.assertTrue(pv_dt["blocks"])
        texts = [b.get("text", "") for b in pv_rk["blocks"] if b["type"] == "p"]
        self.assertIn("POKOK-POKOK KONTRAK", texts)
        self.assertEqual(404, self.client.get("/api/tender/preview/tidak_ada.docx").status_code)

    def test_endpoint_lama_tetap_kompatibel(self):
        dt = self._generate_dt()
        self.assertFalse(dt["contract_separate"])
        self.archive_cls.return_value.save.assert_called_once()  # perilaku lama: arsip dari draft
        text = docx_text(self.client.get(dt["download_url"]).content)
        self.assertIn("PERJANJIAN PELAKSANAAN PEKERJAAN", text)


if __name__ == "__main__":
    unittest.main()
