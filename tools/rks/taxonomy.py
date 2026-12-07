"""Taksonomi pekerjaan RKS: satu-satunya tempat daftar kata (kontrak-01 §3, §5.1).

Modul lain wajib mengimpor daftar dari sini dan tidak boleh membuat daftar sendiri.
Tanpa LLM dan tanpa database. File terkunci: hanya koordinator yang boleh mengubah.
"""
from __future__ import annotations

import re

# §3.1 Jenis kegiatan -> sub-jenis (urutan dict = urutan tabel kontrak).
JENIS: dict[str, dict] = {
    "pembangunan": {"sinonim": ["pembangunan", "konstruksi", "pendirian", "epc", "epcc",
                                "engineering procurement construction"], "sub_jenis": "konstruksi"},
    "pemasangan": {"sinonim": ["pemasangan", "instalasi", "installation"], "sub_jenis": "konstruksi"},
    "pengeboran": {"sinonim": ["pengeboran", "drilling", "semi ipm", "ipm"], "sub_jenis": "konstruksi"},
    "overhaul": {"sinonim": ["overhaul", "oh"], "sub_jenis": "pemeliharaan"},
    "restorasi": {"sinonim": ["restorasi", "rehabilitasi", "revitalisasi"], "sub_jenis": "pemeliharaan"},
    "perbaikan": {"sinonim": ["perbaikan", "pemeliharaan", "perawatan", "maintenance", "repair"],
                  "sub_jenis": "pemeliharaan"},
    "pengecatan": {"sinonim": ["pengecatan", "coating", "blasting", "sandblasting", "vapor blasting"],
                   "sub_jenis": "pemeliharaan"},
    "inspeksi": {"sinonim": ["inspeksi", "pengujian", "kalibrasi", "sertifikasi ulang"],
                 "sub_jenis": "pemeliharaan"},
    "konsultansi": {"sinonim": ["konsultansi", "konsultan", "kajian", "studi", "desain", "perencanaan",
                                "pengawasan", "supervisi"], "sub_jenis": "konsultansi"},
    "survei": {"sinonim": ["survei", "survey", "pemetaan", "topografi", "investigasi tanah"],
               "sub_jenis": "konsultansi"},
    "kebersihan": {"sinonim": ["kebersihan", "cleaning service", "cleaning"], "sub_jenis": "layanan_lokasi"},
    "katering": {"sinonim": ["katering", "catering", "penyediaan makanan", "konsumsi"],
                 "sub_jenis": "layanan_lokasi"},
    "pengamanan": {"sinonim": ["pengamanan", "security", "satpam", "jasa keamanan"],
                   "sub_jenis": "layanan_lokasi"},
    "sewa": {"sinonim": ["sewa", "penyewaan", "rental", "charter", "carter", "affreightment", "coa"],
             "sub_jenis": "angkutan_sewa"},
    "angkutan": {"sinonim": ["angkutan", "pengangkutan", "transportasi", "pengiriman", "pengapalan"],
                 "sub_jenis": "angkutan_sewa"},
    "pembelian": {"sinonim": ["pembelian", "suplai", "supply", "penyediaan barang", "pengadaan barang"],
                  "sub_jenis": "barang"},
}

# §3.2 Objek (urutan dict = urutan tabel kontrak).
OBJEK: dict[str, dict] = {
    "tangki": {"sinonim": ["tangki", "tanki", "tank", "tangki timbun"], "ti": False},
    "saluran": {"sinonim": ["saluran", "drainase", "gorong gorong", "talud", "saluran pembuang"], "ti": False},
    "gedung": {"sinonim": ["gedung", "bangunan", "kantor", "laboratorium", "technology centre",
                           "technology center", "ltc"], "ti": False},
    "pipa": {"sinonim": ["pipa", "pipeline", "jalur pipa", "perpipaan"], "ti": False},
    "kapal": {"sinonim": ["kapal", "spob", "tanker", "tongkang"], "ti": False},
    "fasilitas_gas": {"sinonim": ["fasilitas gas", "fasilitas eksternal gas", "proyek gas"], "ti": False},
    "sumur_panas_bumi": {"sinonim": ["sumur panas bumi", "panas bumi", "geothermal", "sumur"], "ti": False},
    "fasilitas_kesehatan": {"sinonim": ["rumah sakit", "klinik", "rs", "rsp"], "ti": False},
    "kendaraan": {"sinonim": ["kendaraan", "mobil", "truk", "bus", "armada darat"], "ti": False},
    "pompa": {"sinonim": ["pompa", "pump"], "ti": False},
    "perangkat_ti": {"sinonim": ["laptop", "komputer", "server", "perangkat jaringan", "jaringan komputer",
                                 "printer"], "ti": True},
    "perangkat_lunak": {"sinonim": ["aplikasi", "sistem informasi", "perangkat lunak", "software", "website",
                                    "portal", "dashboard"], "ti": True},
}

# §3.3
SUB_JENIS: tuple[str, ...] = ("konstruksi", "pemeliharaan", "konsultansi", "layanan_lokasi",
                              "angkutan_sewa", "ti", "barang")

# §3.4 Kata umum (diabaikan saat mencocokkan). "sistem" hanya diabaikan bila bukan bagian
# frasa objek yang lebih panjang (mis. "sistem informasi"); ini dijamin oleh pencocokan
# frasa terpanjang lebih dulu di profile_text.
KATA_UMUM: frozenset[str] = frozenset({
    "jasa", "pekerjaan", "pengadaan", "rks", "buatkan", "buat", "buatlah", "tolong", "saya", "dokumen",
    "untuk", "dan", "serta", "di", "ke", "yang", "dengan", "proyek", "paket", "kegiatan", "layanan", "unit",
    "kapasitas", "area", "lokasi", "wilayah", "pt", "pertamina", "persero", "tahun", "terminal", "bbm",
    "tbbm", "kilang", "ru", "region", "karyawan", "operasional", "baru", "kantor pusat", "sistem",
})

# §3.5 Kode aset; dicari pada teks mentah (sebelum normalize).
KODE_ASET_RE: re.Pattern = re.compile(r"\b0?\d{2}T-?\d{3}\b", re.IGNORECASE)

_SEPARATORS = re.compile(r"[-_+/.,]")
_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """casefold, ganti - _ + / . , dengan spasi, rapikan spasi."""
    text = _SEPARATORS.sub(" ", str(text or "").casefold())
    return _SPACES.sub(" ", text).strip()


def kode_baku(kode: str) -> str:
    """Bentuk baku kode aset: hapus '-', huruf besar, hapus nol di depan (041T-314 -> 41T314)."""
    return str(kode).replace("-", "").upper().lstrip("0")


def _phrase_index() -> list[tuple[str, str, str]]:
    """(frasa ternormalisasi, kategori, kunci), frasa terpanjang lebih dulu."""
    items: list[tuple[str, str, str]] = []
    for key, info in JENIS.items():
        items += [(normalize(s), "jenis", key) for s in info["sinonim"]]
    for key, info in OBJEK.items():
        items += [(normalize(s), "objek", key) for s in info["sinonim"]]
    items += [(normalize(w), "umum", w) for w in KATA_UMUM]
    # Panjang menurun; kategori taksonomi didahulukan dari kata umum bila panjang sama.
    order = {"jenis": 0, "objek": 1, "umum": 2}
    return sorted(items, key=lambda x: (-len(x[0]), order[x[1]], x[0]))


_PHRASES = _phrase_index()
_PATTERNS = [(re.compile(rf"\b{re.escape(p)}\b"), cat, key) for p, cat, key in _PHRASES]


def profile_text(text: str) -> dict:
    """{"jenis": [keys, urutan tabel §3.1], "objek": [keys, urutan tabel §3.2],
        "kode_aset": [kode_baku, sorted]}"""
    raw = str(text or "")
    work = f" {normalize(raw)} "
    found = {"jenis": set(), "objek": set()}
    for pattern, cat, key in _PATTERNS:
        if not pattern.search(work):
            continue
        if cat != "umum":
            found[cat].add(key)
        # Frasa yang sudah cocok dikeluarkan agar frasa yang lebih pendek di dalamnya tidak ikut cocok.
        work = pattern.sub(lambda m: " " * len(m.group(0)), work)
    return {
        "jenis": [k for k in JENIS if k in found["jenis"]],
        "objek": [k for k in OBJEK if k in found["objek"]],
        "kode_aset": sorted({kode_baku(m.group(0)) for m in KODE_ASET_RE.finditer(raw)}),
    }


def sub_jenis_dari_profil(profil: dict) -> str | None:
    """Objek TI -> "ti"; else sub_jenis dari jenis pertama (urutan tabel §3.1); else None."""
    objek = set(profil.get("objek") or [])
    if any(OBJEK[k]["ti"] for k in objek if k in OBJEK):
        return "ti"
    jenis = set(profil.get("jenis") or [])
    for key, info in JENIS.items():
        if key in jenis:
            return info["sub_jenis"]
    return None
