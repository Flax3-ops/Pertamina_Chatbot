import subprocess
import unittest
from pathlib import Path
from unittest import mock

from tools.tender import doc_text

OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64


def _encrypted_ole(drm: bool) -> bytes:
    body = "EncryptedPackage".encode("utf-16-le")
    if drm:
        body += b"\x00\x00" + "DRMEncryptedDataSpace".encode("utf-16-le")
    return OLE + body


class ConvertDocTest(unittest.TestCase):
    def _fake_run(self, calls, produce=True, returncode=0, stderr=b""):
        def run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            src = Path(cmd[-1])
            calls[-1] = (cmd, kwargs, src.name, src.read_bytes())
            if produce:
                (Path(cmd[cmd.index("--outdir") + 1]) / "input.docx").write_bytes(b"DOCX")
            return subprocess.CompletedProcess(cmd, returncode, b"", stderr)
        return run

    def test_docx_named_ole_is_converted_via_doc_copy_and_separate_outdir(self):
        calls = []
        with mock.patch.object(doc_text, "find_soffice", return_value="soffice"), \
                mock.patch.object(doc_text.subprocess, "run", self._fake_run(calls)):
            out = doc_text.convert_doc_to_docx(OLE)
        self.assertEqual(out, b"DOCX")
        cmd, kwargs, src_name, src_bytes = calls[0]
        self.assertEqual(src_name, "input.doc")
        self.assertEqual(src_bytes, OLE)
        self.assertNotEqual(Path(cmd[cmd.index("--outdir") + 1]), Path(cmd[-1]).parent)
        self.assertTrue(any(a.startswith("-env:UserInstallation=") for a in cmd))
        self.assertIn("timeout", kwargs)

    def test_soffice_error_gives_clear_reason(self):
        calls = []
        run = self._fake_run(calls, produce=False, returncode=1,
                             stderr=b"Warning: failed to launch javaldx\nError: boom\n")
        with mock.patch.object(doc_text, "find_soffice", return_value="soffice"), \
                mock.patch.object(doc_text.subprocess, "run", run):
            result = doc_text.read_document("a.doc", OLE)
        self.assertIn("Konversi .doc ke DOCX gagal", result["skip_reason"])
        self.assertIn("kode keluar 1", result["skip_reason"])
        self.assertIn("boom", result["skip_reason"])
        self.assertNotIn("javaldx", result["skip_reason"])

    def test_timeout_gives_clear_reason(self):
        def run(cmd, **kwargs):
            raise subprocess.TimeoutExpired(cmd, 1)
        with mock.patch.object(doc_text, "find_soffice", return_value="soffice"), \
                mock.patch.object(doc_text.subprocess, "run", run):
            result = doc_text.read_document("a.doc", OLE)
        self.assertIn("batas waktu", result["skip_reason"])

    def test_libreoffice_missing_gives_clear_reason(self):
        with mock.patch.object(doc_text, "find_soffice", return_value=None):
            result = doc_text.read_document("a.doc", OLE)
        self.assertEqual(result["skip_reason"], doc_text.REASON_DOC_NO_CONVERTER)


class EncryptedOfficeTest(unittest.TestCase):
    def test_drm_protected_docx_skips_without_calling_libreoffice(self):
        with mock.patch.object(doc_text.subprocess, "run") as run:
            result = doc_text.read_document("x.docx", _encrypted_ole(drm=True))
        run.assert_not_called()
        self.assertEqual(result["skip_reason"], doc_text.REASON_ENCRYPTED_DRM)

    def test_password_protected_docx_has_own_reason(self):
        result = doc_text.read_document("x.docx", _encrypted_ole(drm=False))
        self.assertEqual(result["skip_reason"], doc_text.REASON_ENCRYPTED_PASSWORD)

    def test_plain_ole_is_not_flagged(self):
        self.assertIsNone(doc_text.encrypted_office_reason(OLE))


if __name__ == "__main__":
    unittest.main()
