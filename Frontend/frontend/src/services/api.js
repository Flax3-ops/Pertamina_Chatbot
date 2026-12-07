import axios from 'axios'

// Origin backend FastAPI. Kosong = same-origin (dev lokal memakai proxy Vite).
// Produksi (Vercel): set VITE_API_URL, mis. https://api.domainanda.com
const API_ORIGIN = (import.meta.env.VITE_API_URL || '').trim().replace(/\/+$/, '')

/**
 * Tambahkan origin backend ke path relatif `/api/...`.
 * URL absolut (http/https) dikembalikan apa adanya.
 * @param {string} path
 */
export const apiUrl = (path) =>
  typeof path === 'string' && path.startsWith('/api') ? `${API_ORIGIN}${path}` : path

const api = axios.create({
  baseURL: apiUrl('/api'),
  timeout: 180000,
})

/**
 * Ubah error axios/FastAPI menjadi string yang aman dirender React.
 * FastAPI mengirim `detail` sebagai string (HTTPException) atau array objek
 * `{loc, msg, type}` (error validasi 422).
 * @param {unknown} err
 * @param {string} fallback
 * @returns {string}
 */
export function getErrorMessage(err, fallback = 'Terjadi kesalahan.') {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map(d => {
        if (typeof d === 'string') return d
        const field = Array.isArray(d?.loc) ? d.loc.filter(p => p !== 'body').join('.') : ''
        const msg = d?.msg ?? JSON.stringify(d)
        return field ? `${field}: ${msg}` : msg
      })
      .join('; ')
  }
  if (detail && typeof detail === 'object') return detail.msg ?? JSON.stringify(detail)
  return err?.message || fallback
}

// ── Chat ──────────────────────────────────────────────────────────────────────

export const chatService = {
  /**
   * Kirim pesan ke agent dan dapatkan respons lengkap (non-streaming).
   * @param {string|null} threadId
   * @param {string} message
   * @returns {Promise<{messages: Array, thread_id: string}>}
   */
  sendMessage: (threadId, message) =>
    api.post('/chat', { thread_id: threadId, message }).then(r => r.data),

  /**
   * Ambil semua thread percakapan dari database.
   */
  listThreads: () =>
    api.get('/chat/threads').then(r => r.data),

  /**
   * Buat thread percakapan baru.
   * @param {string} title
   */
  createThread: (title) =>
    api.post('/chat/threads', { title }).then(r => r.data),

  /**
   * Ambil riwayat pesan dari satu thread.
   * @param {string} threadId
   */
  getMessages: (threadId) =>
    api.get(`/chat/threads/${threadId}/messages`).then(r => r.data),

  /**
   * Hapus thread percakapan.
   * @param {string} threadId
   */
  deleteThread: (threadId) =>
    api.delete(`/chat/threads/${threadId}`).then(r => r.data),

  /**
   * Rename thread percakapan.
   */
  renameThread: (threadId, title) =>
    api.patch(`/chat/threads/${threadId}`, { title }).then(r => r.data),
}

// ── Tender ───────────────────────────────────────────────────────────────────

export const tenderService = {
  extractContext: (formData) =>
    api.post('/tender/extract-context', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data),

  generate: (payload) =>
    api.post('/tender/generate', payload).then(r => r.data),

  downloadUrl: (filename) => apiUrl(`/api/tender/download/${encodeURIComponent(filename)}`),
}

// ── RKS ──────────────────────────────────────────────────────────────────────

export const rksService = {
  generate: (payload) =>
    api.post('/rks/generate', payload).then(r => r.data),

  list: () =>
    api.get('/rks/generated').then(r => r.data),

  /** Status acuan KB untuk satu judul: {kb_match, usulan} (kontrak 01 §7). */
  match: (judul) =>
    api.post('/rks/match', { judul }).then(r => r.data),

  downloadDocxUrl: (artifactId) => apiUrl(`/api/rks/${encodeURIComponent(artifactId)}/document.docx`),
  downloadPdfUrl: (artifactId) => apiUrl(`/api/rks/${encodeURIComponent(artifactId)}/preview.pdf`),
  downloadUrl: (artifactId) => apiUrl(`/api/rks/${encodeURIComponent(artifactId)}/document.docx`),
}

// ── Google Drive & Knowledge Base ─────────────────────────────────────────────

export const gdriveService = {
  getStatus: () => api.get('/gdrive/status').then(r => r.data),
  saveConfig: (payload) => api.post('/gdrive/config', payload).then(r => r.data),
  connect: () => api.post('/gdrive/connect').then(r => r.data),
  saveToken: (payload) => api.post('/gdrive/token', payload).then(r => r.data),
  sync: (payload = {}) => api.post('/gdrive/sync', payload).then(r => r.data),
  getFiles: () => api.get('/gdrive/files').then(r => r.data),
  disconnect: () => api.post('/gdrive/disconnect').then(r => r.data),
}

// ── Amandemen Kontrak ─────────────────────────────────────────────────────────

export const amendmentService = {
  listContracts: () => api.get('/amendment/contracts').then(r => r.data),
  getContractContext: (contractId) => api.get(`/amendment/contract-context/${encodeURIComponent(contractId)}`).then(r => r.data),
  generate: (payload) => api.post('/amendment/generate', payload).then(r => r.data),
  downloadUrl: (filename) => apiUrl(`/api/amendment/download/${encodeURIComponent(filename)}`),
  listHistory: () => api.get('/amendment/list').then(r => r.data),
  hitungWaktu: (payload) => api.post('/amendment/hitung-waktu', payload).then(r => r.data),
}

// ── Health ───────────────────────────────────────────────────────────────────

export const healthCheck = () =>
  api.get('/health').then(r => r.data)

export default api

// ── Job di background (proses AI yang lama) ───────────────────────────────────
//
// Proses AI yang lama dijalankan sebagai job: POST ke endpoint `/jobs` mengembalikan
// `{job_id}`, lalu status dipoll lewat GET /api/jobs/{id} dengan request pendek.
// Job disimpan in-memory di backend: hilang bila server restart (404 -> minta pengguna mengulang).

const COLD_START_HINT_MS = 8000
const isNetworkError = (err) => !err?.response

const abortError = () => Object.assign(new Error('Pemantauan job dihentikan.'), { code: 'aborted' })
/** Apakah error ini berarti pemantauan sengaja dihentikan (unmount), bukan kegagalan job. */
export const isAbortError = (err) => err?.code === 'aborted'

/** Tidur yang dapat dibatalkan lewat AbortSignal (menolak dengan error `aborted`). */
const sleep = (ms, signal) => new Promise((resolve, reject) => {
  if (signal?.aborted) { reject(abortError()); return }
  let timer
  const onAbort = () => { clearTimeout(timer); reject(abortError()) }
  timer = setTimeout(() => { signal?.removeEventListener('abort', onAbort); resolve() }, ms)
  signal?.addEventListener('abort', onAbort, { once: true })
})

const makeEmit = (onProgress, t0) => (info) => {
  try { onProgress({ elapsedMs: Date.now() - t0, ...info }) } catch { /* abaikan error UI */ }
}

/**
 * Polling status job sampai selesai (dipakai runJob dan resumeJob).
 * Request pendek; toleran terhadap gangguan jaringan sesaat. Berhenti segera (error `aborted`)
 * bila `signal` dibatalkan.
 */
async function pollJob(jobId, {
  emit, deadlineAt, intervalMs, pollTimeoutMs, maxPollFailures, jobLostMessage, signal,
}) {
  let failures = 0
  while (Date.now() < deadlineAt) {
    if (signal?.aborted) throw abortError()
    let job
    try {
      job = await api.get(`/jobs/${encodeURIComponent(jobId)}`, { timeout: pollTimeoutMs, signal }).then(r => r.data)
      failures = 0
    } catch (err) {
      if (signal?.aborted) throw abortError()
      if (err?.response?.status === 404) {
        // Job disimpan di memori server: hilang bila server dimulai ulang di tengah proses.
        throw Object.assign(new Error(jobLostMessage, { cause: err }), { code: 'job_lost' })
      }
      failures += 1
      if (failures > maxPollFailures) {
        throw new Error('Koneksi ke server terputus. Periksa jaringan Anda lalu coba lagi.', { cause: err })
      }
      emit({ phase: 'running', message: 'Menyambung kembali ke server…' })
      await sleep(intervalMs, signal)
      continue
    }
    if (signal?.aborted) throw abortError()
    if (job.status === 'done') return job.result
    if (job.status === 'error') throw new Error(job.error || 'Proses gagal.')
    emit({
      phase: job.status,
      message: job.progress || (job.status === 'queued' ? 'Menunggu giliran diproses…' : 'Sedang diproses…'),
      progress: job.progress,
      pct: job.progress_pct,
    })
    await sleep(intervalMs, signal)
  }
  throw new Error('Proses terlalu lama. Silakan coba lagi nanti.')
}

const DEFAULT_JOB_LOST = 'Server sempat dimulai ulang sehingga proses terhenti. Silakan susun ulang.'

/**
 * Jalankan job di background dan tunggu sampai selesai.
 * @param {() => Promise<{job_id: string}>} startFn  memanggil endpoint `/jobs` (mis. api.post(...).then(r => r.data))
 * @param {{onProgress?: Function, onJobId?: (id: string) => void, signal?: AbortSignal, intervalMs?: number, maxWaitMs?: number, pollTimeoutMs?: number, maxPollFailures?: number}} [opts]
 *   onProgress dipanggil dengan {phase: 'starting'|'queued'|'running', message, progress, pct, elapsedMs}.
 *   onJobId dipanggil segera setelah job dibuat (untuk disimpan agar bisa dilanjutkan lewat resumeJob),
 *   walau `signal` sudah dibatalkan. `signal` menghentikan polling (job di server tetap berjalan).
 * @returns {Promise<any>} `result` job. Melempar Error berpesan jelas bila gagal / job hilang / melewati batas waktu.
 */
export async function runJob(startFn, {
  onProgress = () => {},
  onJobId = () => {},
  signal,
  intervalMs = 2000,
  maxWaitMs = 15 * 60 * 1000,
  pollTimeoutMs = 20000,
  maxPollFailures = 6,
  jobLostMessage = DEFAULT_JOB_LOST,
} = {}) {
  const t0 = Date.now()
  const emit = makeEmit(onProgress, t0)

  // 1. Mulai job. Bila lambat (cold start), tampilkan pesan menyiapkan server alih-alih error.
  if (signal?.aborted) throw abortError()
  emit({ phase: 'starting', message: 'Mengirim permintaan…' })
  const hint = setTimeout(
    () => emit({ phase: 'starting', message: 'Menyiapkan server, mohon tunggu…' }),
    COLD_START_HINT_MS,
  )
  let jobId
  try {
    for (let attempt = 0; ; attempt++) {
      try {
        const started = await startFn()
        jobId = started?.job_id
        break
      } catch (err) {
        // Gagal jaringan tanpa respons (server masih bangun): coba lagi beberapa kali.
        if (isNetworkError(err) && attempt < 2) {
          emit({ phase: 'starting', message: 'Menyiapkan server, mohon tunggu…' })
          await sleep(3000, signal)
          continue
        }
        throw err
      }
    }
  } finally {
    clearTimeout(hint)
  }
  if (!jobId) throw new Error('Server tidak mengembalikan ID job. Silakan coba lagi.')
  try { onJobId(jobId) } catch { /* abaikan error penyimpanan */ }

  // 2. Polling.
  return pollJob(jobId, {
    emit, deadlineAt: t0 + maxWaitMs, intervalMs, pollTimeoutMs, maxPollFailures, jobLostMessage, signal,
  })
}

/**
 * Lanjutkan memantau job yang sudah ada (mis. setelah pindah menu / refresh) dengan logika polling
 * yang sama seperti runJob. Batas waktu dihitung dari sekarang; `startedAt` hanya untuk tampilan waktu berjalan.
 * 404 -> Error `code: 'job_lost'`; `signal` dibatalkan -> Error `code: 'aborted'` (lihat isAbortError).
 * @param {string} jobId
 * @param {{onProgress?: Function, signal?: AbortSignal, startedAt?: number, intervalMs?: number, maxWaitMs?: number, pollTimeoutMs?: number, maxPollFailures?: number, jobLostMessage?: string}} [opts]
 */
export async function resumeJob(jobId, {
  onProgress = () => {},
  signal,
  startedAt = Date.now(),
  intervalMs = 2000,
  maxWaitMs = 15 * 60 * 1000,
  pollTimeoutMs = 20000,
  maxPollFailures = 6,
  jobLostMessage = DEFAULT_JOB_LOST,
} = {}) {
  const emit = makeEmit(onProgress, startedAt)
  emit({ phase: 'running', message: 'Melanjutkan pemantauan proses…' })
  return pollJob(jobId, {
    emit, deadlineAt: Date.now() + maxWaitMs, intervalMs, pollTimeoutMs, maxPollFailures, jobLostMessage, signal,
  })
}

/** Versi job dari endpoint yang sama dengan tenderService/rksService (endpoint lama tidak berubah). */
export const jobService = {
  extractContext: (formData, opts) => runJob(
    () => api.post('/tender/extract-context/jobs', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data), opts),

  generateTender: (payload, opts) => runJob(
    () => api.post('/tender/generate/jobs', payload).then(r => r.data), opts),

  generateRks: (payload, opts) => runJob(
    () => api.post('/rks/generate/jobs', payload).then(r => r.data), opts),

  /** Isi otomatis amandemen (kontrak-02 §9.2). formData: contract_id atau contract_file, files (banyak), use_llm. */
  amendmentAutofill: (formData, opts) => runJob(
    () => api.post('/amendment/autofill/jobs', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data), opts),
}

// ── RKS: penyusunan per bab dan revisi lewat chat (Gelombang 3b) ──────────────

const RKS_MISSING_MESSAGE =
  'RKS versi ini tidak tersedia lagi di server. Unduh DOCX yang sudah ada atau susun ulang.'

export const rksComposeService = {
  /** B2-B6. formData: judul, kualifikasi_csms, golongan_usaha, use_kb, files (banyak). Hasil job = manifest (berisi `paket`). */
  compose: (formData, opts) => runJob(
    () => api.post('/rks/compose/jobs', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data), opts),

  /** B9. Hasil job = manifest versi baru (artifact_id baru). */
  revise: (artifactId, instruksi, opts) => runJob(
    () => api.post(`/rks/${encodeURIComponent(artifactId)}/revise/jobs`, { instruksi })
      .then(r => r.data)
      .catch(err => {
        if (err?.response?.status === 404) {
          throw Object.assign(new Error(RKS_MISSING_MESSAGE, { cause: err }), { code: 'rks_missing' })
        }
        throw err
      }),
    { jobLostMessage: 'Server sempat dimulai ulang sehingga proses revisi terhenti. Silakan kirim ulang instruksi revisi.', ...opts }),

  get: (artifactId) => api.get(`/rks/${encodeURIComponent(artifactId)}`).then(r => r.data),
}

// ── Gelombang 3c: paket tender (info RKS, Rancangan Kontrak, pratinjau, unduh) ─────────────────
/** Endpoint baru Dokumen Tender & Rancangan Kontrak; endpoint lama di atas tidak berubah. */
export const tenderPackageService = {
  /** Paket pengadaan dari artifact RKS (judul, CSMS, golongan usaha, lingkup). */
  rksInfo: (artifactId) =>
    api.get(`/tender/rks-info/${encodeURIComponent(artifactId)}`).then(r => r.data),

  /** Rancangan Kontrak (DOCX terpisah) lewat job di background. */
  generateContract: (payload, opts) => runJob(
    () => api.post('/tender/contract/jobs', payload).then(r => r.data), opts),

  /** Pratinjau ringkas DOCX (DT atau RK) sebagai blok paragraf/tabel, per halaman blok (offset). */
  preview: (filename, { offset = 0, maxBlocks } = {}) =>
    api.get(`/tender/preview/${encodeURIComponent(filename)}`, {
      params: { offset, ...(maxBlocks ? { max_blocks: maxBlocks } : {}) },
    }).then(r => r.data),

  tenderDownloadUrl: (filename) => apiUrl(`/api/tender/download/${encodeURIComponent(filename)}`),
  contractDownloadUrl: (filename) => apiUrl(`/api/tender/contract/download/${encodeURIComponent(filename)}`),
}
