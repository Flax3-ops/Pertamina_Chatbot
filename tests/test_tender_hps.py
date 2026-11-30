"""HPS kosong di form tender tidak boleh membuat generate gagal atau memakai angka contoh."""
import unittest
from unittest import mock

from tools.tender import generator
from tools.tender.placeholders import HPS_PRIME_COST, HPS_TOTAL


class _FakeLLM:
    def __init__(self, *args, **kwargs):
        self.prompts = []

    def invoke(self, messages):
        self.prompts.append(messages[0].content)
        return mock.Mock(content="{}")


class TenderHpsTest(unittest.TestCase):
    def _generate(self, **overrides):
        kwargs = {"nama_pengadaan": "Pengadaan Uji", "tkdn_minimal": 40, "prime_cost": None,
                  "total_dengan_kr": None, "resiko_csms": "Sedang"}
        kwargs.update(overrides)
        fake = _FakeLLM()
        with mock.patch.object(generator, "ChatOpenRouter", return_value=fake):
            msg = generator.generate_tender_document.invoke(kwargs)
        hps = generator._active_tender_store["current_draft"]["ketentuan_khusus_ikpp"]["hps_oe"]
        return msg, hps, fake.prompts[0]

    def test_hps_none_uses_placeholder(self):
        msg, hps, prompt = self._generate()
        self.assertNotIn("Error", msg)
        self.assertEqual(HPS_PRIME_COST, hps["prime_cost_str"])
        self.assertEqual(HPS_TOTAL, hps["total_dengan_kr_str"])
        self.assertEqual(0.0, hps["prime_cost"])
        # Baris parameter HPS di prompt memakai placeholder. (Angka contoh 13.283.434.534 masih muncul
        # di contoh skema JSON, tapi nilainya selalu ditimpa oleh hps_oe yang deterministik.)
        hps_line = next(l for l in prompt.splitlines() if "Nilai HPS Prime Cost" in l)
        self.assertIn(HPS_PRIME_COST, hps_line)

    def test_hps_empty_string_and_zero_use_placeholder(self):
        _, hps, _ = self._generate(prime_cost="", total_dengan_kr=0)
        self.assertEqual(HPS_PRIME_COST, hps["prime_cost_str"])
        self.assertEqual(HPS_TOTAL, hps["total_dengan_kr_str"])

    def test_hps_filled_is_formatted(self):
        _, hps, prompt = self._generate(prime_cost=1500000000, total_dengan_kr="1650000000")
        self.assertEqual("Rp1.500.000.000,00", hps["prime_cost_str"])
        self.assertEqual("Rp1.650.000.000,00", hps["total_dengan_kr_str"])
        self.assertEqual(1500000000.0, hps["prime_cost"])
        self.assertIn("Rp1.500.000.000,00", prompt)


if __name__ == "__main__":
    unittest.main()
