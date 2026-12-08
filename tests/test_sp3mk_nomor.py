"""Nomor SP3MK tidak terpotong oleh spasi noise OCR (paket N, bagian M). Data sintetis."""
from __future__ import annotations

import unittest
from unittest import mock

from tests.fixtures.t3 import sintetis as S
from tools.amendment import autofill


def _nomor(teks: str):
    with mock.patch("tools.extract.llm.complete_json", return_value=None):
        h = autofill.autofill_amandemen(None, None, [("BA.pdf", S.pdf_halaman([teks]))], pakai_llm=False)
    return h["field_status"]["nomor_sp3mk"]["value"]


class Sp3mkNomorTest(unittest.TestCase):
    def test_nomor_utuh(self):
        self.assertEqual("SP3MK-007/PND900000/2024-S0", _nomor("BERITA ACARA. SP3MK No. SP3MK-007/PND900000/2024-S0 tanggal 14 Maret 2024."))

    def test_nomor_terpecah_spasi(self):
        self.assertEqual("SP3MK-007/PND900000/2024-S0", _nomor("BERITA ACARA. SP3MK No. SP3MK-007 / PND900000 / 2024-S0 tanggal 14 Maret 2024."))

    def test_kata_berikutnya_tidak_ikut(self):
        self.assertEqual("SP3MK-007/PND900000/2024-S0", _nomor("BERITA ACARA. SP3MK No. SP3MK-007/PND900000/2024-S0 yang diterbitkan."))


if __name__ == "__main__":
    unittest.main()
