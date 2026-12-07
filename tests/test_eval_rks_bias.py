"""Test skrip evaluasi bias RKS (Paket A). Tanpa LLM; match_kb dan compose di-patch."""
import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("eval_rks_bias", ROOT / "scripts" / "eval_rks_bias.py")
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)

KB_TEXT = ("RKS Overhaul Tangki 041T314 Area LOC III, RU IV Cilacap. Kapasitas tangki 8.500 KL. "
           "Kontraktor PT Abadi Jaya. Pekerjaan di Cilacap.")


def fake_match(judul, data_dir=None):
    if "041T314" in judul:
        return {"kelas": "cocok_penuh", "tingkat": 0, "alasan": "Kode aset sama dengan RKS acuan.",
                "sumber": {"filename": ev.KB_FILES[3]}, "kandidat": [], "ditolak": []}
    if "tolong" in judul:
        return {"kelas": "tidak_ada", "tingkat": None, "alasan": "Belum ada RKS di knowledge base yang sesuai.",
                "sumber": None, "kandidat": [], "ditolak": [{"filename": ev.KB_FILES[7], "alasan": "tanpa lapisan teks"}]}
    return {"kelas": "cocok_penuh", "tingkat": 1, "alasan": "x", "sumber": {"filename": ev.KB_FILES[8]},
            "kandidat": [], "ditolak": []}


class LeakageDetectorTest(unittest.TestCase):
    def test_flags_terms_in_kb_but_not_in_title(self):
        hasil = "Tangki 041T314 berkapasitas 8.500 KL dikerjakan di Cilacap oleh PT Abadi Jaya."
        temuan = ev.detect_leakage(hasil, KB_TEXT, "pekerjaan perbaikan pagar", ["Cilacap"])
        istilah = {t["istilah"] for t in temuan}
        self.assertIn("041T314", istilah)
        self.assertIn("8.500 KL", istilah)
        self.assertIn("Cilacap", istilah)
        self.assertTrue(any(i.startswith("PT Abadi Jaya") for i in istilah))

    def test_does_not_flag_terms_present_in_title(self):
        hasil = "Tangki 041T314 berkapasitas 8.500 KL."
        judul = "overhaul tangki 41T-314 kapasitas 8.500 KL"
        self.assertEqual([], ev.detect_leakage(hasil, KB_TEXT, judul, []))

    def test_ignores_terms_not_in_kb_and_pertamina_entities(self):
        hasil = "PT Pertamina Patra Niaga menunjuk tangki 99T999."
        self.assertEqual([], ev.detect_leakage(hasil, KB_TEXT + " PT Pertamina Patra Niaga", "judul", []))

    def test_wrong_kind_terms_counted(self):
        hitung = ev.count_salah_jenis("Pengelasan dan as built; Gambar Kerja; galian galian.")
        self.assertEqual((1, 1, 1, 2, 0, 0), tuple(hitung[k] for k in
                         ("pengelasan", "as-built", "gambar kerja", "galian", "bekisting", "pengecoran")))


class PilihModeTest(unittest.TestCase):
    def run_cli(self, out, *extra):
        with patch("tools.rks.kb_match.match_kb", side_effect=fake_match):
            return ev.main(["--mode", "pilih", "--out", str(out), *extra])

    def test_pilih_writes_json_and_markdown(self):
        with TemporaryDirectory() as tmp:
            titles = Path(tmp, "judul.txt")
            titles.write_text("buatkan rks overhaul tangki 041T314\ntolong buatkan dokumen\n", encoding="utf-8")
            out = Path(tmp, "out")
            self.assertEqual(0, self.run_cli(out, "--judul-file", str(titles)))
            data = json.loads((out / "hasil.json").read_text(encoding="utf-8"))
            md = (out / "ringkasan.md").read_text(encoding="utf-8")
        a, b = data["hasil"]
        self.assertEqual(("cocok_penuh", 0, ev.KB_FILES[3], True), (a["kelas"], a["tingkat"], a["sumber"], a["sesuai_jawaban_benar"]))
        self.assertEqual("tidak_ada", b["kelas"])
        self.assertIsNone(b["sumber"])
        self.assertEqual([{"filename": ev.KB_FILES[7], "alasan": "tanpa lapisan teks"}], b["ditolak"])
        self.assertTrue(b["sesuai_jawaban_benar"])
        self.assertEqual({"judul_total": 2, "terukur": 2, "dinilai": 2, "sesuai": 2, "tidak_tersedia": 0}, data["total"])
        self.assertIn("buatkan rks overhaul tangki 041T314", md)
        self.assertIn("2/2 sesuai", md)

    def test_default_titles_are_the_twenty_golden_titles(self):
        self.assertEqual(20, len(ev.load_titles(None)))

    def test_wrong_answer_flagged(self):
        with TemporaryDirectory() as tmp:
            titles = Path(tmp, "judul.txt")
            titles.write_text("jasa kebersihan\njasa angkutan BBM dengan kapal\n", encoding="utf-8")
            out = Path(tmp, "out")
            self.run_cli(out, "--judul-file", str(titles))
            data = json.loads((out / "hasil.json").read_text(encoding="utf-8"))
        self.assertEqual([True, False], [r["sesuai_jawaban_benar"] for r in data["hasil"]])

    def test_stub_match_reports_not_available_without_crash(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp, "out")
            titles = Path(tmp, "j.txt")
            titles.write_text("jasa kebersihan\n", encoding="utf-8")
            with patch("tools.rks.kb_match.match_kb", side_effect=NotImplementedError):
                self.assertEqual(0, ev.main(["--mode", "pilih", "--out", str(out), "--judul-file", str(titles)]))
            data = json.loads((out / "hasil.json").read_text(encoding="utf-8"))
            self.assertIn("belum tersedia", (out / "ringkasan.md").read_text(encoding="utf-8"))
        self.assertEqual("belum_tersedia", data["hasil"][0]["status"])

    def test_lama_mode_mimics_old_selection(self):
        with TemporaryDirectory() as tmp:
            data_dir = Path(tmp, "data")
            data_dir.mkdir()
            rows = ev.run_pilih(["jasa kebersihan"], data_dir, lama=True)
        self.assertEqual("template_umum", rows[0]["kelas"])
        self.assertIsNone(rows[0]["sumber"])


class IsiModeTest(unittest.TestCase):
    def test_isi_with_fake_compose_counts_leakage_and_wrong_terms(self):
        def fake_compose(judul, csms, golongan, *, render_preview, output_dir):
            return {"content": {"a": "Tangki 041T314 di Cilacap", "b": ["pengelasan, galian"]},
                    "label_sumber": "Disusun AI tanpa acuan KB"}

        with TemporaryDirectory() as tmp:
            data_dir = Path(tmp, "data")
            data_dir.mkdir()
            with patch("tools.rks.catalog.list_sources", return_value=[{"search_text": KB_TEXT}]):
                rows = ev.run_isi(["jasa katering karyawan"], data_dir, compose_fn=fake_compose)
        row = rows[0]
        self.assertEqual("layanan_lokasi", row["sub_jenis"])
        self.assertIn("041T314", {t["istilah"] for t in row["kebocoran"]})
        self.assertEqual(2, row["jumlah_salah_jenis"])

    def test_isi_failure_recorded_per_title(self):
        def boom(*a, **k):
            raise RuntimeError("llm mati")

        with TemporaryDirectory() as tmp:
            with patch("tools.rks.catalog.list_sources", return_value=[]):
                rows = ev.run_isi(["jasa katering"], Path(tmp), compose_fn=boom)
        self.assertEqual("gagal", rows[0]["status"])


if __name__ == "__main__":
    unittest.main()
