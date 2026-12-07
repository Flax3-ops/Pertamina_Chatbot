"""Test paket T: autofill Tender (kontrak-02 §5.8, §6, §9.1, §11.2 baris T). Fixture sintetis, tanpa LLM/jaringan."""
from __future__ import annotations

import io
import unittest
import zipfile
from unittest import mock

import pymupdf
from fastapi.testclient import TestClient

import config
from api.main import _extract_context_sync, app
from tools.extract import upload
from tools.extract.schema import STATUS_DIHITUNG, STATUS_DITEMUKAN, STATUS_KONFLIK, STATUS_KOSONG
from tools.tender import autofill
from tools.tender.autofill import TENDER_SPECS, autofill_tender, golongan_dari_centang, nomor_tender_usulan

NR_NAMA = "NR Pratender [123456] - Contoh Pekerjaan.pdf"
NR_BARIS = [
    "NOTULEN RAPAT PRATENDER",
    "No. : NR-123456/PXX000000/2030-S7",
    "Hari/Tanggal : Selasa / 05 Mei 2030",
    "1. Judul Pekerjaan & PPL",
    "Perbaikan Tangki Contoh",
    "No. Project Request : 123456",
    "2. Pejabat Berwenang Penandatangan Kontrak",
    "Nama Jabatan",
    "Manager Contoh Satu",
    "Keterangan: sesuai aturan",
    "3. Pejabat yang akan mengawasi Kontrak (Pengawas Pekerjaan)",
    "Nama Jabatan Pengawas Pekerjaan",
    "Manager Contoh Dua",
    "Nama Jabatan Pengawas Lapangan (optional)",
    "Asisten Contoh",
    "Masa Pelaksanaan Administrasi Kontrak (MPA) (jika ada) 45 Hari Kalender",
    "23. Syarat Kualifikasi Umum",
    "1. Golongan Usaha:",
    "Kecil",
    "✔ Menengah",
    "Besar",
]


def pdf_bytes(baris: list[str]) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    y = 60
    for teks in baris:
        page.insert_text((40, y), teks, fontsize=9)
        y += 14
    data = doc.tobytes()
    doc.close()
    return data


def dok(filename: str, teks: str, peran: str = "nr", **extra) -> dict:
    d = {"filename": filename, "format": "pdf", "halaman": [{"no": 1, "teks": teks, "scan": False}],
         "halaman_scan": [], "skip_reason": None, "bertanda_tangan": False, "tanggal_dokumen": None,
         "tables": [], "peran": peran}
    d.update(extra)
    return d


NR_TEKS = "\n".join(NR_BARIS)


class NomorTenderTest(unittest.TestCase):
    def test_nomor_dihitung(self):
        k = nomor_tender_usulan([dok(NR_NAMA, NR_TEKS)])
        self.assertEqual(k["value"], "123456/DT/PXX000000/2030-S7")
        self.assertEqual(k["metode"], "dihitung")
        self.assertTrue(k["perlu_dicek"])
        self.assertIn("mohon dicek", k["catatan"])

    def test_unsur_hilang_kosong(self):
        tanpa_pr = NR_TEKS.replace("No. Project Request : 123456", "")
        self.assertIsNone(nomor_tender_usulan([dok("NR Pratender - Contoh.pdf", tanpa_pr)]))
        tanpa_unit = NR_TEKS.replace("NR-123456/PXX000000/2030-S7", "NR-123456")
        self.assertIsNone(nomor_tender_usulan([dok(NR_NAMA, tanpa_unit)]))
        self.assertIsNone(nomor_tender_usulan([]))

    def test_status_dihitung_di_hasil(self):
        hasil = autofill_tender([dok(NR_NAMA, NR_TEKS)], {}, None, pakai_llm=False)
        fs = hasil["field_status"]["nomor_tender"]
        self.assertEqual(fs["status"], STATUS_DIHITUNG)
        self.assertTrue(fs["perlu_dicek"])


class GolonganDanMpaTest(unittest.TestCase):
    def test_satu_centang(self):
        k = golongan_dari_centang("1. Golongan Usaha: Kecil ✔ Menengah Besar Tanpa Golongan")
        self.assertEqual(k["value"], "Menengah")
        self.assertEqual(k["metode"], "regex")
        self.assertIn("Menengah", k["kutipan"])

    def test_dua_centang_atau_nol_ambigu(self):
        self.assertIsNone(golongan_dari_centang("Golongan Usaha: ✔ Kecil ✔ Besar"))
        self.assertIsNone(golongan_dari_centang("Golongan Usaha: Kecil Menengah Besar"))

    def test_tanpa_golongan_tidak_dihitung(self):
        self.assertEqual(golongan_dari_centang("Golongan Usaha: √ Besar ✔ Tanpa Golongan")["value"], "Besar")

    def test_mpa_dan_golongan_dari_nr(self):
        hasil = autofill_tender([dok(NR_NAMA, NR_TEKS)], {}, None, pakai_llm=False)["field_status"]
        self.assertEqual(hasil["mpa_hari"]["value"], 45)
        self.assertEqual(hasil["mpa_hari"]["status"], STATUS_DITEMUKAN)
        self.assertEqual(hasil["mpa_hari"]["metode"], "regex")
        self.assertTrue(hasil["mpa_hari"]["source"]["kutipan"])
        self.assertEqual(hasil["golongan_usaha"]["value"], "Menengah")


class PejabatTest(unittest.TestCase):
    def test_jabatan_dari_nr(self):
        fs = autofill_tender([dok(NR_NAMA, NR_TEKS)], {}, None, pakai_llm=False)["field_status"]
        self.assertEqual(fs["pejabat_berwenang"]["value"], "Manager Contoh Satu")
        self.assertEqual(fs["pengawas_pekerjaan"]["value"], "Manager Contoh Dua")
        self.assertEqual(fs["pejabat_berwenang"]["metode"], "regex")

    def test_nr_kosong_tidak_menebak(self):
        kosong = NR_TEKS.replace("Manager Contoh Satu\n", "").replace("Manager Contoh Dua\n", "")
        fs = autofill_tender([dok(NR_NAMA, kosong)], {}, None, pakai_llm=False)["field_status"]
        self.assertEqual(fs["pejabat_berwenang"]["status"], STATUS_KOSONG)
        self.assertEqual(fs["pengawas_pekerjaan"]["status"], STATUS_KOSONG)

    def test_pengawas_nr_beda_rks_konflik(self):
        rks = dok("RKS Docgen - Contoh.pdf",
                  "33. Direksi Pekerjaan (Jabatan) : Region Manager Contoh 34. Pejabat Berwenang : Manager Contoh Satu, "
                  "35. Redaksional", peran="rks")
        fs = autofill_tender([dok(NR_NAMA, NR_TEKS), rks], {}, None, pakai_llm=False)["field_status"]
        self.assertEqual(fs["pengawas_pekerjaan"]["status"], STATUS_KONFLIK)
        nilai = {fs["pengawas_pekerjaan"]["value"]} | {k["value"] for k in fs["pengawas_pekerjaan"]["konflik"]}
        self.assertEqual(nilai, {"Manager Contoh Dua", "Region Manager Contoh"})
        # pejabat berwenang sama persis di NR dan RKS (koma akhir dibuang) => bukan konflik
        self.assertEqual(fs["pejabat_berwenang"]["status"], STATUS_DITEMUKAN)

    def test_officials_procurement_berlabel(self):
        officials = {"procurement": {"candidates": [
            {"field": "name", "value": "Budi Contoh", "source": {"filename": "RKS.docx", "location": "paragraf 3",
                                                                    "quote": "Pejabat Procurement : Budi Contoh"}}]}}
        fs = autofill_tender([], {}, officials, pakai_llm=False)["field_status"]
        self.assertEqual(fs["pejabat_procurement_nama"]["value"], "Budi Contoh")
        self.assertEqual(fs["pejabat_procurement_jabatan"]["status"], STATUS_KOSONG)


class LlmTest(unittest.TestCase):
    def test_llm_tidak_mengisi_pejabat_jadwal(self):
        dokumen = dok(NR_NAMA, "Teks umum. Pre-bid 01 Januari 2030 di Ruang Contoh. Pejabat Procurement Budi Contoh.")
        jawaban = {"fields": {k: {"nilai": "Budi Contoh", "kutipan": "Pejabat Procurement Budi Contoh",
                                  "berkas": NR_NAMA, "halaman": 1}
                              for k in ("pejabat_procurement_nama", "pejabat_berwenang", "pengawas_pekerjaan",
                                        "prebid_tanggal", "prebid_tempat", "tanggal", "pemasukan_mulai",
                                        "nomor_tender")}}
        with mock.patch("tools.extract.llm.complete_json", return_value=jawaban) as m:
            hasil = autofill_tender([dokumen], {}, None, pakai_llm=True)
        prompt = m.call_args.args[0]
        for key in ("pejabat_procurement_nama", "pejabat_berwenang", "pengawas_pekerjaan", "prebid_tanggal",
                    "tanggal", "pemasukan_mulai", "nomor_tender"):
            self.assertNotIn(f"key: {key} ", prompt)
            self.assertEqual(hasil["field_status"][key]["status"], STATUS_KOSONG, key)

    def test_pakai_llm_false_tidak_memanggil(self):
        with mock.patch("tools.extract.llm.complete_json") as m:
            autofill_tender([dok(NR_NAMA, NR_TEKS)], {}, None, pakai_llm=False)
        m.assert_not_called()

    def test_nilai_pengguna_tidak_dikirim_ke_llm(self):
        with mock.patch("tools.extract.llm.complete_json", return_value=None) as m:
            autofill_tender([dok(NR_NAMA, "Judul Pekerjaan teks")], {}, None, pakai_llm=True,
                            sudah_ada={"nama_pengadaan"})
        prompt = m.call_args.args[0]
        self.assertNotIn("key: nama_pengadaan ", prompt)
        self.assertIn("key: jenis_kontrak ", prompt)

    def test_nilai_pengguna_menang_di_gabungan(self):
        from api.main import _gabung_autofill_tender
        lama = {"nama_pengadaan": {"label": "Nama Pengadaan", "status": "ditemukan", "value": "Pilihan Pengguna",
                                   "source": {"filename": "rks.docx", "location": "teks RKS"},
                                   "asal": "berkas RKS/BoQ yang diunggah"}}
        dp3 = {"dp3_docs": [dok(NR_NAMA, NR_TEKS)], "dp3_fields": {
            "nama_pengadaan": {"value": "Judul Lain", "source": {"filename": NR_NAMA, "location": "x",
                                                                 "method": "label"}, "alternatives": []}}}
        with mock.patch("tools.extract.llm.complete_json", return_value=None):
            gabung, _ = _gabung_autofill_tender(lama, dp3, {}, use_llm=True, extra_docs=[])
        self.assertEqual(gabung["nama_pengadaan"]["value"], "Pilihan Pengguna")
        self.assertEqual(gabung["nama_pengadaan"]["asal"], "berkas RKS/BoQ yang diunggah")
        self.assertEqual(gabung["nama_pengadaan"]["metode"], "pengguna")
        self.assertEqual({s.key for s in TENDER_SPECS}, set(gabung))


class SummarizeModelTest(unittest.TestCase):
    def test_model_dari_config(self):
        from tools.tender import extractor
        with mock.patch("langchain_openrouter.ChatOpenRouter") as chat, \
                mock.patch.object(config, "EXTRACT_LLM_MODEL", "model/uji-123"):
            chat.return_value.invoke.return_value = mock.Mock(content="ringkasan")
            ringkasan, sumber = extractor._summarize_dp3("teks", [])
        self.assertEqual(chat.call_args.kwargs["model"], "model/uji-123")
        self.assertEqual((ringkasan, sumber), ("ringkasan", "llm"))


def _zip_bytes(entri: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for nama, data in entri.items():
            zf.writestr(nama, data)
    return buf.getvalue()


class EndpointTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def _post(self, files, data=None, url="/api/tender/extract-context"):
        with mock.patch("tools.tender.extractor._summarize_dp3", return_value=("", "heuristik")):
            return self.client.post(url, files=files, data=data or {})

    def test_sebelas_berkas_ditolak(self):
        files = [("dp3_files", (f"b{i}.txt", b"isi", "text/plain")) for i in range(11)]
        r = self._post(files)
        self.assertEqual(r.status_code, 422)
        self.assertIn("Maksimal 10", r.json()["detail"])

    def test_berkas_21mb_ditolak(self):
        r = self._post([("dp3_files", ("besar.pdf", b"0" * (21 * 1024 * 1024), "application/pdf"))])
        self.assertEqual(r.status_code, 422)
        self.assertIn("20 MB", r.json()["detail"])

    def test_rks_dan_boq_ikut_dihitung(self):
        files = [("rks_file", ("rks.txt", b"x", "text/plain")), ("boq_file", ("boq.csv", b"x", "text/csv"))]
        files += [("dp3_files", (f"b{i}.txt", b"isi", "text/plain")) for i in range(9)]
        self.assertEqual(self._post(files).status_code, 422)

    def test_zip_berisi_dua_pdf_terbaca(self):
        isi = _zip_bytes({"NR Pratender [123456] - Contoh Pekerjaan.pdf": pdf_bytes(NR_BARIS),
                          "Lain.pdf": pdf_bytes(["Dokumen lain contoh sintetis untuk uji ZIP"]),
                          "catatan.exe": b"MZ"})
        with mock.patch("tools.extract.llm.complete_json", return_value=None):
            r = self._post([("dp3_files", ("paket.zip", isi, "application/zip"))])
        self.assertEqual(r.status_code, 200, r.text)
        body = r.json()
        nama = {f["filename"] for f in body["dp3_files_processed"]}
        self.assertEqual(nama, {"NR Pratender [123456] - Contoh Pekerjaan.pdf", "Lain.pdf"})
        self.assertIn("catatan.exe", {s["filename"] for s in body["dp3_files_skipped"]})
        self.assertEqual(body["nomor_tender"], "123456/DT/PXX000000/2030-S7")
        self.assertEqual(body["mpa_hari"], 45)
        self.assertEqual(body["pejabat_berwenang"], "Manager Contoh Satu")
        for key in ("nomor_tender", "mpa_hari", "tanggal", "prebid_tempat", "pengawas_pekerjaan"):
            self.assertIn(key, body["field_status"])
        self.assertEqual(body["field_status"]["prebid_tanggal"]["status"], STATUS_KOSONG)
        self.assertFalse([i for i in body["issues"] if "Tanggal Pre-Bid" in i or "Waktu Pre-Bid" in i])

    def test_zip_path_traversal_422(self):
        isi = _zip_bytes({"../x.pdf": pdf_bytes(["x contoh"])})
        r = self._post([("dp3_files", ("jahat.zip", isi, "application/zip"))])
        self.assertEqual(r.status_code, 422)
        self.assertIn("ZIP jahat.zip ditolak", r.json()["detail"])

    def test_job_endpoint_ikut_validasi(self):
        files = [("dp3_files", (f"b{i}.txt", b"isi", "text/plain")) for i in range(11)]
        r = self._post(files, url="/api/tender/extract-context/jobs")
        self.assertEqual(r.status_code, 422)

    def test_use_llm_false_tidak_memanggil_llm(self):
        files = [("dp3_files", (NR_NAMA, pdf_bytes(NR_BARIS), "application/pdf"))]
        with mock.patch("tools.extract.llm.complete_json", return_value=None) as m:
            r = self._post(files, data={"use_llm": "false"})
            self.assertEqual(r.status_code, 200)
            m.assert_not_called()
            self._post(files)
            self.assertTrue(m.called)

    def test_use_llm_diteruskan_ke_sync(self):
        with mock.patch("api.main._extract_context_sync", return_value={"status": "success"}) as m:
            self.client.post("/api/tender/extract-context", data={"use_llm": "false"})
        self.assertIs(m.call_args.kwargs["use_llm"], False)

    def test_sync_signature_use_llm(self):
        with mock.patch("tools.extract.llm.complete_json", return_value=None) as m, \
                mock.patch("tools.tender.extractor._summarize_dp3", return_value=("", "heuristik")):
            hasil = _extract_context_sync(dp3_tuples=[(NR_NAMA, pdf_bytes(NR_BARIS))], use_llm=False)
        m.assert_not_called()
        self.assertEqual(hasil["nomor_tender"], "123456/DT/PXX000000/2030-S7")


if __name__ == "__main__":
    unittest.main()
