import { useState } from 'react'
import { Plus, Trash2, ChevronDown, ChevronRight } from 'lucide-react'
import FieldStatusBadge from './FieldStatusBadge'

// Editor rincian lingkup (Lampiran B-II): scope_items = [{title, sub_items: [{title, bullets: [str]} | str]}].
// Terlipat bila tidak perlu tindakan (kosong atau sudah tidak perlu dicek).

const INPUT = 'input-field w-full'
const TOMBOL_KECIL =
  'inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800'
const HAPUS = 'rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600'

// Sub-butir boleh string; ubah ke bentuk objek agar bisa disunting.
const normSub = (s) =>
  typeof s === 'string' ? { title: s, bullets: [] } : { title: s?.title || '', bullets: Array.isArray(s?.bullets) ? s.bullets : [] }

// Jumlah butir = sub-butir + poin di dalamnya.
const hitungButir = (it) =>
  (Array.isArray(it?.sub_items) ? it.sub_items : []).reduce(
    (n, s) => n + 1 + (typeof s === 'object' && Array.isArray(s?.bullets) ? s.bullets.length : 0),
    0,
  )

export default function AmandemenLingkup({ items, onItems, status }) {
  const perluDicek = Boolean(status && (status.perlu_dicek || status.status === 'konflik'))
  const [bukaManual, setBukaManual] = useState(null)
  const terbuka = bukaManual ?? (items.length > 0 && perluDicek)

  const setItem = (i, fn) => onItems(items.map((it, idx) => (idx === i ? fn(it) : it)))
  const setSub = (i, j, fn) =>
    setItem(i, (it) => ({ ...it, sub_items: it.sub_items.map((s, k) => (k === j ? fn(normSub(s)) : s)) }))
  const totalButir = items.reduce((n, it) => n + hitungButir(it), 0)
  const normItem = (it) => ({ title: it.title || '', sub_items: Array.isArray(it.sub_items) ? it.sub_items : [] })

  return (
    <section className="rounded-xl border border-slate-200 dark:border-slate-700" aria-label="Rincian lingkup Lampiran B-II">
      <button
        type="button"
        onClick={() => setBukaManual(!terbuka)}
        aria-expanded={terbuka}
        className="flex w-full items-center gap-2 px-4 py-3 text-left"
      >
        {terbuka ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        <span className="text-sm font-bold text-blue-700 dark:text-sky-400">Rincian Lingkup (Lampiran B-II)</span>
        <span className="text-xs text-slate-500 dark:text-slate-400">
          {items.length ? `${items.length} bagian, ${totalButir} butir` : 'Kosong'}
        </span>
        <span className="ml-auto">
          <FieldStatusBadge status={status} fieldKey="scope_items" />
        </span>
      </button>

      {terbuka && (
        <div className="space-y-4 border-t border-slate-100 p-4 dark:border-slate-800">
          {items.length === 0 && (
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Belum ada rincian lingkup. Tambahkan bagian, atau biarkan kosong agar Lampiran B-II memakai placeholder.
            </p>
          )}

          {items.length > 0 && (
            <p className="text-xs font-semibold text-slate-600 dark:text-slate-300" data-testid="lingkup-total">
              Total: {items.length} bagian, {totalButir} butir
            </p>
          )}

          {items.map((rawItem, i) => {
            const item = normItem(rawItem)
            const jumlahButir = hitungButir(item)
            return (
              <div key={i} className="space-y-2 rounded-lg border border-slate-100 p-3 dark:border-slate-800">
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    aria-label={`Judul bagian ${i + 1}`}
                    placeholder="Judul bagian"
                    value={item.title}
                    onChange={(e) => setItem(i, (it) => ({ ...normItem(it), title: e.target.value }))}
                    className={`${INPUT} font-semibold`}
                  />
                  <span className="whitespace-nowrap text-xs text-slate-500 dark:text-slate-400">{jumlahButir} butir</span>
                  <button
                    type="button"
                    className={TOMBOL_KECIL}
                    disabled={jumlahButir === 0}
                    aria-label={`Hapus semua butir di bagian ${i + 1}`}
                    onClick={() => setItem(i, (it) => ({ ...normItem(it), sub_items: [] }))}
                  >
                    <Trash2 className="h-3 w-3" />
                    Hapus semua di bagian ini
                  </button>
                  <button type="button" aria-label={`Hapus bagian ${i + 1}`} className={HAPUS} onClick={() => onItems(items.filter((_, k) => k !== i))}>
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>

                <div className="space-y-2 pl-4">
                  {item.sub_items.map((rawSub, j) => {
                    const sub = normSub(rawSub)
                    return (
                      <div key={j} className="space-y-1.5">
                        <div className="flex items-center gap-2">
                          <input
                            type="text"
                            aria-label={`Sub-butir ${j + 1} bagian ${i + 1}`}
                            placeholder="Sub-butir"
                            value={sub.title}
                            onChange={(e) => setSub(i, j, (s) => ({ ...s, title: e.target.value }))}
                            className={INPUT}
                          />
                          <button
                            type="button"
                            aria-label={`Hapus sub-butir ${j + 1} bagian ${i + 1}`}
                            className={HAPUS}
                            onClick={() => setItem(i, (it) => ({ ...normItem(it), sub_items: normItem(it).sub_items.filter((_, k) => k !== j) }))}
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
                        </div>
                        <div className="space-y-1.5 pl-4">
                          {sub.bullets.map((b, k) => (
                            <div key={k} className="flex items-center gap-2">
                              <input
                                type="text"
                                aria-label={`Poin ${k + 1} sub-butir ${j + 1} bagian ${i + 1}`}
                                value={b}
                                onChange={(e) => setSub(i, j, (s) => ({ ...s, bullets: s.bullets.map((x, m) => (m === k ? e.target.value : x)) }))}
                                className={INPUT}
                              />
                              <button
                                type="button"
                                aria-label={`Hapus poin ${k + 1}`}
                                className={HAPUS}
                                onClick={() => setSub(i, j, (s) => ({ ...s, bullets: s.bullets.filter((_, m) => m !== k) }))}
                              >
                                <Trash2 className="h-4 w-4" />
                              </button>
                            </div>
                          ))}
                          <button type="button" className={TOMBOL_KECIL} onClick={() => setSub(i, j, (s) => ({ ...s, bullets: [...s.bullets, ''] }))}>
                            <Plus className="h-3 w-3" />
                            Tambah poin
                          </button>
                        </div>
                      </div>
                    )
                  })}
                  <button
                    type="button"
                    className={TOMBOL_KECIL}
                    onClick={() => setItem(i, (it) => ({ ...normItem(it), sub_items: [...normItem(it).sub_items, { title: '', bullets: [] }] }))}
                  >
                    <Plus className="h-3 w-3" />
                    Tambah sub-butir
                  </button>
                </div>
              </div>
            )
          })}

          <button type="button" className={TOMBOL_KECIL} onClick={() => onItems([...items, { title: '', sub_items: [] }])}>
            <Plus className="h-3 w-3" />
            Tambah bagian
          </button>
        </div>
      )}
    </section>
  )
}
