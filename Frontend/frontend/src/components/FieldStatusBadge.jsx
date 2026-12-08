// Badge asal nilai per field hasil ekstraksi (kontrak-02 §3.2, §10.1). TERKUNCI: hanya koordinator yang mengubah.
// Props: status = hasil field {status, value, metode, perlu_dicek, source, konflik, catatan}; undefined -> tidak dirender.

const UANG_KEYS = new Set(['prime_cost', 'total_dengan_kr', 'nilai_pekerjaan_baru', 'nilai_kontrak_induk'])

function sumberTeks(source) {
  if (!source?.filename) return ''
  return source.halaman ? `${source.filename} hal. ${source.halaman}` : source.filename
}

function formatNilai(value, fieldKey) {
  if (value === null || value === undefined || value === '') return '-'
  if (Array.isArray(value)) return value.join('; ')
  if (typeof value === 'number' && UANG_KEYS.has(fieldKey)) {
    return `Rp ${value.toLocaleString('id-ID', { maximumFractionDigits: 2 })}`
  }
  return String(value)
}

export default function FieldStatusBadge({ status, fieldKey = '' }) {
  if (!status || !status.status) return null
  const kutipan = status.source?.kutipan || undefined
  const sumber = sumberTeks(status.source)
  const base = 'text-xs font-medium'

  if (status.status === 'tidak ditemukan') {
    return <span className={`${base} text-amber-600 dark:text-amber-400`}>Perlu diisi</span>
  }

  if (status.status === 'dihitung') {
    return (
      <span className={`${base} text-blue-600 dark:text-sky-400`} title={kutipan}>
        Dihitung, mohon dicek{status.catatan ? ` (${status.catatan})` : ''}
      </span>
    )
  }

  if (status.status === 'konflik') {
    const daftar = [{ value: status.value, source: status.source, terpilih: true }, ...(status.konflik || [])]
    return (
      <details className={`${base} text-orange-600 dark:text-orange-400`}>
        <summary className="cursor-pointer">Konflik: {daftar.length} nilai berbeda</summary>
        <ul className="mt-1 list-disc space-y-0.5 pl-5 font-normal text-slate-600 dark:text-slate-300">
          {daftar.map((item, index) => (
            <li key={index} title={item.source?.kutipan || undefined}>
              {formatNilai(item.value, fieldKey)}
              {sumberTeks(item.source) ? ` (${sumberTeks(item.source)})` : ''}
              {item.terpilih ? ', dipakai' : ''}
            </li>
          ))}
        </ul>
      </details>
    )
  }

  if (status.status === 'ditemukan') {
    if (status.metode === 'llm') {
      return (
        <span className={`${base} text-violet-600 dark:text-violet-400`} title={kutipan}>
          Dibaca AI{sumber ? ` dari ${sumber}` : ''}, mohon dicek
        </span>
      )
    }
    if (status.perlu_dicek === true && status.metode !== 'llm') {
      return (
        <span className={`${base} text-violet-600 dark:text-violet-400`} title={kutipan}>
          Dari {sumber || 'dokumen'}, hasil OCR, mohon dicek
        </span>
      )
    }
    return (
      <span className="text-xs text-slate-500 dark:text-slate-400" title={kutipan}>
        {sumber ? `Dari ${sumber}` : 'Ditemukan di dokumen'}
        {status.perlu_dicek ? ', mohon dicek' : ''}
      </span>
    )
  }

  return null
}
