"""Pola job di background untuk proses AI yang lama.

Proses AI (ekstraksi DP3, generate tender, generate RKS) bisa berjalan lebih dari
batas waktu HTTP (axios 180 dtk, ingress Azure ~240 dtk) dan backend bisa cold start.
Klien memulai job (POST .../jobs -> {"job_id": ...}) lalu polling ``GET /api/jobs/{id}``.

Keterbatasan (sengaja, demi kesederhanaan):
- Penyimpanan in-memory per proses. Job HILANG bila container restart/scale-to-zero atau
  deploy baru; ``GET /api/jobs/{id}`` lalu memberi 404 dan frontend meminta pengguna mengulang.
- Backend berjalan 1 replica dan 1 worker uvicorn, sehingga store in-memory konsisten.
- Job selesai/gagal dihapus setelah TTL; jumlah job dibatasi.
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, Optional

from fastapi import APIRouter, HTTPException

log = logging.getLogger(__name__)

MAX_WORKERS = 2
JOB_TTL_SECONDS = 2 * 60 * 60   # job selesai/gagal dihapus setelah 2 jam
MAX_JOBS = 200                  # batas total job tersimpan
ERROR_MAX_LEN = 500

_local = threading.local()


class JobStore:
    def __init__(self, max_workers: int = MAX_WORKERS, ttl: float = JOB_TTL_SECONDS,
                 max_jobs: int = MAX_JOBS, clock: Callable[[], float] = time.time):
        self._jobs: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="job")
        self.ttl = ttl
        self.max_jobs = max_jobs
        self._clock = clock

    # --- penyimpanan -----------------------------------------------------
    def cleanup(self) -> None:
        now = self._clock()
        with self._lock:
            self._cleanup_locked(now)

    def _cleanup_locked(self, now: float) -> None:
        for jid in [j for j, v in self._jobs.items()
                    if v["status"] in ("done", "error") and now - v["updated_at"] > self.ttl]:
            del self._jobs[jid]
        if len(self._jobs) >= self.max_jobs:
            finished = sorted((v["updated_at"], j) for j, v in self._jobs.items()
                              if v["status"] in ("done", "error"))
            for _, jid in finished[: len(self._jobs) - self.max_jobs + 1]:
                del self._jobs[jid]

    def _update(self, job_id: str, **fields: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                job.update(fields, updated_at=self._clock())

    # --- API -------------------------------------------------------------
    def submit(self, kind: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> str:
        now = self._clock()
        job_id = uuid.uuid4().hex
        with self._lock:
            self._cleanup_locked(now)
            if len(self._jobs) >= self.max_jobs:
                raise HTTPException(503, "Server sedang sibuk (terlalu banyak job aktif). Coba lagi sebentar lagi.")
            self._jobs[job_id] = {
                "job_id": job_id, "kind": kind, "status": "queued",
                "progress": None, "progress_pct": None, "result": None, "error": None,
                "created_at": now, "updated_at": now,
            }
        self._executor.submit(self._run, job_id, fn, args, kwargs)
        return job_id

    def _run(self, job_id: str, fn: Callable[..., Any], args: tuple, kwargs: dict) -> None:
        _local.store, _local.job_id = self, job_id
        self._update(job_id, status="running")
        try:
            result = fn(*args, **kwargs)
            self._update(job_id, status="done", result=result, progress_pct=100)
        except Exception as exc:  # noqa: BLE001
            log.exception("Job %s gagal", job_id)
            self._update(job_id, status="error", error=user_message(exc))
        finally:
            _local.store = _local.job_id = None

    def get(self, job_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            self._cleanup_locked(self._clock())
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def set_progress(self, job_id: str, text: Optional[str] = None, pct: Optional[float] = None) -> None:
        fields: Dict[str, Any] = {}
        if text is not None:
            fields["progress"] = text
        if pct is not None:
            fields["progress_pct"] = max(0, min(100, pct))
        self._update(job_id, **fields)


def user_message(exc: BaseException) -> str:
    """Pesan error yang aman ditampilkan ke pengguna (tanpa traceback)."""
    if isinstance(exc, HTTPException):
        detail = exc.detail
        msg = detail if isinstance(detail, str) else str(detail)
    else:
        msg = str(exc).strip()
        if not msg:
            msg = "Terjadi kesalahan saat memproses."
        elif "Traceback" in msg:
            msg = "Terjadi kesalahan saat memproses. Silakan coba lagi."
    return msg[:ERROR_MAX_LEN]


def report_progress(text: Optional[str] = None, pct: Optional[float] = None) -> None:
    """Dipanggil dari dalam fungsi job untuk memperbarui progres; tidak berefek di luar job."""
    store = getattr(_local, "store", None)
    job_id = getattr(_local, "job_id", None)
    if store is not None and job_id:
        store.set_progress(job_id, text, pct)


store = JobStore()


def submit(kind: str, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> str:
    return store.submit(kind, fn, *args, **kwargs)


router = APIRouter(prefix="/api/jobs", tags=["Jobs"])


@router.get("/{job_id}")
def get_job(job_id: str):
    job = store.get(job_id)
    if job is None:
        raise HTTPException(
            404, "Job tidak ditemukan (mungkin sudah kedaluwarsa atau server dimulai ulang). Silakan ulangi proses.")
    return job
