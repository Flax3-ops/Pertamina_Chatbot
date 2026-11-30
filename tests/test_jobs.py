import threading
import time
import unittest
from unittest import mock

from fastapi import HTTPException
from fastapi.testclient import TestClient

from api import jobs
from api.main import app


def wait_status(store, job_id, wanted=("done", "error"), timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        job = store.get(job_id)
        if job and job["status"] in wanted:
            return job
        time.sleep(0.01)
    raise AssertionError("job tidak selesai tepat waktu")


class JobStoreTest(unittest.TestCase):
    def test_status_cycle_progress_and_result(self):
        store = jobs.JobStore()
        gate, started = threading.Event(), threading.Event()
        box = [None]

        def work(x):
            started.set()
            jobs.report_progress("tahap 1", 40)
            gate.wait(2)
            return {"x": x * 2}

        job_id = store.submit("demo", work, 21)
        box[0] = job_id
        self.assertIn(store.get(job_id)["status"], ("queued", "running"))
        started.wait(2)
        self.assertEqual("running", wait_status(store, job_id, ("running",))["status"])
        self.assertEqual("tahap 1", store.get(job_id)["progress"])
        gate.set()
        job = wait_status(store, job_id)
        self.assertEqual("done", job["status"])
        self.assertEqual({"x": 42}, job["result"])
        self.assertEqual(100, job["progress_pct"])
        self.assertIsNone(job["error"])

    def test_report_progress_inside_job(self):
        store = jobs.JobStore()
        seen = {}

        def work():
            jobs.report_progress("halo", 55)
            seen["job"] = store.get(jobs._local.job_id)
            return 1

        job_id = store.submit("demo", work)
        wait_status(store, job_id)
        self.assertEqual("halo", seen["job"]["progress"])
        self.assertEqual(55, seen["job"]["progress_pct"])

    def test_report_progress_outside_job_is_noop(self):
        jobs.report_progress("x", 1)

    def test_error_has_clear_message_without_traceback(self):
        store = jobs.JobStore()

        def boom():
            raise ValueError("LLM tidak merespons")

        job = wait_status(store, store.submit("demo", boom))
        self.assertEqual("error", job["status"])
        self.assertEqual("LLM tidak merespons", job["error"])
        self.assertNotIn("Traceback", job["error"])

    def test_http_exception_uses_detail(self):
        store = jobs.JobStore()

        def boom():
            raise HTTPException(status_code=500, detail="Error: kunci API salah")

        job = wait_status(store, store.submit("demo", boom))
        self.assertEqual("Error: kunci API salah", job["error"])

    def test_ttl_cleanup_removes_only_finished_jobs(self):
        now = [1000.0]
        store = jobs.JobStore(ttl=100, clock=lambda: now[0])
        gate = threading.Event()
        done_id = store.submit("demo", lambda: "ok")
        wait_status(store, done_id)
        running_id = store.submit("demo", lambda: gate.wait(3))
        wait_status(store, running_id, ("running",))
        now[0] += 101
        store.cleanup()
        self.assertIsNone(store.get(done_id))
        self.assertIsNotNone(store.get(running_id))
        gate.set()

    def test_max_jobs_evicts_oldest_finished(self):
        now = [0.0]
        store = jobs.JobStore(max_jobs=3, clock=lambda: now[0])
        ids = []
        for _ in range(3):
            now[0] += 1
            ids.append(store.submit("demo", lambda: 1))
            wait_status(store, ids[-1])
        now[0] += 1
        new_id = store.submit("demo", lambda: 2)
        self.assertIsNone(store.get(ids[0]))
        self.assertIsNotNone(store.get(new_id))


class JobEndpointTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def poll(self, job_id):
        return wait_status(jobs.store, job_id)

    def test_unknown_job_is_404_with_message(self):
        r = self.client.get("/api/jobs/tidak-ada")
        self.assertEqual(404, r.status_code)
        self.assertIn("Job tidak ditemukan", r.json()["detail"])

    def test_extract_context_job_uses_shared_function(self):
        with mock.patch("api.main._extract_context_sync",
                        return_value={"status": "success", "nama_pengadaan": "X"}) as m:
            r = self.client.post(
                "/api/tender/extract-context/jobs",
                files=[("dp3_files", ("a.txt", b"isi a", "text/plain")),
                       ("dp3_files", ("b.txt", b"isi b", "text/plain"))],
                data={"rks_artifact_id": "abc"})
            self.assertEqual(200, r.status_code)
            job = self.poll(r.json()["job_id"])
        self.assertEqual("done", job["status"])
        self.assertEqual("X", job["result"]["nama_pengadaan"])
        kwargs = m.call_args.kwargs
        self.assertEqual([("a.txt", b"isi a"), ("b.txt", b"isi b")], kwargs["dp3_tuples"])
        self.assertEqual("abc", kwargs["rks_artifact_id"])

    def test_old_extract_endpoint_still_works(self):
        with mock.patch("api.main._extract_context_sync", return_value={"status": "success"}) as m:
            r = self.client.post("/api/tender/extract-context",
                                 files=[("boq_file", ("boq.xlsx", b"123", "application/octet-stream"))])
        self.assertEqual(200, r.status_code)
        self.assertEqual({"status": "success"}, r.json())
        self.assertEqual(b"123", m.call_args.kwargs["boq_bytes"])

    def test_rks_generate_job(self):
        with mock.patch("api.rks.create_document",
                        return_value={"status": "berhasil", "artifact_id": "a1"}) as m:
            r = self.client.post("/api/rks/generate/jobs", json={"query": "RKS tangki timbun"})
            self.assertEqual(200, r.status_code)
            job = self.poll(r.json()["job_id"])
        self.assertEqual("done", job["status"])
        self.assertEqual("a1", job["result"]["artifact_id"])
        m.assert_called_once_with("RKS tangki timbun", "")

    def test_rks_generate_job_validates_body(self):
        r = self.client.post("/api/rks/generate/jobs", json={"query": "x"})
        self.assertEqual(422, r.status_code)

    def test_job_error_surfaces_message(self):
        with mock.patch("api.rks.create_document", side_effect=RuntimeError("LLM timeout")):
            r = self.client.post("/api/rks/generate/jobs", json={"query": "RKS tangki timbun"})
            job = self.poll(r.json()["job_id"])
        self.assertEqual("error", job["status"])
        self.assertEqual("LLM timeout", job["error"])


class TenderJobIsolationTest(unittest.TestCase):
    def test_two_tender_jobs_do_not_overwrite_each_other(self):
        from tools.tender import generator
        exported = []

        class FakeGen:
            @staticmethod
            def invoke(kwargs):
                generator._active_tender_store["current_draft"] = {"nama": kwargs["nama_pengadaan"]}
                time.sleep(0.15)  # beri kesempatan job lain menimpa bila tidak dikunci
                return "OK"

        class FakeExport:
            @staticmethod
            def invoke(args):
                exported.append(generator._active_tender_store["current_draft"]["nama"])
                return "File: /tmp/Dokumen_Tender_x.docx"

        client = TestClient(app)
        with mock.patch("api.main.generate_tender_document", FakeGen), \
                mock.patch("api.main.export_tender_to_docx", FakeExport), \
                mock.patch("api.main.ContractArchive"), \
                mock.patch("api.main.render_contract_to_docx_bytes", return_value=b""), \
                mock.patch("api.main.hashlib.sha256"), \
                mock.patch("api.main.Path"):
            ids = [client.post("/api/tender/generate/jobs",
                               json={"nama_pengadaan": n, "tkdn_minimal": 40}).json()["job_id"]
                   for n in ("Pengadaan A", "Pengadaan B")]
            results = [wait_status(jobs.store, i) for i in ids]
        self.assertEqual(["done", "done"], [r["status"] for r in results])
        self.assertEqual(["Pengadaan A", "Pengadaan B"], sorted(exported))
        self.assertEqual("success", results[0]["result"]["status"])


if __name__ == "__main__":
    unittest.main()
