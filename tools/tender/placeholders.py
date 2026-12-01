"""Visible markers for procurement facts absent from a tender draft."""

NOMOR_TENDER = "[Nomor tender belum diisi]"
TANGGAL_DOKUMEN = "[Tanggal dokumen belum diisi]"
METODE_PEMENUHAN = "[Metode pemenuhan belum diisi]"
JENIS_KONTRAK = "[Jenis kontrak belum diisi]"
HPS_PRIME_COST = "[HPS Prime Cost belum diisi]"
HPS_TOTAL = "[Total HPS belum diisi]"
RISIKO_CSMS = "[Risiko CSMS belum diisi]"


def text_or_placeholder(value, placeholder: str) -> str:
    return str(value).strip() if value is not None and str(value).strip() else placeholder


def amount_or_placeholder(value, placeholder: str, formatter) -> str:
    """Zero in the form denotes missing data, not an approved Rp0 amount."""
    return formatter(value) if value is not None and float(value) > 0 else placeholder

# Rancangan Kontrak: fakta yang baru diketahui setelah pemenang ditetapkan, dikosongkan dengan penanda.
NOMOR_KONTRAK = "[Nomor kontrak belum diisi]"
TANGGAL_KONTRAK = "[Tanggal kontrak belum diisi]"
NAMA_VENDOR = "[Nama penyedia belum diisi]"
ALAMAT_VENDOR = "[Alamat penyedia belum diisi]"
WAKIL_VENDOR = "[Nama wakil penyedia belum diisi]"
JABATAN_VENDOR = "[Jabatan wakil penyedia belum diisi]"
NILAI_KONTRAK = "[Nilai kontrak belum diisi]"
TTD_PERTAMINA = "[Tanda tangan pejabat berwenang Pertamina]"
TTD_VENDOR = "[Tanda tangan wakil penyedia]"
JANGKA_WAKTU = "[Jangka waktu pelaksanaan belum diisi]"
MPA = "[Masa pemeliharaan belum diisi]"
LINGKUP_KOSONG = "[Lingkup pekerjaan tidak ditemukan; isi manual dari RKS]"
PEJABAT_BERWENANG = "[Pejabat berwenang belum diisi]"
DIREKSI_PEKERJAAN = "[Direksi pekerjaan belum diisi]"
TKDN = "[Komitmen TKDN belum diisi]"
