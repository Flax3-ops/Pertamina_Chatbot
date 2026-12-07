"""Test skrip evaluasi ekstraksi (kontrak-02 §11.2 baris E). Data sintetis, tanpa LLM dan tanpa dokumen klien."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.extract import skor

_SKRIP = Path(__file__).resolve().parents[1] / "scripts" / "eval_ekstraksi.py"
_spec = importlib.util.spec_from_file_location("eval_ekstraksi_skrip", _SKRIP)
ev = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ev)

UANG = "987654321"
NAMA = "Budi Contoh"
KUNCI = {"kasus": "tender-banjarmasin", "field": {
    "prime_cost": {"nilai": 987654321, "tipe": "uang", "ada_sumber": True, "pasti": True},
    "company_rep_name": {"nilai": NAMA, "tipe": "teks", "ada_sumber": True, "pasti": True},
    "nomor_tender": {"nilai": "123456/DT/PXX000000/2030-S7", "tipe": "teks", "ada_sumber": True, "pasti": True},
    "prebid_tempat": {"nilai": None, "ada_sumber": False, "pasti": True},
}}


def _hasil(value, metode="regex", status="ditemukan", kutipan="kutipan sintetis"):
    return {"label": "x", "status": status, "value": value, "metode": metode, "perlu_dicek": False,
            "source": {"filename": "a.pdf", "halaman": 1, "location": "", "kutipan": kutipan},
            "alternatif": [], "konflik": [], "catatan": ""}


def _kosong():
    return {"label": "x", "status": "tidak ditemukan", "value": None, "metode": None, "perlu_dicek": False,
            "source": None, "alternatif": [], "konflik": [], "catatan": ""}


def _tender_palsu(masukan, pakai_llm):
    return {"field_status": {
        "prime_cost": _hasil(UANG),
        "company_rep_name": _hasil(NAMA, metode="llm"),
        "nomor_tender": _hasil("123456/DT/PXX000000/2030-S7", metode="dihitung", status="dihitung"),
        "prebid_tempat": _kosong(),
    }}


def _jalankan(argv, *, env=None, muat_kunci=None, muat_masukan=None):
    env = {} if env is None else env
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, env, clear=False), \
            mock.patch.object(skor, "muat_kunci", return_value=muat_kunci), \
            mock.patch.object(skor, "muat_masukan", return_value=muat_masukan), \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        kode = ev.main(argv)
    return kode, out.getvalue(), err.getvalue()


class EvalEkstraksiTest(unittest.TestCase):
    def test_menulis_hasil_dan_ringkasan_tersamarkan(self):
        with tempfile.TemporaryDirectory() as sample, tempfile.TemporaryDirectory() as out:
            with mock.patch.object(ev, "jalankan_tender", side_effect=_tender_palsu) as pelari, \
                    mock.patch("tools.extract.verify.cari_kutipan", return_value=None):
                kode, _, _ = _jalankan(
                    ["--kasus", "tender-banjarmasin", "--out", out],
                    env={skor.ENV_SAMPLE_DIR: sample}, muat_kunci=KUNCI,
                    muat_masukan={"dp3_tuples": [("a.pdf", b"x")]})
            self.assertEqual(kode, 0)
            self.assertEqual(pelari.call_args.args[1], False)  # tanpa --llm
            hasil = json.loads((Path(out) / "hasil.json").read_text(encoding="utf-8"))
            h = hasil["kasus"]["tender-banjarmasin"]
            self.assertEqual(h["ada_sumber"]["total"], 3)
            self.assertEqual(h["ada_sumber"]["benar"], 3)
            self.assertEqual(h["tanpa_sumber"]["persen"], 100.0)
            self.assertEqual(h["llm_pejabat"], 1)          # company_rep_name ber-metode llm
            self.assertEqual(h["llm_kutipan_gagal"], 1)    # kutipan tidak ditemukan
            ringkasan = (Path(out) / "ringkasan.md").read_text(encoding="utf-8")
            self.assertIn("prime_cost", ringkasan)
            self.assertIn("[disamarkan]", ringkasan)
            for rahasia in (UANG, NAMA):
                self.assertNotIn(rahasia, ringkasan)
                self.assertNotIn(rahasia, json.dumps(hasil, ensure_ascii=False))
            self.assertIn("target", ringkasan)

    def test_flag_llm_diteruskan_dan_folder_bawaan(self):
        with tempfile.TemporaryDirectory() as sample:
            with mock.patch.object(ev, "jalankan_tender", side_effect=_tender_palsu) as pelari:
                kode, stdout, _ = _jalankan(
                    ["--kasus", "tender-banjarmasin", "--llm"],
                    env={skor.ENV_SAMPLE_DIR: sample}, muat_kunci=KUNCI,
                    muat_masukan={"dp3_tuples": []})
            self.assertEqual(kode, 0)
            self.assertEqual(pelari.call_args.args[1], True)
            folder = list((Path(sample) / "revisi" / "eval").iterdir())
            self.assertEqual(len(folder), 1)
            self.assertTrue(folder[0].name.endswith("-ekstraksi-llm"))
            self.assertTrue((folder[0] / "hasil.json").is_file())

    def test_tanpa_sample_dir_keluar_kode_2(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop(skor.ENV_SAMPLE_DIR, None)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                kode = ev.main(["--kasus", "semua"])
        self.assertEqual(kode, 2)
        self.assertIn("PERTAMINA_SAMPLE_DIR", err.getvalue())

    def test_kunci_tidak_ada_keluar_kode_2(self):
        with tempfile.TemporaryDirectory() as sample:
            kode, _, err = _jalankan(["--kasus", "amandemen-palangkaraya"],
                                     env={skor.ENV_SAMPLE_DIR: sample}, muat_kunci=None, muat_masukan=None)
        self.assertEqual(kode, 2)
        self.assertIn("amandemen-palangkaraya", err)


if __name__ == "__main__":
    unittest.main()
