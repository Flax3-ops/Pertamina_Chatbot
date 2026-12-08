// Konstanta bersama halaman Amandemen dan ringkasan isi otomatis.

export const AUTO_LEVEL = '__auto__'
export const ROMAN = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X']
export const LEVEL_OPTIONS = ROMAN.map((r) => `Amendemen ${r}`)
export const JENIS_OPTIONS = [
  { value: 'waktu', label: 'Waktu' },
  { value: 'nilai', label: 'Nilai' },
  { value: 'lingkup', label: 'Lingkup' },
]

// Masukan hitung-waktu (diambil dari hasil isi otomatis) dan keluarannya (kontrak-02 §8).
export const WAKTU_MASUKAN = [
  'tanggal_mulai_pekerjaan',
  'mpl_awal_hari',
  'tambahan_hari',
  'mpa_hari',
  'masa_pemeliharaan_hari',
  'durasi_kontrak_hari',
]
export const WAKTU_KELUARAN = ['mpl_hari', 'mpp_hari', 'mpl_tanggal', 'mpa_tanggal', 'tanggal_berlaku_amendemen', 'tanggal_akhir_kontrak']
