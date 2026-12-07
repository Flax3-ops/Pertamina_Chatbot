import React, { useState, useRef, useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Upload,
  FileText,
  ClipboardList,
  AlertCircle,
  CheckCircle2,
  Download,
  Loader2,
  FolderOpen,
  FolderPlus,
  Trash2,
  X,
  Plus,
  RotateCcw,
  Eye,
  ArrowRight,
  ArrowLeft,
  ChevronDown,
} from 'lucide-react'
import { jobService, tenderPackageService, resumeJob, isAbortError, getErrorMessage } from '../services/api'
import { JobProgress, JobError } from '../components/JobStatus'
import FieldStatusBadge from '../components/FieldStatusBadge'
import {
  useSessionState,
  useJobAbort,
  readSession,
  writeSession,
  loadActiveJob,
  saveActiveJob,
  clearActiveJob,
  clearSessionPage,
} from '../hooks/useSessionState'

const RKS_ID_PATTERN = /^[0-9a-f]{32}$/
const STEPS = ['Info & DP3', 'Periksa Data', 'Unduh Hasil']

// Kunci sessionStorage halaman ini (lihat hooks/useSessionState.js). Konstanta di bawah menjadi
// nilai awal sehingga state "kosong" tidak ditulis ke storage.
const PAGE = 'tender'
const EMPTY_INFO = { judul: '', csms: '', golongan: '' }
const NO_LIST = []
const NO_OBJ = {}

const MAKS_BERKAS = 10
const MAKS_BYTES = 20 * 1024 * 1024
// Field yang tidak ada di dokumen (K§6): setelah ekstraksi selalu "Perlu diisi".
const SELALU_KOSONG = ['tanggal', 'prebid_tanggal', 'prebid_waktu', 'prebid_tempat', 'pemasukan_mulai', 'pemasukan_selesai']
const DEFAULT_FORM_VALUE = { tkdn_minimal: '0' }

// Pemeriksaan sisi klien sebelum unggah (K§10.2); ZIP dihitung 1 berkas, isinya diperiksa server.
function cekUnggahan(files) {
  if (files.length > MAKS_BERKAS) {
    return `Terlalu banyak berkas: ${files.length}. Maksimal ${MAKS_BERKAS} berkas per unggahan (arsip ZIP dihitung 1 berkas).`
  }
  const besar = files.find((f) => f.size > MAKS_BYTES)
  if (besar) return `Berkas "${besar.name}" melebihi batas ${MAKS_BYTES / 1024 / 1024} MB.`
  return null
}

function FieldGroup({ label, children, hint, status, fieldKey = '', className = '' }) {
  // status: entri field_status dari extract-context (hasil kontrak §3.2); badge dirender FieldStatusBadge
  return (
    <div className={`flex flex-col gap-1.5 ${className}`}>
      <label className="text-sm font-semibold text-slate-700 dark:text-slate-200">{label}</label>
      {children}
      {hint && <span className="text-xs text-slate-500 dark:text-slate-400">{hint}</span>}
      <FieldStatusBadge status={status} fieldKey={fieldKey} />
    </div>
  )
}

const emptyForm = {
  nama_pengadaan: '',
  nomor_tender: '',
  tanggal: '',
  prime_cost: '',
  total_dengan_kr: '',
  resiko_csms: '',
  golongan_usaha: '',
  jangka_waktu_hari: '',
  mpa_hari: '',
  tkdn_minimal: '0',
  pejabat_procurement_nama: '',
  pejabat_procurement_jabatan: '',
  pejabat_berwenang: '',
  pengawas_pekerjaan: '',
  metode_pemenuhan: '',
  jenis_kontrak: '',
  prebid_tanggal: '',
  prebid_waktu: '',
  prebid_tempat: '',
  pemasukan_mulai: '',
  pemasukan_selesai: '',
  output_filename: '',
  // Data hasil ekstraksi yang diteruskan ke backend
  context_summary: '',
  boq_items: null,
  officials: null,
  rks_artifact_id: null,
}

const toNumber = (v) => (v === '' || v == null ? null : parseFloat(v))
const toInt = (v) => (v === '' || v == null ? null : parseInt(v, 10))

export default function TenderPage() {
  const [searchParams] = useSearchParams()
  const rksParam = searchParams.get('rks') || ''
  const rksId = RKS_ID_PATTERN.test(rksParam) ? rksParam : ''
  const beginJob = useJobAbort()

  // Saat dibuka: bila URL membawa RKS yang berbeda dari data tersimpan, data tersimpan dibuang
  // (data dari URL menang). RKS sama -> data tersimpan dipakai dan info tidak diambil ulang
  // (agar koreksi pengguna tidak tertimpa). Dijalankan sekali (initializer idempoten).
  const [boot] = useState(() => {
    if (rksId && readSession(PAGE, 'owner', '') !== rksId) clearSessionPage(PAGE)
    if (rksId) writeSession(PAGE, 'owner', rksId)
    const restored = rksId && readSession(PAGE, 'paketMeta', null) ? rksId : ''
    return { skipFetchFor: restored, job: loadActiveJob(PAGE) }
  })

  const [step, setStep] = useSessionState(PAGE, 'step', 1) // 1=info + DP3, 2=periksa data, 3=hasil
  const [dp3Files, setDp3Files] = useState([]) // objek File tidak dapat diserialisasi: hanya di memori
  const [dp3Meta, setDp3Meta] = useSessionState(PAGE, 'dp3Meta', NO_LIST) // [{name, size}] pengingat pilih ulang

  // C3: info paket yang divalidasi pengguna (judul, CSMS, golongan usaha; boleh bertambah)
  const [info, setInfo] = useSessionState(PAGE, 'info', EMPTY_INFO)
  const [extraInfo, setExtraInfo] = useSessionState(PAGE, 'extraInfo', NO_LIST)
  const [paketMeta, setPaketMeta] = useSessionState(PAGE, 'paketMeta', null) // {sumber, tidak_ditemukan}
  const [rksLoading, setRksLoading] = useState(Boolean(rksId) && boot.skipFetchFor !== rksId)
  const [rksNotice, setRksNotice] = useSessionState(PAGE, 'rksNotice', null)

  // Hasil ekstraksi
  const [dp3Summary, setDp3Summary] = useSessionState(PAGE, 'dp3Summary', '')
  const [savedDp3Summary, setSavedDp3Summary] = useSessionState(PAGE, 'savedDp3Summary', '')
  const [dp3FilesProcessed, setDp3FilesProcessed] = useSessionState(PAGE, 'dp3FilesProcessed', NO_LIST)
  const [dp3FilesSkipped, setDp3FilesSkipped] = useSessionState(PAGE, 'dp3FilesSkipped', NO_LIST)
  const [contextHead, setContextHead] = useSessionState(PAGE, 'contextHead', '') // ringkasan dasar + info tambahan (di luar DP3)
  const [fieldStatus, setFieldStatus] = useSessionState(PAGE, 'fieldStatus', NO_OBJ)
  const [lingkup, setLingkup] = useSessionState(PAGE, 'lingkup', null) // {teks, sumber} atau null
  const [lingkupTeks, setLingkupTeks] = useSessionState(PAGE, 'lingkupTeks', '')
  const [extractIssues, setExtractIssues] = useSessionState(PAGE, 'extractIssues', NO_LIST)

  // State sementara (tidak disimpan): proses berjalan, error, progres.
  const [extracting, setExtracting] = useState(() => boot.job?.action === 'extract')
  const [generating, setGenerating] = useState(
    () => boot.job?.action === 'tender' || (boot.job?.action === 'contract' && Boolean(boot.job?.tender))
  )
  const [error, setError] = useState(null)
  const [retryAction, setRetryAction] = useState(null)
  const [jobInfo, setJobInfo] = useState(null)
  const [result, setResult] = useSessionState(PAGE, 'result', null) // {tender, contract, contractError}

  const [form, setForm] = useSessionState(PAGE, 'form', emptyForm)
  const setField = (key, val) => setForm((f) => ({ ...f, [key]: val }))

  // C1a/C2a: dari halaman RKS (?rks=<id>) isi info dari paket RKS.
  useEffect(() => {
    if (!rksId || rksId === boot.skipFetchFor) return undefined
    writeSession(PAGE, 'owner', rksId)
    let cancelled = false
    tenderPackageService
      .rksInfo(rksId)
      .then((p) => {
        if (cancelled) return
        setInfo({ judul: p.judul || '', csms: p.kualifikasi_csms || '', golongan: p.golongan_usaha || '' })
        setPaketMeta({ sumber: p.sumber, tidak_ditemukan: p.tidak_ditemukan || [] })
        if (p.sumber === 'fallback') {
          setRksNotice('RKS ini dibuat sebelum data paket tersedia; info dibaca dari dokumen RKS dan perlu diperiksa.')
        }
        setForm((f) => ({ ...f, rks_artifact_id: rksId }))
      })
      .catch((e) => {
        if (cancelled) return
        setRksNotice(
          e?.response?.status === 404
            ? 'RKS ini tidak tersedia lagi di server (mungkin server dimulai ulang). Isi judul pengadaan secara manual atau susun ulang RKS.'
            : getErrorMessage(e, 'RKS tidak ditemukan.') + ' Isi judul pengadaan secara manual.'
        )
      })
      .finally(() => {
        if (!cancelled) setRksLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [rksId, rksParam]) // eslint-disable-line react-hooks/exhaustive-deps

  const infoMissing = (key, value) => Boolean(paketMeta?.tidak_ditemukan?.includes(key)) && !value

  /**
   * Jalankan satu alur job (ekstraksi / tender+kontrak / kontrak) dengan penanganan seragam.
   * body(mk, live): mk(action, {prefix, extra}) membuat opts {signal, onProgress, onJobId} dan mencatat
   * job aktif di sessionStorage; live() false setelah unmount. Unmount: polling berhenti, tanpa setState,
   * job aktif dibiarkan agar dilanjutkan saat halaman dibuka lagi.
   */
  const runFlow = async (setBusy, errorFallback, retry, body) => {
    const ac = beginJob()
    const live = () => !ac.signal.aborted
    const mk = (action, { prefix = '', extra = {} } = {}) => ({
      signal: ac.signal,
      onProgress: (i) => {
        if (live()) setJobInfo(prefix ? { ...i, message: `${prefix}${i.message}` } : i)
      },
      onJobId: (id) => saveActiveJob(PAGE, { id, action, ...extra }),
    })
    setError(null)
    setRetryAction(null)
    setJobInfo(null)
    setBusy(true)
    try {
      await body(mk, live)
      if (live()) clearActiveJob(PAGE)
    } catch (e) {
      if (isAbortError(e) || !live()) return
      clearActiveJob(PAGE)
      setError(getErrorMessage(e, errorFallback))
      if (retry) setRetryAction(() => retry)
    } finally {
      if (live()) {
        setBusy(false)
        setJobInfo(null)
      }
    }
  }

  const applyExtract = (data) => {
    const dp3Text = data.dp3_summary || ''
    const baseText = data.base_context_summary || ''
    setDp3Summary(dp3Text)
    setSavedDp3Summary(dp3Text)
    setDp3FilesProcessed(data.dp3_files_processed || NO_LIST)
    setDp3FilesSkipped(data.dp3_files_skipped || NO_LIST)
    setFieldStatus(data.field_status || NO_OBJ)
    setExtractIssues(data.issues || NO_LIST)
    setLingkup(data.lingkup_pekerjaan || null)
    setLingkupTeks(data.lingkup_pekerjaan?.teks || '')

    const extraLines = extraInfo
      .filter((r) => r.label.trim() && r.value.trim())
      .map((r) => `${r.label.trim()}: ${r.value.trim()}`)
    const infoBlock = extraLines.length ? `--- INFORMASI TAMBAHAN PAKET ---\n${extraLines.join('\n')}` : ''
    const head = [baseText, infoBlock].filter(Boolean).join('\n\n')
    setContextHead(head)
    const combined = dp3Text.trim() ? `${head}\n\n--- DOKUMEN PENDUKUNG (DP3) ---\n${dp3Text.trim()}` : head

    // Info yang divalidasi pengguna menang atas hasil ekstraksi. Nilai ekstraksi hanya mengisi field form
    // yang masih kosong (ketikan pengguna tidak ditimpa, K§10.2). Nilai: key top-level, cadangan field_status.
    const fs = data.field_status || NO_OBJ
    const fromData = (key) => {
      const v = data[key] ?? fs[key]?.value
      return v === null || v === undefined || Array.isArray(v) || typeof v === 'object' ? '' : String(v)
    }
    const fillEmpty = (f, key) => {
      const cur = f[key]
      const kosong = cur == null || String(cur).trim() === '' || cur === DEFAULT_FORM_VALUE[key]
      return kosong ? fromData(key) || cur : cur
    }
    setForm((f) => ({
      ...f,
      nama_pengadaan: info.judul.trim() || fillEmpty(f, 'nama_pengadaan'),
      resiko_csms: info.csms || fillEmpty(f, 'resiko_csms'),
      golongan_usaha: info.golongan || fillEmpty(f, 'golongan_usaha'),
      ...Object.fromEntries(
        [
          'nomor_tender',
          'jangka_waktu_hari',
          'mpa_hari',
          'prime_cost',
          'total_dengan_kr',
          'tkdn_minimal',
          'metode_pemenuhan',
          'jenis_kontrak',
          'pejabat_procurement_nama',
          'pejabat_procurement_jabatan',
          'pejabat_berwenang',
          'pengawas_pekerjaan',
        ].map((key) => [key, fillEmpty(f, key)])
      ),
      context_summary: combined || f.context_summary,
      boq_items: data.boq_items?.length ? data.boq_items : f.boq_items,
      officials: data.officials || f.officials,
      rks_artifact_id: data.rks_artifact_id || rksId || f.rks_artifact_id,
    }))
    setStep(2)
  }

  const handleExtract = () => {
    const tolak = cekUnggahan(dp3Files)
    if (tolak) {
      setError(tolak)
      setRetryAction(null)
      return undefined
    }
    return runExtract()
  }

  const runExtract = () =>
    runFlow(setExtracting, 'Gagal mengekstrak konteks dari dokumen.', handleExtract, async (mk) => {
      const fd = new FormData()
      if (rksId) fd.append('rks_artifact_id', rksId)
      dp3Files.forEach((f) => fd.append('dp3_files', f))
      applyExtract(await jobService.extractContext(fd, mk('extract')))
    })

  const rebuildContext = (dp3Part) => {
    const combined = dp3Part.trim()
      ? `${contextHead}\n\n--- DOKUMEN PENDUKUNG (DP3) ---\n${dp3Part.trim()}`
      : contextHead
    setForm((f) => ({ ...f, context_summary: combined }))
  }

  const handleEditDp3Summary = (newVal) => {
    setDp3Summary(newVal)
    rebuildContext(newVal)
  }

  const handleRemoveDp3 = () => {
    setDp3Summary('')
    setDp3FilesProcessed([])
    setDp3FilesSkipped([])
    rebuildContext('')
  }

  const handleRestoreDp3 = () => {
    setDp3Summary(savedDp3Summary)
    rebuildContext(savedDp3Summary)
  }

  const lingkupFromPaket = lingkup?.sumber === 'paket RKS'

  const contractPayload = (tenderFilename) => ({
    nama_pengadaan: form.nama_pengadaan,
    nomor_tender: form.nomor_tender,
    resiko_csms: form.resiko_csms,
    golongan_usaha: form.golongan_usaha,
    jenis_kontrak: form.jenis_kontrak,
    prime_cost: toNumber(form.prime_cost),
    total_dengan_kr: toNumber(form.total_dengan_kr),
    tkdn_minimal: toNumber(form.tkdn_minimal),
    jangka_waktu_hari: toInt(form.jangka_waktu_hari),
    mpa_hari: toInt(form.mpa_hari),
    pejabat_berwenang: form.pejabat_berwenang,
    pengawas_pekerjaan: form.pengawas_pekerjaan,
    boq_items: form.boq_items,
    rks_artifact_id: form.rks_artifact_id,
    // Teks paket RKS diambil server dari artifact (persis); hanya teks hasil ekstraksi/ketikan yang dikirim.
    lingkup_teks: lingkupFromPaket ? null : lingkupTeks.trim() ? lingkupTeks : null,
    lingkup_sumber: lingkupFromPaket
      ? 'paket RKS'
      : lingkup?.sumber && lingkupTeks === lingkup.teks
        ? lingkup.sumber
        : 'input pengguna',
    tender_filename: tenderFilename || '',
  })

  // Rancangan Kontrak (job 2/2). Gagal biasa -> disimpan sebagai contractError (tender tetap tersedia);
  // pembatalan (unmount) dilempar ulang agar tidak ada setState. `resumeId`: lanjutkan job yang sudah ada.
  const runContract = async (tenderResult, mk, live, resume) => {
    const opts = mk('contract', { prefix: '2/2 Rancangan Kontrak: ', extra: { tender: tenderResult } })
    try {
      const contract = resume
        ? await resumeJob(resume.id, { ...opts, startedAt: resume.startedAt })
        : await tenderPackageService.generateContract(contractPayload(tenderResult?.filename), opts)
      if (!live()) return
      setResult({ tender: tenderResult, contract, contractError: null })
    } catch (e) {
      if (isAbortError(e) || !live()) throw e
      setResult({
        tender: tenderResult,
        contract: null,
        contractError: getErrorMessage(e, 'Gagal membuat Rancangan Kontrak.'),
      })
    }
  }

  // resume: {id, action: 'tender'|'contract', startedAt, tender?} dari job aktif tersimpan.
  const generateFlow = (resume) =>
    runFlow(setGenerating, 'Gagal menghasilkan Dokumen Tender.', handleGenerate, async (mk, live) => {
      let tender
      let contractResume = null
      if (resume?.action === 'contract') {
        tender = resume.tender
        contractResume = resume
      } else {
        const tenderOpts = mk('tender', { prefix: '1/2 Dokumen Tender: ' })
        if (resume) {
          tender = await resumeJob(resume.id, { ...tenderOpts, startedAt: resume.startedAt })
        } else {
          const payload = {
            ...form,
            prime_cost: toNumber(form.prime_cost),
            total_dengan_kr: toNumber(form.total_dengan_kr),
            tkdn_minimal: toNumber(form.tkdn_minimal) || 0,
            jangka_waktu_hari: toInt(form.jangka_waktu_hari),
            separate_contract: true,
          }
          delete payload.mpa_hari
          tender = await jobService.generateTender(payload, tenderOpts)
        }
      }
      if (!live()) return
      await runContract(tender, mk, live, contractResume)
      if (live()) setStep(3)
    })

  const handleGenerate = (e) => {
    e?.preventDefault?.()
    return generateFlow(null)
  }

  const handleRetryContract = async () => {
    const tender = result?.tender
    await runFlow(setGenerating, 'Gagal membuat Rancangan Kontrak.', null, (mk, live) =>
      runContract(tender, mk, live, null)
    )
  }

  // Kembali ke halaman saat ada job berjalan: lanjutkan pantau, lalu terapkan hasil seperti alur normal.
  useEffect(() => {
    const job = boot.job
    if (!job) return
    if (job.action === 'extract') {
      // File DP3 tidak tersimpan: bila gagal, pengguna menekan "Lanjut" lagi (tanpa tombol Coba lagi).
      queueMicrotask(() =>
        runFlow(setExtracting, 'Gagal mengekstrak konteks dari dokumen.', null, async (mk) => {
          applyExtract(await resumeJob(job.id, { ...mk('extract'), startedAt: job.startedAt }))
        })
      )
    } else if (job.action === 'tender' || (job.action === 'contract' && job.tender)) {
      queueMicrotask(() => generateFlow(job))
    } else {
      // Catatan job tidak dikenal: buang (flag busy awal hanya true untuk aksi yang dikenal).
      clearActiveJob(PAGE)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // "Buat Dokumen Lain": kosongkan hasil, form, dan hasil ekstraksi tersimpan; info pengadaan dipertahankan.
  const resetAll = () => {
    clearActiveJob(PAGE)
    setStep(1)
    setResult(null)
    setError(null)
    setRetryAction(null)
    setDp3Files([])
    setDp3Meta(NO_LIST)
    setExtraInfo(NO_LIST)
    setDp3Summary('')
    setSavedDp3Summary('')
    setContextHead('')
    setDp3FilesProcessed(NO_LIST)
    setDp3FilesSkipped(NO_LIST)
    setFieldStatus(NO_OBJ)
    setLingkup(null)
    setLingkupTeks('')
    setExtractIssues(NO_LIST)
    setForm({
      ...emptyForm,
      rks_artifact_id: rksId || null,
      nama_pengadaan: info.judul,
      resiko_csms: info.csms,
      golongan_usaha: info.golongan,
    })
  }

  const changeDp3Files = (next) => {
    const files = typeof next === 'function' ? next(dp3Files) : next
    setDp3Files(files)
    setDp3Meta(files.length ? files.map((f) => ({ name: f.name, size: f.size })) : NO_LIST)
  }
  const needReselectDp3 = dp3Files.length === 0 && dp3Meta.length > 0

  const busy = extracting || generating
  const uploadError = cekUnggahan(dp3Files)
  const canExtract = info.judul.trim().length > 0 && !busy && !rksLoading && !uploadError

  // Badge per field; field yang tidak ada di dokumen selalu "Perlu diisi" setelah ekstraksi berjalan.
  const sudahEkstrak = Object.keys(fieldStatus).length > 0
  const statusFor = (key) =>
    fieldStatus[key] ||
    (sudahEkstrak && SELALU_KOSONG.includes(key) ? { label: key, status: 'tidak ditemukan', value: null } : undefined)

  return (
    <div className="mx-auto w-full max-w-4xl px-4 pt-6 pb-20 sm:px-6 lg:pt-8">
      {/* Blue Hero Page Header */}
      <div className="hero-blue-banner relative mb-6 overflow-hidden rounded-2xl p-5 text-white sm:p-6">
        <div className="hero-grid-overlay pointer-events-none absolute inset-0 opacity-50" />
        <div className="relative z-10 flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/15 text-white ring-1 ring-white/25 backdrop-blur-xs">
            <ClipboardList className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
              Generate Dokumen Tender &amp; Rancangan Kontrak
            </h1>
            <p className="mt-1 text-sm text-blue-100">
              Periksa info pengadaan, unggah Dokumen Pendukung (DP3), lalu unduh Dokumen Tender dan
              Rancangan Kontrak sebagai dua berkas terpisah.
            </p>
          </div>
        </div>
      </div>

      {/* Stepper */}
      <div className="surface-card mb-6 flex items-center justify-between gap-2 px-4 py-3.5 sm:px-6">
        {STEPS.map((label, idx) => {
          const num = idx + 1
          const isDone = step > num
          const isActive = step === num
          return (
            <React.Fragment key={label}>
              <div className="flex items-center gap-2.5">
                <div
                  className={[
                    'flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-xs font-bold transition-colors',
                    isDone
                      ? 'bg-emerald-50 text-emerald-600 ring-1 ring-emerald-300 dark:bg-emerald-500/20 dark:text-emerald-300 dark:ring-emerald-500/40'
                      : isActive
                        ? 'bg-blue-600 text-white shadow-xs shadow-blue-600/30'
                        : 'bg-slate-100 text-slate-400 ring-1 ring-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:ring-slate-700',
                  ].join(' ')}
                >
                  {isDone ? <CheckCircle2 className="h-4 w-4" /> : num}
                </div>
                <span
                  className={`hidden text-xs font-semibold sm:inline ${
                    isActive
                      ? 'text-slate-900 dark:text-white'
                      : isDone
                        ? 'text-emerald-700 dark:text-emerald-300'
                        : 'text-slate-400 dark:text-slate-500'
                  }`}
                >
                  {label}
                </span>
              </div>
              {idx < STEPS.length - 1 && (
                <div
                  className={`h-px flex-1 ${
                    isDone ? 'bg-emerald-400 dark:bg-emerald-500/50' : 'bg-slate-200 dark:bg-slate-700'
                  }`}
                />
              )}
            </React.Fragment>
          )
        })}
      </div>

      <JobError message={error} onRetry={retryAction ? () => retryAction() : null} disabled={busy} />
      <JobProgress info={busy ? jobInfo : null} />

      {/* Step 1: info paket + DP3 */}
      {step === 1 && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (canExtract) handleExtract()
          }}
          className="surface-card space-y-6 p-5 sm:p-6"
        >
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">Info Pengadaan</h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              {rksId
                ? 'Terisi dari RKS yang baru dibuat. Periksa dan koreksi bila perlu.'
                : 'Isi judul pengadaan. Data lain dibaca dari dokumen DP3.'}
            </p>

            {rksLoading && (
              <p className="mt-2.5 inline-flex items-center gap-2 text-xs font-medium text-blue-600 dark:text-sky-400">
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                Mengambil data RKS…
              </p>
            )}

            {(rksNotice || (rksParam && !rksId)) && (
              <div
                role="alert"
                className="mt-3 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs font-medium text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{rksNotice || 'Tautan RKS tidak valid; isi judul pengadaan secara manual.'}</span>
              </div>
            )}

            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <FieldGroup
                label={
                  <>
                    Judul Pengadaan <span className="text-rose-600 dark:text-rose-400">*</span>
                  </>
                }
                hint={infoMissing('judul', info.judul) ? 'Judul tidak ditemukan di RKS, mohon isi manual.' : null}
                className="sm:col-span-2"
              >
                <input
                  id="tender-judul"
                  name="judul_pengadaan"
                  type="text"
                  value={info.judul}
                  onChange={(e) => setInfo((i) => ({ ...i, judul: e.target.value }))}
                  placeholder="cth. Pengadaan Jasa Perbaikan Tangki Timbun Kapasitas 5.000 KL"
                  required
                  className="input-field"
                />
              </FieldGroup>

              <FieldGroup
                label="Kualifikasi CSMS"
                hint={infoMissing('kualifikasi_csms', info.csms) ? 'Tidak ditemukan di RKS, mohon pilih manual.' : null}
              >
                <select
                  id="tender-csms"
                  name="kualifikasi_csms"
                  value={info.csms}
                  onChange={(e) => setInfo((i) => ({ ...i, csms: e.target.value }))}
                  className="input-field"
                >
                  <option value="">— Pilih —</option>
                  <option value="Tinggi">Tinggi</option>
                  <option value="Sedang">Sedang</option>
                  <option value="Rendah">Rendah</option>
                </select>
              </FieldGroup>

              <FieldGroup
                label="Golongan Usaha"
                hint={infoMissing('golongan_usaha', info.golongan) ? 'Tidak ditemukan di RKS, mohon pilih manual.' : null}
              >
                <select
                  id="tender-golongan"
                  name="golongan_usaha"
                  value={info.golongan}
                  onChange={(e) => setInfo((i) => ({ ...i, golongan: e.target.value }))}
                  className="input-field"
                >
                  <option value="">— Pilih —</option>
                  <option value="Kecil">Kecil</option>
                  <option value="Menengah">Menengah</option>
                  <option value="Besar">Besar</option>
                </select>
              </FieldGroup>
            </div>

            {extraInfo.length > 0 && (
              <div className="mt-4 space-y-2.5">
                {extraInfo.map((row, idx) => (
                  <div key={idx} className="flex flex-col gap-2 sm:flex-row sm:items-center">
                    <input
                      id={`extra-label-${idx}`}
                      name={`extra_label_${idx}`}
                      aria-label={`Nama info tambahan ${idx + 1}`}
                      type="text"
                      placeholder="Nama info (cth. Lokasi Kerja)"
                      value={row.label}
                      onChange={(e) =>
                        setExtraInfo((rows) =>
                          rows.map((r, i) => (i === idx ? { ...r, label: e.target.value } : r))
                        )
                      }
                      className="input-field sm:w-1/3"
                    />
                    <input
                      id={`extra-val-${idx}`}
                      name={`extra_val_${idx}`}
                      aria-label={`Isi info tambahan ${idx + 1}`}
                      type="text"
                      placeholder="Isi"
                      value={row.value}
                      onChange={(e) =>
                        setExtraInfo((rows) =>
                          rows.map((r, i) => (i === idx ? { ...r, value: e.target.value } : r))
                        )
                      }
                      className="input-field flex-1"
                    />
                    <button
                      type="button"
                      onClick={() => setExtraInfo((rows) => rows.filter((_, i) => i !== idx))}
                      title="Hapus info ini"
                      aria-label="Hapus baris info"
                      className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-slate-500 transition-colors hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-400 dark:hover:border-rose-500/40 dark:hover:bg-rose-500/10 dark:hover:text-rose-400"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <button
              type="button"
              onClick={() => setExtraInfo((rows) => [...rows, { label: '', value: '' }])}
              className="mt-3 inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold text-slate-700 transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200 dark:hover:border-sky-500/50 dark:hover:bg-slate-800 dark:hover:text-white"
            >
              <Plus className="h-3.5 w-3.5 text-blue-600 dark:text-sky-400" />
              Tambah info
            </button>
          </div>

          <div className="border-t border-slate-100 pt-5 dark:border-slate-800">
            <Dp3DropZone files={dp3Files} onChange={changeDp3Files} />
            {needReselectDp3 && (
              <p
                className="mt-3 rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"
                role="status"
              >
                Dokumen DP3 yang Anda pilih sebelumnya ({dp3Meta.map((m) => m.name).join(', ')}) tidak tersimpan
                setelah pindah halaman. Pilih ulang file DP3 bila ingin diekstrak lagi; hasil ekstraksi yang sudah ada
                tetap tersimpan.
              </p>
            )}
          </div>

          {uploadError && (
            <p
              role="alert"
              className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{uploadError}</span>
            </p>
          )}

          <div className="pt-1">
            <button
              type="submit"
              disabled={!canExtract}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 py-3 text-sm font-semibold text-white shadow-sm shadow-blue-600/20 transition-all hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 disabled:shadow-none disabled:ring-1 disabled:ring-slate-200 dark:disabled:bg-slate-800 dark:disabled:text-slate-500 dark:disabled:ring-slate-700"
            >
              {extracting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Mengekstrak Konteks…
                </>
              ) : (
                <>
                  Lanjut ke Pemeriksaan Data
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
            {dp3Files.length === 0 && (
              <p className="mt-2 text-center text-xs text-slate-500 dark:text-slate-400">
                Tanpa DP3, data HPS, jangka waktu, dan lainnya harus diisi manual.
              </p>
            )}
          </div>
        </form>
      )}

      {/* Step 2: Form */}
      {step === 2 && (
        <form onSubmit={handleGenerate} className="surface-card space-y-6 p-5 sm:p-6">
          {extractIssues.length > 0 && (
            <details className="rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
              <summary className="flex cursor-pointer list-none items-center justify-between font-semibold">
                <span className="flex items-center gap-2">
                  <AlertCircle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
                  {extractIssues.length} catatan dari pembacaan dokumen
                </span>
                <ChevronDown className="h-4 w-4 opacity-70" />
              </summary>
              <ul className="mt-2.5 list-disc space-y-1 pl-5 text-xs leading-relaxed">
                {extractIssues.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
            </details>
          )}

          {/* DP3 Summary Accordion Card */}
          {dp3Summary ? (
            <details
              open
              className="rounded-2xl border border-blue-200/80 bg-blue-50/40 dark:border-blue-500/25 dark:bg-blue-500/5"
            >
              <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-5">
                <div className="flex items-center gap-2.5 text-sm font-bold text-slate-900 dark:text-white">
                  <FolderOpen className="h-4 w-4 shrink-0 text-blue-600 dark:text-sky-400" />
                  <span>
                    Dokumen Pendukung (DP3) Terintegrasi ({dp3FilesProcessed.length || 'Berkas'} dokumen)
                  </span>
                </div>
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    handleRemoveDp3()
                  }}
                  title="Hapus konteks DP3 dari Dokumen Tender"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-rose-200 bg-white px-2.5 py-1.5 text-xs font-semibold text-rose-600 transition-colors hover:bg-rose-50 dark:border-rose-500/30 dark:bg-slate-900/70 dark:text-rose-400 dark:hover:bg-rose-500/15"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Hapus Konteks DP3
                </button>
              </summary>

              <div className="space-y-4 border-t border-blue-200/70 px-4 py-4 sm:px-5 dark:border-blue-500/20">
                {dp3FilesProcessed.length > 0 && (
                  <div>
                    <span className="mb-2 block text-xs font-semibold text-slate-600 dark:text-slate-300">
                      Berkas terbaca:
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {dp3FilesProcessed.map((file, idx) => (
                        <span
                          key={idx}
                          title={file.snippet || file.filename}
                          className="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-white px-2.5 py-1 text-xs font-medium text-blue-700 dark:border-blue-500/30 dark:bg-slate-900/70 dark:text-sky-300"
                        >
                          <FileText className="h-3.5 w-3.5 shrink-0" />
                          <span className="max-w-[220px] truncate">{file.filename}</span>
                          <span className="text-slate-400 dark:text-slate-500">({file.size_kb} KB)</span>
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {dp3FilesSkipped?.length > 0 && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
                    <span className="font-semibold">{dp3FilesSkipped.length} berkas dilewati:</span>
                    <ul className="mt-1 list-disc space-y-0.5 pl-4">
                      {dp3FilesSkipped.map((s, idx) => (
                        <li key={idx}>
                          <strong>{s.filename}</strong>: {s.reason}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div>
                  <label className="mb-1.5 block text-xs font-semibold text-slate-700 dark:text-slate-200">
                    Poin Kunci Dokumen Pendukung (DP3) yang Ditemukan AI:
                  </label>
                  <textarea
                    className="input-field font-mono text-xs leading-relaxed"
                    value={dp3Summary}
                    onChange={(e) => handleEditDp3Summary(e.target.value)}
                    rows={6}
                    placeholder="Poin-poin spesifikasi teknis, kualifikasi, atau HSSE dari dokumen DP3..."
                  />
                  <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
                    Poin ini otomatis dimasukkan ke dalam Lampiran 2A (Kriteria Evaluasi Teknis) dan Pasal 2
                    (Lingkup Pekerjaan). Anda dapat mengedit teks di atas sesuai kebutuhan.
                  </p>
                </div>
              </div>
            </details>
          ) : savedDp3Summary ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-600 dark:border-slate-700 dark:bg-slate-800/60 dark:text-slate-300">
              <span>Konteks DP3 telah dinonaktifkan untuk dokumen tender ini.</span>
              <button
                type="button"
                onClick={handleRestoreDp3}
                className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-white px-3 py-1.5 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-50 dark:border-sky-500/40 dark:bg-slate-900 dark:text-sky-300 dark:hover:bg-slate-800"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Pulihkan Konteks DP3
              </button>
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FieldGroup
              label={
                <>
                  Nama Pengadaan <span className="text-rose-600 dark:text-rose-400">*</span>
                </>
              }
              status={statusFor('nama_pengadaan')} fieldKey="nama_pengadaan"
              className="sm:col-span-2"
            >
              <input
                className="input-field"
                value={form.nama_pengadaan}
                onChange={(e) => setField('nama_pengadaan', e.target.value)}
                required
              />
            </FieldGroup>

            <FieldGroup label="Nomor Tender" status={statusFor('nomor_tender')} fieldKey="nomor_tender">
              <input
                className="input-field"
                value={form.nomor_tender}
                onChange={(e) => setField('nomor_tender', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Tanggal Dokumen" status={statusFor('tanggal')} fieldKey="tanggal">
              <input
                className="input-field"
                type="date"
                value={form.tanggal}
                onChange={(e) => setField('tanggal', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Risiko CSMS" status={statusFor('resiko_csms')} fieldKey="resiko_csms">
              <select
                className="input-field"
                value={form.resiko_csms}
                onChange={(e) => setField('resiko_csms', e.target.value)}
              >
                <option value="">— Pilih —</option>
                <option value="Tinggi">Tinggi</option>
                <option value="Sedang">Sedang</option>
                <option value="Rendah">Rendah</option>
              </select>
            </FieldGroup>

            <FieldGroup label="Golongan Usaha" status={statusFor('golongan_usaha')} fieldKey="golongan_usaha">
              <select
                className="input-field"
                value={form.golongan_usaha}
                onChange={(e) => setField('golongan_usaha', e.target.value)}
              >
                <option value="">— Pilih —</option>
                <option value="Kecil">Kecil</option>
                <option value="Menengah">Menengah</option>
                <option value="Besar">Besar</option>
              </select>
            </FieldGroup>

            <FieldGroup label="HPS Prime Cost (Rp)" status={statusFor('prime_cost')} fieldKey="prime_cost">
              <input
                className="input-field"
                type="number"
                value={form.prime_cost}
                onChange={(e) => setField('prime_cost', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Total HPS dengan KR (Rp)" status={statusFor('total_dengan_kr')} fieldKey="total_dengan_kr">
              <input
                className="input-field"
                type="number"
                value={form.total_dengan_kr}
                onChange={(e) => setField('total_dengan_kr', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Jangka Waktu Pelaksanaan (hari kalender)" status={statusFor('jangka_waktu_hari')} fieldKey="jangka_waktu_hari">
              <input
                className="input-field"
                type="number"
                min="0"
                value={form.jangka_waktu_hari}
                onChange={(e) => setField('jangka_waktu_hari', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup
              label="Masa Pemeliharaan (hari kalender)"
              hint="Opsional; dikosongkan dengan penanda bila tidak diisi."
              status={statusFor('mpa_hari')}
              fieldKey="mpa_hari"
            >
              <input
                className="input-field"
                type="number"
                min="0"
                value={form.mpa_hari}
                onChange={(e) => setField('mpa_hari', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="TKDN Minimal (%)" status={statusFor('tkdn_minimal')} fieldKey="tkdn_minimal">
              <input
                className="input-field"
                type="number"
                min="0"
                max="100"
                value={form.tkdn_minimal}
                onChange={(e) => setField('tkdn_minimal', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Metode Pemenuhan" status={statusFor('metode_pemenuhan')} fieldKey="metode_pemenuhan">
              <input
                className="input-field"
                value={form.metode_pemenuhan}
                onChange={(e) => setField('metode_pemenuhan', e.target.value)}
                placeholder="cth. Tender Terbuka"
              />
            </FieldGroup>

            <FieldGroup label="Jenis Kontrak" status={statusFor('jenis_kontrak')} fieldKey="jenis_kontrak">
              <input
                className="input-field"
                value={form.jenis_kontrak}
                onChange={(e) => setField('jenis_kontrak', e.target.value)}
                placeholder="cth. Lump Sum"
              />
            </FieldGroup>

            <FieldGroup label="Pejabat Procurement – Nama" status={statusFor('pejabat_procurement_nama')} fieldKey="pejabat_procurement_nama">
              <input
                className="input-field"
                value={form.pejabat_procurement_nama}
                onChange={(e) => setField('pejabat_procurement_nama', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Pejabat Procurement – Jabatan" status={statusFor('pejabat_procurement_jabatan')} fieldKey="pejabat_procurement_jabatan">
              <input
                className="input-field"
                value={form.pejabat_procurement_jabatan}
                onChange={(e) => setField('pejabat_procurement_jabatan', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Pejabat Berwenang" status={statusFor('pejabat_berwenang')} fieldKey="pejabat_berwenang">
              <input
                className="input-field"
                value={form.pejabat_berwenang}
                onChange={(e) => setField('pejabat_berwenang', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Pengawas Pekerjaan (Direksi Pekerjaan)" status={statusFor('pengawas_pekerjaan')} fieldKey="pengawas_pekerjaan">
              <input
                className="input-field"
                value={form.pengawas_pekerjaan}
                onChange={(e) => setField('pengawas_pekerjaan', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Tanggal Pre-Bid Meeting" status={statusFor('prebid_tanggal')} fieldKey="prebid_tanggal">
              <input
                className="input-field"
                type="date"
                value={form.prebid_tanggal}
                onChange={(e) => setField('prebid_tanggal', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Waktu Pre-Bid" status={statusFor('prebid_waktu')} fieldKey="prebid_waktu">
              <input
                className="input-field"
                type="time"
                value={form.prebid_waktu}
                onChange={(e) => setField('prebid_waktu', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Tempat Pre-Bid" status={statusFor('prebid_tempat')} fieldKey="prebid_tempat">
              <input
                className="input-field"
                value={form.prebid_tempat}
                onChange={(e) => setField('prebid_tempat', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Pemasukan Penawaran – Mulai" status={statusFor('pemasukan_mulai')} fieldKey="pemasukan_mulai">
              <input
                className="input-field"
                type="datetime-local"
                value={form.pemasukan_mulai}
                onChange={(e) => setField('pemasukan_mulai', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Pemasukan Penawaran – Selesai" status={statusFor('pemasukan_selesai')} fieldKey="pemasukan_selesai">
              <input
                className="input-field"
                type="datetime-local"
                value={form.pemasukan_selesai}
                onChange={(e) => setField('pemasukan_selesai', e.target.value)}
              />
            </FieldGroup>

            <FieldGroup label="Nama File Dokumen Tender" hint="Opsional, tanpa ekstensi .docx">
              <input
                className="input-field"
                value={form.output_filename}
                onChange={(e) => setField('output_filename', e.target.value)}
                placeholder="Dokumen_Tender_ProyekXYZ"
              />
            </FieldGroup>
          </div>

          {/* Lingkup pekerjaan untuk Lampiran B Rancangan Kontrak */}
          <div className="border-t border-slate-100 pt-5 dark:border-slate-800">
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">
              Lingkup Pekerjaan (Lampiran B Rancangan Kontrak)
            </h2>
            {lingkupFromPaket ? (
              <div className="mt-2 space-y-2.5">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Diambil persis dari RKS (sumber: paket RKS, {lingkup.teks.length.toLocaleString('id-ID')} karakter) dan
                  disalin tanpa perubahan. Untuk mengubahnya, revisi RKS.
                </p>
                <details className="rounded-xl border border-slate-200 bg-slate-50/70 px-4 py-3 dark:border-slate-700 dark:bg-slate-900/50">
                  <summary className="cursor-pointer text-xs font-semibold text-blue-600 dark:text-sky-400">
                    Lihat teks lingkup
                  </summary>
                  <pre className="mt-3 max-h-64 overflow-auto whitespace-pre-wrap font-mono text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                    {lingkup.teks}
                  </pre>
                </details>
              </div>
            ) : (
              <div className="mt-2 space-y-2">
                <p
                  className={`text-xs font-medium ${
                    lingkup
                      ? 'text-blue-600 dark:text-sky-400'
                      : 'text-amber-600 dark:text-amber-400'
                  }`}
                >
                  {lingkup
                    ? `Diambil dari ${lingkup.sumber}; periksa terhadap RKS. Teks disalin apa adanya ke Lampiran B.`
                    : 'Lingkup pekerjaan tidak ditemukan. Tempel dari RKS, atau biarkan kosong (Lampiran B diberi penanda).'}
                </p>
                <textarea
                  className="input-field"
                  rows={8}
                  value={lingkupTeks}
                  onChange={(e) => setLingkupTeks(e.target.value)}
                  placeholder="Teks Lingkup Pekerjaan dari RKS…"
                />
              </div>
            )}
          </div>

          <div className="flex flex-col-reverse gap-3 pt-2 sm:flex-row sm:justify-between">
            <button
              type="button"
              onClick={() => setStep(1)}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <ArrowLeft className="h-4 w-4" />
              Kembali
            </button>
            <button
              type="submit"
              disabled={generating}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white shadow-xs transition-all hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 dark:disabled:bg-slate-800 dark:disabled:text-slate-500"
            >
              {generating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Membuat Dokumen…
                </>
              ) : (
                <>
                  Generate Dokumen Tender &amp; Rancangan Kontrak
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </div>
        </form>
      )}

      {/* Step 3: Hasil — dua berkas terpisah */}
      {step === 3 && result && (
        <div className="surface-card space-y-6 p-6">
          <div className="flex flex-col items-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200 dark:bg-emerald-500/20 dark:text-emerald-300 dark:ring-emerald-500/40">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">Dokumen Berhasil Dibuat</h2>
            {form.nama_pengadaan && (
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{form.nama_pengadaan}</p>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <ResultFile
              title="Dokumen Tender"
              file={result.tender}
              downloadUrl={tenderPackageService.tenderDownloadUrl(result.tender.filename)}
            />
            {result.contract ? (
              <ResultFile
                title="Rancangan Kontrak"
                file={result.contract}
                downloadUrl={tenderPackageService.contractDownloadUrl(result.contract.filename)}
              />
            ) : (
              <div className="flex flex-col justify-between rounded-xl border border-rose-200 bg-rose-50/50 p-4 dark:border-rose-500/30 dark:bg-rose-500/5">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 dark:text-white">Rancangan Kontrak</h3>
                  <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-rose-200 bg-white px-3 py-2 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-950/40 dark:text-rose-300">
                    <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                    <span>{result.contractError}</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleRetryContract}
                  disabled={generating}
                  className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                >
                  {generating ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Memproses…
                    </>
                  ) : (
                    <>
                      <RotateCcw className="h-4 w-4" />
                      Coba lagi
                    </>
                  )}
                </button>
              </div>
            )}
          </div>

          <div className="flex justify-center">
            <button
              type="button"
              onClick={resetAll}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <RotateCcw className="h-4 w-4" />
              Buat Dokumen Lain
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

function ResultFile({ title, file, downloadUrl }) {
  const [open, setOpen] = useState(false)
  return (
    <div
      className={`flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-700/80 dark:bg-slate-900/50 ${
        open ? 'sm:col-span-2' : ''
      }`}
    >
      <div>
        <h3 className="text-sm font-bold text-slate-900 dark:text-white">{title}</h3>
        <p className="mt-1 break-all font-mono text-xs text-blue-600 dark:text-sky-400">{file.filename}</p>

        {file.contract_archive_warning && (
          <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{file.contract_archive_warning}</span>
          </div>
        )}
        {file.missing_fields?.length > 0 && (
          <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>Belum terisi (diberi penanda di dokumen): {file.missing_fields.join(', ')}</span>
          </div>
        )}
        {file.details?.missing_fields?.length > 0 && (
          <div className="mt-2.5 flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
            <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>Belum terisi (diberi penanda di dokumen): {file.details.missing_fields.join(', ')}</span>
          </div>
        )}
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <a
          href={downloadUrl}
          download
          className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-700"
        >
          <Download className="h-4 w-4" />
          Unduh DOCX
        </a>
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          <Eye className="h-4 w-4" />
          {open ? 'Tutup Pratinjau' : 'Pratinjau'}
        </button>
      </div>

      {open && <DocxPreview filename={file.filename} />}
    </div>
  )
}

const PREVIEW_PAGE = 1500

/**
 * Pratinjau teks ringkas: blok paragraf/tabel dirender sebagai teks biasa (tanpa HTML dari server).
 * Dokumen panjang dimuat per halaman blok; daftar bagian (Pokok Kontrak, Lampiran, BAB) untuk lompat langsung.
 */
function DocxPreview({ filename }) {
  const [state, setState] = useState({ loading: true, data: null, blocks: [], error: null, more: false })
  const boxRef = useRef(null)
  const reqRef = useRef(0)

  // setState hanya dari callback promise; `req` mengabaikan respons usang (klik cepat, ganti berkas, unmount).
  const fetchPage = (offset, append) => {
    const req = ++reqRef.current
    tenderPackageService
      .preview(filename, { offset, maxBlocks: PREVIEW_PAGE })
      .then(
        (data) =>
          req === reqRef.current &&
          setState((s) => ({
            loading: false,
            more: false,
            error: null,
            data,
            blocks: append ? [...s.blocks, ...data.blocks] : data.blocks,
            start: append ? s.start : data.offset,
          }))
      )
      .catch(
        (e) =>
          req === reqRef.current &&
          setState((s) => ({
            ...s,
            loading: false,
            more: false,
            error: getErrorMessage(e, 'Pratinjau gagal dimuat.'),
          }))
      )
  }

  const load = (offset, append) => {
    setState((s) => ({ ...s, loading: !append, more: append, error: null }))
    fetchPage(offset, append)
  }

  useEffect(() => {
    fetchPage(0, false)
    return () => {
      reqRef.current += 1
    }
  }, [filename]) // eslint-disable-line react-hooks/exhaustive-deps

  const jump = (index) => {
    if (boxRef.current) boxRef.current.scrollTop = 0
    load(index, false)
  }

  if (state.loading && !state.data) {
    return (
      <p className="mt-3 inline-flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        Memuat pratinjau…
      </p>
    )
  }
  if (state.error && !state.data) {
    return (
      <div className="mt-3 flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
        <AlertCircle className="h-3.5 w-3.5 shrink-0" />
        <span>{state.error}</span>
      </div>
    )
  }

  const { data, blocks, start = 0 } = state
  const sections = data.sections || []
  const shownEnd = start + blocks.length

  return (
    <div className="mt-4 space-y-2.5 border-t border-slate-200 pt-3.5 dark:border-slate-700">
      {sections.length > 1 && (
        <div className="flex flex-wrap gap-1.5" aria-label="Lompat ke bagian">
          <button
            type="button"
            onClick={() => jump(0)}
            disabled={state.loading}
            className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:border-sky-500/50 dark:hover:bg-slate-700"
          >
            Awal
          </button>
          {sections.map((sec) => (
            <button
              key={`${sec.index}-${sec.title}`}
              type="button"
              title={sec.title}
              onClick={() => jump(sec.index)}
              disabled={state.loading}
              className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:border-sky-500/50 dark:hover:bg-slate-700"
            >
              {sec.title.length > 28 ? `${sec.title.slice(0, 27)}…` : sec.title}
            </button>
          ))}
        </div>
      )}

      <div
        ref={boxRef}
        className="max-h-[460px] space-y-2 overflow-y-auto rounded-xl border border-slate-200 bg-white p-4 text-xs leading-relaxed text-slate-800 dark:border-slate-700 dark:bg-slate-950/60 dark:text-slate-200"
      >
        {state.loading && (
          <p className="inline-flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            Memuat…
          </p>
        )}
        {blocks.map((b, i) =>
          b.type === 'table' ? (
            <div key={start + i} className="my-2 overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <tbody>
                  {b.rows.map((row, r) => (
                    <tr key={r}>
                      {row.map((cell, c) => (
                        <td
                          key={c}
                          className="border border-slate-200 px-2.5 py-1.5 align-top dark:border-slate-700"
                        >
                          {cell}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p
              key={start + i}
              style={{
                fontWeight: b.bold ? 700 : 400,
                textAlign: b.center ? 'center' : 'left',
                minHeight: '1em',
              }}
            >
              {b.text}
            </p>
          )
        )}

        {data.truncated && (
          <div className="flex flex-wrap items-center gap-2 pt-2 text-xs text-slate-500 dark:text-slate-400">
            <span>
              Menampilkan blok {start + 1}–{shownEnd} dari {data.total_blocks}.
            </span>
            {data.next_offset != null && (
              <button
                type="button"
                disabled={state.more}
                onClick={() => load(data.next_offset, true)}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-100 disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                {state.more ? (
                  <>
                    <Loader2 className="h-3 w-3 animate-spin" />
                    Memuat…
                  </>
                ) : (
                  'Muat berikutnya'
                )}
              </button>
            )}
          </div>
        )}

        {state.error && (
          <div className="mt-2 flex items-center gap-2 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
            <span>{state.error}</span>
          </div>
        )}
      </div>
    </div>
  )
}

function Dp3DropZone({ files, onChange }) {
  const fileInputRef = useRef(null)
  const folderInputRef = useRef(null)

  const handleAddFiles = (newFiles) => {
    if (!newFiles || newFiles.length === 0) return
    const fileArray = Array.from(newFiles)
    onChange((prev) => {
      const existingKeys = new Set(prev.map((f) => `${f.name}-${f.size}`))
      const uniqueNew = fileArray.filter((f) => !existingKeys.has(`${f.name}-${f.size}`))
      return [...prev, ...uniqueNew]
    })
  }

  const handleRemoveFile = (indexToRemove) => {
    onChange((prev) => prev.filter((_, idx) => idx !== indexToRemove))
  }

  const handleClearAll = () => {
    onChange([])
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <label className="text-sm font-semibold text-slate-700 dark:text-slate-200">
          Dokumen Pendukung Pemilihan Pengadaan (DP3)
        </label>
        {files.length > 0 && (
          <button
            type="button"
            onClick={handleClearAll}
            className="text-xs font-semibold text-rose-600 hover:text-rose-700 dark:text-rose-400 dark:hover:text-rose-300"
          >
            Hapus Semua ({files.length})
          </button>
        )}
      </div>

      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault()
          if (e.dataTransfer.files) {
            handleAddFiles(e.dataTransfer.files)
          }
        }}
        className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-slate-50/70 px-4 py-7 text-center transition-colors hover:border-blue-400 hover:bg-blue-50/40 dark:border-slate-700 dark:bg-slate-900/50 dark:hover:border-sky-500/50 dark:hover:bg-slate-900/80"
      >
        <input
          ref={fileInputRef}
          type="file"
          className="hidden"
          accept=".pdf,.docx,.doc,.xlsx,.xls,.csv,.txt,.zip"
          multiple
          onChange={(e) => {
            handleAddFiles(e.target.files)
            e.target.value = ''
          }}
        />
        <input
          ref={folderInputRef}
          type="file"
          className="hidden"
          webkitdirectory=""
          directory=""
          multiple
          onChange={(e) => {
            handleAddFiles(e.target.files)
            e.target.value = ''
          }}
        />

        <div className="mb-2.5 flex h-11 w-11 items-center justify-center rounded-full bg-blue-100 text-blue-600 dark:bg-blue-500/15 dark:text-sky-300">
          <FolderPlus className="h-5 w-5" />
        </div>
        <p className="text-sm font-semibold text-slate-700 dark:text-slate-200">
          Seret banyak file DP3 ke sini, atau tambahkan satu per satu
        </p>
        <p className="mt-1 max-w-md text-xs text-slate-500 dark:text-slate-400">
          PDF, Word, Excel, CSV, TXT, atau arsip ZIP. Klik tombol berulang kali untuk menambah file; file yang sama
          tidak dobel.
        </p>

        <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-2 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-blue-700"
          >
            <Upload className="h-3.5 w-3.5" />
            {files.length ? 'Tambah File / ZIP' : 'Pilih File / ZIP'}
          </button>
          <button
            type="button"
            onClick={() => folderInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:border-sky-500/50 dark:hover:bg-slate-700"
          >
            <FolderOpen className="h-3.5 w-3.5" />
            Pilih Folder DP3
          </button>
        </div>
      </div>

      {files.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-medium text-slate-600 dark:text-slate-300">
            {files.length} dokumen DP3 dipilih untuk dianalisis:
          </p>
          <div className="flex flex-wrap gap-2">
            {files.map((f, i) => (
              <span
                key={`${f.name}-${i}`}
                title={f.name}
                className="inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-medium text-blue-700 dark:border-blue-500/30 dark:bg-blue-500/15 dark:text-sky-300"
              >
                <FileText className="h-3.5 w-3.5 shrink-0" />
                <span className="max-w-[220px] truncate">{f.name}</span>
                <span className="text-blue-500/80 dark:text-sky-400/70">({(f.size / 1024).toFixed(0)} KB)</span>
                <button
                  type="button"
                  onClick={() => handleRemoveFile(i)}
                  title="Hapus file ini"
                  aria-label={`Hapus ${f.name}`}
                  className="text-blue-600 hover:text-blue-900 dark:text-sky-300 dark:hover:text-white"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
