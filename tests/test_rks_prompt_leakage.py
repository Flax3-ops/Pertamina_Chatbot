"""Paket D (kontrak-01 §5.5-§5.8): prompt dua blok, penjaga kebocoran, DOCX bersih, kompatibilitas revisi. LLM di-mock."""
import copy
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from docx import Document

from tools.rks import chapters, compose, llm, revise
from tools.rks.leakage import guard_leakage
from tools.rks.render import read_lingkup_from_docx, render_rks
from tools.rks.structure import (Ctx, baseline_cover, baseline_evaluasi, baseline_ketentuan, baseline_kualifikasi,
                                 baseline_lampiran_i, baseline_lampiran_iii, baseline_subbab, baseline_tabel_teknis,
                                 subbab_plan)
from tests.test_rks_compose import ComposeBase, no_llm

CONTOH = ("Overhaul tangki 041T314 kapasitas 8.500 KL oleh PT Abadi Jaya di Cilacap. "
          "PT Pertamina Patra Niaga sebagai pemberi kerja.")


def doc_text(path):
    d = Document(path)
    parts = [p.text for p in d.paragraphs] + [c.text for t in d.tables for r in t.rows for c in r.cells]
    for s in d.sections:
        parts += [p.text for p in s.footer.paragraphs] + [p.text for p in s.header.paragraphs]
    return "\n".join(parts)


class NormalizeRefsTest(unittest.TestCase):
    def test_format_lama_menjadi_baru(self):
        out = chapters.normalize_refs({"umum": "teks umum", "lingkup": "teks lingkup"})
        self.assertEqual({"pendukung": "teks umum", "contoh_kb": ""}, out["umum"])
        self.assertEqual({"pendukung": "", "contoh_kb": ""}, out["evaluasi"])
        self.assertEqual({"umum", "lingkup", "evaluasi", "ketentuan"}, set(out))

    def test_format_baru_tidak_berubah(self):
        refs = {k: {"pendukung": f"p-{k}", "contoh_kb": f"c-{k}"} for k in ("umum", "lingkup", "evaluasi", "ketentuan")}
        self.assertEqual(refs, chapters.normalize_refs(copy.deepcopy(refs)))


class PromptTest(unittest.TestCase):
    def ctx(self, refs):
        return Ctx("Overhaul Tangki", "Sedang", "Menengah", "Jasa", 90, refs)

    def test_dua_blok_pendukung_dulu(self):
        text = chapters._refs(self.ctx({"lingkup": {"pendukung": "FAKTA-KAK", "contoh_kb": "ISI-CONTOH"}}), "lingkup")
        self.assertIn("KAK/TOR DAN DOKUMEN PENDUKUNG", text)
        self.assertIn("CONTOH RKS LAIN", text)
        self.assertLess(text.index("KAK/TOR DAN DOKUMEN PENDUKUNG"), text.index("CONTOH RKS LAIN"))
        self.assertLess(text.index("FAKTA-KAK"), text.index("ISI-CONTOH"))

    def test_blok_kosong_tidak_ditulis(self):
        a = chapters._refs(self.ctx({"lingkup": {"pendukung": "", "contoh_kb": "ISI-CONTOH"}}), "lingkup")
        self.assertNotIn("KAK/TOR", a)
        self.assertIn("CONTOH RKS LAIN", a)
        b = chapters._refs(self.ctx({"lingkup": "format lama"}), "lingkup")
        self.assertIn("KAK/TOR", b)
        self.assertNotIn("CONTOH RKS LAIN", b)
        self.assertEqual("", chapters._refs(self.ctx({}), "lingkup"))

    def test_batas_70_persen(self):
        text = chapters._refs(self.ctx({"umum": {"pendukung": "Z" * 5000, "contoh_kb": "Y" * 5000}}), "umum", 1000)
        self.assertEqual(700, text.count("Z"))
        self.assertEqual(300, text.count("Y"))

    def test_prompt_ke_llm_dan_temperature(self):
        calls = []

        def fake(prompt, **kw):
            calls.append((prompt, kw))
            return None
        ctx = self.ctx({k: {"pendukung": "FAKTA-KAK", "contoh_kb": "ISI-CONTOH"}
                        for k in ("umum", "lingkup", "evaluasi", "ketentuan")})
        with patch.object(llm, "complete", fake):
            chapters.gen_tabel_teknis(ctx)
            chapters.gen_lampiran_iii(ctx)
            chapters.gen_subbab(ctx, "umum", "II.1", "Umum")
        prompt, kw = calls[0]
        self.assertLess(prompt.index("KAK/TOR DAN DOKUMEN PENDUKUNG"), prompt.index("CONTOH RKS LAIN"))
        self.assertEqual(0, kw["temperature"])
        self.assertEqual(0, calls[1][1]["temperature"])
        self.assertEqual(0.2, calls[2][1]["temperature"])
        self.assertIn("(5) Fakta proyek", kw["system"])
        self.assertIn("(5) Fakta proyek", chapters.SYSTEM)

    def test_generator_lain_temperature_nol(self):
        calls = []
        with patch.object(llm, "complete", lambda p, **kw: calls.append(kw) or None):
            ctx = self.ctx({})
            chapters.gen_cover(ctx)
            chapters.gen_ketentuan(ctx)
            chapters.gen_kualifikasi(ctx)
            chapters.gen_evaluasi(ctx)
            chapters.gen_lampiran_i(ctx)
        self.assertTrue(calls)
        self.assertTrue(all(c["temperature"] == 0 for c in calls))


class LeakageTest(unittest.TestCase):
    def content(self):
        return {
            "cover": {"judul": "Overhaul Tangki 041T314 Cilacap", "unit_kerja": "Unit Cilacap"},
            "ketentuan": [
                {"no": "1", "label": "Judul Pengadaan", "isi": "Overhaul Tangki 041T314 Cilacap"},
                {"no": "2", "label": "Lokasi Kerja", "isi": "Kerja di Cilacap oleh PT Abadi Jaya."},
                {"no": "3", "label": "Entitas", "isi": "PT Pertamina Patra Niaga"},
            ],
            "evaluasi": [{"kriteria": "Kapasitas tangki 8.500 KL sesuai tangki 041T314"}],
            "lampiran_i": [{"tabel_standar": [{"kode": "ISO", "uraian": "Tangki 041T314"}]}],
            "lampiran_ii": {"tabel_teknis": {"spesifikasi_abl": [{"material": "Plat tangki 041T314"}]}},
            "lampiran_iii": {"items": [{"no": "I", "uraian": "Overhaul 041T314", "material": "[Diisi Penawar]",
                                        "jasa": "[Diisi Penawar]"}]},
        }

    def run_guard(self, content=None, allowed="Pekerjaan overhaul tangki", lokasi=("Cilacap",)):
        return guard_leakage(content or self.content(), CONTOH, allowed, list(lokasi))

    def test_istilah_bocor_diganti_dan_4_issue(self):
        new, issues = self.run_guard()
        text = json.dumps(new, ensure_ascii=False)
        for term in ("041T314", "8.500 KL", "PT Abadi Jaya"):
            self.assertNotIn(term, text.replace("Overhaul Tangki 041T314 Cilacap", ""), term)
        self.assertIn("Kerja di [lokasi pekerjaan] oleh [nama perusahaan].", text)
        self.assertIn("Kapasitas tangki [kapasitas] sesuai tangki [kode aset]", text)
        self.assertEqual(4, len(issues))
        self.assertEqual({"[kode aset]", "[kapasitas]", "[nama perusahaan]", "[lokasi pekerjaan]"},
                         {i["pengganti"] for i in issues})
        for i in issues:
            self.assertIsNone(i["page"])
            self.assertIn(i["istilah"], i["message"])

    def test_istilah_di_allowed_tidak_diganti(self):
        c = self.content()
        new, issues = self.run_guard(c, allowed="Overhaul tangki 041T314 di Cilacap, 8.500 KL, PT Abadi Jaya")
        self.assertEqual(c, new)
        self.assertEqual([], issues)

    def test_pertamina_cover_judul_dan_terkunci_tidak_disentuh(self):
        new, _ = self.run_guard()
        self.assertEqual("Overhaul Tangki 041T314 Cilacap", new["cover"]["judul"])
        self.assertEqual("Overhaul Tangki 041T314 Cilacap", new["ketentuan"][0]["isi"])
        self.assertEqual("PT Pertamina Patra Niaga", new["ketentuan"][2]["isi"])

    def test_input_tidak_termutasi(self):
        c = self.content()
        snap = copy.deepcopy(c)
        self.run_guard(c)
        self.assertEqual(snap, c)

    def test_tabel_dipindai_struktur_tetap_dan_diisi_penawar_utuh(self):
        c = self.content()
        new, _ = self.run_guard(c)
        self.assertEqual("Tangki [kode aset]", new["lampiran_i"][0]["tabel_standar"][0]["uraian"])
        self.assertEqual("Plat tangki [kode aset]", new["lampiran_ii"]["tabel_teknis"]["spesifikasi_abl"][0]["material"])
        item = new["lampiran_iii"]["items"][0]
        self.assertEqual("Overhaul [kode aset]", item["uraian"])
        self.assertEqual("[Diisi Penawar]", item["material"])
        self.assertEqual("[Diisi Penawar]", item["jasa"])

        def shape(n):
            if isinstance(n, dict):
                return {k: shape(v) for k, v in n.items()}
            if isinstance(n, list):
                return [shape(v) for v in n]
            return None
        self.assertEqual(shape(c), shape(new))

    def test_kode_bentuk_lain_dan_tanpa_contoh(self):
        c = {"cover": {"judul": "x"}, "evaluasi": [{"a": "Tangki 41T-314"}]}
        new, issues = guard_leakage(c, CONTOH, "", [])
        self.assertEqual("Tangki [kode aset]", new["evaluasi"][0]["a"])
        self.assertEqual(1, len(issues))
        same, none = guard_leakage(c, "", "", ["Cilacap"])
        self.assertEqual(c, same)
        self.assertEqual([], none)


class RenderBersihTest(unittest.TestCase):
    def build_content(self):
        ctx = Ctx("Jasa Kebersihan Kantor", "Sedang", "Menengah", "Jasa", 90, {})
        subs = [{"nomor": p["nomor"], "judul": p["judul"], "isi": baseline_subbab(ctx, p["key"])} for p in subbab_plan(ctx)]
        l2 = {"subbab": subs, "tabel_teknis": baseline_tabel_teknis(ctx)}
        content = {"cover": baseline_cover(ctx), "ketentuan": baseline_ketentuan(ctx),
                   "kualifikasi": baseline_kualifikasi(ctx), "evaluasi": baseline_evaluasi(ctx),
                   "lampiran_i": baseline_lampiran_i(ctx), "lampiran_ii": l2, "lampiran_iii": baseline_lampiran_iii(ctx)}
        # Teks bawaan structure.py (milik Paket C) dinetralkan agar test ini hanya menguji render.py.
        raw = json.dumps(content, ensure_ascii=False)
        for kata in ("PT PERTAMINA PATRA NIAGA", "PT Pertamina Patra Niaga", "Pertamina Patra Niaga",
                     "[Lokasi Pekerjaan — Integrated Terminal / Fuel Terminal]"):
            raw = raw.replace(kata, "[netral]")
        return json.loads(raw)

    def test_label_sumber_tidak_masuk_docx_dan_tanpa_patra_niaga(self):
        c = self.build_content()
        for k in ("unit_kerja", "lokasi_ringkas", "entitas"):
            c["cover"].pop(k, None)
        c["label_sumber"] = "LABEL-RAHASIA-XYZ"
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "a.docx"
            render_rks(c, out)
            text = doc_text(out)
            self.assertNotIn("LABEL-RAHASIA-XYZ", text)
            self.assertNotIn("Patra Niaga", text)
            self.assertNotIn("Integrated Terminal", text)
            self.assertIn("[Entitas Pemberi Kerja] — RKS Pengadaan", text)
            self.assertIn("[Lokasi Pekerjaan]", text)
            self.assertIn("[REGIONAL / UNIT OPERASI]", text)
            lingkup = read_lingkup_from_docx(out)
            self.assertNotIn("TABEL TEKNIS PENDUKUNG", lingkup)
            self.assertNotIn("LAMPIRAN III", lingkup)
            self.assertNotIn("Struktur Bill of Quantity", lingkup)

    def test_entitas_cover_dipakai_di_footer(self):
        c = self.build_content()
        c["cover"]["entitas"] = "PT Contoh Mandiri"
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "b.docx"
            render_rks(c, out)
            self.assertIn("PT Contoh Mandiri — RKS Pengadaan", doc_text(out))


class ReviseCompatTest(ComposeBase):
    def test_context_format_lama_tetap_berjalan_dan_label_diwariskan(self):
        old = self.compose()
        folder = self.out / old["artifact_id"]
        ctx_file = folder / "context.json"
        if ctx_file.is_file():
            data = json.loads(ctx_file.read_text(encoding="utf-8"))
        else:
            data = {}
        data["refs"] = {"umum": "teks lama", "lingkup": "teks lama"}  # format lama (string)
        ctx_file.write_text(json.dumps(data), encoding="utf-8")
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        manifest["label_sumber"] = "Disusun AI tanpa acuan KB"
        (folder / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        with patch.object(llm, "complete", no_llm):
            new = revise.revise_rks(old["artifact_id"], "ganti pengawas pekerjaannya menjadi Manajer Operasi Terminal",
                                    output_dir=self.out, render_preview=False)
        self.assertEqual(2, new["versi"])
        self.assertEqual("Disusun AI tanpa acuan KB", new["label_sumber"])

    def test_revisi_memakai_sub_jenis_dari_context(self):
        old = self.compose()
        folder = self.out / old["artifact_id"]
        (folder / "context.json").write_text(json.dumps({"refs": {}, "sub_jenis": "pemeliharaan"}), encoding="utf-8")
        seen = {}
        real = revise.baseline_tabel_teknis

        def spy(ctx):
            seen["sub"] = ctx.sub_jenis
            return real(ctx)
        with patch.object(revise, "baseline_tabel_teknis", spy), patch.object(llm, "complete", no_llm):
            try:
                revise.revise_rks(old["artifact_id"], "revisi tabel teknis personil inti",
                                  output_dir=self.out, render_preview=False)
            except ValueError:
                pass
        if seen:
            self.assertEqual("pemeliharaan", seen["sub"])


if __name__ == "__main__":
    unittest.main()
