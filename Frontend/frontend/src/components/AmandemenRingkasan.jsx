import { useState } from 'react'
import { CheckCheck, Check, ChevronDown, ChevronRight, Loader2, Pencil, AlertCircle } from 'lucide-react'
import FieldStatusBadge from './FieldStatusBadge'
import { AUTO_LEVEL, LEVEL_OPTIONS, JENIS_OPTIONS, WAKTU_MASUKAN, WAKTU_KELUARAN } from './amandemenKonstanta'

// Ringkasan hasil "Isi otomatis" halaman Amandemen: hanya kolom yang butuh tindakan yang terbuka.
// Semua nilai tetap hidup di state halaman (form), jadi payload generate tidak berubah.

const FIELDS = {
  contract_ref: { label: 'Nomor Referensi Kontrak Induk', wajib: true, ph: 'cth. SP-068/PND900000/2024-S0' },
  contract_date: { label: 'Tanggal Kontrak Induk', wajib: true, ph: 'cth. 25 April 2024' },
  project_name: { label: 'Nama Pekerjaan / Proyek', wajib: true },
  contractor_name: { label: 'Nama Kontraktor', wajib: true },
  // wajib hanya untuk jenis nilai (dihitung di komponen); tidak pernah diisi AI
  nilai_pekerjaan_baru: { label: 'Nilai Pekerjaan Baru (Rp, belum PPN)', type: 'number' },
  tanggal_amendemen: { label: 'Tanggal Amandemen Ditandatangani', ph: 'Kosongkan untuk hari ini' },
  company_rep_name: { label: 'Pejabat Perusahaan (Pertamina)' },
  company_rep_title: { label: 'Jabatan Pejabat Perusahaan' },
  contractor_rep_name: { label: 'Pejabat Kontraktor' },
  nomor_sp3mk: { label: 'Nomor SP3MK' },
  tanggal_sp3mk: { label: 'Tanggal SP3MK' },
  lingkup_pekerjaan: { label: 'Klausul Lingkup Pekerjaan Utama', type: 'textarea' },
  tambahan_pekerjaan: { label: 'Tambahan / Perubahan Lingkup Pekerjaan', type: 'textarea' },
  dasar_dokumen_text: { label: 'Dasar Dokumen Perubahan (satu per baris)', type: 'textarea', statusKey: 'dasar_dokumen' },
  tanggal_mulai_pekerjaan: { label: 'Tanggal Mulai Pekerjaan', ph: 'cth. 03 Desember 2024' },
  mpl_awal_hari: { label: 'MPL Awal (Hari)', type: 'number' },
  tambahan_hari: { label: 'Tambahan Hari (isi 0 bila tidak ada)', type: 'number' },
  mpa_hari: { label: 'Masa Penyelesaian Adm (MPA) Hari', type: 'number', wajib: true },
  masa_pemeliharaan_hari: { label: 'Masa Pemeliharaan (Hari)', type: 'number' },
  durasi_kontrak_hari: { label: 'Masa Berlaku Kontrak setelah MPP dan MP (Hari)', type: 'number' },
  mpl_hari: { label: 'Masa Penyelesaian Lingkup (MPL) Hari', type: 'number', wajib: true },
  mpp_hari: { label: 'Masa Penyelesaian Pekerjaan (MPP) Hari', type: 'number', wajib: true },
  mpl_tanggal: { label: 'Target Tanggal Selesai MPL' },
  mpa_tanggal: { label: 'Target Tanggal Selesai MPA' },
  tanggal_berlaku_amendemen: { label: 'Tanggal Mulai Berlaku Amendemen' },
  tanggal_akhir_kontrak: { label: 'Tanggal Akhir Jangka Waktu Kontrak' },
}
// Urutan field non-waktu (di luar tingkat/jenis) yang dikelola ringkasan ini.
const FIELD_UMUM = [
  'contract_ref', 'contract_date', 'project_name', 'contractor_name', 'nilai_pekerjaan_baru', 'tanggal_amendemen',
  'company_rep_name', 'company_rep_title', 'contractor_rep_name', 'nomor_sp3mk', 'tanggal_sp3mk',
  'lingkup_pekerjaan', 'tambahan_pekerjaan', 'dasar_dokumen_text',
]
const KOSONG_STATUS = new Set(['tidak ditemukan', 'tidak_ditemukan', 'perlu_diisi'])

const isEmpty = (v) => v === null || v === undefined || (typeof v === 'string' && v.trim() === '') || (Array.isArray(v) && v.length === 0)
const toInput = (v) => (Array.isArray(v) ? v.join('\n') : v === null || v === undefined ? '' : String(v))
const tampil = (v) => {
  const t = toInput(v).replace(/\s*\n\s*/g, '; ')
  if (!t) return '-'
  return t.length > 140 ? `${t.slice(0, 140)}…` : t
}
const angka = (v) => (v === '' || v === null || v === undefined || Number.isNaN(Number(v)) ? null : Number(v))
const sumberKonflik = (s) => (s?.filename ? `${s.filename}${s.halaman ? ` hal. ${s.halaman}` : ''}` : '')

function Lipat({ judul, jumlah, terbuka, onToggle, children, hint }) {
  return (
    <div className="rounded-xl border border-slate-200 dark:border-slate-800">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={terbuka}
        className="flex w-full items-center gap-2 px-4 py-3 text-left text-sm font-semibold text-slate-700 dark:text-slate-200"
      >
        {terbuka ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        <span>
          {judul} ({jumlah})
        </span>
        <span className="ml-auto text-xs font-normal text-slate-500 dark:text-slate-400">{terbuka ? 'sembunyikan' : hint}</span>
      </button>
      {terbuka && <div className="border-t border-slate-100 p-4 dark:border-slate-800">{children}</div>}
    </div>
  )
}

function Kolom({ k, form, onField, status, tanpaBadge = false, wajibNilai = false, children }) {
  const def = FIELDS[k]
  const wajib = k === 'nilai_pekerjaan_baru' ? wajibNilai : Boolean(def.wajib)
  const id = `rk-${k}`
  const nilai = toInput(form[k])
  const common = {
    id,
    name: k,
    value: nilai,
    onChange: (e) => onField(k, e.target.value),
    placeholder: def.ph,
    className: 'input-field',
  }
  return (
    <div className={def.type === 'textarea' ? 'sm:col-span-2' : ''}>
      <label htmlFor={id} className="mb-1.5 block text-sm font-semibold">
        {def.label} {wajib && <span className="text-rose-600 dark:text-rose-400">*</span>}
      </label>
      {def.type === 'textarea' ? (
        <textarea rows={3} {...common} />
      ) : (
        <input type={def.type === 'number' ? 'number' : 'text'} min={def.type === 'number' ? '0' : undefined} {...common} />
      )}
      {!tanpaBadge && <FieldStatusBadge status={status} fieldKey={k} />}
      {children}
    </div>
  )
}

export default function AmandemenRingkasan({
  form,
  fieldStatus,
  autofill,
  jenisDipilih,
  levelInfo,
  onField,
  onToggleJenis,
  onLevelChange,
  dikonfirmasi,
  onKonfirmasi,
  hitungBusy,
  hitungError,
}) {
  const [ubahBaris, setUbahBaris] = useState([])
  const [bukaTerisi, setBukaTerisi] = useState(false)
  const [bukaOpsional, setBukaOpsional] = useState(false)
  const [ubahTingkat, setUbahTingkat] = useState(false)
  const [ubahWaktu, setUbahWaktu] = useState(false)

  const konf = new Set(dikonfirmasi)
  const stat = (k) => fieldStatus?.[FIELDS[k]?.statusKey || k]
  const kosongSt = (st) => KOSONG_STATUS.has(st?.status)
  const perluCek = (st) => Boolean(st?.perlu_dicek) && (st.status === 'ditemukan' || st.status === 'dihitung')

  const nilaiWajib = Array.isArray(jenisDipilih) && jenisDipilih.includes('nilai')

  // Klasifikasi per field: butuh tindakan, perlu dicek, terisi, atau opsional yang tidak ditemukan.
  const need = []
  const cek = []
  const terisi = []
  const opsional = []
  for (const k of FIELD_UMUM) {
    const st = stat(k)
    const wajib = k === 'nilai_pekerjaan_baru' ? nilaiWajib : Boolean(FIELDS[k].wajib)
    if (st?.status === 'konflik') need.push(k)
    else if (kosongSt(st) || !st) (wajib ? need : opsional).push(k)
    else if (perluCek(st) && !konf.has(k) && !isEmpty(form[k])) cek.push(k)
    else terisi.push(k)
  }
  for (const k of WAKTU_MASUKAN) {
    const st = stat(k)
    if (st?.status === 'konflik' || kosongSt(st)) need.push(k)
    else if (perluCek(st) && !konf.has(k) && !isEmpty(form[k])) cek.push(k)
  }
  for (const k of WAKTU_KELUARAN) {
    if (stat(k)?.status === 'konflik') need.push(k)
  }

  const levelKosong = isEmpty(form.amendment_level)
  const jenisKosong = jenisDipilih.length === 0
  const belum = (k) => (stat(k)?.status === 'konflik' ? !konf.has(k) : isEmpty(form[k]))
  const belumJumlah = need.filter(belum).length + (levelKosong ? 1 : 0) + (jenisKosong ? 1 : 0)
  const totalNeed = need.length + (levelKosong ? 1 : 0) + (jenisKosong ? 1 : 0)
  const tingkatTerbuka = ubahTingkat || levelKosong || jenisKosong

  const pilihAlternatif = (k, nilai) => {
    onField(k, toInput(nilai))
    onKonfirmasi([k])
  }
  const bukaBaris = (k) => setUbahBaris((l) => (l.includes(k) ? l : [...l, k]))
  const selesaiBaris = (k) => {
    setUbahBaris((l) => l.filter((x) => x !== k))
    onKonfirmasi([k])
  }

  const alternatif = (k) => {
    const st = stat(k)
    if (st?.status !== 'konflik') return null
    const daftar = [{ value: st.value, source: st.source }, ...(st.konflik || [])]
    return (
      <div className="mt-1.5">
        <p className="text-xs font-medium text-orange-600 dark:text-orange-400">
          Konflik: {daftar.length} nilai berbeda di dokumen. Pilih salah satu atau ketik sendiri.
        </p>
        <div className="mt-1 flex flex-wrap gap-2">
          {daftar.map((a, i) => (
            <button
              key={i}
              type="button"
              title={a.source?.kutipan || undefined}
              onClick={() => pilihAlternatif(k, a.value)}
              className={[
                'rounded-lg border px-2.5 py-1 text-left text-xs transition-colors',
                toInput(a.value) === toInput(form[k])
                  ? 'border-blue-500 bg-blue-50 font-semibold text-blue-700 dark:border-sky-400 dark:bg-sky-500/10 dark:text-sky-300'
                  : 'border-slate-200 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800',
              ].join(' ')}
            >
              {tampil(a.value)}
              {sumberKonflik(a.source) ? ` (${sumberKonflik(a.source)})` : ''}
            </button>
          ))}
        </div>
      </div>
    )
  }

  // Ringkasan tingkat dan jenis satu baris; "Ubah" membuka dropdown dan centang.
  const jenisTeks = JENIS_OPTIONS.filter((o) => jenisDipilih.includes(o.value))
    .map((o) => o.label)
    .join(', ')
  const sumberTingkat = autofill?.jenis?.otomatis && autofill.jenis.sumber?.filename
    ? `dari ${autofill.jenis.sumber.filename}`
    : levelInfo?.bisa_otomatis && levelInfo.sumber
      ? levelInfo.sumber
      : ''
  const cekTingkat = perluCek(fieldStatus?.amendment_level) || perluCek(fieldStatus?.jenis_amandemen)
  const blokTingkat = (
    <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="text-sm font-semibold text-slate-800 dark:text-slate-100">
          {levelKosong ? 'Tingkat belum dipilih' : form.amendment_level} · {jenisKosong ? 'Jenis belum dipilih' : jenisTeks}
        </span>
        {sumberTingkat && <span className="text-xs text-slate-500 dark:text-slate-400">{sumberTingkat}</span>}
        {cekTingkat && !levelKosong && !jenisKosong && (
          <span className="text-xs font-medium text-violet-600 dark:text-violet-400">mohon dicek</span>
        )}
        {!levelKosong && !jenisKosong && (
          <button
            type="button"
            onClick={() => setUbahTingkat((v) => !v)}
            className="ml-auto inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Pencil className="h-3 w-3" />
            {ubahTingkat ? 'Tutup' : 'Ubah'}
          </button>
        )}
      </div>
      {tingkatTerbuka && (
        <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="rk-level" className="mb-1.5 block text-sm font-semibold">
              Tingkat Amendemen <span className="text-rose-600 dark:text-rose-400">*</span>
            </label>
            <select
              id="rk-level"
              name="amendment_level"
              value={levelInfo && form.level_auto && levelInfo.bisa_otomatis ? AUTO_LEVEL : form.amendment_level}
              onChange={(e) => onLevelChange(e.target.value)}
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
            <FieldStatusBadge status={fieldStatus?.amendment_level} fieldKey="amendment_level" />
          </div>
          <fieldset>
            <legend className="mb-1.5 text-sm font-semibold text-slate-700 dark:text-slate-200">
              Jenis Amandemen <span className="text-rose-600 dark:text-rose-400">*</span>
            </legend>
            <div className="flex flex-wrap gap-4">
              {JENIS_OPTIONS.map((o) => (
                <label key={o.value} className="inline-flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={jenisDipilih.includes(o.value)} onChange={() => onToggleJenis(o.value)} />
                  {o.label}
                </label>
              ))}
            </div>
            {jenisKosong && (
              <p className="mt-1.5 text-xs font-medium text-amber-600 dark:text-amber-400">
                Jenis tidak dapat ditentukan dari dokumen; pilih minimal satu jenis.
              </p>
            )}
          </fieldset>
        </div>
      )}
    </div>
  )
  const tingkatDiAtas = levelKosong || jenisKosong

  // Tabel waktu: hasil hitung-waktu saja.
  const mplLama = angka(form.mpl_awal_hari)
  const mpaLama = angka(form.mpa_hari)
  const mppLama = mplLama !== null && mpaLama !== null ? mplLama + mpaLama : null
  const hari = (v) => (isEmpty(v) ? '-' : `${v} hari`)
  const barisWaktu = [
    ['Masa Penyelesaian Lingkup (MPL)', mplLama === null ? '-' : `${mplLama} hari`, hari(form.mpl_hari)],
    ['Masa Penyelesaian Pekerjaan (MPP)', mppLama === null ? '-' : `${mppLama} hari`, hari(form.mpp_hari)],
    ['Masa Penyelesaian Adm (MPA)', mpaLama === null ? '-' : `${mpaLama} hari`, hari(form.mpa_hari)],
    ['Target selesai MPL', '', tampil(form.mpl_tanggal)],
    ['Target selesai MPA', '', tampil(form.mpa_tanggal)],
    ['Tanggal mulai berlaku amendemen', '', tampil(form.tanggal_berlaku_amendemen)],
    ['Tanggal akhir kontrak baru', '', tampil(form.tanggal_akhir_kontrak)],
  ]
  const waktuBelumAda = isEmpty(form.mpl_hari) && isEmpty(form.mpp_hari)

  const barisCek = (k) => {
    const st = stat(k)
    const sedangUbah = ubahBaris.includes(k)
    return (
      <li key={k} className="rounded-lg border border-slate-200 p-3 dark:border-slate-800">
        {sedangUbah ? (
          <div className="space-y-2">
            <Kolom k={k} wajibNilai={nilaiWajib} form={form} onField={onField} status={st} />
            <button
              type="button"
              onClick={() => selesaiBaris(k)}
              className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
            >
              <Check className="h-3.5 w-3.5" />
              Selesai
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-start gap-x-3 gap-y-2">
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-slate-500 dark:text-slate-400">{FIELDS[k].label}</div>
              <div className="text-sm font-medium break-words text-slate-800 dark:text-slate-100">{tampil(form[k])}</div>
              <FieldStatusBadge status={st} fieldKey={k} />
            </div>
            <div className="flex shrink-0 gap-2">
              <button
                type="button"
                onClick={() => onKonfirmasi([k])}
                className="inline-flex items-center gap-1 rounded-lg border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700 hover:bg-emerald-100 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300"
              >
                <Check className="h-3.5 w-3.5" />
                Konfirmasi
              </button>
              <button
                type="button"
                onClick={() => bukaBaris(k)}
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
              >
                <Pencil className="h-3 w-3" />
                Ubah
              </button>
            </div>
          </div>
        )}
      </li>
    )
  }

  return (
    <div className="space-y-4">
      {/* 1. Perlu dilengkapi */}
      {totalNeed > 0 ? (
        <div className="rounded-xl border border-amber-300 bg-amber-50/60 p-4 dark:border-amber-500/40 dark:bg-amber-500/5">
          <h3 className="mb-3 flex items-center gap-2 text-sm font-bold text-amber-800 dark:text-amber-300">
            <AlertCircle className="h-4 w-4" />
            Perlu Anda lengkapi ({belumJumlah})
            {totalNeed > belumJumlah && (
              <span className="text-xs font-normal">{totalNeed - belumJumlah} dari {totalNeed} sudah selesai</span>
            )}
          </h3>
          {tingkatDiAtas && <div className="mb-4">{blokTingkat}</div>}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {need.map((k) => (
              <Kolom key={k} k={k} wajibNilai={nilaiWajib} form={form} onField={onField} status={stat(k)} tanpaBadge={stat(k)?.status === 'konflik'}>
                {alternatif(k)}
              </Kolom>
            ))}
          </div>
        </div>
      ) : (
        <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm font-medium text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300">
          Tidak ada kolom yang perlu Anda lengkapi.
        </p>
      )}

      {!tingkatDiAtas && blokTingkat}

      {/* 2. Perlu dicek */}
      {cek.length > 0 && (
        <div className="rounded-xl border border-violet-200 p-4 dark:border-violet-500/30">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-bold text-violet-700 dark:text-violet-300">Mohon dicek ({cek.length})</h3>
            <button
              type="button"
              onClick={() => onKonfirmasi(cek)}
              className="ml-auto inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
            >
              <CheckCheck className="h-3.5 w-3.5" />
              Konfirmasi semua
            </button>
          </div>
          <ul className="space-y-2">{cek.map(barisCek)}</ul>
        </div>
      )}

      {/* 3. Waktu */}
      <div className="rounded-xl border border-slate-200 p-4 dark:border-slate-800">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <h3 className="text-sm font-bold text-slate-800 dark:text-slate-100">Jangka waktu (Lampiran D-II)</h3>
          <span className="rounded-full bg-blue-50 px-2 py-0.5 text-xs font-semibold text-blue-700 dark:bg-blue-500/15 dark:text-sky-300">
            Dihitung otomatis
          </span>
          {hitungBusy && <Loader2 className="h-4 w-4 animate-spin text-blue-600 dark:text-sky-400" />}
          <button
            type="button"
            onClick={() => setUbahWaktu((v) => !v)}
            className="ml-auto inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <Pencil className="h-3 w-3" />
            {ubahWaktu ? 'Tutup' : 'Ubah'}
          </button>
        </div>
        {waktuBelumAda && !hitungBusy ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Tanggal akan dihitung otomatis setelah tanggal mulai, MPL awal, dan MPA terisi. Anda juga dapat mengisi MPL dan
            MPP langsung lewat tombol Ubah.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[420px] border-collapse text-left text-sm">
              <thead className="text-xs font-bold tracking-wide text-slate-500 uppercase dark:text-slate-400">
                <tr className="border-b border-slate-200 dark:border-slate-800">
                  <th className="py-2 pr-3">Komponen</th>
                  <th className="px-3 py-2">Lama</th>
                  <th className="px-3 py-2">Baru</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                {barisWaktu.map(([nama, lama, baru]) => (
                  <tr key={nama}>
                    <td className="py-2 pr-3 text-slate-700 dark:text-slate-200">{nama}</td>
                    <td className="px-3 py-2 text-slate-500 dark:text-slate-400">{lama || '—'}</td>
                    <td className="px-3 py-2 font-semibold text-slate-900 dark:text-white">{baru}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
              Nilai &quot;Lama&quot; diturunkan dari MPL awal dan MPA.
            </p>
          </div>
        )}
        {hitungError && (
          <p role="alert" className="mt-2 text-xs font-medium text-rose-600 dark:text-rose-400">
            {hitungError}
          </p>
        )}
        {ubahWaktu && (
          <div className="mt-4 grid grid-cols-1 gap-4 border-t border-slate-100 pt-4 sm:grid-cols-2 dark:border-slate-800">
            {[...WAKTU_MASUKAN, ...WAKTU_KELUARAN].map((k) => (
              <Kolom key={k} k={k} wajibNilai={nilaiWajib} form={form} onField={onField} status={stat(k)} />
            ))}
          </div>
        )}
      </div>

      {/* 4. Terisi otomatis */}
      {terisi.length > 0 && (
        <Lipat
          judul="Data terisi otomatis"
          jumlah={terisi.length}
          terbuka={bukaTerisi}
          onToggle={() => setBukaTerisi((v) => !v)}
          hint="lihat/ubah"
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {terisi.map((k) => (
              <Kolom key={k} k={k} wajibNilai={nilaiWajib} form={form} onField={onField} status={stat(k)} />
            ))}
          </div>
        </Lipat>
      )}

      {/* 5. Opsional yang tidak ditemukan */}
      {opsional.length > 0 && (
        <Lipat
          judul="Opsional, belum ditemukan di dokumen"
          jumlah={opsional.length}
          terbuka={bukaOpsional}
          onToggle={() => setBukaOpsional((v) => !v)}
          hint="isi bila perlu"
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            {opsional.map((k) => (
              <Kolom key={k} k={k} wajibNilai={nilaiWajib} form={form} onField={onField} status={stat(k)} />
            ))}
          </div>
        </Lipat>
      )}
    </div>
  )
}
