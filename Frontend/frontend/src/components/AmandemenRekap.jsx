import { Plus, Trash2, AlertCircle } from 'lucide-react'
import { hitungRekap, formatAngkaId } from './rekapHitung'

// Tabel isian rekap harga Lampiran C (muncul bila jenis "nilai" dicentang).
// Rincian rekap tidak bersumber dokumen, jadi diisi pengguna; hasil dihitung langsung di sini.

const INPUT = 'input-field w-full'

export default function AmandemenRekap({ baris, onBaris, persenRisiko, onPersenRisiko, pembulatan, onPembulatan, nilaiBaru }) {
  const hasil = hitungRekap(baris, persenRisiko, pembulatan, nilaiBaru)

  const ubah = (idx, key, val) => onBaris(baris.map((b, i) => (i === idx ? { ...b, [key]: val } : b)))
  const tambah = () => onBaris([...baris, { uraian: '', material: '', jasa: '' }])
  const hapus = (idx) => onBaris(baris.filter((_, i) => i !== idx))

  return (
    <section className="space-y-3 rounded-xl border border-slate-200 p-4 dark:border-slate-700" aria-label="Rekap harga Lampiran C">
      <h2 className="text-sm font-bold text-blue-700 dark:text-sky-400">Rekap Harga (Lampiran C)</h2>

      {baris.length === 0 && (
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Tanpa rekap, Lampiran C hanya memuat total dan rujukan ke BA Klarifikasi & Negosiasi.
        </p>
      )}

      {baris.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500 dark:text-slate-400">
                <th className="w-8 pb-1">No</th>
                <th className="pb-1">Uraian</th>
                <th className="w-40 pb-1">Material (Rp)</th>
                <th className="w-40 pb-1">Jasa (Rp)</th>
                <th className="w-10 pb-1" />
              </tr>
            </thead>
            <tbody>
              {baris.map((b, idx) => (
                <tr key={idx}>
                  <td className="py-1 pr-2 text-xs text-slate-500">{idx + 1}</td>
                  <td className="py-1 pr-2">
                    <input
                      type="text"
                      aria-label={`Uraian baris ${idx + 1}`}
                      value={b.uraian}
                      onChange={(e) => ubah(idx, 'uraian', e.target.value)}
                      className={INPUT}
                    />
                  </td>
                  <td className="py-1 pr-2">
                    <input
                      type="number"
                      min="0"
                      step="any"
                      aria-label={`Material baris ${idx + 1}`}
                      value={b.material}
                      onChange={(e) => ubah(idx, 'material', e.target.value)}
                      className={INPUT}
                    />
                  </td>
                  <td className="py-1 pr-2">
                    <input
                      type="number"
                      min="0"
                      step="any"
                      aria-label={`Jasa baris ${idx + 1}`}
                      value={b.jasa}
                      onChange={(e) => ubah(idx, 'jasa', e.target.value)}
                      className={INPUT}
                    />
                  </td>
                  <td className="py-1">
                    <button
                      type="button"
                      onClick={() => hapus(idx)}
                      aria-label={`Hapus baris ${idx + 1}`}
                      className="rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <button
        type="button"
        onClick={tambah}
        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
      >
        <Plus className="h-3.5 w-3.5" />
        Tambah baris
      </button>

      {baris.length > 0 && (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
            Risiko & keuntungan (%)
            <input
              type="number"
              min="0"
              step="any"
              value={persenRisiko}
              onChange={(e) => onPersenRisiko(e.target.value)}
              className={`${INPUT} mt-1`}
            />
          </label>
          <label className="block text-xs font-semibold text-slate-700 dark:text-slate-200">
            Pembulatan (Rp, opsional)
            <input
              type="number"
              min="0"
              step="any"
              value={pembulatan}
              placeholder={hasil ? `Otomatis: ${formatAngkaId(Math.ceil(hasil.totalSebelumBulat / 100000) * 100000)}` : ''}
              onChange={(e) => onPembulatan(e.target.value)}
              className={`${INPUT} mt-1`}
            />
          </label>
        </div>
      )}

      {hasil && (
        <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm text-slate-700 dark:text-slate-200">
          <dt>Subtotal material</dt>
          <dd className="text-right tabular-nums">{formatAngkaId(hasil.subtotalMaterial)}</dd>
          <dt>Subtotal jasa</dt>
          <dd className="text-right tabular-nums">{formatAngkaId(hasil.subtotalJasa)}</dd>
          <dt>Total material + jasa</dt>
          <dd className="text-right tabular-nums">{formatAngkaId(hasil.total)}</dd>
          <dt>Risiko & keuntungan ({formatAngkaId(hasil.persenRisiko)}%)</dt>
          <dd className="text-right tabular-nums">{formatAngkaId(hasil.risiko)}</dd>
          <dt>Total sebelum pembulatan</dt>
          <dd className="text-right tabular-nums">{formatAngkaId(hasil.totalSebelumBulat)}</dd>
          <dt className="font-semibold">Total setelah pembulatan</dt>
          <dd className="text-right font-semibold tabular-nums">{formatAngkaId(hasil.pembulatan)}</dd>
          <dt>Selisih dengan Nilai Pekerjaan Baru</dt>
          <dd className="text-right tabular-nums">{hasil.selisih === null ? 'Nilai baru belum diisi' : formatAngkaId(hasil.selisih)}</dd>
        </dl>
      )}

      {hasil?.peringatan.map((p) => (
        <div
          key={p}
          role="alert"
          className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-medium text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-300"
        >
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          <span>{p}. Periksa kembali angka rekap atau Nilai Pekerjaan Baru (dokumen tetap bisa dibuat).</span>
        </div>
      ))}
    </section>
  )
}
