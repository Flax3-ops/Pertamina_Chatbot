import { useState, useEffect, useCallback, useRef } from 'react'
import {
  FilePen,
  AlertCircle,
  CheckCircle2,
  Download,
  Loader2,
  Calendar,
  DollarSign,
  Clock,
  FileText,
  History,
  Sparkles,
  Layers,
  RefreshCw,
  FileCheck2,
  RotateCcw,
} from 'lucide-react'
import { amendmentService, getErrorMessage } from '../services/api'
import { useSessionState, readSession, writeSession, removeSession } from '../hooks/useSessionState'

// Kunci sessionStorage halaman ini (lihat hooks/useSessionState.js).
const PAGE = 'amandemen'
// Generate amandemen adalah satu request panjang (bukan job), jadi tidak bisa dipantau ulang: bila halaman
// ditinggalkan saat berjalan, hasilnya tetap ditulis ke storage begitu respons tiba.
const PENDING_MAX_MS = 3 * 60 * 1000

const DEFAULT_FORM = {
  contract_id: 'template_ikn',
  project_name: 'Pembangunan DPPU Nusantara Ibu Kota Negara (IKN) – Penajam Paser Utara',
  contract_ref: 'SP-068/PND900000/2024-S0',
  contract_date: '25 April 2024',
  amendment_level: 'Amendemen II',
  tanggal_amendemen: '',
  company_name: 'PT Pertamina Patra Niaga',
  company_office:
    'Jakarta Selatan dan berkantor pusat di Gedung Wisma Tugu II Lantai 2, Jalan HR. Rasuna Said Kav. C7-9, Kota Administrasi Jakarta Selatan, Provinsi DKI Jakarta',
  company_rep_name: 'Riki Madyanto',
  company_rep_title: 'Sr. Manager Opt. & Maint. Kalimantan',
  contractor_name: 'PT PGAS Solution',
  contractor_office: 'Jakarta Pusat dan berkantor pusat di Jakarta',
  contractor_rep_name: 'Heru Indriatno',
  contractor_rep_title: 'Direktur Teknik dan Pengembangan',
  nilai_pekerjaan_baru: 28642900000,
  tanggal_sp3mk: '14 Maret 2024',
  nomor_sp3mk: 'SP3MK-007/PND900000/2024-S0',
  durasi_bulan_pemeliharaan: 6,
  tanggal_berlaku_amendemen: '04 September 2025',
  mpp_hari: 839,
  mpl_hari: 749,
  mpa_hari: 90,
  mpl_tanggal: '01 April 2026',
  mpa_tanggal: '30 Juni 2026',
  durasi_kontrak_hari: 180,
  tanggal_akhir_kontrak: '25 Juni 2027',
  lingkup_pekerjaan:
    '2. Pekerjaan yang harus dilaksanakan oleh KONTRAKTOR adalah Pembangunan DPPU Nusantara Ibu Kota Negara (IKN) – Penajam Paser Utara dengan ruang lingkup sebagaimana diuraikan dalam Lampiran B-I AMENDEMEN II.',
  tambahan_pekerjaan:
    '3. Pekerjaan yang harus dilaksanakan oleh KONTRAKTOR Pengadaan 1 (Satu) Unit Pompa PMK Kap. 3000 GPM di IT Balikpapan dengan ruang lingkup sebagaimana diuraikan dalam Lampiran B KONTRAK dengan penambahan terdapat dalam Lampiran B-I AMENDEMEN II.',
  dasar_dokumen_text: [
    'Surat KONTRAKTOR kepada PERUSAHAAN No.10150.S/DPPU-IKN/PGAS/XI/2025 tanggal 21 November 2025 perihal Revisi Penawaran Harga dan Waktu pada Pembangunan DPPU Nusantara Ibu Kota Negara (IKN) – Penajam Paser Utara;',
    'Notulen Rapat No.NR-794/PND95C000/2025-S5 tanggal 13 Oktober 2025 perihal War Room dan Pembahasan Pengajuan Amendemen Pekerjaan Pembangunan DPPU Ibu Kota Nusantara (IKN) Penajam Paser Utara;',
    'Notulen Rapat No.NR-950/PND95C000/2025-S5 tanggal 18 November 2025 perihal Pembahasan Pengajuan Amendemen Pekerjaan Pembangunan DPPU Ibu Kota Nusantara (IKN) Penajam Paser Utara;',
    'Berita Acara Klarifikasi dan Negosiasi Amendemen Waktu dan Biaya No.951/PND95C000/2025-S5 tanggal 02 Desember 2025.',
  ].join('\n'),
}

function formatRupiah(val) {
  const num = Number(val) || 0
  return 'Rp ' + num.toLocaleString('id-ID')
}

export default function AmandemenPage() {
  const mountedRef = useRef(true)
  useEffect(() => {
    mountedRef.current = true
    return () => {
      mountedRef.current = false
    }
  }, [])

  const [tab, setTab] = useSessionState(PAGE, 'tab', 'generate') // 'generate' | 'history'
  const [contracts, setContracts] = useState([])
  const [selectedContractId, setSelectedContractId] = useSessionState(PAGE, 'contractId', 'template_ikn')
  const [loadingContracts, setLoadingContracts] = useState(false)
  const [loadingContext, setLoadingContext] = useState(false)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useSessionState(PAGE, 'result', null)
  // Request generate yang ditinggalkan saat berjalan (tidak dapat dilanjutkan; hasil ditulis ke storage saat tiba).
  const [pendingSince] = useState(() => {
    const t = readSession(PAGE, 'pending', 0)
    return Date.now() - t < PENDING_MAX_MS && t ? t : 0
  })
  const [pendingDismissed, setPendingDismissed] = useState(false)
  const [historyList, setHistoryList] = useState([])
  const [loadingHistory, setLoadingHistory] = useState(false)

  const [form, setForm] = useSessionState(PAGE, 'form', DEFAULT_FORM)

  const setField = (key, val) => setForm((f) => ({ ...f, [key]: val }))

  // 1. Load available contracts on mount
  const loadContracts = useCallback(async () => {
    setLoadingContracts(true)
    try {
      const res = await amendmentService.listContracts()
      const list = res.contracts || []
      setContracts(list)
      if (list.length > 0 && !selectedContractId) {
        setSelectedContractId(list[0].id)
      }
    } catch {
      // Keep default template fallback
    } finally {
      setLoadingContracts(false)
    }
  }, [selectedContractId, setSelectedContractId])

  // 2. Load context when a contract is selected
  const loadContractContext = useCallback(
    async (contractId) => {
      if (!contractId) return
      setLoadingContext(true)
      setError(null)
      try {
        const res = await amendmentService.getContractContext(contractId)
        const ctx = res.context || {}
        setForm((prev) => ({
          ...prev,
          contract_id: contractId,
          project_name: ctx.project_name || prev.project_name,
          contract_ref: ctx.contract_ref || prev.contract_ref,
          contract_date: ctx.contract_date || prev.contract_date,
          amendment_level: ctx.amendment_level || prev.amendment_level,
          tanggal_amendemen: ctx.tanggal_amendemen || prev.tanggal_amendemen,
          company_name: ctx.company_name || prev.company_name,
          company_office: ctx.company_office || prev.company_office,
          company_rep_name: ctx.company_rep_name || prev.company_rep_name,
          company_rep_title: ctx.company_rep_title || prev.company_rep_title,
          contractor_name: ctx.contractor_name || prev.contractor_name,
          contractor_office: ctx.contractor_office || prev.contractor_office,
          contractor_rep_name: ctx.contractor_rep_name || prev.contractor_rep_name,
          contractor_rep_title: ctx.contractor_rep_title || prev.contractor_rep_title,
          nilai_pekerjaan_baru: ctx.nilai_pekerjaan_baru || prev.nilai_pekerjaan_baru,
          tanggal_sp3mk: ctx.tanggal_sp3mk || prev.tanggal_sp3mk,
          nomor_sp3mk: ctx.nomor_sp3mk || prev.nomor_sp3mk,
          durasi_bulan_pemeliharaan: ctx.durasi_bulan_pemeliharaan || prev.durasi_bulan_pemeliharaan,
          tanggal_berlaku_amendemen: ctx.tanggal_berlaku_amendemen || prev.tanggal_berlaku_amendemen,
          mpp_hari: ctx.mpp_hari || prev.mpp_hari,
          mpl_hari: ctx.mpl_hari || prev.mpl_hari,
          mpa_hari: ctx.mpa_hari || prev.mpa_hari,
          mpl_tanggal: ctx.mpl_tanggal || prev.mpl_tanggal,
          mpa_tanggal: ctx.mpa_tanggal || prev.mpa_tanggal,
          durasi_kontrak_hari: ctx.durasi_kontrak_hari || prev.durasi_kontrak_hari,
          tanggal_akhir_kontrak: ctx.tanggal_akhir_kontrak || prev.tanggal_akhir_kontrak,
          lingkup_pekerjaan:
            ctx.lingkup_pekerjaan ?? (contractId === 'template_ikn' ? DEFAULT_FORM.lingkup_pekerjaan : ''),
          tambahan_pekerjaan:
            ctx.tambahan_pekerjaan ?? (contractId === 'template_ikn' ? DEFAULT_FORM.tambahan_pekerjaan : ''),
          dasar_dokumen_text: Array.isArray(ctx.dasar_dokumen)
            ? ctx.dasar_dokumen.join('\n')
            : contractId === 'template_ikn'
              ? prev.dasar_dokumen_text
              : '',
        }))
      } catch (err) {
        setError(getErrorMessage(err, 'Gagal memuat konteks kontrak acuan.'))
      } finally {
        setLoadingContext(false)
      }
    },
    [setForm]
  )

  // 3. Load history
  const loadHistory = useCallback(async () => {
    setLoadingHistory(true)
    try {
      const res = await amendmentService.listHistory()
      setHistoryList(res.amendments || [])
    } catch {
      setHistoryList([])
    } finally {
      setLoadingHistory(false)
    }
  }, [])

  useEffect(() => {
    Promise.resolve().then(() => loadContracts())
  }, [loadContracts])

  useEffect(() => {
    if (tab === 'history') {
      Promise.resolve().then(() => loadHistory())
    }
  }, [tab, loadHistory])

  const handleContractChange = (e) => {
    const id = e.target.value
    setSelectedContractId(id)
    loadContractContext(id)
  }

  const isValidNumber = (val) =>
    val !== '' && val !== null && val !== undefined && !Number.isNaN(Number(val)) && Number(val) >= 0

  const formComplete = Boolean(
    form.amendment_level?.trim() &&
      form.project_name?.trim() &&
      form.contract_ref?.trim() &&
      form.contract_date?.trim() &&
      form.contractor_name?.trim() &&
      isValidNumber(form.nilai_pekerjaan_baru) &&
      isValidNumber(form.mpp_hari) &&
      isValidNumber(form.mpl_hari) &&
      isValidNumber(form.mpa_hari)
  )

  // Handle Generate Submission
  const handleGenerate = async (e) => {
    e.preventDefault()
    if (generating || !formComplete) return

    setError(null)
    setResult(null)
    setGenerating(true)
    setPendingDismissed(true)
    writeSession(PAGE, 'pending', Date.now())

    try {
      const dasarList = (form.dasar_dokumen_text || '')
        .split('\n')
        .map((l) => l.trim())
        .filter(Boolean)

      const payload = {
        contract_id: selectedContractId,
        project_name: form.project_name.trim(),
        contract_ref: form.contract_ref.trim(),
        contract_date: form.contract_date.trim(),
        amendment_level: form.amendment_level.trim(),
        tanggal_amendemen: (form.tanggal_amendemen || '').trim(),
        company_name: (form.company_name || '').trim(),
        company_office: (form.company_office || '').trim(),
        company_rep_name: (form.company_rep_name || '').trim(),
        company_rep_title: (form.company_rep_title || '').trim(),
        contractor_name: form.contractor_name.trim(),
        contractor_office: (form.contractor_office || '').trim(),
        contractor_rep_name: (form.contractor_rep_name || '').trim(),
        contractor_rep_title: (form.contractor_rep_title || '').trim(),
        nilai_pekerjaan_baru: Number(form.nilai_pekerjaan_baru) || 0,
        tanggal_sp3mk: (form.tanggal_sp3mk || '').trim(),
        nomor_sp3mk: (form.nomor_sp3mk || '').trim(),
        durasi_bulan_pemeliharaan: Number(form.durasi_bulan_pemeliharaan) || 6,
        tanggal_berlaku_amendemen: (form.tanggal_berlaku_amendemen || '').trim(),
        mpp_hari: Number(form.mpp_hari) || 839,
        mpl_hari: Number(form.mpl_hari) || 749,
        mpa_hari: Number(form.mpa_hari) || 90,
        mpl_tanggal: (form.mpl_tanggal || '').trim(),
        mpa_tanggal: (form.mpa_tanggal || '').trim(),
        durasi_kontrak_hari: Number(form.durasi_kontrak_hari) || 180,
        tanggal_akhir_kontrak: (form.tanggal_akhir_kontrak || '').trim(),
        lingkup_pekerjaan: (form.lingkup_pekerjaan || '').trim(),
        tambahan_pekerjaan: form.tambahan_pekerjaan?.trim() || null,
        dasar_dokumen: dasarList,
      }

      const res = await amendmentService.generate(payload)
      removeSession(PAGE, 'pending')
      // Halaman sudah ditinggalkan: jangan setState, simpan hasil agar tampil saat kembali.
      if (mountedRef.current) setResult(res)
      else writeSession(PAGE, 'result', res)
    } catch (err) {
      removeSession(PAGE, 'pending')
      if (mountedRef.current) setError(getErrorMessage(err, 'Gagal menyusun dokumen amandemen kontrak.'))
    } finally {
      if (mountedRef.current) setGenerating(false)
    }
  }

  return (
    <div className="mx-auto w-full max-w-5xl px-4 pt-6 pb-20 sm:px-6 lg:pt-8">
      {/* Blue Hero Page Header */}
      <div className="hero-blue-banner relative mb-6 overflow-hidden rounded-2xl p-5 text-white sm:p-6">
        <div className="hero-grid-overlay pointer-events-none absolute inset-0 opacity-50" />
        <div className="relative z-10 flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/15 text-white ring-1 ring-white/25 backdrop-blur-xs">
            <FilePen className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
              Generate Dokumen Amandemen Kontrak
            </h1>
            <p className="mt-1 text-sm text-blue-100">
              Susun paket pokok-pokok amandemen kontrak resmi standar Pertamina lengkap dengan
              Lampiran B-I, C-I, D-II, G-II & Lembar Pembatas.
            </p>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div className="mb-5 flex gap-1.5 border-b border-slate-200 dark:border-slate-800">
        <button
          type="button"
          onClick={() => setTab('generate')}
          className={[
            'inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors',
            tab === 'generate'
              ? 'border-blue-600 text-blue-600 dark:border-sky-400 dark:text-sky-400'
              : 'border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200',
          ].join(' ')}
        >
          <Sparkles className="h-4 w-4" />
          Buat Amandemen
        </button>
        <button
          type="button"
          onClick={() => setTab('history')}
          className={[
            'inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors',
            tab === 'history'
              ? 'border-blue-600 text-blue-600 dark:border-sky-400 dark:text-sky-400'
              : 'border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200',
          ].join(' ')}
        >
          <History className="h-4 w-4" />
          Riwayat Dokumen
          {historyList.length > 0 && (
            <span className="rounded-full bg-blue-50 px-2 py-0.5 text-xs font-bold text-blue-700 dark:bg-blue-500/20 dark:text-sky-300">
              {historyList.length}
            </span>
          )}
        </button>
      </div>

      {pendingSince > 0 && !pendingDismissed && !result && (
        <div
          role="status"
          className="mb-4 flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>
            Penyusunan amandemen sebelumnya belum selesai saat Anda meninggalkan halaman ini dan tidak dapat
            dipantau ulang. Periksa tab Riwayat Dokumen beberapa saat lagi; bila tidak muncul, tekan Generate kembali.
          </span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mb-4 flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* TAB 1: FORM GENERATOR */}
      {tab === 'generate' && !result && (
        <form
          onSubmit={handleGenerate}
          className="surface-card space-y-6 p-5 sm:p-6 [&_hr]:border-slate-100 dark:[&_hr]:border-slate-800 [&_h2]:text-blue-700 dark:[&_h2]:text-sky-400 [&_label]:text-slate-700 dark:[&_label]:text-slate-200 [&_p]:text-slate-500 dark:[&_p]:text-slate-400"
        >
          {/* Section 1: Kontrak Acuan */}
          <div>
            <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-blue-700">
              <Layers className="h-4 w-4" />
              1. Kontrak Induk Acuan
            </h2>
            <div>
              <label
                htmlFor="amd-contract"
                className="mb-1.5 block text-sm font-semibold text-slate-700"
              >
                Pilih Kontrak Induk <span className="text-rose-600 dark:text-rose-400">*</span>
              </label>
              <select
                id="amd-contract"
                name="contract_id"
                value={selectedContractId}
                onChange={handleContractChange}
                disabled={loadingContracts || loadingContext || generating}
                className="input-field"
              >
                {contracts.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.is_default_template ? '[Template Resmi] ' : ''}
                    {c.project_name} ({c.contract_ref || c.id})
                  </option>
                ))}
              </select>
              <p className="mt-1.5 text-xs text-slate-500">
                Pilih kontrak dari gudang kontrak atau gunakan template resmi bawaan (DPPU
                Nusantara IKN).
              </p>
            </div>
          </div>

          <hr className="border-slate-100" />

          {/* Section 2: Pokok Kontrak & Para Pihak */}
          <div>
            <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-blue-700">
              <FileText className="h-4 w-4" />
              2. Pokok-Pokok Kontrak & Identitas Para Pihak
            </h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="amd-level"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Tingkat Amendemen <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <select
                  id="amd-level"
                  name="amendment_level"
                  value={form.amendment_level}
                  onChange={(e) => setField('amendment_level', e.target.value)}
                  className="input-field"
                >
                  <option value="Amendemen I">Amendemen I</option>
                  <option value="Amendemen II">Amendemen II</option>
                  <option value="Amendemen III">Amendemen III</option>
                  <option value="Amendemen IV">Amendemen IV</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="amd-ref"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Nomor Referensi Kontrak Induk <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <input
                  id="amd-ref"
                  name="contract_ref"
                  value={form.contract_ref}
                  onChange={(e) => setField('contract_ref', e.target.value)}
                  placeholder="cth. SP-068/PND900000/2024-S0"
                  required
                  className="input-field"
                />
              </div>

              <div>
                <label
                  htmlFor="amd-date"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Tanggal Kontrak Induk <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <input
                  id="amd-date"
                  name="contract_date"
                  value={form.contract_date}
                  onChange={(e) => setField('contract_date', e.target.value)}
                  placeholder="cth. 25 April 2024"
                  required
                  className="input-field"
                />
              </div>

              <div>
                <label
                  htmlFor="amd-sign-date"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Tanggal Amandemen Ditandatangani
                </label>
                <input
                  id="amd-sign-date"
                  name="tanggal_amendemen"
                  value={form.tanggal_amendemen}
                  onChange={(e) => setField('tanggal_amendemen', e.target.value)}
                  placeholder="cth. 02 Desember 2025 (kosongkan untuk hari ini)"
                  className="input-field"
                />
              </div>

              <div className="sm:col-span-2">
                <label
                  htmlFor="amd-project"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Nama Pekerjaan / Proyek <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <input
                  id="amd-project"
                  name="project_name"
                  value={form.project_name}
                  onChange={(e) => setField('project_name', e.target.value)}
                  placeholder="Nama lengkap pekerjaan proyek"
                  required
                  className="input-field"
                />
              </div>

              <div>
                <label
                  htmlFor="amd-comp-rep"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Pejabat Perusahaan (Pertamina)
                </label>
                <input
                  id="amd-comp-rep"
                  name="company_rep_name"
                  value={form.company_rep_name}
                  onChange={(e) => setField('company_rep_name', e.target.value)}
                  placeholder="Nama pejabat berwenang"
                  className="input-field"
                />
              </div>

              <div>
                <label
                  htmlFor="amd-comp-title"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Jabatan Pejabat Perusahaan
                </label>
                <input
                  id="amd-comp-title"
                  name="company_rep_title"
                  value={form.company_rep_title}
                  onChange={(e) => setField('company_rep_title', e.target.value)}
                  placeholder="Jabatan"
                  className="input-field"
                />
              </div>

              <div>
                <label
                  htmlFor="amd-contractor"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Nama Kontraktor <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <input
                  id="amd-contractor"
                  name="contractor_name"
                  value={form.contractor_name}
                  onChange={(e) => setField('contractor_name', e.target.value)}
                  placeholder="Nama PT Kontraktor"
                  required
                  className="input-field"
                />
              </div>

              <div>
                <label
                  htmlFor="amd-contractor-rep"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Pejabat Kontraktor
                </label>
                <input
                  id="amd-contractor-rep"
                  name="contractor_rep_name"
                  value={form.contractor_rep_name}
                  onChange={(e) => setField('contractor_rep_name', e.target.value)}
                  placeholder="Nama direktur / pejabat kontraktor"
                  className="input-field"
                />
              </div>
            </div>
          </div>

          <hr className="border-slate-100" />

          {/* Section 3: Harga Kontrak (Lampiran C-I) */}
          <div>
            <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-blue-700">
              <DollarSign className="h-4 w-4" />
              3. Harga Kontrak & Ketentuan Pembayaran (Lampiran C-I)
            </h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="amd-nilai"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Nilai Pekerjaan Baru (Rp) <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <input
                  id="amd-nilai"
                  name="nilai_pekerjaan_baru"
                  type="number"
                  min="0"
                  step="100000"
                  value={form.nilai_pekerjaan_baru}
                  onChange={(e) => setField('nilai_pekerjaan_baru', e.target.value)}
                  required
                  className="input-field"
                />
                <p className="mt-1.5 text-xs text-slate-500">
                  Format:{' '}
                  <strong className="text-slate-800 dark:text-slate-200">
                    {formatRupiah(form.nilai_pekerjaan_baru)}
                  </strong>{' '}
                  (belum PPN)
                </p>
              </div>

              <div>
                <label
                  htmlFor="amd-berlaku"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Tanggal Mulai Berlaku Amendemen
                </label>
                <input
                  id="amd-berlaku"
                  name="tanggal_berlaku_amendemen"
                  value={form.tanggal_berlaku_amendemen}
                  onChange={(e) => setField('tanggal_berlaku_amendemen', e.target.value)}
                  placeholder="cth. 04 September 2025"
                  className="input-field"
                />
              </div>
            </div>
          </div>

          <hr className="border-slate-100" />

          {/* Section 4: Waktu Pelaksanaan (Lampiran D-II) */}
          <div>
            <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-blue-700">
              <Clock className="h-4 w-4" />
              4. Jangka Waktu & Jadwal Pelaksanaan (Lampiran D-II)
            </h2>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label htmlFor="amd-mpp" className="mb-1.5 block text-sm font-semibold text-slate-700">
                  Masa Penyelesaian Pekerjaan (MPP) Hari <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <input
                  id="amd-mpp"
                  name="mpp_hari"
                  type="number"
                  value={form.mpp_hari}
                  onChange={(e) => setField('mpp_hari', e.target.value)}
                  required
                  className="input-field"
                />
              </div>
              <div>
                <label htmlFor="amd-mpl" className="mb-1.5 block text-sm font-semibold text-slate-700">
                  Masa Penyelesaian Lingkup (MPL) Hari <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <input
                  id="amd-mpl"
                  name="mpl_hari"
                  type="number"
                  value={form.mpl_hari}
                  onChange={(e) => setField('mpl_hari', e.target.value)}
                  required
                  className="input-field"
                />
              </div>
              <div>
                <label htmlFor="amd-mpa" className="mb-1.5 block text-sm font-semibold text-slate-700">
                  Masa Penyelesaian Adm (MPA) Hari <span className="text-rose-600 dark:text-rose-400">*</span>
                </label>
                <input
                  id="amd-mpa"
                  name="mpa_hari"
                  type="number"
                  value={form.mpa_hari}
                  onChange={(e) => setField('mpa_hari', e.target.value)}
                  required
                  className="input-field"
                />
              </div>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="amd-mpl-tgl"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Target Tanggal Selesai MPL
                </label>
                <input
                  id="amd-mpl-tgl"
                  name="mpl_tanggal"
                  value={form.mpl_tanggal}
                  onChange={(e) => setField('mpl_tanggal', e.target.value)}
                  placeholder="cth. 01 April 2026"
                  className="input-field"
                />
              </div>
              <div>
                <label
                  htmlFor="amd-mpa-tgl"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Target Tanggal Selesai MPA
                </label>
                <input
                  id="amd-mpa-tgl"
                  name="mpa_tanggal"
                  value={form.mpa_tanggal}
                  onChange={(e) => setField('mpa_tanggal', e.target.value)}
                  placeholder="cth. 30 Juni 2026"
                  className="input-field"
                />
              </div>
              <div>
                <label
                  htmlFor="amd-akhir"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Tanggal Akhir Jangka Waktu Kontrak
                </label>
                <input
                  id="amd-akhir"
                  name="tanggal_akhir_kontrak"
                  value={form.tanggal_akhir_kontrak}
                  onChange={(e) => setField('tanggal_akhir_kontrak', e.target.value)}
                  placeholder="cth. 25 Juni 2027"
                  className="input-field"
                />
              </div>
              <div>
                <label
                  htmlFor="amd-sp3mk-no"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Nomor SP3MK
                </label>
                <input
                  id="amd-sp3mk-no"
                  name="nomor_sp3mk"
                  value={form.nomor_sp3mk}
                  onChange={(e) => setField('nomor_sp3mk', e.target.value)}
                  placeholder="SP3MK-007/PND900000/2024-S0"
                  className="input-field"
                />
              </div>
              <div className="sm:col-span-2">
                <label
                  htmlFor="amd-sp3mk-tgl"
                  className="mb-1.5 block text-sm font-semibold text-slate-700"
                >
                  Tanggal SP3MK
                </label>
                <input
                  id="amd-sp3mk-tgl"
                  name="tanggal_sp3mk"
                  value={form.tanggal_sp3mk}
                  onChange={(e) => setField('tanggal_sp3mk', e.target.value)}
                  placeholder="14 Maret 2024"
                  className="input-field"
                />
              </div>
            </div>
          </div>

          <hr className="border-slate-100" />

          {/* Section 5: Dokumen Acuan & Lingkup (Lampiran G-II & B-I) */}
          <div className="space-y-4">
            <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-blue-700">
              <Calendar className="h-4 w-4" />
              5. Dokumen Pengadaan & Negosiasi (Lampiran G-II & B-I)
            </h2>

            <div>
              <label
                htmlFor="amd-lingkup"
                className="mb-1.5 block text-sm font-semibold text-slate-700"
              >
                Klausul Lingkup Pekerjaan Utama
              </label>
              <textarea
                id="amd-lingkup"
                name="lingkup_pekerjaan"
                rows={3}
                value={form.lingkup_pekerjaan}
                onChange={(e) => setField('lingkup_pekerjaan', e.target.value)}
                className="input-field"
              />
              <p className="mt-1.5 text-xs text-slate-500">
                Klausul ruang lingkup pekerjaan utama pada Pokok-Pokok Kontrak / Lampiran B-I.
              </p>
            </div>

            <div>
              <label
                htmlFor="amd-tambahan"
                className="mb-1.5 block text-sm font-semibold text-slate-700"
              >
                Tambahan / Perubahan Lingkup Pekerjaan (Opsional)
              </label>
              <textarea
                id="amd-tambahan"
                name="tambahan_pekerjaan"
                rows={3}
                value={form.tambahan_pekerjaan}
                onChange={(e) => setField('tambahan_pekerjaan', e.target.value)}
                placeholder="Kosongkan jika tidak ada penambahan lingkup pekerjaan"
                className="input-field"
              />
              <p className="mt-1.5 text-xs text-slate-500">
                Kosongkan jika tidak ada penambahan ruang lingkup pekerjaan.
              </p>
            </div>

            <div>
              <label
                htmlFor="amd-dasar"
                className="mb-1.5 block text-sm font-semibold text-slate-700"
              >
                Dasar Dokumen Perubahan (Satu per baris)
              </label>
              <textarea
                id="amd-dasar"
                name="dasar_dokumen_text"
                rows={4}
                value={form.dasar_dokumen_text}
                onChange={(e) => setField('dasar_dokumen_text', e.target.value)}
                className="input-field"
              />
              <p className="mt-1.5 text-xs text-slate-500">
                Daftar surat penawaran kontraktor, notulen war room, risalah rapat pembahasan, dan
                berita acara klarifikasi/negosiasi.
              </p>
            </div>
          </div>

          <div>
            <button
              type="submit"
              disabled={generating || !formComplete}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-5 py-3 text-sm font-semibold text-white shadow-sm shadow-blue-600/20 transition-all hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 disabled:shadow-none dark:disabled:bg-slate-800 dark:disabled:text-slate-500"
            >
              {generating ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Menyusun Dokumen & Lampiran Resmi…
                </>
              ) : (
                <>
                  <FileCheck2 className="h-4 w-4" />
                  Generate Dokumen Amandemen
                </>
              )}
            </button>
            {!formComplete && (
              <p className="mt-2 text-xs font-medium text-amber-600 dark:text-amber-400">
                Lengkapi seluruh kolom wajib bertanda * dengan nilai yang valid sebelum menyusun dokumen.
              </p>
            )}
          </div>
        </form>
      )}

      {/* TAB 1: RESULT CARD */}
      {tab === 'generate' && result && (
        <div className="surface-card space-y-6 p-6">
          <div className="flex flex-col items-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400 dark:ring-emerald-500/30">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white">
              Dokumen Amandemen Berhasil Disusun!
            </h2>
            <p className="mt-1 break-all font-mono text-xs text-blue-600 dark:text-sky-400">
              {result.filename}
            </p>
            <p className="mt-2 max-w-lg text-sm text-slate-500 dark:text-slate-400">
              Paket amandemen kontrak lengkap telah digenerate sesuai standar format resmi Pertamina Patra Niaga.
            </p>
          </div>

          <div className="mx-auto max-w-xl rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/50">
            <div className="mb-2.5 text-xs font-bold tracking-wide text-slate-500 uppercase dark:text-slate-400">
              Lampiran Resmi Termasuk:
            </div>
            <ul className="space-y-2 text-sm text-slate-700 dark:text-slate-200">
              {(
                result.annexes || [
                  'Pokok-Pokok Kontrak (3 Halaman & Tabel Tanda Tangan)',
                  'Lampiran B-I (Lingkup Pekerjaan Persiapan, Sipil, Mekanikal, Elektrikal, HSE)',
                  'Lampiran C-I (Tabel Rekapitulasi Harga 15 Baris & Margin 8%)',
                  'Lampiran D-II (Jadwal Pelaksanaan MPP, MPL, MPA & SP3MK)',
                  'Lampiran G-II (Dokumen Pengadaan & Berita Acara Negosiasi)',
                  'Lembar Pembatas Resmi (LAMPIRAN AMENDEMEN)',
                ]
              ).map((annex, idx) => (
                <li key={idx} className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
                  <span>{annex}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-3">
            <a
              href={amendmentService.downloadUrl(result.filename)}
              download={result.filename}
              className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700"
            >
              <Download className="h-4 w-4" />
              Unduh File DOCX
            </a>
            <button
              type="button"
              onClick={() => setResult(null)}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <RotateCcw className="h-4 w-4" />
              Buat Amandemen Baru
            </button>
          </div>
        </div>
      )}

      {/* TAB 2: HISTORY TABLE */}
      {tab === 'history' && (
        <div className="surface-card p-5 sm:p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900 dark:text-white">
              <History className="h-4 w-4 text-blue-600 dark:text-sky-400" />
              Gudang Dokumen Amandemen Tersimpan
            </h2>
            <button
              type="button"
              onClick={loadHistory}
              disabled={loadingHistory}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingHistory ? 'animate-spin' : ''}`} />
              Segarkan
            </button>
          </div>

          {loadingHistory ? (
            <div className="flex flex-col items-center justify-center py-12 text-center text-sm text-slate-500 dark:text-slate-400">
              <Loader2 className="mb-2 h-6 w-6 animate-spin text-blue-600 dark:text-sky-400" />
              <p>Memuat riwayat dokumen amandemen…</p>
            </div>
          ) : historyList.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-12 text-center">
              <p className="text-sm text-slate-500 dark:text-slate-400">
                Belum ada dokumen amandemen yang tersimpan di sistem.
              </p>
              <button
                type="button"
                onClick={() => setTab('generate')}
                className="mt-4 inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700"
              >
                <Sparkles className="h-4 w-4" />
                Buat Dokumen Sekarang
              </button>
            </div>
          ) : (
            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
              <table className="w-full min-w-[700px] border-collapse text-left text-sm">
                <thead className="bg-slate-50 text-xs font-bold tracking-wide text-slate-500 uppercase dark:bg-slate-900/80 dark:text-slate-300">
                  <tr className="border-b border-slate-200 dark:border-slate-800">
                    <th className="w-32 px-4 py-3 whitespace-nowrap">Tingkat</th>
                    <th className="px-4 py-3">Nama Pekerjaan</th>
                    <th className="w-60 px-4 py-3">File Dokumen</th>
                    <th className="w-32 px-4 py-3 whitespace-nowrap">Tanggal Dibuat</th>
                    <th className="w-28 px-4 py-3 text-right whitespace-nowrap">Aksi</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800/80 dark:bg-transparent">
                  {historyList.map((item) => (
                    <tr
                      key={item.id}
                      className="transition-colors hover:bg-blue-50/40 dark:hover:bg-slate-800/50"
                    >
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <span className="inline-flex rounded-full bg-blue-50 px-2.5 py-0.5 text-xs font-semibold text-blue-700 ring-1 ring-blue-200 dark:bg-blue-500/15 dark:text-sky-300 dark:ring-blue-500/30">
                          {item.amendment_level}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 font-medium text-slate-800 dark:text-slate-100">
                        <div className="line-clamp-2 leading-snug">{item.project_name}</div>
                      </td>
                      <td className="max-w-[240px] px-4 py-3.5">
                        <code
                          title={item.amendment_filename}
                          className="block truncate rounded-md bg-slate-100 px-2 py-1 text-xs text-slate-700 dark:bg-slate-900/90 dark:text-sky-200 dark:ring-1 dark:ring-slate-800"
                        >
                          {item.amendment_filename}
                        </code>
                      </td>
                      <td className="px-4 py-3.5 text-xs whitespace-nowrap text-slate-500 dark:text-slate-400">
                        {item.created_at
                          ? new Date(item.created_at).toLocaleDateString('id-ID', {
                              day: '2-digit',
                              month: 'short',
                              year: 'numeric',
                            })
                          : '-'}
                      </td>
                      <td className="px-4 py-3.5 text-right whitespace-nowrap">
                        <a
                          href={amendmentService.downloadUrl(item.amendment_filename)}
                          download={item.amendment_filename}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-blue-200 bg-blue-50 px-3 py-1.5 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-600 hover:text-white dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:border-blue-500 dark:hover:bg-blue-600"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Unduh
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  )
}
