"""Builder amandemen per jenis (kontrak-02 §5.11, §7.5) dan perbaikan tool.py. Data sintetis saja."""
from __future__ import annotations

import io
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from docx import Document

from tools.amendment.builder import build_amendment_docx, lampiran_untuk
from tools.amendment.tool import GenerateAmendmentDocumentTool

BASE = {
    "project_name": "Pekerjaan Uji Contoh",
    "contract_ref": "SP-999/PZZ00000/2030-S0",
    "contract_date": "01 Januari 2030",
    "company_name": "PT Contoh Persada",
    "contractor_name": "PT Contoh Jaya",
    "contractor_office": "Kota Contoh",
    "amendment_level": "Amendemen I",
    "tanggal_amendemen": "02 Februari 2030",
    "mpp_hari": 460,
    "mpl_hari": 370,
    "mpa_hari": 90,
    "mpl_tanggal": "10 Maret 2031",
    "mpa_tanggal": "08 Juni 2031",
    "durasi_kontrak_hari": 360,
    "tanggal_akhir_kontrak": "01 Juni 2032",
    "tanggal_mulai_pekerjaan": "05 Januari 2030",
    "tanggal_berlaku_amendemen": "02 Februari 2030",
    "huruf_awal_dasar": "l",
    "dasar_dokumen": ["Nota Dinas No. ND-123456/PXX000000/2030-S0 tanggal 01 Februari 2030;"],
}


def _teks(data: bytes) -> str:
    doc = Document(io.BytesIO(data))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


def _build(**extra) -> str:
    return _teks(build_amendment_docx({**BASE, **extra}))


class LampiranUntukTest(unittest.TestCase):
    def test_kosong_perilaku_lama(self):
        self.assertEqual(["B-I", "C-I", "D-II", "G-II"], lampiran_untuk({}))
        self.assertEqual(["B-I", "C-I", "D-II", "G-II"], lampiran_untuk({"amendment_level": "Amendemen III"}))

    def test_waktu_dan_gabungan(self):
        self.assertEqual(["C-II", "D-II", "G-II"],
                         lampiran_untuk({"jenis_amandemen": ["waktu"], "amendment_level": "Amandemen Kedua"}))
        self.assertEqual(["B-I", "C-I", "G-I"],
                         lampiran_untuk({"jenis_amandemen": ["nilai", "lingkup"], "amendment_level": "Amendemen I"}))
        self.assertEqual(["B-III", "G-III"],
                         lampiran_untuk({"jenis_amandemen": ["lingkup"], "amendment_level": "AMD 3"}))

    def test_tingkat_tidak_dikenal_pakai_placeholder(self):
        self.assertEqual(["C-[tingkat]", "D-[tingkat]", "G-[tingkat]"],
                         lampiran_untuk({"jenis_amandemen": ["waktu"], "amendment_level": ""}))


class BuilderJenisTest(unittest.TestCase):
    def test_waktu(self):
        t = _build(jenis_amandemen=["waktu"])
        for s in ("Lampiran C-I", "7.9", "30 (tiga puluh) HARI KALENDER", "Lampiran D-I", "Lampiran G-I",
                  "TANGGAL DIMULAINYA PEKERJAAN", "HARI KALENDER setelah berakhirnya MASA PENYELESAIAN",
                  "Lampiran C KONTRAK, Lampiran D KONTRAK dan Lampiran G KONTRAK", "l. Nota Dinas"):
            self.assertIn(s, t)
        for s in ("Lampiran B-I", "Rekapitulasi", "Nilai PEKERJAAN yang harus dibayar", "SP3MK", "DRAF"):
            self.assertNotIn(s, t)

    def test_waktu_dengan_sp3mk(self):
        t = _build(jenis_amandemen=["waktu"], tanggal_sp3mk="03 Januari 2030", nomor_sp3mk="SP3MK-999/PZZ00000/2030-S0")
        self.assertIn("TANGGAL SP3MK No.SP3MK-999/PZZ00000/2030-S0", t)

    def test_nilai_memuat_peringatan(self):
        t = _build(jenis_amandemen=["nilai"], nilai_pekerjaan_baru=123456)
        self.assertNotIn("BELUM TERVALIDASI", t)  # banner T-01 dihapus (rencana-04)
        self.assertIn("rincian sesuai Berita Acara Klarifikasi dan Negosiasi terlampir", t)  # tanpa rekap
        self.assertIn("Lampiran C-I", t)
        self.assertNotIn("Lampiran D-I", t)

    def test_lingkup(self):
        t = _build(jenis_amandemen=["lingkup"], tambahan_pekerjaan="3. Tambahan pekerjaan uji.")
        self.assertIn("Lampiran B-I", t)
        self.assertIn("Tambahan pekerjaan uji.", t)
        self.assertNotIn("Nilai PEKERJAAN yang harus dibayar", t)

    def test_kosong_identik_tanpa_kunci(self):
        for extra in ({}, {"amendment_level": "Amendemen II"}):
            params = {**BASE, **extra}
            tanpa = _teks(build_amendment_docx(params))
            dengan = _teks(build_amendment_docx({**params, "jenis_amandemen": []}))
            self.assertEqual(tanpa, dengan)
            self.assertIn("Lampiran B-I", tanpa)
            self.assertIn("Lampiran D-II", tanpa)


class ToolTest(unittest.TestCase):
    def _jalankan(self, kontrak, query):
        arsip = MagicMock()
        arsip.list.return_value = kontrak
        arsip.get.return_value = {**(kontrak[0] if kontrak else {}), "docx": b""}
        tool = GenerateAmendmentDocumentTool()
        asal = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            os.chdir(tmp)
            try:
                with patch("tools.amendment.tool.ContractArchive", return_value=arsip), \
                     patch("tools.amendment.tool.AmendmentArchive.save", return_value=("abcdef123456", "uji.docx")):
                    return tool._run(contract_query=query, amendment_level="Amendemen I")
            finally:
                os.chdir(asal)

    def test_tanpa_none_hari(self):
        hasil = self._jalankan([{"id": "k-1", "project_name": "Pekerjaan Uji Contoh", "contract_filename": "k.docx"}],
                               "Pekerjaan Uji")
        self.assertNotIn("None hari", hasil)
        self.assertNotIn("None", hasil)
        self.assertIn("[MPP] hari", hasil)

    def test_tanpa_kontrak_dan_tanpa_ikn_minta_pilih(self):
        for kontrak in ([], [{"id": "k-1", "project_name": "A", "contract_filename": "a.docx"},
                             {"id": "k-2", "project_name": "B", "contract_filename": "b.docx"}]):
            hasil = self._jalankan(kontrak, "Proyek Tidak Ada")
            self.assertIn("halaman Amandemen", hasil)
            self.assertNotIn("Berhasil Disusun", hasil)

    def test_query_ikn_boleh_template(self):
        hasil = self._jalankan([], "template IKN")
        self.assertIn("Berhasil Disusun", hasil)


if __name__ == "__main__":
    unittest.main()
