"""Gelombang 3b: penyusunan RKS per bab, paket pengadaan, dan revisi parsial. LLM dan KB di-mock; tanpa jaringan."""
import io
import json
import time
import unittest
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document
from fastapi.testclient import TestClient

from api import jobs
from api.main import app
from tools.rks import chapters, compose, llm, revise
from tools.rks.classify import classify_jenis_pengadaan
from tools.rks.render import read_lingkup_from_docx
from tools.rks.service import get_document
from tools.rks.structure import CHAPTERS, lingkup_teks


def no_llm(prompt, **kwargs):
    return None


KB_TIDAK_ADA = {"kelas": "tidak_ada", "tingkat": None, "sumber": None, "kandidat": [], "ditolak": [],
                "judul_terbaca": {"jenis": [], "objek": [], "kode_aset": [], "sub_jenis": None},
                "alasan": "Belum ada RKS di knowledge base yang sesuai."}


def kb_mirip(filename="RKS-contoh-sintetis.pdf"):
    return {"kelas": "mirip_sebagian", "tingkat": 3, "kandidat": [],
            "ditolak": [{"filename": "scan.pdf", "alasan": "tanpa lapisan teks"}],
            "judul_terbaca": {"jenis": [], "objek": ["tangki"], "kode_aset": [], "sub_jenis": "pemeliharaan"},
            "sumber": {"source_id": "x1", "filename": filename, "judul": "Judul Contoh", "jenis": ["overhaul"],
                       "objek": ["tangki"], "sub_jenis": "pemeliharaan"},
            "alasan": "Objek dan kelompok pekerjaan sama; RKS dipakai sebagai contoh."}


class ClassifyTest(unittest.TestCase):
    def test_judul_barang_jasa_gabungan(self):
        cases = {
            "Pengadaan Pompa Transfer Produk 50 m3/jam": "Barang",
            "Pembelian Selang dan Valve Dispenser": "Barang",
            "Pengadaan Jasa Perbaikan Tangki Timbun Kapasitas 5.000 KL": "Jasa",
            "Overhaul Tangki Timbun": "Jasa",
            "Jasa Pengamanan Terminal": "Jasa",
            "Pengadaan dan Pemasangan Pompa Transfer": "Barang & Jasa",
            "Supply and Install Flowmeter": "Barang & Jasa",
            "Pengadaan Material dan Jasa Konstruksi Pipa": "Barang & Jasa",
        }
        with patch.object(llm, "complete", no_llm):
            for title, expected in cases.items():
                self.assertEqual(expected, classify_jenis_pengadaan(title)["jenis"], title)

    def test_judul_ambigu_memakai_llm_lalu_default(self):
        with patch.object(llm, "complete", lambda *a, **k: "Barang & Jasa"):
            self.assertEqual("Barang & Jasa", classify_jenis_pengadaan("Paket Alfa Bravo")["jenis"])
        with patch.object(llm, "complete", no_llm):
            hasil = classify_jenis_pengadaan("Paket Alfa Bravo")
        self.assertEqual("Jasa", hasil["jenis"])
        self.assertEqual("default", hasil["metode"])


class ComposeBase(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.out = Path(self.temp.name) / "rks"
        self.out.mkdir()
        for target, value in (("tools.rks.llm.complete", no_llm), ("tools.rks.compose.match_kb", lambda *a, **k: KB_TIDAK_ADA)):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def compose(self, judul="Pengadaan Jasa Perbaikan Tangki Timbun Kapasitas 5.000 KL", csms="Tinggi",
                golongan="Besar", **kw):
        return compose.compose_rks(judul, csms, golongan, output_dir=self.out, render_preview=False, **kw)


class ComposeTest(ComposeBase):
    def test_validasi_form(self):
        for args in (("", "Tinggi", "Besar"), ("Pengadaan Jasa X", "Sangat", "Besar"), ("Pengadaan Jasa X", "Tinggi", "Raksasa")):
            with self.assertRaises(ValueError):
                compose.validate_form(*args)

    def test_semua_bab_berisi_saat_kb_dan_llm_kosong(self):
        m = self.compose()
        c = m["content"]
        self.assertEqual([k for k, _ in CHAPTERS], [b["id"] for b in m["bab_status"]])
        self.assertTrue(all(b["sumber"] == "baseline" for b in m["bab_status"]))
        self.assertGreaterEqual(len(c["ketentuan"]), 30)
        self.assertTrue(all(len(r["isi"].strip()) >= 4 for r in c["ketentuan"]))
        self.assertTrue(all(len(r["persyaratan"]) > 20 and r["dokumen"] for r in c["kualifikasi"]))
        self.assertEqual(100, sum(r["bobot"] for r in c["evaluasi"]))
        self.assertGreaterEqual(len(c["lampiran_i"]), 8)
        self.assertTrue(all(len(s["isi"].split()) >= 30 for s in c["lampiran_i"]))
        self.assertTrue(any(s.get("tabel_standar") for s in c["lampiran_i"]))
        self.assertGreaterEqual(len(c["lampiran_ii"]["subbab"]), 8)
        self.assertTrue(all(len(s["isi"].split()) >= 40 for s in c["lampiran_ii"]["subbab"]))
        self.assertEqual("II.1", c["lampiran_ii"]["subbab"][0]["nomor"])
        teknis = c["lampiran_ii"].get("tabel_teknis") or {}
        for key in ("personil_inti", "milestone_jadwal", "spesifikasi_abl", "matriks_csms"):
            self.assertTrue(len(teknis.get(key, [])) >= 3, key)
        self.assertTrue(len(c["lampiran_iii"]["items"]) >= 4)
        self.assertTrue(all(it["material"] == "[Diisi Penawar]" and it["jasa"] == "[Diisi Penawar]" for it in c["lampiran_iii"]["items"]))
        self.assertTrue(c["cover"]["perlu_dicek"])

    def test_docx_memuat_semua_bab_bukan_heading_saja(self):
        m = self.compose()
        doc = Document(self.out / m["artifact_id"] / "RKS.docx")
        body = "\n".join(p.text for p in doc.paragraphs)
        for heading in ("RENCANA KERJA DAN SYARAT", "PERSYARATAN KUALIFIKASI KHUSUS", "PERSYARATAN EVALUASI TEKNIS",
                        "LAMPIRAN I - PENJELASAN PROYEK", "LAMPIRAN II - LINGKUP PEKERJAAN",
                        "LAMPIRAN III - STRUKTUR BILL OF QUANTITY"):
            self.assertIn(heading, body)
        self.assertIn("REVISION LOG", body)
        self.assertIn("DAFTAR ISI", body)
        # Daftar Isi memakai paragraf standar (PAGEREF), bukan tabel kotak
        instr = " ".join(node.text or "" for node in doc.element.xpath(".//w:instrText"))
        self.assertIn("PAGEREF", instr)
        self.assertFalse(any(t.rows[0].cells[0].text.strip() == "Bagian" for t in doc.tables))
        self.assertGreaterEqual(len(doc.tables), 12)
        self.assertGreater(len(body.split()), 900)

    def test_boq_guard_dan_render_legacy_kompatibel(self):
        # LLM yang mencoba mengarang angka Rupiah pada BoQ harus diganti ke [Diisi Penawar]
        def fake_boq(prompt, **kw):
            if "Bill of Quantity" in prompt or "BoQ" in prompt:
                return json.dumps({"items": [
                    {"no": "I", "uraian": "Persiapan", "volume": "1", "satuan": "Ls", "material": "Rp 500.000.000", "jasa": "Rp 200.000.000"},
                    {"no": "II", "uraian": "Konstruksi", "volume": "1", "satuan": "Ls", "material": "1000000", "jasa": "2000000"},
                    {"no": "III", "uraian": "Inspeksi", "volume": "1", "satuan": "Ls", "material": "999", "jasa": "888"},
                    {"no": "IV", "uraian": "Serah Terima", "volume": "1", "satuan": "Ls", "material": "-", "jasa": "-"},
                ]})
            return None
        with patch.object(llm, "complete", fake_boq):
            m = self.compose()
        for row in m["content"]["lampiran_iii"]["items"]:
            self.assertEqual("[Diisi Penawar]", row["material"])
            self.assertEqual("[Diisi Penawar]", row["jasa"])

        # Legacy content tanpa tabel_standar, tabel_teknis, dan lampiran_iii tetap dapat dirender aman
        from tools.rks.render import render_rks
        legacy_content = {
            "cover": {"judul": "Paket Lama", "nomor_rks": "[Nomor RKS]",
                      "kbup": [{"kode": "01", "deskripsi": "Jasa"}], "kbli": [{"kode": "42919", "deskripsi": "Konstruksi"}],
                      "perlu_dicek": True, "catatan": "Perlu dicek."},
            "ketentuan": [{"no": 1, "label": "Judul Pengadaan", "isi": "Paket Lama"}],
            "kualifikasi": [{"no": 1, "kriteria": "K1", "persyaratan": "Syarat memadai.", "dokumen": "Dok"}],
            "evaluasi": [{"no": 1, "kriteria": "E1", "parameter": "Parameter memadai.", "dokumen": "Dok", "bobot": 100}],
            "lampiran_i": [{"nomor": "I.1", "judul": "Latar Belakang", "isi": "Penjelasan proyek paket lama yang cukup panjang untuk pengujian."}],
            "lampiran_ii": {"judul_bagian": "LINGKUP PEKERJAAN",
                            "subbab": [{"nomor": "II.1", "judul": "Umum", "isi": "Lingkup umum paket lama sesuai standar."}]},
        }
        out_legacy = self.out / "legacy_render.docx"
        render_rks(legacy_content, out_legacy)
        self.assertEqual("II.1 Umum\nLingkup umum paket lama sesuai standar.", read_lingkup_from_docx(out_legacy))

    def test_placeholder_untuk_nilai_tidak_diketahui(self):
        m = self.compose()
        ket = {r["label"]: r["isi"] for r in m["content"]["ketentuan"]}
        for label in ("Nomor RKS", "Informasi HPS", "Pengawas Pekerjaan", "Pejabat Penandatangan"):
            self.assertRegex(ket[label], r"\[[^\]]+\]", label)
        self.assertEqual("[Nomor RKS]", m["content"]["cover"]["nomor_rks"])
        self.assertIsNone(m["paket"]["jangka_waktu_hari"])
        self.assertIn("[Jangka waktu", ket["Jangka Waktu Pelaksanaan"])

    def test_paket_lengkap_dan_teks_sama_dengan_docx(self):
        m = self.compose("Pengadaan Jasa Overhaul Tangki 420 hari kalender")
        paket = m["paket"]
        self.assertEqual({"paket_version", "judul", "kualifikasi_csms", "golongan_usaha", "jenis_pengadaan",
                          "ruang_lingkup", "jangka_waktu_hari", "sub_jenis", "sumber"}, set(paket))
        self.assertEqual(1, paket["paket_version"])
        self.assertEqual("Pengadaan Jasa Overhaul Tangki 420 hari kalender", paket["judul"])
        self.assertEqual(("Tinggi", "Besar", "Jasa"),
                         (paket["kualifikasi_csms"], paket["golongan_usaha"], paket["jenis_pengadaan"]))
        self.assertEqual(420, paket["jangka_waktu_hari"])
        self.assertEqual("rks-generator", paket["sumber"])
        rl = paket["ruang_lingkup"]
        self.assertEqual("LINGKUP PEKERJAAN", rl["judul_bagian"])
        self.assertTrue(all({"nomor", "judul", "isi"} <= set(s) for s in rl["subbab"]))
        docx_text = read_lingkup_from_docx(self.out / m["artifact_id"] / "RKS.docx")
        self.assertEqual(docx_text, rl["teks"])
        self.assertEqual(lingkup_teks(rl["subbab"]), rl["teks"])
        # manifest tersimpan di disk memuat paket yang sama
        self.assertEqual(paket, get_document(m["artifact_id"], self.out)["paket"])

    def test_jenis_barang_mengubah_struktur_lampiran_ii(self):
        m = self.compose("Pengadaan Pompa Transfer Produk")
        self.assertEqual("Barang", m["paket"]["jenis_pengadaan"])
        titles = [s["judul"] for s in m["paket"]["ruang_lingkup"]["subbab"]]
        self.assertIn("Garansi dan Layanan Purna Jual", titles)

    def test_dokumen_pendukung_dibaca_dan_dilaporkan(self):
        txt = ("Jangka waktu pelaksanaan pekerjaan selama 300 hari kalender.\n" * 3).encode()
        m = self.compose(support_files=[("rks-mirip.txt", txt), ("rusak.bin", b"\x00\x01")])
        status = {x["filename"]: x["status"] for x in m["compose"]["pendukung"]}
        self.assertEqual({"rks-mirip.txt": "dibaca", "rusak.bin": "dilewati"}, status)
        self.assertEqual(300, m["paket"]["jangka_waktu_hari"])

    def test_llm_menyempurnakan_tetapi_butir_terkunci_tetap(self):
        def fake(prompt, **kw):
            if "Draf tabel ketentuan" in prompt:
                return json.dumps({"butir": [{"no": 1, "isi": "JUDUL PALSU"}, {"no": 3, "isi": "Barang"},
                                             {"no": 4, "isi": "Mekanisme Pemilihan Penyedia: Tender terbuka dengan dua sampul sesuai tata kerja."}]})
            if "isi subbab" in prompt:
                return "- " + " kata".join(["isi"] * 60)
            if "Draf evaluasi" in prompt:
                rows = [{"kriteria": f"K{i}", "parameter": "parameter terukur lengkap", "dokumen": "dok", "bobot": 30}
                        for i in range(4)]
                return json.dumps({"evaluasi": rows})  # jumlah 120 -> dinormalisasi ke 100
            return None
        with patch.object(llm, "complete", fake):
            m = self.compose()
        ket = {r["no"]: r for r in m["content"]["ketentuan"]}
        self.assertEqual(m["paket"]["judul"], ket[1]["isi"])
        self.assertEqual("Jasa", ket[3]["isi"])
        self.assertTrue(ket[4]["isi"].startswith("Tender terbuka"))
        self.assertEqual(100, sum(r["bobot"] for r in m["content"]["evaluasi"]))
        sumber = {b["id"]: b["sumber"] for b in m["bab_status"]}
        self.assertEqual("llm", sumber["ketentuan"])
        self.assertEqual("llm", sumber["lampiran_ii"])
        self.assertEqual("baseline", sumber["kualifikasi"])  # keluaran LLM tidak valid -> isi dasar

    def test_kb_dipakai_sebagai_referensi_prompt(self):
        seen = []
        contoh = {"umum": "Umum sintetis acuan.", "lingkup": "Isi acuan sintetis tentang tangki.",
                  "evaluasi": "", "ketentuan": ""}

        def fake(prompt, **kw):
            seen.append(prompt)
            return None
        with patch("tools.rks.compose.match_kb", lambda *a, **k: kb_mirip()), \
                patch("tools.rks.compose.contoh_refs", lambda *a, **k: contoh), \
                patch.object(llm, "complete", fake):
            m = self.compose(support_files=[("kak.txt", b"Lingkup pekerjaan pada KAK sintetis.")])
        hit = [p for p in seen if "Isi acuan sintetis" in p]
        self.assertTrue(hit)
        for p in hit:
            self.assertIn("CONTOH RKS LAIN", p)
            if "KAK/TOR DAN DOKUMEN PENDUKUNG" in p:
                self.assertLess(p.index("KAK/TOR DAN DOKUMEN PENDUKUNG"), p.index("CONTOH RKS LAIN"))
        self.assertEqual("RKS-contoh-sintetis.pdf", m["evidence"][0]["sources"][0]["filename"])
        self.assertEqual("contoh dipakai", m["evidence"][0]["status"])
        self.assertTrue(m["label_sumber"].startswith("Disusun AI dengan contoh: "))

    def test_contoh_refs_gagal_tidak_menggagalkan(self):
        def boom(*a, **k):
            raise RuntimeError("berkas hilang")
        with patch("tools.rks.compose.match_kb", lambda *a, **k: kb_mirip()), \
                patch("tools.rks.compose.contoh_refs", boom):
            m = self.compose()
        self.assertEqual("Disusun AI tanpa acuan KB", m["label_sumber"])
        self.assertEqual("tanpa contoh KB", m["evidence"][0]["status"])
        self.assertEqual([k for k, _ in CHAPTERS], [b["id"] for b in m["bab_status"]])

    def test_tidak_ada_tanpa_contoh_dan_label_tidak_di_docx(self):
        seen = []

        def fake(prompt, **kw):
            seen.append(prompt)
            return None
        with patch("tools.rks.compose.contoh_refs") as cr, patch.object(llm, "complete", fake):
            m = self.compose()
        cr.assert_not_called()
        self.assertFalse(any("CONTOH RKS LAIN" in p for p in seen))
        self.assertEqual("Disusun AI tanpa acuan KB", m["label_sumber"])
        self.assertEqual("tanpa contoh KB", m["evidence"][0]["status"])
        self.assertNotIn("label_sumber", m["content"])
        manifest = json.loads((self.out / m["artifact_id"] / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual("Disusun AI tanpa acuan KB", manifest["label_sumber"])
        doc = Document(self.out / m["artifact_id"] / "RKS.docx")
        text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(
            c.text for t in doc.tables for r in t.rows for c in r.cells)
        self.assertNotIn("Disusun AI", text)

    def test_mirip_sebagian_memanggil_contoh_refs_sekali(self):
        src = kb_mirip()
        with patch("tools.rks.compose.match_kb", lambda *a, **k: src), \
                patch("tools.rks.compose.contoh_refs", return_value={"umum": "u", "lingkup": "l", "evaluasi": "e",
                                                                     "ketentuan": "k"}) as cr:
            m = self.compose()
        cr.assert_called_once_with(src["sumber"])
        self.assertEqual("Disusun AI dengan contoh: RKS-contoh-sintetis", m["label_sumber"])
        self.assertEqual(src, m["kb_match"])
        self.assertEqual(src["ditolak"], m["evidence"][0]["ditolak"])

    def test_use_kb_false_sama_dengan_tidak_ada(self):
        with patch("tools.rks.compose.match_kb", lambda *a, **k: kb_mirip()), \
                patch("tools.rks.compose.contoh_refs") as cr:
            m = self.compose(use_kb=False)
        cr.assert_not_called()
        self.assertEqual("KB dinonaktifkan", m["evidence"][0]["status"])
        self.assertEqual("Disusun AI tanpa acuan KB", m["label_sumber"])

    def test_penjaga_kebocoran_dipanggil_dan_issue_masuk_manifest(self):
        contoh = {"umum": "Tangki 041T314 di Cilacap", "lingkup": "", "evaluasi": "", "ketentuan": ""}
        calls = []
        real = compose.guard_leakage

        def spy(*a, **k):
            calls.append(a)
            content, issues = real(*a, **k)
            return content, issues + [{"page": None, "message": "issue uji kebocoran"}]
        with patch("tools.rks.compose.match_kb", lambda *a, **k: kb_mirip()), \
                patch("tools.rks.compose.contoh_refs", lambda *a, **k: contoh), \
                patch("tools.rks.compose.guard_leakage", spy):
            m = self.compose()
        self.assertEqual(1, len(calls))
        self.assertIn("041T314", calls[0][1])
        self.assertIn("issue uji kebocoran", [i["message"] for i in m["issues"]])
        self.assertIn("issue uji kebocoran", [i["message"] for i in get_document(m["artifact_id"], self.out)["issues"]])

    def test_manifest_dan_context_memuat_field_baru(self):
        m = self.compose("Jasa Katering Karyawan Kantor Pusat 12 bulan")
        self.assertEqual("layanan_lokasi", m["sub_jenis"])
        self.assertEqual("layanan_lokasi", m["paket"]["sub_jenis"])
        self.assertEqual("tidak_ada", m["kb_match"]["kelas"])
        self.assertEqual("Disusun AI tanpa acuan KB", m["label_sumber"])
        ctx = json.loads((self.out / m["artifact_id"] / "context.json").read_text(encoding="utf-8"))
        self.assertEqual({"refs", "sub_jenis", "label_sumber"}, set(ctx))
        self.assertEqual("layanan_lokasi", ctx["sub_jenis"])
        self.assertEqual({"umum", "lingkup", "evaluasi", "ketentuan"}, set(ctx["refs"]))
        for item in ctx["refs"].values():
            self.assertEqual({"pendukung", "contoh_kb"}, set(item))
        self.assertIn("Standar Tingkat Layanan (SLA)", [s["judul"] for s in m["content"]["lampiran_ii"]["subbab"]])

    def test_sub_jenis_ti_fallback_memakai_cabang_ti(self):
        m = self.compose("Pengembangan Aplikasi Sistem Informasi Manajemen Aset")
        self.assertEqual("ti", m["sub_jenis"])
        blob = json.dumps([m["content"]["lampiran_ii"]["tabel_teknis"], m["content"]["lampiran_iii"]],
                          ensure_ascii=False).lower()
        for kata in ("ptw", "site engineer"):
            self.assertNotIn(kata, blob)

    def test_dokumen_pendukung_masuk_blok_pendukung(self):
        seen = []

        def fake(prompt, **kw):
            seen.append(prompt)
            return None
        with patch.object(llm, "complete", fake):
            self.compose(support_files=[("kak.txt", b"Ruang lingkup: pekerjaan di lokasi Fiktif Raya.")])
        self.assertTrue(any("KAK/TOR DAN DOKUMEN PENDUKUNG" in p and "Fiktif Raya" in p for p in seen))

    def test_alur_penyusunan_tanpa_pgvector(self):
        import inspect
        self.assertFalse(hasattr(compose, "collect_refs"))
        self.assertNotIn("vector_store", inspect.getsource(compose))
        self.assertNotIn("fetch_relevant_documents", inspect.getsource(compose))


class ReviseTest(ComposeBase):
    @staticmethod
    def no(manifest, label):
        return next(r["no"] for r in manifest["content"]["ketentuan"] if r["label"] == label)

    def fake_llm(self, prompt, **kw):
        if "isi subbab" in prompt and "II.3" in prompt:
            return "- Revisi sintetis yang lebih jelas. " + " ".join(["rinci"] * 60)
        if "Instruksi revisi pengguna" in prompt:
            return json.dumps({"targets": ["subbab:II.3"]})
        return None

    def test_ganti_pengawas_hanya_mengubah_satu_butir(self):
        old = self.compose()
        with patch.object(llm, "complete", no_llm):
            new = revise.revise_rks(old["artifact_id"], "ganti pengawas pekerjaannya menjadi Manajer Operasi Terminal",
                                    output_dir=self.out, render_preview=False)
        self.assertNotEqual(old["artifact_id"], new["artifact_id"])
        before = {r["label"]: r["isi"] for r in old["content"]["ketentuan"]}
        after = {r["label"]: r["isi"] for r in new["content"]["ketentuan"]}
        self.assertEqual("Manajer Operasi Terminal", after["Pengawas Pekerjaan"])
        self.assertEqual({"Pengawas Pekerjaan"}, {k for k in before if before[k] != after[k]})
        for key in ("cover", "kualifikasi", "evaluasi", "lampiran_i", "lampiran_ii"):
            self.assertEqual(old["content"][key], new["content"][key], key)
        self.assertEqual(old["paket"]["ruang_lingkup"], new["paket"]["ruang_lingkup"])
        self.assertEqual([f"ketentuan:{self.no(old, 'Pengawas Pekerjaan')}"], new["bagian_diubah"])
        # versi + riwayat + tautan
        self.assertEqual(2, new["versi"])
        self.assertEqual(old["artifact_id"], new["parent_artifact_id"])
        self.assertEqual(old["artifact_id"], new["root_artifact_id"])
        self.assertEqual([1, 2], [r["versi"] for r in new["riwayat"]])
        self.assertEqual("ganti pengawas pekerjaannya menjadi Manajer Operasi Terminal", new["riwayat"][1]["instruksi"])
        # DOCX versi baru ikut berubah; versi lama tetap
        new_doc = "\n".join(c.text for t in Document(self.out / new["artifact_id"] / "RKS.docx").tables for r in t.rows for c in r.cells)
        old_doc = "\n".join(c.text for t in Document(self.out / old["artifact_id"] / "RKS.docx").tables for r in t.rows for c in r.cells)
        self.assertIn("Manajer Operasi Terminal", new_doc)
        self.assertNotIn("Manajer Operasi Terminal", old_doc)
        self.assertEqual(old["content"], get_document(old["artifact_id"], self.out)["content"])

    def test_revisi_subbab_mengubah_hanya_subbab_itu(self):
        old = self.compose()
        with patch.object(llm, "complete", self.fake_llm):
            new = revise.revise_rks(old["artifact_id"], "perjelas subbab II.3", output_dir=self.out, render_preview=False)
        o, n = old["content"]["lampiran_ii"]["subbab"], new["content"]["lampiran_ii"]["subbab"]
        self.assertEqual(["II.3"], [a["nomor"] for a, b in zip(o, n) if a["isi"] != b["isi"]])
        self.assertEqual(old["content"]["ketentuan"], new["content"]["ketentuan"])
        # paket dan teks DOCX ikut diperbarui
        self.assertIn("Revisi sintetis", new["paket"]["ruang_lingkup"]["teks"])
        self.assertNotEqual(old["paket"]["ruang_lingkup"]["teks"], new["paket"]["ruang_lingkup"]["teks"])
        self.assertEqual(new["paket"]["ruang_lingkup"]["teks"],
                         read_lingkup_from_docx(self.out / new["artifact_id"] / "RKS.docx"))

    def test_revisi_berantai_menambah_riwayat(self):
        v1 = self.compose()
        v2 = revise.revise_rks(v1["artifact_id"], "ganti pengawas pekerjaan menjadi A", output_dir=self.out, render_preview=False)
        v3 = revise.revise_rks(v2["artifact_id"], "ganti pengawas pekerjaan menjadi B", output_dir=self.out, render_preview=False)
        self.assertEqual(3, v3["versi"])
        self.assertEqual(v1["artifact_id"], v3["root_artifact_id"])
        self.assertEqual([v1["artifact_id"], v2["artifact_id"], v3["artifact_id"]], [r["artifact_id"] for r in v3["riwayat"]])

    def test_revisi_ditolak_bila_tidak_jelas_atau_butir_terkunci(self):
        old = self.compose()
        with patch.object(llm, "complete", no_llm):
            with self.assertRaisesRegex(ValueError, "dipetakan"):
                revise.revise_rks(old["artifact_id"], "buat lebih bagus", output_dir=self.out, render_preview=False)
            with self.assertRaisesRegex(ValueError, "form awal"):
                revise.revise_rks(old["artifact_id"], "ganti jenis pengadaan menjadi Barang", output_dir=self.out,
                                  render_preview=False)

    def test_instruksi_tak_bermakna_ditolak_tanpa_versi_baru(self):
        old = self.compose()
        before = sorted(p.name for p in self.out.iterdir())
        # LLM yang "ngawur" memilih Judul/cover tidak boleh sampai dipakai untuk instruksi tak bermakna
        bad = lambda prompt, **kw: json.dumps({"targets": ["ketentuan:1", "cover"]})  # noqa: E731
        for llm_fn in (no_llm, bad):
            with patch.object(llm, "complete", llm_fn):
                for text in ("bagus ya", "terima kasih", "asdf qwerty", "ok"):
                    with self.assertRaisesRegex(ValueError, "dipetakan"):
                        revise.revise_rks(old["artifact_id"], text, output_dir=self.out, render_preview=False)
        self.assertEqual(before, sorted(p.name for p in self.out.iterdir()))

    def test_llm_menjawab_tidak_ada_ditolak(self):
        old = self.compose()
        for answer in ('{"targets": []}', "tidak ada", '{"targets": ["bukan:id"]}'):
            with patch.object(llm, "complete", lambda p, a=answer, **kw: a):
                with self.assertRaisesRegex(ValueError, "dipetakan"):
                    revise.revise_rks(old["artifact_id"], "tolong dibuat lebih sesuai dengan kondisi lapangan",
                                      output_dir=self.out, render_preview=False)

    def test_pesan_terkunci_hanya_untuk_butir_terkunci(self):
        old = self.compose()
        with patch.object(llm, "complete", no_llm):
            with self.assertRaisesRegex(ValueError, "form awal"):
                revise.revise_rks(old["artifact_id"], "ganti judul pengadaan menjadi X", output_dir=self.out,
                                  render_preview=False)
            with self.assertRaises(ValueError) as cm:
                revise.revise_rks(old["artifact_id"], "asdf qwerty", output_dir=self.out, render_preview=False)
            self.assertNotIn("form awal", str(cm.exception))

    def test_artifact_lama_tanpa_content_ditolak(self):
        legacy = "a" * 32
        (self.out / legacy).mkdir()
        (self.out / legacy / "manifest.json").write_text(json.dumps({"artifact_id": legacy, "status": "lengkap"}))
        with self.assertRaisesRegex(ValueError, "alur lama"):
            revise.revise_rks(legacy, "perjelas subbab II.3", output_dir=self.out, render_preview=False)

    def test_pemetaan_target(self):
        m = self.compose()
        c = m["content"]
        ids = lambda text: [u["id"] for u in revise.resolve_targets(text, c)]  # noqa: E731
        with patch.object(llm, "complete", no_llm):
            self.assertEqual(["subbab:II.5"], ids("tolong rinci subbab II.5"))
            self.assertEqual([f"ketentuan:{self.no(m, 'Pengawas Pekerjaan')}"], ids("ganti pengawas pekerjaannya menjadi X"))
            self.assertEqual([f"ketentuan:{self.no(m, 'Jaminan Pelaksanaan')}"], ids("ubah jaminan pelaksanaan menjadi 5 persen"))
            self.assertEqual(["evaluasi"], ids("naikkan bobot personel"))
            self.assertEqual(["lampiran_iii"], ids("tambahkan item baru di BoQ Lampiran III"))
            self.assertEqual(["tabel_teknis"], ids("perbarui tabel personil inti"))
            self.assertEqual([], ids("buat lebih bagus"))

    def test_revisi_lampiran_iii_boq_dan_guard_harga(self):
        old = self.compose()

        def fake_boq_rev(prompt, **kw):
            if "Instruksi revisi pengguna" in prompt:
                return json.dumps({"targets": ["lampiran_iii"]})
            if "BoQ" in prompt or "Bill of Quantity" in prompt:
                return json.dumps({"items": [
                    {"no": "I", "uraian": "Persiapan & SIKA Revisi", "volume": "1", "satuan": "Ls", "material": "Rp 999", "jasa": "Rp 888"},
                    {"no": "II", "uraian": "Perbaikan Tangki Utama", "volume": "[Vol]", "satuan": "Ls", "material": "-", "jasa": "-"},
                    {"no": "III", "uraian": "NDT & Hydrotest Tambahan", "volume": "1", "satuan": "Ls", "material": "-", "jasa": "-"},
                    {"no": "IV", "uraian": "Demobilisasi", "volume": "1", "satuan": "Ls", "material": "-", "jasa": "-"},
                ]})
            return None

        with patch.object(llm, "complete", fake_boq_rev):
            new = revise.revise_rks(old["artifact_id"], "tambahkan item NDT & Hydrotest Tambahan di BoQ Lampiran III",
                                    output_dir=self.out, render_preview=False)
        self.assertEqual(["lampiran_iii"], new["bagian_diubah"])
        self.assertEqual(old["content"]["cover"], new["content"]["cover"])
        self.assertEqual(old["paket"]["ruang_lingkup"], new["paket"]["ruang_lingkup"])
        self.assertIn("NDT & Hydrotest Tambahan", new["content"]["lampiran_iii"]["items"][2]["uraian"])
        self.assertTrue(all(it["material"] == "[Diisi Penawar]" and it["jasa"] == "[Diisi Penawar]"
                            for it in new["content"]["lampiran_iii"]["items"]))


class EndpointTest(ComposeBase):
    def setUp(self):
        super().setUp()
        self.client = TestClient(app)
        for target, value in (
            ("api.rks.rks_compose.compose_rks", partial(compose.compose_rks, output_dir=self.out, render_preview=False)),
            ("api.rks.revise_rks", partial(revise.revise_rks, output_dir=self.out, render_preview=False)),
            ("api.rks.get_document", partial(get_document, output_dir=self.out)),
        ):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def wait(self, job_id):
        end = time.time() + 20
        while time.time() < end:
            job = self.client.get(f"/api/jobs/{job_id}").json()
            if job["status"] in ("done", "error"):
                return job
            time.sleep(0.05)
        self.fail("job tidak selesai")

    def test_compose_job_end_to_end_dan_revisi(self):
        res = self.client.post("/api/rks/compose/jobs",
                               data={"judul": "Pengadaan Jasa Perbaikan Tangki Timbun", "kualifikasi_csms": "Sedang",
                                     "golongan_usaha": "Menengah"},
                               files=[("files", ("acuan.txt", io.BytesIO(b"Lingkup acuan sintetis."), "text/plain"))])
        self.assertEqual(200, res.status_code, res.text)
        job = self.wait(res.json()["job_id"])
        self.assertEqual("done", job["status"], job)
        manifest = job["result"]
        self.assertEqual("Jasa", manifest["paket"]["jenis_pengadaan"])
        self.assertEqual("Sedang", manifest["paket"]["kualifikasi_csms"])
        detail = self.client.get(f"/api/rks/{manifest['artifact_id']}").json()
        self.assertEqual(manifest["paket"], detail["paket"])
        revise_res = self.client.post(f"/api/rks/{manifest['artifact_id']}/revise/jobs",
                                      json={"instruksi": "ganti pengawas pekerjaan menjadi Kepala Terminal"})
        self.assertEqual(200, revise_res.status_code)
        revised = self.wait(revise_res.json()["job_id"])
        self.assertEqual("done", revised["status"], revised)
        self.assertEqual(2, revised["result"]["versi"])

    def test_compose_menolak_form_tidak_lengkap(self):
        for data in ({"judul": "Pengadaan Jasa X Y Z", "kualifikasi_csms": "Tinggi", "golongan_usaha": "Raksasa"},
                     {"judul": "Pengadaan Jasa X Y Z", "kualifikasi_csms": "Tinggi"},
                     {"judul": "", "kualifikasi_csms": "Tinggi", "golongan_usaha": "Besar"}):
            self.assertEqual(422, self.client.post("/api/rks/compose/jobs", data=data).status_code, data)

    def test_progres_per_bab_dilaporkan(self):
        seen = []
        real = jobs.report_progress
        with patch("tools.rks.compose.jobs.report_progress", lambda text=None, pct=None: (seen.append(text), real(text, pct))):
            self.compose_direct()
        bab = [t for t in seen if t and t.startswith("Menyusun bab")]
        total_bab = len(CHAPTERS)
        self.assertTrue(any(f"bab 1/{total_bab}" in t for t in bab), bab)
        self.assertTrue(any(f"bab 6/{total_bab}" in t and "subbab" in t for t in bab), bab)
        self.assertTrue(any(f"bab {total_bab}/{total_bab}" in t for t in bab), bab)

    def compose_direct(self):
        return compose.compose_rks("Pengadaan Jasa Perbaikan Tangki", "Rendah", "Kecil", output_dir=self.out,
                                   render_preview=False)

    def test_classify_endpoint_dan_revisi_artifact_lama(self):
        self.assertEqual("Barang", self.client.post("/api/rks/classify", json={"judul": "Pengadaan Pompa Transfer"}).json()["jenis"])
        legacy = "b" * 32
        (self.out / legacy).mkdir()
        (self.out / legacy / "manifest.json").write_text(json.dumps({"artifact_id": legacy, "status": "lengkap"}))
        res = self.client.post(f"/api/rks/{legacy}/revise/jobs", json={"instruksi": "perjelas subbab II.3"})
        self.assertEqual(409, res.status_code)
        self.assertEqual(404, self.client.post(f"/api/rks/{'c' * 32}/revise/jobs", json={"instruksi": "perjelas subbab II.3"}).status_code)


if __name__ == "__main__":
    unittest.main()
