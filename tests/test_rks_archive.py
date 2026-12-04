"""Arsip artifact RKS di database: simpan, pulihkan setelah folder lokal hilang, tahan gagal. DB di-fake."""
import io
import shutil
import unittest
import zipfile
from unittest.mock import patch

from tools.rks import archive, revise
from tools.rks.service import artifact_file, get_document, list_documents
from tools.tender.paket import load_paket
from tests.test_rks_compose import ComposeBase, no_llm


class ArchiveBase(ComposeBase):
    def setUp(self):
        super().setUp()
        self.db = {}
        self.meta = {}

        def put(artifact_id, meta, blob):
            self.db[artifact_id] = blob
            self.meta[artifact_id] = meta

        def lst(limit):
            return [{"artifact_id": k, "created_at": m["created_at"], "title": m["title"], "status": m["status"],
                     "mode": m["mode"], "source": None, "preview_available": False, "related_documents": []}
                    for k, m in self.meta.items()][:limit]

        for target, value in (("tools.rks.archive._put", put), ("tools.rks.archive._get", self.db.get),
                              ("tools.rks.archive._list", lst), ("tools.rks.archive.ARCHIVE_ROOT", self.out),
                              ("tools.rks.llm.complete", no_llm)):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        env = patch.dict("os.environ", {"DATABASE_URL": "postgresql://fake/fake"})
        env.start()
        self.addCleanup(env.stop)

    def hapus_lokal(self, artifact_id):
        shutil.rmtree(self.out / artifact_id)


class ArsipPulihTest(ArchiveBase):
    def test_simpan_lalu_pulihkan_untuk_semua_pembaca(self):
        manifest = self.compose()
        aid = manifest["artifact_id"]
        self.assertIn(aid, self.db)
        self.hapus_lokal(aid)
        self.assertEqual(aid, get_document(aid, self.out)["artifact_id"])
        self.hapus_lokal(aid)
        self.assertTrue(artifact_file(aid, "docx", self.out).is_file())
        self.hapus_lokal(aid)
        self.assertEqual(aid, load_paket(aid, self.out)["artifact_id"])

    def test_revisi_dari_arsip_dan_versi_baru_diarsipkan(self):
        old = self.compose()
        self.hapus_lokal(old["artifact_id"])
        new = revise.revise_rks(old["artifact_id"], "ganti pengawas pekerjaannya menjadi Manajer Operasi Terminal",
                                output_dir=self.out, render_preview=False)
        self.assertIn(new["artifact_id"], self.db)
        with zipfile.ZipFile(io.BytesIO(self.db[new["artifact_id"]])) as zf:
            self.assertIn("manifest.json", zf.namelist())
            self.assertIn("RKS.docx", zf.namelist())
            self.assertIn("context.json", zf.namelist())

    def test_sha256_tetap_dicek_setelah_pemulihan(self):
        aid = self.compose()["artifact_id"]
        self.hapus_lokal(aid)
        with zipfile.ZipFile(io.BytesIO(self.db[aid])) as zf:
            files = {n: zf.read(n) for n in zf.namelist()}
        files["RKS.docx"] += b"rusak"
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for n, b in files.items():
                zf.writestr(n, b)
        self.db[aid] = buf.getvalue()
        with self.assertRaises(FileNotFoundError):
            artifact_file(aid, "docx", self.out)

    def test_list_mencakup_arsip(self):
        aid = self.compose()["artifact_id"]
        self.hapus_lokal(aid)
        self.assertIn(aid, [d["artifact_id"] for d in list_documents(self.out)])

    def test_nama_berkas_berbahaya_ditolak(self):
        aid = "a" * 32
        for bad in ("../evil.txt", "sub/evil.txt", "..\evil.txt", "/abs.txt"):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as zf:
                zf.writestr("manifest.json", "{}")
                zf.writestr(bad, "x")
            self.db[aid] = buf.getvalue()
            self.assertFalse(archive.restore_folder(aid, self.out))
            self.assertFalse((self.out / aid).exists())
            self.assertFalse((self.out.parent / "evil.txt").exists())
        with self.assertRaises(FileNotFoundError):
            get_document(aid, self.out)

    def test_id_tidak_valid_tidak_menyentuh_arsip(self):
        with patch("tools.rks.archive._get", side_effect=AssertionError("tidak boleh dipanggil")):
            with self.assertRaises(FileNotFoundError):
                get_document("../x", self.out)


class ArsipGagalTest(ArchiveBase):
    def test_db_gagal_tidak_menggagalkan_generate_dan_revisi(self):
        with patch("tools.rks.archive._put", side_effect=RuntimeError("db mati")):
            old = self.compose()
            new = revise.revise_rks(old["artifact_id"], "ganti pengawas pekerjaannya menjadi Manajer Operasi Terminal",
                                    output_dir=self.out, render_preview=False)
        self.assertTrue(artifact_file(new["artifact_id"], "docx", self.out).is_file())

    def test_db_gagal_saat_baca_berperilaku_lokal(self):
        aid = self.compose()["artifact_id"]
        with patch("tools.rks.archive._get", side_effect=RuntimeError("db mati")), \
                patch("tools.rks.archive._list", side_effect=RuntimeError("db mati")):
            self.assertEqual(aid, get_document(aid, self.out)["artifact_id"])
            self.hapus_lokal(aid)
            with self.assertRaises(FileNotFoundError):
                get_document(aid, self.out)
            self.assertEqual([], list_documents(self.out))

    def test_tanpa_database_url_dilewati(self):
        with patch.dict("os.environ", {"DATABASE_URL": ""}):
            aid = self.compose()["artifact_id"]
            self.assertNotIn(aid, self.db)
            self.hapus_lokal(aid)
            with self.assertRaises(FileNotFoundError):
                get_document(aid, self.out)

    def test_folder_selain_output_produksi_tidak_diarsipkan(self):
        with patch("tools.rks.archive.ARCHIVE_ROOT", self.out.parent / "lain"):
            aid = self.compose()["artifact_id"]
        self.assertNotIn(aid, self.db)


if __name__ == "__main__":
    unittest.main()
