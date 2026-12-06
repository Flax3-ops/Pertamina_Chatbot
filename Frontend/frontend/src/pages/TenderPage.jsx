import React, { useState, useRef, useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  Upload,
  FileText,
  ClipboardList,
  AlertCircle,
  CheckCircle,
  Download,
  Loader2,
  FolderOpen,
  FolderPlus,
  Trash2,
  X,
  Plus,
  RotateCcw,
  Eye,
} from 'lucide-react'
import { jobService, tenderPackageService, resumeJob, isAbortError, getErrorMessage } from '../services/api'
import { JobProgress, JobError } from '../components/JobStatus'
import {
  useSessionState, useJobAbort, readSession, writeSession, loadActiveJob, saveActiveJob,
  clearActiveJob, clearSessionPage,
} from '../hooks/useSessionState'
import './FormPage.css'
import './TenderPage.css'

const RKS_ID_PATTERN = /^[0-9a-f]{32}$/

// Kunci sessionStorage halaman ini (lihat hooks/useSessionState.js). Konstanta di bawah menjadi
// nilai awal sehingga state "kosong" tidak ditulis ke storage.
const PAGE = 'tender'
const EMPTY_INFO = { judul: '', csms: '', golongan: '' }
const NO_LIST = []
const NO_OBJ = {}

function FieldGroup({ label, children, hint, status }) {
  // status: entri field_status dari extract-context (tidak ditemukan / dihitung / ditemukan + sumber)
  const missing = status?.status === 'tidak ditemukan'
  const computed = status?.status === 'dihitung'
  return (
    <div className="field-group">
      <label className="field-label">{label}</label>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
      {missing && (
        <span className="field-hint tender-missing">
          Tidak ditemukan di dokumen, mohon isi manual.
        </span>
      )}
      {computed && (
        <span className="field-hint tender-computed">
          Dihitung otomatis dari {status.source?.filename}; mohon periksa.
        </span>
      )}
      {status?.status === 'ditemukan' && status.source?.filename && (
        <span className="field-hint">
          Sumber: {status.source.filename}{status.source.location ? ` (${status.source.location})` : ''}
        </span>
      )}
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
  const [generating, setGenerating] = useState(() => boot.job?.action === 'tender' || (boot.job?.action === 'contract' && Boolean(boot.job?.tender)))
  const [error, setError] = useState(null)
  const [retryAction, setRetryAction] = useState(null)
  const [jobInfo, setJobInfo] = useState(null)
  const [result, setResult] = useSessionState(PAGE, 'result', null) // {tender, contract, contractError}

  const [form, setForm] = useSessionState(PAGE, 'form', emptyForm)
  const setField = (key, val) => setForm(f => ({ ...f, [key]: val }))

  // C1a/C2a: dari halaman RKS (?rks=<id>) isi info dari paket RKS.
  useEffect(() => {
    if (!rksId || rksId === boot.skipFetchFor) return undefined
    writeSession(PAGE, 'owner', rksId)
    let cancelled = false
    tenderPackageService.rksInfo(rksId)
      .then(p => {
        if (cancelled) return
        setInfo({ judul: p.judul || '', csms: p.kualifikasi_csms || '', golongan: p.golongan_usaha || '' })
        setPaketMeta({ sumber: p.sumber, tidak_ditemukan: p.tidak_ditemukan || [] })
        if (p.sumber === 'fallback') {
          setRksNotice('RKS ini dibuat sebelum data paket tersedia; info dibaca dari dokumen RKS dan perlu diperiksa.')
        }
        setForm(f => ({ ...f, rks_artifact_id: rksId }))
      })
      .catch(e => {
        if (cancelled) return
        setRksNotice(e?.response?.status === 404
          ? 'RKS ini tidak tersedia lagi di server (mungkin server dimulai ulang). Isi judul pengadaan secara manual atau susun ulang RKS.'
          : getErrorMessage(e, 'RKS tidak ditemukan.') + ' Isi judul pengadaan secara manual.')
      })
      .finally(() => { if (!cancelled) setRksLoading(false) })
    return () => { cancelled = true }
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
      onProgress: i => { if (live()) setJobInfo(prefix ? { ...i, message: `${prefix}${i.message}` } : i) },
      onJobId: id => saveActiveJob(PAGE, { id, action, ...extra }),
    })
    setError(null); setRetryAction(null); setJobInfo(null); setBusy(true)
    try {
      await body(mk, live)
      if (live()) clearActiveJob(PAGE)
    } catch (e) {
      if (isAbortError(e) || !live()) return
      clearActiveJob(PAGE)
      setError(getErrorMessage(e, errorFallback))
      if (retry) setRetryAction(() => retry)
    } finally {
      if (live()) { setBusy(false); setJobInfo(null) }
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

    const extraLines = extraInfo.filter(r => r.label.trim() && r.value.trim())
      .map(r => `${r.label.trim()}: ${r.value.trim()}`)
    const infoBlock = extraLines.length ? `--- INFORMASI TAMBAHAN PAKET ---\n${extraLines.join('\n')}` : ''
    const head = [baseText, infoBlock].filter(Boolean).join('\n\n')
    setContextHead(head)
    const combined = dp3Text.trim() ? `${head}\n\n--- DOKUMEN PENDUKUNG (DP3) ---\n${dp3Text.trim()}` : head

    // Info yang divalidasi pengguna menang atas hasil ekstraksi; selebihnya terisi dari dokumen.
    setForm(f => ({
      ...f,
      nama_pengadaan: info.judul.trim() || data.nama_pengadaan || f.nama_pengadaan,
      resiko_csms: info.csms || data.resiko_csms || f.resiko_csms,
      golongan_usaha: info.golongan || data.golongan_usaha || f.golongan_usaha,
      jangka_waktu_hari: data.jangka_waktu_hari != null ? String(data.jangka_waktu_hari) : f.jangka_waktu_hari,
      mpa_hari: data.mpa_hari != null ? String(data.mpa_hari) : f.mpa_hari,
      prime_cost: data.prime_cost != null ? String(data.prime_cost) : f.prime_cost,
      total_dengan_kr: data.total_dengan_kr != null ? String(data.total_dengan_kr) : f.total_dengan_kr,
      tkdn_minimal: data.tkdn_minimal != null ? String(data.tkdn_minimal) : f.tkdn_minimal,
      metode_pemenuhan: data.metode_pemenuhan || f.metode_pemenuhan,
      jenis_kontrak: data.jenis_kontrak || f.jenis_kontrak,
      context_summary: combined || f.context_summary,
      boq_items: data.boq_items?.length ? data.boq_items : f.boq_items,
      officials: data.officials || f.officials,
      rks_artifact_id: data.rks_artifact_id || (rksId || f.rks_artifact_id),
    }))
    setStep(2)
  }

  const handleExtract = () => runFlow(setExtracting, 'Gagal mengekstrak konteks dari dokumen.', handleExtract, async (mk) => {
    const fd = new FormData()
    if (rksId) fd.append('rks_artifact_id', rksId)
    dp3Files.forEach(f => fd.append('dp3_files', f))
    applyExtract(await jobService.extractContext(fd, mk('extract')))
  })

  const rebuildContext = (dp3Part) => {
    const combined = dp3Part.trim() ? `${contextHead}\n\n--- DOKUMEN PENDUKUNG (DP3) ---\n${dp3Part.trim()}` : contextHead
    setForm(f => ({ ...f, context_summary: combined }))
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
    lingkup_teks: lingkupFromPaket ? null : (lingkupTeks.trim() ? lingkupTeks : null),
    lingkup_sumber: lingkupFromPaket ? 'paket RKS' : (lingkup?.sumber && lingkupTeks === lingkup.teks ? lingkup.sumber : 'input pengguna'),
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
      setResult({ tender: tenderResult, contract: null,
                  contractError: getErrorMessage(e, 'Gagal membuat Rancangan Kontrak.') })
    }
  }

  // resume: {id, action: 'tender'|'contract', startedAt, tender?} dari job aktif tersimpan.
  const generateFlow = (resume) => runFlow(setGenerating, 'Gagal menghasilkan Dokumen Tender.', handleGenerate, async (mk, live) => {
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
    await runFlow(setGenerating, 'Gagal membuat Rancangan Kontrak.', null,
      (mk, live) => runContract(tender, mk, live, null))
  }

  // Kembali ke halaman saat ada job berjalan: lanjutkan pantau, lalu terapkan hasil seperti alur normal.
  useEffect(() => {
    const job = boot.job
    if (!job) return
    if (job.action === 'extract') {
      // File DP3 tidak tersimpan: bila gagal, pengguna menekan "Lanjut" lagi (tanpa tombol Coba lagi).
      queueMicrotask(() => runFlow(setExtracting, 'Gagal mengekstrak konteks dari dokumen.', null, async (mk) => {
        applyExtract(await resumeJob(job.id, { ...mk('extract'), startedAt: job.startedAt }))
      }))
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
    setDp3Files([]); setDp3Meta(NO_LIST)
    setExtraInfo(NO_LIST)
    setDp3Summary(''); setSavedDp3Summary(''); setContextHead('')
    setDp3FilesProcessed(NO_LIST); setDp3FilesSkipped(NO_LIST)
    setFieldStatus(NO_OBJ); setLingkup(null); setLingkupTeks(''); setExtractIssues(NO_LIST)
    setForm({ ...emptyForm, rks_artifact_id: rksId || null, nama_pengadaan: info.judul,
              resiko_csms: info.csms, golongan_usaha: info.golongan })
  }

  const changeDp3Files = (next) => {
    const files = typeof next === 'function' ? next(dp3Files) : next
    setDp3Files(files)
    setDp3Meta(files.length ? files.map(f => ({ name: f.name, size: f.size })) : NO_LIST)
  }
  const needReselectDp3 = dp3Files.length === 0 && dp3Meta.length > 0

  const busy = extracting || generating
  const canExtract = info.judul.trim().length > 0 && !busy && !rksLoading

  return (
    <div className="form-page">
      <div className="form-page-header">
        <div className="page-icon-wrap">
          <ClipboardList size={22} />
        </div>
        <div>
          <h1 className="form-page-title">Generate Dokumen Tender &amp; Rancangan Kontrak</h1>
          <p className="form-page-subtitle">
            Periksa info pengadaan, unggah Dokumen Pendukung (DP3), lalu unduh Dokumen Tender dan Rancangan Kontrak
            sebagai dua berkas terpisah
          </p>
        </div>
      </div>

      {/* Steps indicator */}
      <div className="steps-indicator">
        {['Info & DP3', 'Periksa Data', 'Unduh Hasil'].map((s, i) => (
          <React.Fragment key={i}>
            <div className={`step-dot ${step > i + 1 ? 'done' : step === i + 1 ? 'active' : ''}`}>
              {step > i + 1 ? <CheckCircle size={14} /> : <span>{i + 1}</span>}
              <span className="step-label">{s}</span>
            </div>
            {i < 2 && <div className={`step-line ${step > i + 1 ? 'done' : ''}`} />}
          </React.Fragment>
        ))}
      </div>

      <JobError message={error} onRetry={retryAction ? () => retryAction() : null} disabled={busy} />
      <JobProgress info={busy ? jobInfo : null} />

      {/* Step 1: info paket + DP3 */}
      {step === 1 && (
        <div className="form-card">
          <div className="tender-section">
            <h2 className="tender-section-title">Info Pengadaan</h2>
            <p className="field-hint">
              {rksId
                ? 'Terisi dari RKS yang baru dibuat. Periksa dan koreksi bila perlu.'
                : 'Isi judul pengadaan. Data lain dibaca dari dokumen DP3.'}
            </p>
            {rksLoading && <p className="field-hint"><Loader2 size={13} className="spin" /> Mengambil data RKS…</p>}
            {(rksNotice || (rksParam && !rksId)) && (
              <div className="result-warning">
                <AlertCircle size={14} /> {rksNotice || 'Tautan RKS tidak valid; isi judul pengadaan secara manual.'}
              </div>
            )}
            <div className="form-grid">
              <FieldGroup label="Judul Pengadaan *"
                          hint={infoMissing('judul', info.judul) ? 'Judul tidak ditemukan di RKS, mohon isi manual.' : null}>
                <input className="field-input" value={info.judul}
                       onChange={e => setInfo(i => ({ ...i, judul: e.target.value }))} required />
              </FieldGroup>
              <FieldGroup label="Kualifikasi CSMS"
                          hint={infoMissing('kualifikasi_csms', info.csms) ? 'Tidak ditemukan di RKS, mohon pilih manual.' : null}>
                <select className="field-input" value={info.csms}
                        onChange={e => setInfo(i => ({ ...i, csms: e.target.value }))}>
                  <option value="">— Pilih —</option>
                  <option value="Tinggi">Tinggi</option>
                  <option value="Sedang">Sedang</option>
                  <option value="Rendah">Rendah</option>
                </select>
              </FieldGroup>
              <FieldGroup label="Golongan Usaha"
                          hint={infoMissing('golongan_usaha', info.golongan) ? 'Tidak ditemukan di RKS, mohon pilih manual.' : null}>
                <select className="field-input" value={info.golongan}
                        onChange={e => setInfo(i => ({ ...i, golongan: e.target.value }))}>
                  <option value="">— Pilih —</option>
                  <option value="Kecil">Kecil</option>
                  <option value="Menengah">Menengah</option>
                  <option value="Besar">Besar</option>
                </select>
              </FieldGroup>
            </div>
            {extraInfo.map((row, idx) => (
              <div className="tender-extra-row" key={idx}>
                <input className="field-input" placeholder="Nama info" value={row.label}
                       onChange={e => setExtraInfo(rows => rows.map((r, i) => i === idx ? { ...r, label: e.target.value } : r))} />
                <input className="field-input" placeholder="Isi" value={row.value}
                       onChange={e => setExtraInfo(rows => rows.map((r, i) => i === idx ? { ...r, value: e.target.value } : r))} />
                <button type="button" className="dp3-chip-remove" title="Hapus info ini"
                        onClick={() => setExtraInfo(rows => rows.filter((_, i) => i !== idx))}>
                  <X size={14} />
                </button>
              </div>
            ))}
            <button type="button" className="dp3-pick-btn secondary tender-add-info"
                    onClick={() => setExtraInfo(rows => [...rows, { label: '', value: '' }])}>
              <Plus size={14} /> Tambah info
            </button>
          </div>

          <Dp3DropZone files={dp3Files} onChange={changeDp3Files} />
          {needReselectDp3 && (
            <p className="field-hint" role="status">
              Dokumen DP3 yang Anda pilih sebelumnya ({dp3Meta.map(m => m.name).join(', ')}) tidak tersimpan
              setelah pindah halaman. Pilih ulang file DP3 bila ingin diekstrak lagi; hasil ekstraksi yang sudah ada tetap tersimpan.
            </p>
          )}

          <button className="primary-btn" onClick={handleExtract} disabled={!canExtract}>
            {extracting ? <><Loader2 size={15} className="spin" /> Mengekstrak Konteks…</> : 'Lanjut →'}
          </button>
          {dp3Files.length === 0 && (
            <span className="field-hint">Tanpa DP3, data HPS, jangka waktu, dan lainnya harus diisi manual.</span>
          )}
        </div>
      )}

      {/* Step 2: Form */}
      {step === 2 && (
        <form className="form-card" onSubmit={handleGenerate}>
          {extractIssues.length > 0 && (
            <details className="tender-issues">
              <summary>{extractIssues.length} catatan dari pembacaan dokumen</summary>
              <ul>{extractIssues.map((m, i) => <li key={i}>{m}</li>)}</ul>
            </details>
          )}

          {/* DP3 Summary Accordion Card */}
          {dp3Summary ? (
            <details className="dp3-summary-card" open>
              <summary className="dp3-summary-header">
                <div className="dp3-summary-title">
                  <FolderOpen size={18} className="dp3-icon" />
                  <span>
                    Dokumen Pendukung (DP3) Terintegrasi ({dp3FilesProcessed.length || 'Berkas'} dokumen)
                  </span>
                </div>
                <button
                  type="button"
                  className="dp3-dismiss-btn"
                  onClick={(e) => {
                    e.preventDefault()
                    e.stopPropagation()
                    handleRemoveDp3()
                  }}
                  title="Hapus konteks DP3 dari Dokumen Tender"
                >
                  <Trash2 size={13} /> Hapus Konteks DP3
                </button>
              </summary>

              <div className="dp3-summary-content">
                {dp3FilesProcessed.length > 0 && (
                  <div className="dp3-files-list">
                    <span className="dp3-sublabel">Berkas terbaca:</span>
                    <div className="dp3-badge-list">
                      {dp3FilesProcessed.map((file, idx) => (
                        <span key={idx} className="dp3-file-badge" title={file.snippet || file.filename}>
                          <FileText size={12} />
                          <span className="dp3-badge-name">{file.filename}</span>
                          <span className="dp3-badge-size">({file.size_kb} KB)</span>
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {dp3FilesSkipped?.length > 0 && (
                  <div className="dp3-skipped-box">
                    <span className="dp3-skipped-title">{dp3FilesSkipped.length} berkas dilewati:</span>
                    <ul className="dp3-skipped-list">
                      {dp3FilesSkipped.map((s, idx) => (
                        <li key={idx}><strong>{s.filename}</strong>: {s.reason}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="dp3-extracted-text">
                  <label className="field-label">Poin Kunci Dokumen Pendukung (DP3) yang Ditemukan AI:</label>
                  <textarea
                    className="field-input field-textarea dp3-textarea"
                    value={dp3Summary}
                    onChange={(e) => handleEditDp3Summary(e.target.value)}
                    rows={6}
                    placeholder="Poin-poin spesifikasi teknis, kualifikasi, atau HSSE dari dokumen DP3..."
                  />
                  <small className="field-hint">
                    Poin ini otomatis dimasukkan ke dalam Lampiran 2A (Kriteria Evaluasi Teknis) dan Pasal 2 (Lingkup Pekerjaan). Anda dapat mengedit teks di atas sesuai kebutuhan.
                  </small>
                </div>
              </div>
            </details>
          ) : savedDp3Summary ? (
            <div className="dp3-dismissed-banner">
              <span>Konteks DP3 telah dinonaktifkan untuk dokumen tender ini.</span>
              <button type="button" className="dp3-restore-btn" onClick={handleRestoreDp3}>
                <RotateCcw size={13} /> Pulihkan Konteks DP3
              </button>
            </div>
          ) : null}

          <div className="form-grid">
            <FieldGroup label="Nama Pengadaan *" status={fieldStatus.nama_pengadaan}>
              <input className="field-input" value={form.nama_pengadaan} onChange={e => setField('nama_pengadaan', e.target.value)} required />
            </FieldGroup>
            <FieldGroup label="Nomor Tender">
              <input className="field-input" value={form.nomor_tender} onChange={e => setField('nomor_tender', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Tanggal Dokumen">
              <input className="field-input" type="date" value={form.tanggal} onChange={e => setField('tanggal', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Risiko CSMS" status={fieldStatus.resiko_csms}>
              <select className="field-input" value={form.resiko_csms} onChange={e => setField('resiko_csms', e.target.value)}>
                <option value="">— Pilih —</option>
                <option value="Tinggi">Tinggi</option>
                <option value="Sedang">Sedang</option>
                <option value="Rendah">Rendah</option>
              </select>
            </FieldGroup>
            <FieldGroup label="Golongan Usaha" status={fieldStatus.golongan_usaha}>
              <select className="field-input" value={form.golongan_usaha} onChange={e => setField('golongan_usaha', e.target.value)}>
                <option value="">— Pilih —</option>
                <option value="Kecil">Kecil</option>
                <option value="Menengah">Menengah</option>
                <option value="Besar">Besar</option>
              </select>
            </FieldGroup>
            <FieldGroup label="HPS Prime Cost (Rp)" status={fieldStatus.prime_cost}>
              <input className="field-input" type="number" value={form.prime_cost} onChange={e => setField('prime_cost', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Total HPS dengan KR (Rp)" status={fieldStatus.total_dengan_kr}>
              <input className="field-input" type="number" value={form.total_dengan_kr} onChange={e => setField('total_dengan_kr', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Jangka Waktu Pelaksanaan (hari kalender)" status={fieldStatus.jangka_waktu_hari}>
              <input className="field-input" type="number" min="0" value={form.jangka_waktu_hari} onChange={e => setField('jangka_waktu_hari', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Masa Pemeliharaan (hari kalender)" hint="Opsional; dikosongkan dengan penanda bila tidak diisi.">
              <input className="field-input" type="number" min="0" value={form.mpa_hari} onChange={e => setField('mpa_hari', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="TKDN Minimal (%)" status={fieldStatus.tkdn_minimal}>
              <input className="field-input" type="number" min="0" max="100" value={form.tkdn_minimal} onChange={e => setField('tkdn_minimal', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Metode Pemenuhan" status={fieldStatus.metode_pemenuhan}>
              <input className="field-input" value={form.metode_pemenuhan} onChange={e => setField('metode_pemenuhan', e.target.value)} placeholder="cth. Tender Terbuka" />
            </FieldGroup>
            <FieldGroup label="Jenis Kontrak" status={fieldStatus.jenis_kontrak}>
              <input className="field-input" value={form.jenis_kontrak} onChange={e => setField('jenis_kontrak', e.target.value)} placeholder="cth. Lump Sum" />
            </FieldGroup>
            <FieldGroup label="Pejabat Procurement – Nama">
              <input className="field-input" value={form.pejabat_procurement_nama} onChange={e => setField('pejabat_procurement_nama', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Pejabat Procurement – Jabatan">
              <input className="field-input" value={form.pejabat_procurement_jabatan} onChange={e => setField('pejabat_procurement_jabatan', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Pejabat Berwenang">
              <input className="field-input" value={form.pejabat_berwenang} onChange={e => setField('pejabat_berwenang', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Pengawas Pekerjaan (Direksi Pekerjaan)">
              <input className="field-input" value={form.pengawas_pekerjaan} onChange={e => setField('pengawas_pekerjaan', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Tanggal Pre-Bid Meeting">
              <input className="field-input" type="date" value={form.prebid_tanggal} onChange={e => setField('prebid_tanggal', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Waktu Pre-Bid">
              <input className="field-input" type="time" value={form.prebid_waktu} onChange={e => setField('prebid_waktu', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Tempat Pre-Bid">
              <input className="field-input" value={form.prebid_tempat} onChange={e => setField('prebid_tempat', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Pemasukan Penawaran – Mulai">
              <input className="field-input" type="datetime-local" value={form.pemasukan_mulai} onChange={e => setField('pemasukan_mulai', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Pemasukan Penawaran – Selesai">
              <input className="field-input" type="datetime-local" value={form.pemasukan_selesai} onChange={e => setField('pemasukan_selesai', e.target.value)} />
            </FieldGroup>
            <FieldGroup label="Nama File Dokumen Tender" hint="Opsional, tanpa ekstensi .docx">
              <input className="field-input" value={form.output_filename} onChange={e => setField('output_filename', e.target.value)} placeholder="Dokumen_Tender_ProyekXYZ" />
            </FieldGroup>
          </div>

          {/* Lingkup pekerjaan untuk Lampiran B Rancangan Kontrak */}
          <div className="tender-section">
            <h2 className="tender-section-title">Lingkup Pekerjaan (Lampiran B Rancangan Kontrak)</h2>
            {lingkupFromPaket ? (
              <>
                <p className="field-hint">
                  Diambil persis dari RKS (sumber: paket RKS, {lingkup.teks.length.toLocaleString('id-ID')} karakter)
                  dan disalin tanpa perubahan. Untuk mengubahnya, revisi RKS.
                </p>
                <details>
                  <summary>Lihat teks lingkup</summary>
                  <pre className="tender-scope-pre">{lingkup.teks}</pre>
                </details>
              </>
            ) : (
              <>
                <p className={`field-hint ${lingkup ? 'tender-computed' : 'tender-missing'}`}>
                  {lingkup
                    ? `Diambil dari ${lingkup.sumber}; periksa terhadap RKS. Teks disalin apa adanya ke Lampiran B.`
                    : 'Lingkup pekerjaan tidak ditemukan. Tempel dari RKS, atau biarkan kosong (Lampiran B diberi penanda).'}
                </p>
                <textarea className="field-input field-textarea" rows={8} value={lingkupTeks}
                          onChange={e => setLingkupTeks(e.target.value)}
                          placeholder="Teks Lingkup Pekerjaan dari RKS…" />
              </>
            )}
          </div>

          <div className="form-actions">
            <button type="button" className="secondary-btn" onClick={() => setStep(1)}>← Kembali</button>
            <button type="submit" className="primary-btn" disabled={generating}>
              {generating ? <><Loader2 size={15} className="spin" /> Membuat Dokumen…</> : 'Generate Dokumen Tender & Rancangan Kontrak'}
            </button>
          </div>
        </form>
      )}

      {/* Step 3: Hasil — dua berkas terpisah */}
      {step === 3 && result && (
        <div className="form-card result-card">
          <div className="result-icon"><CheckCircle size={36} /></div>
          <h2 className="result-title">Dokumen Berhasil Dibuat</h2>
          <div className="tender-results">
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
              <div className="tender-result-card">
                <h3>Rancangan Kontrak</h3>
                <div className="result-warning"><AlertCircle size={14} /> {result.contractError}</div>
                <button type="button" className="secondary-btn" onClick={handleRetryContract} disabled={generating}>
                  {generating ? <><Loader2 size={14} className="spin" /> Memproses…</> : <><RotateCcw size={14} /> Coba lagi</>}
                </button>
              </div>
            )}
          </div>
          <div className="result-actions">
            <button className="secondary-btn" onClick={resetAll}>Buat Dokumen Lain</button>
          </div>
        </div>
      )}
    </div>
  )
}

function ResultFile({ title, file, downloadUrl }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="tender-result-card">
      <h3>{title}</h3>
      <p className="result-filename">{file.filename}</p>
      {file.contract_archive_warning && (
        <div className="result-warning"><AlertCircle size={14} /> {file.contract_archive_warning}</div>
      )}
      {file.missing_fields?.length > 0 && (
        <div className="result-warning">
          <AlertCircle size={14} /> Belum terisi (diberi penanda di dokumen): {file.missing_fields.join(', ')}
        </div>
      )}
      {file.details?.missing_fields?.length > 0 && (
        <div className="result-warning">
          <AlertCircle size={14} /> Belum terisi (diberi penanda di dokumen): {file.details.missing_fields.join(', ')}
        </div>
      )}
      <div className="result-actions">
        <a href={downloadUrl} download className="primary-btn"><Download size={15} /> Unduh DOCX</a>
        <button type="button" className="secondary-btn" onClick={() => setOpen(o => !o)}>
          <Eye size={15} /> {open ? 'Tutup Pratinjau' : 'Pratinjau'}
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
    tenderPackageService.preview(filename, { offset, maxBlocks: PREVIEW_PAGE })
      .then(data => req === reqRef.current && setState(s => ({
        loading: false, more: false, error: null, data,
        blocks: append ? [...s.blocks, ...data.blocks] : data.blocks,
        start: append ? s.start : data.offset,
      })))
      .catch(e => req === reqRef.current && setState(s => ({ ...s, loading: false, more: false, error: getErrorMessage(e, 'Pratinjau gagal dimuat.') })))
  }

  const load = (offset, append) => {
    setState(s => ({ ...s, loading: !append, more: append, error: null }))
    fetchPage(offset, append)
  }

  useEffect(() => {
    fetchPage(0, false)
    return () => { reqRef.current += 1 }
  }, [filename]) // eslint-disable-line react-hooks/exhaustive-deps

  const jump = (index) => {
    if (boxRef.current) boxRef.current.scrollTop = 0
    load(index, false)
  }

  if (state.loading && !state.data) return <p className="field-hint"><Loader2 size={13} className="spin" /> Memuat pratinjau…</p>
  if (state.error && !state.data) return <div className="result-warning"><AlertCircle size={14} /> {state.error}</div>
  const { data, blocks, start = 0 } = state
  const sections = data.sections || []
  const shownEnd = start + blocks.length
  return (
    <>
      {sections.length > 1 && (
        <div className="preview-sections" aria-label="Lompat ke bagian">
          <button type="button" className="preview-section-btn" onClick={() => jump(0)} disabled={state.loading}>Awal</button>
          {sections.map(sec => (
            <button key={`${sec.index}-${sec.title}`} type="button" className="preview-section-btn"
              title={sec.title} onClick={() => jump(sec.index)} disabled={state.loading}>
              {sec.title.length > 28 ? `${sec.title.slice(0, 27)}…` : sec.title}
            </button>
          ))}
        </div>
      )}
      <div className="tender-preview" ref={boxRef}>
        {state.loading && <p className="field-hint"><Loader2 size={13} className="spin" /> Memuat…</p>}
        {blocks.map((b, i) => b.type === 'table' ? (
          <table key={start + i}>
            <tbody>
              {b.rows.map((row, r) => (
                <tr key={r}>{row.map((cell, c) => <td key={c}>{cell}</td>)}</tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p key={start + i} style={{ fontWeight: b.bold ? 700 : 400, textAlign: b.center ? 'center' : 'left', minHeight: '1em' }}>
            {b.text}
          </p>
        ))}
        {data.truncated && (
          <p className="field-hint">
            Menampilkan blok {start + 1}–{shownEnd} dari {data.total_blocks}.
            {data.next_offset != null && (
              <> <button type="button" className="secondary-btn preview-more-btn" disabled={state.more}
                onClick={() => load(data.next_offset, true)}>
                {state.more ? <><Loader2 size={13} className="spin" /> Memuat…</> : 'Muat berikutnya'}
              </button></>
            )}
          </p>
        )}
        {state.error && <div className="result-warning"><AlertCircle size={14} /> {state.error}</div>}
      </div>
    </>
  )
}

function Dp3DropZone({ files, onChange }) {
  const fileInputRef = useRef(null)
  const folderInputRef = useRef(null)

  const handleAddFiles = (newFiles) => {
    if (!newFiles || newFiles.length === 0) return
    const fileArray = Array.from(newFiles)
    onChange(prev => {
      const existingKeys = new Set(prev.map(f => `${f.name}-${f.size}`))
      const uniqueNew = fileArray.filter(f => !existingKeys.has(`${f.name}-${f.size}`))
      return [...prev, ...uniqueNew]
    })
  }

  const handleRemoveFile = (indexToRemove) => {
    onChange(prev => prev.filter((_, idx) => idx !== indexToRemove))
  }

  const handleClearAll = () => {
    onChange([])
  }

  return (
    <div className="dp3-drop-zone">
      <div className="dp3-drop-header">
        <label className="field-label" style={{ marginBottom: 0 }}>
          Dokumen Pendukung Pemilihan Pengadaan (DP3)
        </label>
        {files.length > 0 && (
          <button type="button" className="dp3-clear-btn" onClick={handleClearAll}>
            Hapus Semua ({files.length})
          </button>
        )}
      </div>

      <div
        className="drop-zone dp3-box"
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault()
          if (e.dataTransfer.files) {
            handleAddFiles(e.dataTransfer.files)
          }
        }}
      >
        <input
          ref={fileInputRef}
          type="file"
          style={{ display: 'none' }}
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
          style={{ display: 'none' }}
          webkitdirectory=""
          directory=""
          multiple
          onChange={(e) => {
            handleAddFiles(e.target.files)
            e.target.value = ''
          }}
        />

        <div className="dp3-box-content">
          <FolderPlus size={28} className="dp3-box-icon" />
          <span className="dp3-box-title">Seret banyak file DP3 ke sini, atau tambahkan satu per satu</span>
          <small className="dp3-box-desc">
            PDF, Word, Excel, CSV, TXT, atau arsip ZIP. Klik tombol berulang kali untuk menambah file; file yang sama tidak dobel.
          </small>
          <div className="dp3-action-buttons">
            <button
              type="button"
              className="dp3-pick-btn"
              onClick={() => fileInputRef.current?.click()}
            >
              <Upload size={14} /> {files.length ? 'Tambah File / ZIP' : 'Pilih File / ZIP'}
            </button>
            <button
              type="button"
              className="dp3-pick-btn secondary"
              onClick={() => folderInputRef.current?.click()}
            >
              <FolderOpen size={14} /> Pilih Folder DP3
            </button>
          </div>
        </div>
      </div>

      {files.length > 0 && (
        <div className="dp3-selected-list">
          <div className="dp3-selected-title">
            <span>{files.length} dokumen DP3 dipilih untuk dianalisis:</span>
          </div>
          <div className="dp3-chips">
            {files.map((f, i) => (
              <span key={`${f.name}-${i}`} className="dp3-chip" title={f.name}>
                <FileText size={13} className="dp3-chip-icon" />
                <span className="dp3-chip-name">{f.name}</span>
                <span className="dp3-chip-size">({(f.size / 1024).toFixed(0)} KB)</span>
                <button
                  type="button"
                  className="dp3-chip-remove"
                  onClick={() => handleRemoveFile(i)}
                  title="Hapus file ini"
                >
                  <X size={12} />
                </button>
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
