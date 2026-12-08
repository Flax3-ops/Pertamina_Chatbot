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
  Upload,
  X,
  ChevronDown,
  ChevronRight,
} from 'lucide-react'
import { amendmentService, jobService, getErrorMessage } from '../services/api'
import { useSessionState, readSession, writeSession, removeSession } from '../hooks/useSessionState'
import FieldStatusBadge from '../components/FieldStatusBadge'
import AmandemenRingkasan from '../components/AmandemenRingkasan'
import AmandemenRekap from '../components/AmandemenRekap'
import AmandemenLingkup from '../components/AmandemenLingkup'
import { barisUntukApi, keAngka } from '../components/rekapHitung'
import { AUTO_LEVEL, LEVEL_OPTIONS, JENIS_OPTIONS, WAKTU_MASUKAN, WAKTU_KELUARAN } from '../components/amandemenKonstanta'

// Opsi dropdown kontrak untuk kontrak induk dari luar aplikasi (kontrak-02 §10.3).
const UPLOAD_CONTRACT = '__upload__'
const TEMPLATE_IKN = 'template_ikn'
const MAX_FILES = 10
const MAX_FILE_BYTES = 20 * 1024 * 1024
// Key hasil hitung-waktu (kontrak-02 §9.2) yang mengisi form.
const HITUNG_KEYS = WAKTU_KELUARAN
// Key konteks isi otomatis yang dipetakan satu-satu ke field form (selain dasar_dokumen).
const AUTOFILL_KEYS = [
  'project_name', 'contract_ref', 'contract_date', 'tanggal_amendemen', 'company_rep_name', 'company_rep_title',
  'contractor_name', 'contractor_office', 'contractor_rep_name', 'contractor_rep_title', 'nilai_pekerjaan_baru',
  'tanggal_sp3mk', 'nomor_sp3mk', 'durasi_bulan_pemeliharaan', 'durasi_kontrak_hari', 'lingkup_pekerjaan',
  'tambahan_pekerjaan', 'tanggal_mulai_pekerjaan', 'mpl_awal_hari', 'tambahan_hari', 'masa_pemeliharaan_hari',
  'huruf_awal_dasar', 'mpa_hari', ...HITUNG_KEYS,
]

// Penanda dokumen yang dibutuhkan untuk isi otomatis tetapi belum diunggah.
function BintangBelumUnggah() {
  return (
    <span
      title="Belum diunggah"
      aria-label="belum diunggah"
      className="ml-1 inline-flex h-4 w-4 items-center justify-center rounded-full bg-rose-600 text-[11px] leading-none font-bold text-white"
    >
      *
    </span>
  )
}

function ringkasHalaman(halaman) {
  const nomor = (Array.isArray(halaman) ? halaman : [])
    .flatMap((p) => (Array.isArray(p) ? p : [p]))
    .map(Number)
    .filter((n) => Number.isFinite(n))
    .sort((a, b) => a - b)
  const out = []
  let i = 0
  while (i < nomor.length) {
    let j = i
    while (j + 1 < nomor.length && nomor[j + 1] === nomor[j] + 1) j++
    out.push(i === j ? `${nomor[i]}` : `${nomor[i]}–${nomor[j]}`)
    i = j + 1
  }
  return out.join(', ')
}

function periksaBerkas(berkas) {
  if (berkas.length > MAX_FILES) return `Maksimal ${MAX_FILES} berkas per unggahan (ZIP dihitung 1 berkas).`
  const besar = berkas.find((f) => f.size > MAX_FILE_BYTES)
  if (besar) return `Berkas "${besar.name}" melebihi 20 MB.`
  return ''
}

// Kunci sessionStorage halaman ini (lihat hooks/useSessionState.js).
const PAGE = 'amandemen'
// Generate amandemen adalah satu request panjang (bukan job), jadi tidak bisa dipantau ulang: bila halaman
// ditinggalkan saat berjalan, hasilnya tetap ditulis ke storage begitu respons tiba.
const PENDING_MAX_MS = 3 * 60 * 1000

// Nilai awal kosong: data proyek (nama, kontraktor, nilai, jadwal) tidak boleh berasal dari contoh IKN.
// Template IKN mengisi form dari API (/contract-context/template_ikn).
const DEFAULT_FORM = {
  contract_id: UPLOAD_CONTRACT,
  project_name: '',
  contract_ref: '',
  contract_date: '',
  amendment_level: 'Amendemen I',
  tanggal_amendemen: '',
  company_name: 'PT Pertamina Patra Niaga',
  company_office:
    'Jakarta Selatan dan berkantor pusat di Gedung Wisma Tugu II Lantai 2, Jalan HR. Rasuna Said Kav. C7-9, Kota Administrasi Jakarta Selatan, Provinsi DKI Jakarta',
  company_rep_name: '',
  company_rep_title: '',
  contractor_name: '',
  contractor_office: '',
  contractor_rep_name: '',
  contractor_rep_title: '',
  nilai_pekerjaan_baru: '',
  tanggal_sp3mk: '',
  nomor_sp3mk: '',
  durasi_bulan_pemeliharaan: '',
  tanggal_berlaku_amendemen: '',
  mpp_hari: '',
  mpl_hari: '',
  mpa_hari: '',
  mpl_tanggal: '',
  mpa_tanggal: '',
  durasi_kontrak_hari: '',
  tanggal_akhir_kontrak: '',
  lingkup_pekerjaan: '',
  tambahan_pekerjaan: '',
  dasar_dokumen_text: '',
  jenis_amandemen: [],
  level_auto: false,
  tanggal_mulai_pekerjaan: '',
  mpl_awal_hari: '',
  tambahan_hari: '',
  masa_pemeliharaan_hari: '',
  huruf_awal_dasar: '',
}

// Nilai dari API bisa null/undefined: tampilkan sebagai string kosong.
const orEmpty = (v) => (v === null || v === undefined ? '' : v)
// Angka kosong dikirim sebagai null agar builder memberi placeholder.
const numOrNull = (v) => (v === '' || v === null || v === undefined || Number.isNaN(Number(v)) ? null : Number(v))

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
  // Alur utama = unggah dokumen; template IKN hanya bila dipilih eksplisit (kunci sesi baru agar pilihan lama tidak terbawa).
  const [selectedContractId, setSelectedContractId] = useSessionState(PAGE, 'contractId2', UPLOAD_CONTRACT)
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

  const [form, setForm] = useSessionState(PAGE, 'form2', DEFAULT_FORM)

  // Hasil isi otomatis (status per field, daftar dokumen, issues, info tingkat/jenis). Berkas tidak disimpan di sesi.
  const [fieldStatus, setFieldStatus] = useSessionState(PAGE, 'fieldStatus', {})
  const [autofill, setAutofill] = useSessionState(PAGE, 'autofill', null)
  // Rekap harga Lampiran C (diisi pengguna) dan rincian lingkup B-II (usulan dari isi otomatis, bisa disunting).
  const [rekapBaris, setRekapBaris] = useSessionState(PAGE, 'rekapBaris', [])
  const [persenRisiko, setPersenRisiko] = useSessionState(PAGE, 'persenRisiko', '8')
  const [pembulatanRekap, setPembulatanRekap] = useSessionState(PAGE, 'pembulatanRekap', '')
  const [scopeItems, setScopeItemsState] = useSessionState(PAGE, 'scopeItems', [])
  const [contractFile, setContractFile] = useState(null)
  const [baseFiles, setBaseFiles] = useState([])
  const [useLlm, setUseLlm] = useState(true)
  const [autofilling, setAutofilling] = useState(false)
  const [autofillProgress, setAutofillProgress] = useState(null)
  const [autofillError, setAutofillError] = useState('')
  const [hitungBusy, setHitungBusy] = useState(false)
  const [hitungError, setHitungError] = useState('')
  // Field yang sudah dikonfirmasi pengguna pada daftar "Mohon dicek"; bagian manual (form lengkap) terlipat bawaan.
  const [dikonfirmasi, setDikonfirmasi] = useSessionState(PAGE, 'dikonfirmasi', [])
  const [manualOpen, setManualOpen] = useSessionState(PAGE, 'manualOpen', false)
  // Field yang sudah disentuh pengguna sejak pemuatan terakhir: tidak ditimpa isi otomatis.
  const touchedRef = useRef(new Set())
  // Tanda masukan waktu terakhir yang sudah dihitung (mencegah hitung ulang berulang); undefined = belum diinisialisasi.
  const lastHitungRef = useRef(undefined)
  const hitungRef = useRef(null)

  const setScopeItems = (val) => {
    touchedRef.current.add('scope_items')
    setScopeItemsState(val)
  }

  const setField = (key, val) => {
    touchedRef.current.add(key)
    setForm((f) => ({ ...f, [key]: val }))
  }

  const isTemplate = selectedContractId === TEMPLATE_IKN
  const isUpload = selectedContractId === UPLOAD_CONTRACT
  const jenisDipilih = Array.isArray(form.jenis_amandemen) ? form.jenis_amandemen : []
  const levelInfo = autofill?.level || null
  const badge = (key) => <FieldStatusBadge status={fieldStatus?.[key]} fieldKey={key} />

  const toggleJenis = (value) => {
    touchedRef.current.add('jenis_amandemen')
    setForm((f) => {
      const cur = Array.isArray(f.jenis_amandemen) ? f.jenis_amandemen : []
      const next = cur.includes(value) ? cur.filter((v) => v !== value) : [...cur, value]
      return { ...f, jenis_amandemen: JENIS_OPTIONS.map((o) => o.value).filter((v) => next.includes(v)) }
    })
  }

  const handleLevelChange = (value) => {
    touchedRef.current.add('amendment_level')
    if (value === AUTO_LEVEL && levelInfo?.label) {
      setForm((f) => ({ ...f, amendment_level: levelInfo.label, level_auto: true }))
    } else {
      setForm((f) => ({ ...f, amendment_level: value, level_auto: false }))
    }
  }

  const resetAutofill = () => {
    touchedRef.current = new Set()
    setFieldStatus({})
    setScopeItemsState([])
    setAutofill(null)
    setAutofillError('')
    setHitungError('')
    setDikonfirmasi([])
  }

  const konfirmasi = (keys) => setDikonfirmasi((prev) => [...new Set([...(Array.isArray(prev) ? prev : []), ...keys])])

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
      if (!contractId || contractId === UPLOAD_CONTRACT) return
      setLoadingContext(true)
      setError(null)
      try {
        const res = await amendmentService.getContractContext(contractId)
        const ctx = res.context || {}
        setForm((prev) => ({
          ...prev,
          contract_id: contractId,
          project_name: orEmpty(ctx.project_name),
          contract_ref: orEmpty(ctx.contract_ref),
          contract_date: orEmpty(ctx.contract_date),
          amendment_level: orEmpty(ctx.amendment_level),
          tanggal_amendemen: orEmpty(ctx.tanggal_amendemen),
          company_name: ctx.company_name || prev.company_name,
          company_office: ctx.company_office || prev.company_office,
          company_rep_name: orEmpty(ctx.company_rep_name),
          company_rep_title: orEmpty(ctx.company_rep_title),
          contractor_name: orEmpty(ctx.contractor_name),
          contractor_office: orEmpty(ctx.contractor_office),
          contractor_rep_name: orEmpty(ctx.contractor_rep_name),
          contractor_rep_title: orEmpty(ctx.contractor_rep_title),
          nilai_pekerjaan_baru: orEmpty(ctx.nilai_pekerjaan_baru),
          tanggal_sp3mk: orEmpty(ctx.tanggal_sp3mk),
          nomor_sp3mk: orEmpty(ctx.nomor_sp3mk),
          durasi_bulan_pemeliharaan: orEmpty(ctx.durasi_bulan_pemeliharaan),
          tanggal_berlaku_amendemen: orEmpty(ctx.tanggal_berlaku_amendemen),
          mpp_hari: orEmpty(ctx.mpp_hari),
          mpl_hari: orEmpty(ctx.mpl_hari),
          mpa_hari: orEmpty(ctx.mpa_hari),
          mpl_tanggal: orEmpty(ctx.mpl_tanggal),
          mpa_tanggal: orEmpty(ctx.mpa_tanggal),
          durasi_kontrak_hari: orEmpty(ctx.durasi_kontrak_hari),
          tanggal_akhir_kontrak: orEmpty(ctx.tanggal_akhir_kontrak),
          lingkup_pekerjaan: orEmpty(ctx.lingkup_pekerjaan),
          tambahan_pekerjaan: orEmpty(ctx.tambahan_pekerjaan),
          dasar_dokumen_text: Array.isArray(ctx.dasar_dokumen) ? ctx.dasar_dokumen.join('\n') : '',
          jenis_amandemen: [],
          level_auto: false,
          tanggal_mulai_pekerjaan: orEmpty(ctx.tanggal_mulai_pekerjaan),
          mpl_awal_hari: orEmpty(ctx.mpl_awal_hari),
          tambahan_hari: orEmpty(ctx.tambahan_hari),
          masa_pemeliharaan_hari: orEmpty(ctx.masa_pemeliharaan_hari),
          huruf_awal_dasar: orEmpty(ctx.huruf_awal_dasar),
        }))
        touchedRef.current = new Set()
        setFieldStatus({})
        setAutofill(null)
        setDikonfirmasi([])
      } catch (err) {
        setError(getErrorMessage(err, 'Gagal memuat konteks kontrak acuan.'))
      } finally {
        setLoadingContext(false)
      }
    },
    [setForm, setFieldStatus, setAutofill, setDikonfirmasi]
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

  // Form awal kosong: isi dari kontrak acuan terpilih (template IKN mengisi data resminya lewat API).
  const initialContextLoaded = useRef(false)
  useEffect(() => {
    if (initialContextLoaded.current) return
    initialContextLoaded.current = true
    if (!form.project_name && selectedContractId !== UPLOAD_CONTRACT) {
      Promise.resolve().then(() => loadContractContext(selectedContractId))
    }
  }, [form.project_name, selectedContractId, loadContractContext])

  useEffect(() => {
    if (tab === 'history') {
      Promise.resolve().then(() => loadHistory())
    }
  }, [tab, loadHistory])

  const handleContractChange = (e) => {
    const id = e.target.value
    setSelectedContractId(id)
    setBaseFiles([])
    setContractFile(null)
    if (id === UPLOAD_CONTRACT) {
      // Kontrak induk dari luar aplikasi: form dimulai kosong, diisi lewat "Isi otomatis".
      setForm({ ...DEFAULT_FORM, contract_id: UPLOAD_CONTRACT })
      resetAutofill()
      return
    }
    loadContractContext(id)
  }

  const handleAutofill = async () => {
    if (autofilling) return
    setAutofillError('')
    if (isUpload && !contractFile) {
      setAutofillError('Pilih berkas kontrak induk (DOCX/PDF) terlebih dahulu.')
      return
    }
    if (baseFiles.length === 0) {
      setAutofillError('Unggah minimal satu dokumen dasar amandemen.')
      return
    }
    const semua = [...baseFiles, ...(contractFile ? [contractFile] : [])]
    const salah = periksaBerkas(semua)
    if (salah) {
      setAutofillError(salah)
      return
    }
    const fd = new FormData()
    if (isUpload) fd.append('contract_file', contractFile)
    else fd.append('contract_id', selectedContractId)
    baseFiles.forEach((f) => fd.append('files', f))
    fd.append('use_llm', useLlm ? 'true' : 'false')
    setAutofilling(true)
    setAutofillProgress({ message: 'Mengirim permintaan…', pct: 0 })
    try {
      const res = await jobService.amendmentAutofill(fd, {
        onProgress: (p) => mountedRef.current && setAutofillProgress({ message: p.message, pct: p.pct ?? p.progress ?? 0 }),
      })
      if (!mountedRef.current) return
      terapkanAutofill(res || {})
    } catch (err) {
      if (mountedRef.current) setAutofillError(getErrorMessage(err, 'Gagal mengisi otomatis dari dokumen.'))
    } finally {
      if (mountedRef.current) {
        setAutofilling(false)
        setAutofillProgress(null)
      }
    }
  }

  // Hasil mengisi hanya field yang belum disentuh pengguna dan hanya dengan nilai yang tidak kosong.
  const terapkanAutofill = (res) => {
    const ctx = res.context || {}
    const touched = touchedRef.current
    const level = res.amendment_level || null
    const jenis = res.jenis_amandemen || null
    setDikonfirmasi([])
    lastHitungRef.current = null // paksa hitung-waktu otomatis setelah isi otomatis
    setForm((prev) => {
      const next = { ...prev }
      for (const key of AUTOFILL_KEYS) {
        if (touched.has(key)) continue
        const v = ctx[key]
        if (v === null || v === undefined || v === '') continue
        next[key] = v
      }
      if (!touched.has('dasar_dokumen_text') && Array.isArray(ctx.dasar_dokumen) && ctx.dasar_dokumen.length) {
        next.dasar_dokumen_text = ctx.dasar_dokumen.join('\n')
      }
      if (!touched.has('jenis_amandemen') && Array.isArray(jenis?.nilai)) {
        next.jenis_amandemen = JENIS_OPTIONS.map((o) => o.value).filter((v) => jenis.nilai.includes(v))
      }
      if (!touched.has('amendment_level') && level) {
        if (level.bisa_otomatis && level.label) {
          next.amendment_level = level.label
          next.level_auto = true
        } else {
          // Tidak bisa ditentukan otomatis: pengguna wajib memilih sendiri.
          next.amendment_level = ''
          next.level_auto = false
        }
      }
      return next
    })
    const scopeBaru = Array.isArray(ctx.scope_items) && ctx.scope_items.length ? ctx.scope_items : res.field_status?.scope_items?.value
    if (!touched.has('scope_items') && Array.isArray(scopeBaru) && scopeBaru.length) setScopeItemsState(scopeBaru)
    setFieldStatus((prev) => {
      const next = { ...prev }
      for (const [key, st] of Object.entries(res.field_status || {})) {
        if (!touched.has(key)) next[key] = st
      }
      return next
    })
    setAutofill({
      dokumen: res.dokumen || [],
      issues: res.issues || [],
      peringatan: res.peringatan || null,
      jenis: jenis ? { otomatis: Boolean(jenis.otomatis), sumber: jenis.sumber || null } : null,
      level,
    })
  }

  const handleHitungWaktu = async () => {
    if (hitungBusy) return
    setHitungError('')
    const angka = (v) => (v === '' || v === null || v === undefined ? 0 : Number(v))
    const payload = {
      tanggal_mulai: (form.tanggal_mulai_pekerjaan || '').trim(),
      mpl_awal_hari: angka(form.mpl_awal_hari),
      tambahan_hari: angka(form.tambahan_hari),
      mpa_hari: angka(form.mpa_hari),
      masa_pemeliharaan_hari: angka(form.masa_pemeliharaan_hari),
      durasi_kontrak_hari: angka(form.durasi_kontrak_hari),
    }
    if (!payload.tanggal_mulai) {
      setHitungError('Isi tanggal mulai pekerjaan terlebih dahulu.')
      return
    }
    setHitungBusy(true)
    try {
      const res = await amendmentService.hitungWaktu(payload)
      if (!mountedRef.current) return
      const baru = {}
      const status = {}
      for (const key of HITUNG_KEYS) {
        if (res?.[key] === null || res?.[key] === undefined) continue
        baru[key] = res[key]
        status[key] = {
          label: key,
          status: 'dihitung',
          value: res[key],
          metode: 'dihitung',
          perlu_dicek: true,
          source: null,
          catatan: 'dihitung dari masukan waktu',
        }
        touchedRef.current.add(key)
      }
      setForm((f) => ({ ...f, ...baru }))
      // Status konflik dari dokumen dipertahankan agar pengguna tetap melihat pilihan alternatifnya.
      setFieldStatus((prev) => {
        const next = { ...prev }
        for (const [key, st] of Object.entries(status)) {
          if (prev?.[key]?.status !== 'konflik') next[key] = st
        }
        return next
      })
    } catch (err) {
      if (mountedRef.current) setHitungError(getErrorMessage(err, 'Gagal menghitung ulang tanggal.'))
    } finally {
      if (mountedRef.current) setHitungBusy(false)
    }
  }

  // Hitung otomatis (tanpa tombol) bila masukan waktu inti lengkap; ulang saat masukan berubah.
  useEffect(() => {
    hitungRef.current = handleHitungWaktu
  })
  const waktuSig = WAKTU_MASUKAN.map((k) => String(form[k] ?? '')).join('|')
  const waktuLengkap = Boolean(
    String(form.tanggal_mulai_pekerjaan ?? '').trim() &&
      String(form.mpl_awal_hari ?? '') !== '' &&
      String(form.mpa_hari ?? '') !== ''
  )
  useEffect(() => {
    if (!autofill || isTemplate) return undefined
    if (lastHitungRef.current === undefined) {
      lastHitungRef.current = waktuSig // sesi dipulihkan: jangan hitung ulang tanpa perubahan
      return undefined
    }
    if (!waktuLengkap || lastHitungRef.current === waktuSig) return undefined
    const t = setTimeout(() => {
      lastHitungRef.current = waktuSig
      hitungRef.current?.()
    }, 600)
    return () => clearTimeout(t)
  }, [autofill, isTemplate, waktuLengkap, waktuSig])

  const pilihBerkasDasar = (e) => {
    const dipilih = Array.from(e.target.files || [])
    e.target.value = ''
    if (dipilih.length === 0) return
    const gabung = [...baseFiles, ...dipilih.filter((f) => !baseFiles.some((b) => b.name === f.name && b.size === f.size))]
    const salah = periksaBerkas([...gabung, ...(contractFile ? [contractFile] : [])])
    if (salah) {
      setAutofillError(salah)
      return
    }
    setAutofillError('')
    setBaseFiles(gabung)
  }

  const pilihKontrakInduk = (e) => {
    const f = e.target.files?.[0] || null
    e.target.value = ''
    if (!f) return
    if (!/\.(docx|pdf)$/i.test(f.name)) {
      setAutofillError('Kontrak induk harus DOCX atau PDF.')
      return
    }
    const salah = periksaBerkas([...baseFiles, f])
    if (salah) {
      setAutofillError(salah)
      return
    }
    setAutofillError('')
    setContractFile(f)
  }

  const isValidNumber = (val) =>
    val !== '' && val !== null && val !== undefined && !Number.isNaN(Number(val)) && Number(val) >= 0

  const formComplete = Boolean(
    form.amendment_level?.trim() &&
      form.project_name?.trim() &&
      form.contract_ref?.trim() &&
      form.contract_date?.trim() &&
      form.contractor_name?.trim() &&
      // Nilai baru wajib untuk jenis nilai (dan template IKN); amandemen waktu saja tidak memerlukannya.
      (!(isTemplate || jenisDipilih.includes('nilai')) || isValidNumber(form.nilai_pekerjaan_baru)) &&
      isValidNumber(form.mpp_hari) &&
      isValidNumber(form.mpl_hari) &&
      isValidNumber(form.mpa_hari) &&
      // Template IKN tetap berjalan seperti semula; selain itu minimal satu jenis amandemen wajib.
      (isTemplate || jenisDipilih.length > 0)
  )
  const tampilkanNilaiWarning = !isTemplate && jenisDipilih.includes('nilai')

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
        contract_id: isUpload ? null : selectedContractId,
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
        nilai_pekerjaan_baru: numOrNull(form.nilai_pekerjaan_baru),
        tanggal_sp3mk: (form.tanggal_sp3mk || '').trim(),
        nomor_sp3mk: (form.nomor_sp3mk || '').trim(),
        durasi_bulan_pemeliharaan: numOrNull(form.durasi_bulan_pemeliharaan),
        tanggal_berlaku_amendemen: (form.tanggal_berlaku_amendemen || '').trim(),
        mpp_hari: numOrNull(form.mpp_hari),
        mpl_hari: numOrNull(form.mpl_hari),
        mpa_hari: numOrNull(form.mpa_hari),
        mpl_tanggal: (form.mpl_tanggal || '').trim(),
        mpa_tanggal: (form.mpa_tanggal || '').trim(),
        durasi_kontrak_hari: numOrNull(form.durasi_kontrak_hari),
        tanggal_akhir_kontrak: (form.tanggal_akhir_kontrak || '').trim(),
        lingkup_pekerjaan: (form.lingkup_pekerjaan || '').trim(),
        tambahan_pekerjaan: form.tambahan_pekerjaan?.trim() || null,
        dasar_dokumen: dasarList,
        jenis_amandemen: isTemplate ? [] : jenisDipilih,
        tanggal_mulai_pekerjaan: (form.tanggal_mulai_pekerjaan || '').trim() || null,
        mpl_awal_hari: numOrNull(form.mpl_awal_hari),
        tambahan_hari: numOrNull(form.tambahan_hari),
        masa_pemeliharaan_hari: numOrNull(form.masa_pemeliharaan_hari),
        huruf_awal_dasar: (form.huruf_awal_dasar || '').trim() || null,
        rekap_harga: !isTemplate && jenisDipilih.includes('nilai') && barisUntukApi(rekapBaris).length ? barisUntukApi(rekapBaris) : null,
        persen_risiko: keAngka(persenRisiko) ?? 8,
        pembulatan_rekap: keAngka(pembulatanRekap),
        scope_items: !isTemplate && jenisDipilih.includes('lingkup') && scopeItems.length ? scopeItems : null,
        field_status: !isTemplate && Object.keys(fieldStatus || {}).length ? fieldStatus : null,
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

  // Form lengkap (bagian 2-5): tampil langsung untuk template IKN, terlipat sebagai "Isi manual tanpa dokumen" selain itu.
  const manualForm = (
    <div className="space-y-6">
            <hr className="border-slate-100" />

            {/* Section 2: Pokok Kontrak & Para Pihak */}
            <div>
              <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-blue-700">
                <FileText className="h-4 w-4" />
                2. Pokok-Pokok Kontrak & Identitas Para Pihak
              </h2>
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {!isTemplate && (
                  <fieldset className="sm:col-span-2">
                    <legend className="mb-1.5 text-sm font-semibold text-slate-700 dark:text-slate-200">
                      Jenis Amandemen <span className="text-rose-600 dark:text-rose-400">*</span>
                    </legend>
                    <div className="flex flex-wrap gap-4">
                      {JENIS_OPTIONS.map((o) => (
                        <label key={o.value} className="inline-flex items-center gap-2 text-sm">
                          <input
                            type="checkbox"
                            name="jenis_amandemen"
                            checked={jenisDipilih.includes(o.value)}
                            onChange={() => toggleJenis(o.value)}
                          />
                          {o.label}
                        </label>
                      ))}
                    </div>
                    {autofill?.jenis?.otomatis && (
                      <p className="mt-1.5 text-xs text-slate-500">
                        Terisi otomatis
                        {autofill.jenis.sumber?.filename
                          ? ` dari ${autofill.jenis.sumber.filename}${autofill.jenis.sumber.halaman ? ` hal. ${autofill.jenis.sumber.halaman}` : ''}`
                          : ''}
                        , mohon dicek.
                      </p>
                    )}
                    {autofill?.jenis && !autofill.jenis.otomatis && jenisDipilih.length === 0 && (
                      <p className="mt-1.5 text-xs font-medium text-amber-600 dark:text-amber-400">
                        Jenis tidak dapat ditentukan dari dokumen; pilih minimal satu jenis.
                      </p>
                    )}
                    {jenisDipilih.length === 0 && (
                      <p className="mt-1.5 text-xs font-medium text-amber-600 dark:text-amber-400">
                        Pilih minimal satu jenis amandemen.
                      </p>
                    )}
                  </fieldset>
                )}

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
                    value={levelInfo && form.level_auto && levelInfo.bisa_otomatis ? AUTO_LEVEL : form.amendment_level}
                    onChange={(e) => handleLevelChange(e.target.value)}
                    className="input-field"
                  >
                    {levelInfo && (
                      <option value={AUTO_LEVEL} disabled={!levelInfo.bisa_otomatis || !levelInfo.label}>
                        {levelInfo.bisa_otomatis && levelInfo.label
                          ? `Otomatis — ${levelInfo.label}${levelInfo.sumber ? ` (${levelInfo.sumber})` : ''}`
                          : 'Otomatis — tidak dapat ditentukan, pilih manual'}
                      </option>
                    )}
                    {!form.amendment_level && <option value="">Pilih tingkat…</option>}
                    {form.amendment_level && !LEVEL_OPTIONS.includes(form.amendment_level) && (
                      <option value={form.amendment_level}>{form.amendment_level}</option>
                    )}
                    {LEVEL_OPTIONS.map((lv) => (
                      <option key={lv} value={lv}>
                        {lv}
                      </option>
                    ))}
                  </select>
                  {badge('amendment_level')}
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
  {badge('contract_ref')}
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
  {badge('contract_date')}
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
  {badge('tanggal_amendemen')}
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
  {badge('project_name')}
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
  {badge('company_rep_name')}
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
  {badge('company_rep_title')}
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
  {badge('contractor_name')}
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
  {badge('contractor_rep_name')}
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
                    Nilai Pekerjaan Baru (Rp){' '}
                    {(isTemplate || jenisDipilih.includes('nilai')) && <span className="text-rose-600 dark:text-rose-400">*</span>}
                  </label>
                  <input
                    id="amd-nilai"
                    name="nilai_pekerjaan_baru"
                    type="number"
                    min="0"
                    step="100000"
                    value={form.nilai_pekerjaan_baru}
                    onChange={(e) => setField('nilai_pekerjaan_baru', e.target.value)}
                    required={isTemplate || jenisDipilih.includes('nilai')}
                    className="input-field"
                  />
  {badge('nilai_pekerjaan_baru')}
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
  {badge('tanggal_berlaku_amendemen')}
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
  {badge('mpp_hari')}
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
  {badge('mpl_hari')}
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
  {badge('mpa_hari')}
                </div>
              </div>

              {!isTemplate && (
                <div className="mt-4 rounded-xl border border-slate-200 p-4 dark:border-slate-800">
                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div>
                      <label htmlFor="amd-mulai" className="mb-1.5 block text-sm font-semibold text-slate-700">
                        Tanggal Mulai Pekerjaan
                      </label>
                      <input
                        id="amd-mulai"
                        name="tanggal_mulai_pekerjaan"
                        value={form.tanggal_mulai_pekerjaan ?? ''}
                        onChange={(e) => setField('tanggal_mulai_pekerjaan', e.target.value)}
                        placeholder="cth. 03 Desember 2024"
                        className="input-field"
                      />
  {badge('tanggal_mulai_pekerjaan')}
                    </div>
                    <div>
                      <label htmlFor="amd-mpl-awal" className="mb-1.5 block text-sm font-semibold text-slate-700">
                        MPL Awal (Hari)
                      </label>
                      <input
                        id="amd-mpl-awal"
                        name="mpl_awal_hari"
                        type="number"
                        min="0"
                        value={form.mpl_awal_hari ?? ''}
                        onChange={(e) => setField('mpl_awal_hari', e.target.value)}
                        className="input-field"
                      />
  {badge('mpl_awal_hari')}
                    </div>
                    <div>
                      <label htmlFor="amd-tambah-hari" className="mb-1.5 block text-sm font-semibold text-slate-700">
                        Tambahan Hari
                      </label>
                      <input
                        id="amd-tambah-hari"
                        name="tambahan_hari"
                        type="number"
                        min="0"
                        value={form.tambahan_hari ?? ''}
                        onChange={(e) => setField('tambahan_hari', e.target.value)}
                        className="input-field"
                      />
  {badge('tambahan_hari')}
                    </div>
                    <div>
                      <label htmlFor="amd-mp-hari" className="mb-1.5 block text-sm font-semibold text-slate-700">
                        Masa Pemeliharaan (Hari)
                      </label>
                      <input
                        id="amd-mp-hari"
                        name="masa_pemeliharaan_hari"
                        type="number"
                        min="0"
                        value={form.masa_pemeliharaan_hari ?? ''}
                        onChange={(e) => setField('masa_pemeliharaan_hari', e.target.value)}
                        className="input-field"
                      />
  {badge('masa_pemeliharaan_hari')}
                    </div>
                    <div>
                      <label htmlFor="amd-durasi-kontrak" className="mb-1.5 block text-sm font-semibold text-slate-700">
                        Masa Berlaku Kontrak setelah MPP dan MP (Hari)
                      </label>
                      <input
                        id="amd-durasi-kontrak"
                        name="durasi_kontrak_hari"
                        type="number"
                        min="0"
                        value={form.durasi_kontrak_hari ?? ''}
                        onChange={(e) => setField('durasi_kontrak_hari', e.target.value)}
                        className="input-field"
                      />
  {badge('durasi_kontrak_hari')}
                    </div>
                  </div>
                  <div className="mt-3 flex flex-wrap items-center gap-3">
                    <button
                      type="button"
                      onClick={handleHitungWaktu}
                      disabled={hitungBusy}
                      className="inline-flex items-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-4 py-2 text-sm font-semibold text-blue-700 transition-colors hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-sky-300 dark:hover:bg-slate-700"
                    >
                      {hitungBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
                      Hitung ulang tanggal
                    </button>
                    <span className="text-xs text-slate-500">
                      Mengisi MPL, MPP, tanggal MPL/MPA, tanggal berlaku, dan tanggal akhir kontrak.
                    </span>
                  </div>
                  {hitungError && (
                    <p role="alert" className="mt-2 text-xs font-medium text-rose-600 dark:text-rose-400">
                      {hitungError}
                    </p>
                  )}
                </div>
              )}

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
  {badge('mpl_tanggal')}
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
  {badge('mpa_tanggal')}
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
  {badge('tanggal_akhir_kontrak')}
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
  {badge('nomor_sp3mk')}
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
  {badge('tanggal_sp3mk')}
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
  {badge('lingkup_pekerjaan')}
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
  {badge('tambahan_pekerjaan')}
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
  {badge('dasar_dokumen')}
                <p className="mt-1.5 text-xs text-slate-500">
                  Daftar surat penawaran kontraktor, notulen war room, risalah rapat pembahasan, dan
                  berita acara klarifikasi/negosiasi.
                </p>
              </div>
            </div>
    </div>
  )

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
          noValidate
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
                <option value={UPLOAD_CONTRACT}>Unggah kontrak induk (DOCX/PDF)</option>
              </select>
              <p className="mt-1.5 text-xs text-slate-500">
                Pilih kontrak dari gudang kontrak atau gunakan template resmi bawaan (DPPU
                Nusantara IKN).
              </p>
            </div>

            {isUpload && (
              <div className="mt-4">
                <label htmlFor="amd-contract-file" className="mb-1.5 block text-sm font-semibold text-slate-700">
                  Berkas Kontrak Induk (DOCX/PDF) {!contractFile && <BintangBelumUnggah />}
                </label>
                <input
                  id="amd-contract-file"
                  type="file"
                  accept=".docx,.pdf"
                  onChange={pilihKontrakInduk}
                  disabled={autofilling}
                  className="input-field"
                />
                {contractFile && (
                  <p className="mt-1.5 text-xs text-slate-500">
                    Terpilih: <strong className="text-slate-800 dark:text-slate-200">{contractFile.name}</strong>
                  </p>
                )}
              </div>
            )}

            {!isTemplate && (
              <div className="mt-4 rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/50">
                <h3 className="flex items-center gap-2 text-sm font-bold text-slate-800 dark:text-slate-100">
                  <Upload className="h-4 w-4" />
                  Dokumen dasar amandemen {baseFiles.length === 0 && <BintangBelumUnggah />}
                </h3>
                <p className="mt-1 text-xs text-slate-500">
                  Dokumen ini membuat isian terisi otomatis, jadi Anda hanya perlu melengkapi yang kurang. Unggah nota dinas, notulen, atau berita acara (PDF/DOCX, boleh ZIP). Maksimal {MAX_FILES} berkas, 20 MB
                  per berkas; ZIP dihitung 1 berkas.
                </p>
                <input
                  id="amd-base-files"
                  type="file"
                  multiple
                  accept=".pdf,.docx,.xlsx,.txt,.zip"
                  onChange={pilihBerkasDasar}
                  disabled={autofilling}
                  className="input-field mt-3"
                />
                {baseFiles.length > 0 && (
                  <ul className="mt-2 space-y-1 text-xs text-slate-700 dark:text-slate-200">
                    {baseFiles.map((f, i) => (
                      <li key={`${f.name}-${i}`} className="flex items-center justify-between gap-2">
                        <span className="truncate">{f.name}</span>
                        <button
                          type="button"
                          aria-label={`Hapus ${f.name}`}
                          disabled={autofilling}
                          onClick={() => setBaseFiles((list) => list.filter((_, idx) => idx !== i))}
                          className="shrink-0 text-slate-400 hover:text-rose-600"
                        >
                          <X className="h-3.5 w-3.5" />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                <label className="mt-3 flex items-center gap-2 text-xs">
                  <input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} disabled={autofilling} />
                  Lengkapi dengan AI (hasil AI ditandai dan perlu dicek)
                </label>
                <div className="mt-3 flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    onClick={handleAutofill}
                    disabled={autofilling || generating || loadingContext}
                    className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    {autofilling ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                    Isi otomatis
                  </button>
                  {autofilling && autofillProgress && (
                    <span role="status" className="text-xs text-slate-500">
                      {autofillProgress.message}
                      {autofillProgress.pct ? ` (${Math.round(autofillProgress.pct)}%)` : ''}
                    </span>
                  )}
                </div>
                {autofillError && (
                  <p role="alert" className="mt-2 text-xs font-medium text-rose-600 dark:text-rose-400">
                    {autofillError}
                  </p>
                )}

                {autofill && (
                  <div className="mt-4 space-y-3 text-xs">
                    {autofill.dokumen.length > 0 && (
                      <ul className="space-y-1 text-slate-700 dark:text-slate-200">
                        {autofill.dokumen.map((d, i) => {
                          const scan = ringkasHalaman(d.halaman_scan)
                          return (
                            <li key={`${d.filename}-${i}`}>
                              <span className="font-semibold">{d.filename}</span>
                              {d.peran ? ` (${String(d.peran).replace(/_/g, ' ')})` : ''}
                              {d.terbaca === false ? `, tidak terbaca${d.skip_reason ? `: ${d.skip_reason}` : ''}` : ''}
                              {scan && (
                                <span className="ml-1 font-medium text-amber-600 dark:text-amber-400">
                                  halaman {scan} scan, perlu dibaca manual
                                </span>
                              )}
                            </li>
                          )
                        })}
                      </ul>
                    )}
                    {autofill.issues.length > 0 && (
                      <ul className="list-disc space-y-0.5 pl-5 text-amber-700 dark:text-amber-300">
                        {autofill.issues.map((m, i) => (
                          <li key={i}>{m}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>

          {isTemplate ? (
            manualForm
          ) : (
            <>
              <hr className="border-slate-100" />
              {autofill && (
                <div>
                  <h2 className="mb-3 flex items-center gap-2 text-sm font-bold text-blue-700">
                    <FileText className="h-4 w-4" />
                    2. Tinjau Hasil Isi Otomatis
                  </h2>
                  <AmandemenRingkasan
                    form={form}
                    fieldStatus={fieldStatus}
                    autofill={autofill}
                    jenisDipilih={jenisDipilih}
                    levelInfo={levelInfo}
                    onField={setField}
                    onToggleJenis={toggleJenis}
                    onLevelChange={handleLevelChange}
                    dikonfirmasi={Array.isArray(dikonfirmasi) ? dikonfirmasi : []}
                    onKonfirmasi={konfirmasi}
                    hitungBusy={hitungBusy}
                    hitungError={hitungError}
                  />
                </div>
              )}
              <div className="rounded-xl border border-slate-200 dark:border-slate-800">
                <button
                  type="button"
                  onClick={() => setManualOpen((v) => !v)}
                  aria-expanded={manualOpen}
                  className="flex w-full items-center gap-2 px-4 py-3 text-left text-sm font-semibold text-slate-700 dark:text-slate-200"
                >
                  {manualOpen ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
                  Isi manual tanpa dokumen
                  <span className="ml-auto text-xs font-normal text-slate-500 dark:text-slate-400">
                    {manualOpen ? 'sembunyikan' : 'tampilkan semua kolom'}
                  </span>
                </button>
                {manualOpen && <div className="border-t border-slate-100 p-4 dark:border-slate-800 [&>div>hr:first-child]:hidden">{manualForm}</div>}
              </div>
            </>
          )}

          {!isTemplate && jenisDipilih.includes('nilai') && (
            <AmandemenRekap
              baris={rekapBaris}
              onBaris={setRekapBaris}
              persenRisiko={persenRisiko}
              onPersenRisiko={setPersenRisiko}
              pembulatan={pembulatanRekap}
              onPembulatan={setPembulatanRekap}
              nilaiBaru={form.nilai_pekerjaan_baru}
            />
          )}

          {!isTemplate && jenisDipilih.includes('lingkup') && (
            <AmandemenLingkup items={scopeItems} onItems={setScopeItems} status={fieldStatus?.scope_items} />
          )}

          <div>
            {tampilkanNilaiWarning && autofill?.peringatan && (
              <div
                role="alert"
                className="mb-3 flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{autofill.peringatan}</span>
              </div>
            )}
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
                {!isTemplate && !autofill && ' Unggah dokumen lalu klik Isi otomatis, atau isi manual di bagian bawah.'}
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
            {result.peringatan && (
              <p
                role="alert"
                className="mt-3 max-w-lg rounded-xl border border-rose-300 bg-rose-50 px-4 py-2 text-sm font-semibold text-rose-700 dark:border-rose-500/40 dark:bg-rose-500/10 dark:text-rose-300"
              >
                {result.peringatan}
              </p>
            )}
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
