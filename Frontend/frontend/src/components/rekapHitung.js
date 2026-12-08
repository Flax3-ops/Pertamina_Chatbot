// Hitung rekap Lampiran C di sisi form. Rumus sama dengan tools/amendment/rekap.py (brief-04 §2.1).

const KELIPATAN = 100000
const AMBANG_SELISIH = 100000

const bulat2 = (n) => Math.round((n + Number.EPSILON) * 100) / 100

/** '' / null / tidak valid -> null; selain itu Number. */
export function keAngka(v) {
  if (v === '' || v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

/** Format angka Indonesia: 1.234.567,89 (tanpa desimal bila bulat). */
export function formatAngkaId(n) {
  if (n === null || n === undefined || !Number.isFinite(n)) return '-'
  return n.toLocaleString('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
}

/** Baris yang uraian dan angkanya sama-sama kosong diabaikan. */
export function barisTerisi(baris) {
  return (baris || []).filter(
    (b) => (b.uraian || '').trim() !== '' || keAngka(b.material) !== null || keAngka(b.jasa) !== null,
  )
}

/** Kembalian null bila tidak ada baris terisi (artinya: tanpa tabel). */
export function hitungRekap(baris, persenRisiko = 8, pembulatan = null, nilaiBaru = null) {
  const terisi = barisTerisi(baris)
  if (!terisi.length) return null
  const subtotalMaterial = bulat2(terisi.reduce((s, b) => s + (keAngka(b.material) ?? 0), 0))
  const subtotalJasa = bulat2(terisi.reduce((s, b) => s + (keAngka(b.jasa) ?? 0), 0))
  const total = bulat2(subtotalMaterial + subtotalJasa)
  const persen = keAngka(persenRisiko) ?? 8
  const risiko = bulat2((total * persen) / 100)
  const totalSebelumBulat = bulat2(total + risiko)
  const bulatManual = keAngka(pembulatan)
  const pembulatanAkhir = bulatManual !== null ? bulatManual : Math.ceil(totalSebelumBulat / KELIPATAN) * KELIPATAN
  const nilai = keAngka(nilaiBaru)
  const selisih = nilai !== null ? bulat2(pembulatanAkhir - nilai) : null
  const peringatan = []
  if (selisih !== null && Math.abs(selisih) > AMBANG_SELISIH) {
    peringatan.push('Total rekap berbeda dengan Nilai Pekerjaan Baru')
  }
  return {
    subtotalMaterial,
    subtotalJasa,
    total,
    risiko,
    persenRisiko: persen,
    totalSebelumBulat,
    pembulatan: pembulatanAkhir,
    selisih,
    peringatan,
  }
}

/** Baris untuk dikirim ke API: hanya yang terisi; angka kosong menjadi null. */
export function barisUntukApi(baris) {
  return barisTerisi(baris).map((b) => ({
    uraian: (b.uraian || '').trim(),
    material: keAngka(b.material),
    jasa: keAngka(b.jasa),
  }))
}
