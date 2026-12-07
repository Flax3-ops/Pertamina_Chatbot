"""Struktur RKS generik dan isi dasar (tanpa LLM, tanpa KB).

Isi dasar ini menjamin setiap bab berisi teks substantif bahkan ketika LLM/KB tidak tersedia.
Nilai yang tidak diketahui (HPS, nomor RKS, nama pejabat, persentase, tanggal) selalu berupa
placeholder dalam kurung siku, tidak pernah angka atau nama karangan.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

CSMS_LEVELS = ("Tinggi", "Sedang", "Rendah")
GOLONGAN = ("Kecil", "Menengah", "Besar")

CSMS_ENGLISH = {"Tinggi": "High", "Sedang": "Medium", "Rendah": "Low"}

# Butir yang nilainya ditetapkan pengguna; tidak diubah oleh LLM.
LOCKED_LABELS = ("Judul Pengadaan", "Jenis Pengadaan", "Golongan Usaha Penyedia", "Persyaratan Risiko/CSMS")

# Placeholder entitas & lokasi (kontrak-01 §5.4a). P0: hanya definisi; dipakai Paket C dan D.
ENTITAS_PLACEHOLDER = "[Entitas Pemberi Kerja]"
LOKASI_PLACEHOLDER = "[Lokasi Pekerjaan]"
UNIT_KERJA_PLACEHOLDER = "[UNIT KERJA]\n[REGIONAL / UNIT OPERASI]\n[ENTITAS PEMBERI KERJA]"

CHAPTERS = (
    ("cover", "Cover, KBUP, dan KBLI"),
    ("ketentuan", "Tabel Ketentuan"),
    ("kualifikasi", "Persyaratan Kualifikasi Khusus"),
    ("evaluasi", "Persyaratan Evaluasi Teknis"),
    ("lampiran_i", "Lampiran I: Penjelasan Proyek"),
    ("lampiran_ii", "Lampiran II: Lingkup Pekerjaan"),
    ("lampiran_iii", "Lampiran III: Struktur BoQ (Tanpa Harga)"),
)


@dataclass
class Ctx:
    judul: str
    csms: str
    golongan: str
    jenis: str
    jangka_waktu_hari: int | None = None
    refs: dict = field(default_factory=dict)  # {"umum": "...", "lingkup": "...", "evaluasi": "..."}
    sub_jenis: str | None = None  # enum taxonomy.SUB_JENIS; None = perilaku lama per `jenis`

    @property
    def objek(self) -> str:
        return self.judul.strip()

    @property
    def csms_text(self) -> str:
        return f"{self.csms} ({CSMS_ENGLISH.get(self.csms, self.csms)})"


def _jangka(ctx: Ctx) -> str:
    return (f"{ctx.jangka_waktu_hari} hari kalender terhitung sejak tanggal mulai kerja yang tercantum dalam kontrak."
            if ctx.jangka_waktu_hari else "[Jangka waktu pelaksanaan dalam hari kalender]")


def baseline_ketentuan(ctx: Ctx) -> list[dict]:
    barang = ctx.jenis in ("Barang", "Barang & Jasa")
    jasa = ctx.jenis in ("Jasa", "Barang & Jasa")
    tinggi = ctx.csms == "Tinggi"
    rows = [
        ("Judul Pengadaan", ctx.judul),
        ("Nomor RKS", "[Nomor RKS]"),
        ("Jenis Pengadaan", ctx.jenis),
        ("Mekanisme Pemilihan Penyedia",
         "[Tender / Pemilihan Langsung / Penunjukan Langsung: tetapkan sesuai nilai HPS dan tata kerja pengadaan yang berlaku]"),
        ("Metode Pemasukan Penawaran", "[Satu sampul / dua sampul (teknis dan harga)]"),
        ("Jenis Kontrak",
         "[Harga satuan / lumpsum / gabungan: tetapkan sesuai karakter pekerjaan]" if jasa
         else "[Harga satuan / lumpsum: tetapkan sesuai karakter pengadaan barang]"),
        ("Jumlah Pemenang", "[Jumlah pemenang; umumnya satu penyedia]"),
        ("Metode Peringkat",
         "Penawar yang lulus evaluasi administrasi, kualifikasi, dan teknis diperingkat menurut harga penawaran "
         "terendah yang responsif, dengan koreksi aritmatik atas dokumen harga."),
        ("Metode Evaluasi",
         "Evaluasi dilakukan bertahap: administrasi, kualifikasi, teknis, kemudian harga. Penawaran yang tidak lulus "
         "suatu tahap tidak dilanjutkan ke tahap berikutnya."),
        ("Evaluasi Teknis",
         "Evaluasi teknis mengikuti Persyaratan Evaluasi Teknis pada dokumen ini dengan total bobot 100. "
         "Ambang batas kelulusan: [nilai ambang lulus]."),
        ("Golongan Usaha Penyedia", f"Usaha {ctx.golongan}"),
        ("Persyaratan Kualifikasi Umum",
         "Penyedia berbadan usaha yang sah, memiliki izin usaha sesuai bidang pekerjaan, tidak sedang dalam sanksi "
         "daftar hitam, tidak dalam pengawasan pengadilan atau pailit, serta memenuhi kewajiban perpajakan."),
        ("Persyaratan Kualifikasi Khusus", "Mengikuti tabel Persyaratan Kualifikasi Khusus pada dokumen ini."),
        ("Persyaratan Risiko/CSMS",
         f"Kualifikasi CSMS (Contractor Safety Management System) yang dipersyaratkan: {ctx.csms_text}. "
         + ("Pekerjaan berisiko tinggi; penyedia wajib memiliki sertifikat CSMS yang masih berlaku serta rencana "
            "HSSE khusus pekerjaan." if tinggi else
            "Penyedia wajib memiliki hasil penilaian CSMS yang masih berlaku untuk tingkat risiko tersebut.")),
        ("Evaluasi TKDN",
         "Penyedia wajib menyampaikan komitmen Tingkat Komponen Dalam Negeri (TKDN) sesuai ketentuan yang berlaku; "
         "target minimal TKDN: [persentase target TKDN]."),
        ("Metode Pemenuhan Kebutuhan",
         "Pemenuhan kebutuhan dilakukan melalui penyedia " +
         ("barang dan jasa." if ctx.jenis == "Barang & Jasa" else "barang." if ctx.jenis == "Barang" else "jasa.")),
        ("Lokasi Pekerjaan", "[Lokasi pelaksanaan pekerjaan / tujuan penyerahan barang]"),
        ("Jangka Waktu Pelaksanaan", _jangka(ctx)),
        ("Masa Pemeliharaan/Garansi",
         "[Masa garansi/pemeliharaan] terhitung sejak serah terima pertama; penyedia wajib memperbaiki cacat "
         "atas biaya sendiri selama masa tersebut."),
        ("Informasi HPS",
         "Harga Perkiraan Sendiri (HPS) bersifat rahasia dan ditetapkan oleh pejabat berwenang: [nilai HPS]."),
        ("Rincian HPS",
         "Prime Cost: [nilai]; Estimate Cost: [nilai]; At Cost: [nilai]; Total termasuk Kontraktor dan Risiko (K&R): [nilai]."),
        ("Tata Cara Pembayaran",
         "Pembayaran dilakukan secara [termin / sekaligus] setelah penyedia menyampaikan tagihan lengkap beserta "
         "Berita Acara pencapaian pekerjaan/penerimaan barang yang telah disetujui Direksi Pekerjaan, dalam [jumlah] hari kerja."),
        ("Denda Keterlambatan",
         "Keterlambatan penyelesaian dikenakan denda sebesar [persentase] per hari dari nilai kontrak, "
         "dengan batas maksimum [persentase maksimum]."),
        ("Jaminan Penawaran",
         "Berupa jaminan bank/surety bond sebesar [nilai atau persentase] yang berlaku selama [masa berlaku jaminan]."),
        ("Jaminan Pelaksanaan",
         "Sebesar [persentase] dari nilai kontrak, diserahkan sebelum penandatanganan kontrak dan berlaku sampai serah terima pekerjaan."),
        ("Jaminan Uang Muka",
         "Bila uang muka diberikan, wajib disertai jaminan uang muka sebesar [persentase] dari nilai uang muka."),
        ("Jaminan Pemeliharaan", "Sebesar [persentase] dari nilai kontrak selama masa pemeliharaan/garansi."),
        ("Asuransi",
         "Penyedia wajib menyediakan asuransi " + ("pengangkutan, " if barang else "") +
         ("tenaga kerja, peralatan, dan tanggung gugat pihak ketiga " if jasa else "barang selama pengiriman ") +
         "sesuai ketentuan pada Rancangan Kontrak."),
        ("Ketentuan Aspek HSSE",
         "Penyedia wajib mematuhi seluruh ketentuan HSSE Pertamina, menyusun rencana HSSE sebelum mulai kerja, "
         "melaporkan insiden paling lambat [batas waktu pelaporan], dan menyediakan alat pelindung diri bagi seluruh personel."),
        ("Penjelasan Pekerjaan (Pre-Bid Meeting)", "[Tanggal, waktu, dan tempat/tautan penjelasan pekerjaan]"),
        ("Alamat Penyerahan Dokumen", "[Alamat atau portal pengadaan untuk penyampaian dokumen penawaran]"),
        ("Direksi Pekerjaan", "[Jabatan Direksi Pekerjaan]"),
        ("Pengawas Pekerjaan", "[Nama/jabatan Pengawas Pekerjaan]"),
        ("Pejabat Penandatangan", "[Nama dan jabatan pejabat penandatangan sesuai tingkat kewenangan]"),
        ("Redaksional",
         "Apabila terdapat perbedaan antara dokumen ini dan dokumen pengadaan lain, urutan prioritas ditetapkan "
         "dalam Rancangan Kontrak. Pertanyaan teknis disampaikan secara tertulis selama masa penjelasan pekerjaan."),
    ]
    return [{"no": i, "label": label, "isi": isi} for i, (label, isi) in enumerate(rows, 1)]


def baseline_cover(ctx: Ctx) -> dict:
    return {
        "judul": ctx.judul,
        "nomor_rks": "[Nomor RKS]",
        "unit_kerja": UNIT_KERJA_PLACEHOLDER,
        "mata_anggaran": "[ABI RKAP / ABO — Tahun Anggaran]",
        "revisi": "00",
        "tanggal": "[Bulan Tahun]",
        "ppc_pr_no": "[No. PPC / PR]",
        "lokasi_ringkas": LOKASI_PLACEHOLDER,
        "jenis_pengadaan": ctx.jenis,
        "kualifikasi_csms": ctx.csms,
        "golongan_usaha": ctx.golongan,
        "kbup": [{"kode": "[Kode KBUP]", "deskripsi": f"[Sub bidang usaha Pertamina yang sesuai dengan: {ctx.judul}]"}],
        "kbli": [{"kode": "[Kode KBLI]", "deskripsi": f"[Klasifikasi baku lapangan usaha yang sesuai dengan: {ctx.judul}]"}],
        "perlu_dicek": True,
        "catatan": "KBUP dan KBLI di atas adalah usulan otomatis dan wajib diperiksa oleh pengguna sebelum dokumen dipakai.",
    }


def baseline_kualifikasi(ctx: Ctx) -> list[dict]:
    keuangan = {
        "Kecil": "Memiliki kemampuan keuangan yang memadai untuk pekerjaan usaha kecil: modal kerja atau dukungan bank "
                 "sekurang-kurangnya [persentase] dari nilai HPS.",
        "Menengah": "Memiliki kemampuan keuangan yang sehat: rasio lancar sekurang-kurangnya [nilai rasio] dan modal kerja "
                    "sekurang-kurangnya [persentase] dari nilai HPS.",
        "Besar": "Memiliki kemampuan keuangan yang sehat: rasio lancar sekurang-kurangnya [nilai rasio], ekuitas positif, "
                 "dan modal kerja sekurang-kurangnya [persentase] dari nilai HPS.",
    }[ctx.golongan]
    rows = [
        ("Pengalaman",
         f"Memiliki pengalaman pekerjaan sejenis dengan \"{ctx.judul}\" sekurang-kurangnya [jumlah] kontrak dalam [jumlah] tahun terakhir.",
         "Salinan kontrak dan Berita Acara Serah Terima atau referensi dari pemberi kerja."),
        ("Kemampuan Keuangan", keuangan,
         "Laporan keuangan [jumlah] tahun terakhir yang telah diaudit atau surat dukungan bank."),
        ("Legalitas dan Izin Usaha",
         "Memiliki Nomor Induk Berusaha (NIB) dan izin usaha dengan klasifikasi yang sesuai bidang pekerjaan.",
         "NIB, akta pendirian beserta perubahan, NPWP, dan izin usaha yang masih berlaku."),
        ("Sertifikasi Keselamatan (CSMS)",
         f"Memiliki penilaian CSMS dengan tingkat risiko {ctx.csms_text} yang masih berlaku, dan penerapan sistem manajemen K3.",
         "Sertifikat atau hasil penilaian CSMS, sertifikat SMK3 atau ISO 45001 bila ada."),
    ]
    if ctx.jenis in ("Jasa", "Barang & Jasa"):
        rows += [
            ("Personel Inti",
             "Memiliki personel inti yang kompeten dan bersertifikat sesuai bidang pekerjaan (penanggung jawab lapangan, pengawas K3, tenaga ahli).",
             "Daftar personel, curriculum vitae, ijazah, dan sertifikat kompetensi."),
            ("Peralatan Utama",
             "Memiliki atau menguasai peralatan utama yang laik pakai untuk pelaksanaan pekerjaan.",
             "Daftar peralatan, bukti kepemilikan atau sewa, dan sertifikat kalibrasi/laik operasi."),
        ]
    if ctx.jenis in ("Barang", "Barang & Jasa"):
        rows += [
            ("Dukungan Pabrikan/Distributor",
             "Merupakan pabrikan, agen resmi, atau distributor resmi barang yang ditawarkan.",
             "Surat dukungan pabrikan atau surat penunjukan agen/distributor yang masih berlaku."),
            ("Komitmen TKDN",
             "Menyampaikan komitmen TKDN untuk barang yang ditawarkan.",
             "Sertifikat TKDN atau surat pernyataan komitmen TKDN."),
        ]
    return [{"no": i, "kriteria": k, "persyaratan": p, "dokumen": d} for i, (k, p, d) in enumerate(rows, 1)]


def baseline_evaluasi(ctx: Ctx) -> list[dict]:
    jasa = [
        ("Pengalaman Perusahaan", "Jumlah dan kesesuaian pekerjaan sejenis; kinerja pada pemberi kerja terdahulu.",
         "Kontrak, BAST, referensi pemberi kerja.", 15),
        ("Personel Inti", "Kualifikasi, sertifikasi, dan pengalaman personel inti dibandingkan kebutuhan pekerjaan.",
         "Daftar personel, CV, sertifikat.", 20),
        ("Peralatan", "Kecukupan jumlah, kapasitas, dan kondisi peralatan utama.",
         "Daftar peralatan, bukti kepemilikan/sewa, sertifikat laik operasi.", 20),
        ("Metode Kerja dan Jadwal",
         "Kelengkapan dan ketepatan metode pelaksanaan, urutan kerja, serta kewajaran jadwal terhadap jangka waktu.",
         "Metode pelaksanaan dan jadwal kerja (kurva S).", 25),
        ("HSSE", "Rencana HSSE, analisis risiko pekerjaan, dan kesesuaian dengan kualifikasi CSMS.",
         "Rencana HSSE, JSA/analisis risiko, sertifikat CSMS.", 20),
    ]
    barang = [
        ("Spesifikasi Teknis Barang", "Kesesuaian spesifikasi barang yang ditawarkan dengan spesifikasi yang diminta.",
         "Lembar data (datasheet), brosur, hasil uji tipe.", 40),
        ("Dukungan Pabrikan dan Pengalaman", "Status keagenan/distribusi dan pengalaman pasokan barang sejenis.",
         "Surat dukungan pabrikan, referensi pasokan.", 15),
        ("Jadwal dan Logistik Pengiriman", "Kewajaran jadwal pengiriman dan rencana logistik.",
         "Jadwal pengiriman dan rencana pengangkutan.", 20),
        ("Garansi dan Layanan Purna Jual", "Masa garansi, ketersediaan suku cadang, dan layanan purna jual.",
         "Surat garansi dan komitmen layanan purna jual.", 15),
        ("HSSE dan TKDN", "Kepatuhan HSSE penyedia dan komitmen TKDN.",
         "Sertifikat CSMS, sertifikat/komitmen TKDN.", 10),
    ]
    gabungan = [
        ("Spesifikasi Teknis Barang", "Kesesuaian barang yang ditawarkan dengan spesifikasi yang diminta.",
         "Datasheet, brosur, hasil uji tipe.", 20),
        ("Pengalaman Perusahaan", "Pengalaman pasokan dan pemasangan sejenis.", "Kontrak, BAST, referensi.", 15),
        ("Personel dan Peralatan", "Kualifikasi personel inti dan kecukupan peralatan pemasangan.",
         "Daftar personel, CV, sertifikat, daftar peralatan.", 20),
        ("Metode Kerja dan Jadwal", "Metode pengiriman, pemasangan, pengujian, serta kewajaran jadwal.",
         "Metode pelaksanaan dan jadwal kerja.", 25),
        ("HSSE, Garansi, dan TKDN", "Rencana HSSE, masa garansi, dan komitmen TKDN.",
         "Rencana HSSE, surat garansi, komitmen TKDN.", 20),
    ]
    chosen = {"Jasa": jasa, "Barang": barang}.get(ctx.jenis, gabungan)
    return [{"no": i, "kriteria": k, "parameter": p, "dokumen": d, "bobot": w}
            for i, (k, p, d, w) in enumerate(chosen, 1)]


def _standar_teknis_rows_lama(ctx: Ctx) -> list[dict]:
    if ctx.jenis == "Barang":
        rows = [
            ("UU No. 1 Tahun 1970 & Regulasi TKDN", "Keselamatan Kerja serta Ketentuan Tingkat Komponen Dalam Negeri (TKDN) Nasional"),
            ("ISO 9001:2015", "Quality Management Systems — Persyaratan Sistem Manajemen Mutu Pabrikan/Pemasok"),
            ("ISO 45001:2018", "Occupational Health and Safety Management Systems dalam Pengiriman dan Handling Barang"),
            ("SNI Terkait", "Standar Nasional Indonesia untuk Mutu Material, Peralatan, dan Pengujian Kesesuaian"),
            ("API / ASME / ANSI / IEC", "Standar Internasional Desain, Manufaktur, dan Factory Acceptance Test (FAT) sesuai Jenis Barang"),
            ("Pedoman Pengadaan & CSMS Pertamina", f"Ketentuan Tata Kerja Pengadaan Barang/Jasa dan CSMS {ENTITAS_PLACEHOLDER}"),
        ]
    elif ctx.jenis == "Barang & Jasa":
        rows = [
            ("UU No. 1 Tahun 1970", "Keselamatan Kerja dan Peraturan Pelaksanaan K3 Nasional"),
            ("ISO 9001:2015", "Quality Management Systems untuk Pengadaan Barang dan Jasa Pelaksanaan"),
            ("ISO 45001:2018", "Occupational Health and Safety Management Systems"),
            ("SNI & Ketentuan TKDN", "Standar Nasional Indonesia serta Ketentuan Tingkat Komponen Dalam Negeri yang Berlaku"),
            ("API / ASME / ANSI / IEC", "Standar Internasional Desain, Manufaktur, Instalasi, serta Pengujian FAT dan SAT"),
            ("Pedoman Pengadaan & CSMS Pertamina", f"Tata Kerja Pengadaan Barang/Jasa dan Contractor Safety Management System {ENTITAS_PLACEHOLDER}"),
        ]
    else:
        rows = [
            ("UU No. 1 Tahun 1970", "Keselamatan Kerja dan Peraturan Pelaksanaan K3 Nasional"),
            ("ISO 45001:2018", "Occupational Health and Safety Management Systems"),
            ("ISO 9001:2015", "Quality Management Systems — Persyaratan Sistem Manajemen Mutu Pekerjaan"),
            ("SNI Terkait", "Standar Nasional Indonesia yang Relevan dengan Disiplin Pekerjaan pada Lingkup Kerja"),
            ("API / ASME / ANSI / IEC", "Standar Internasional Konstruksi, Inspeksi, dan Pengujian sesuai Karakteristik Pekerjaan"),
            ("Pedoman TKO/TKI & CSMS Pertamina", f"Tata Kerja Organisasi HSSE dan Contractor Safety Management System {ENTITAS_PLACEHOLDER}"),
        ]
    return [{"no": i, "kode": kode, "judul": judul} for i, (kode, judul) in enumerate(rows, 1)]


def baseline_lampiran_i(ctx: Ctx) -> list[dict]:
    o = ctx.objek
    parts = [
        ("Penjelasan Umum",
         f"{ENTITAS_PLACEHOLDER} membutuhkan pelaksanaan pengadaan \"{o}\" guna menjaga keandalan operasional, "
         "keselamatan fasilitas, kepatuhan regulasi, dan kesinambungan layanan distribusi energi.\n"
         "Parameter umum paket pengadaan ini dirangkum sebagai berikut:\n"
         f"a. Nama Paket Pekerjaan: {o}\n"
         f"b. Jenis Pengadaan: {ctx.jenis}\n"
         f"c. Golongan Usaha Penyedia: Usaha {ctx.golongan}\n"
         f"d. Kualifikasi Risiko / CSMS: {ctx.csms_text}\n"
         f"e. Lokasi Pekerjaan: {LOKASI_PLACEHOLDER}\n"
         f"f. Jangka Waktu Pelaksanaan: {_jangka(ctx)}\n"
         "g. Sumber Anggaran / Mata Anggaran: [ABI RKAP / ABO — Tahun Anggaran]\n"
         "h. Nomor Referensi PPC / PR: [No. PPC / PR]\n"
         "Rincian kondisi eksisting serta data teknis pendukung mengacu pada dokumen referensi pengadaan: "
         "[data kondisi eksisting dan referensi dokumen teknis]."),
        ("Maksud dan Tujuan",
         f"Maksud pengadaan ini adalah memperoleh Penyedia barang/jasa yang berpengalaman, berkompeten, dan memenuhi "
         f"persyaratan kualifikasi maupun teknis untuk melaksanakan \"{o}\" secara tepat mutu, tepat waktu, dan patuh HSSE.\n"
         "Tujuan utama pelaksanaan pekerjaan meliputi:\n"
         "- Terpenuhinya seluruh cakupan pekerjaan dan spesifikasi teknis sebagaimana ditetapkan dalam Lampiran II.\n"
         "- Terjaminnya mutu hasil pekerjaan atau barang melalui inspeksi, pengujian, dan serah terima yang terdokumentasi.\n"
         "- Terlaksananya kegiatan tanpa insiden kecelakaan kerja, tanpa kerusakan aset, dan tanpa pencemaran lingkungan."),
        ("Judul Pekerjaan",
         f"Paket pengadaan ini secara resmi berjudul \"{o}\" dengan klasifikasi jenis pengadaan {ctx.jenis}, "
         f"kualifikasi golongan usaha penyedia Usaha {ctx.golongan}, serta persyaratan tingkat risiko keselamatan "
         f"CSMS kategori {ctx.csms_text}.\n"
         "Seluruh dokumen penawaran, korespondensi administrasi, pelaporan kemajuan, dan Berita Acara Serah Terima "
         "wajib merujuk secara konsisten pada judul pekerjaan ini beserta nomor kontrak yang ditetapkan kemudian."),
        ("Lokasi Pekerjaan",
         f"Lokasi pelaksanaan atau penyerahan hasil pekerjaan berada di: {LOKASI_PLACEHOLDER}.\n"
         "Penyedia wajib melakukan peninjauan lapangan (site visit) apabila dijadwalkan pada masa penjelasan pekerjaan "
         "serta dianggap telah memahami kondisi geografis, akses masuk kendaraan/peralatan, ketersediaan utilitas, area "
         "kerja terbatas, dan seluruh batasan operasional fasilitas Pertamina yang sedang beroperasi aktif."),
        ("Filosofi Operasi",
         f"Pelaksanaan \"{o}\" harus selaras dengan filosofi operasi fasilitas Pertamina yang mengutamakan aspek "
         "keselamatan proses, keandalan sistem berkelanjutan, efisiensi operasional, serta kepatuhan terhadap standar "
         "HSSE dan tata kelola perusahaan.\n"
         "Selama pekerjaan berlangsung, Penyedia wajib memastikan kegiatan operasional terminal atau fasilitas sekitar "
         "tetap berjalan aman tanpa gangguan tak terencana melalui penerapan prosedur isolasi energi, izin kerja selamat, "
         "dan koordinasi harian bersama Pengawas Pekerjaan."),
        ("Referensi dan Standar Teknis",
         f"Seluruh tahapan pelaksanaan \"{o}\" wajib mengacu pada peraturan perundang-undangan Republik Indonesia yang "
         "berlaku, standar nasional (SNI), standar internasional yang relevan, serta pedoman teknis dan Tata Kerja "
         f"Organisasi/Individu (TKO/TKI) HSSE {ENTITAS_PLACEHOLDER}.\n"
         "Apabila terdapat perbedaan ketentuan antar standar, standar dengan persyaratan keselamatan dan mutu yang lebih "
         "ketat berlaku setelah mendapat persetujuan tertulis dari Direksi Pekerjaan."),
        ("Definisi dan Singkatan",
         "Untuk keseragaman penafsiran dalam RKS ini ditetapkan definisi dan singkatan sebagai berikut:\n"
         f"- Pemberi Kerja: {ENTITAS_PLACEHOLDER} sebagai pemilik dan pengguna hasil pekerjaan.\n"
         "- Penyedia: Badan usaha pemenang pengadaan yang terikat kontrak melaksanakan pekerjaan.\n"
         "- Direksi Pekerjaan: Pejabat yang ditunjuk Pemberi Kerja untuk memimpin dan mengendalikan pelaksanaan kontrak.\n"
         "- Pengawas Pekerjaan: Personel yang ditunjuk untuk mengawasi pelaksanaan teknis dan HSSE di lapangan.\n"
         "- HSSE: Health, Safety, Security, and Environment.\n"
         "- CSMS: Contractor Safety Management System.\n"
         "- RKS: Rencana Kerja dan Syarat-syarat beserta seluruh lampiran dan adendumnya."),
        ("Ringkasan Ruang Lingkup Pekerjaan",
         f"Secara garis besar, ruang lingkup pekerjaan \"{o}\" mencakup tahap persiapan dan pemenuhan izin kerja, "
         "mobilisasi sumber daya atau pengadaan material/peralatan sesuai spesifikasi teknis yang disetujui, pelaksanaan "
         "pekerjaan utama atau pengiriman dan instalasi di lokasi, pelaksanaan inspeksi dan pengujian penerimaan (FAT/SAT "
         "atau uji mutu), penerapan pengendalian risiko HSSE secara penuh, hingga pembersihan lokasi, penyusunan "
         "dokumen akhir, dan serah terima pekerjaan sebagaimana dirinci pada Lampiran II serta struktur BoQ pada Lampiran III."),
    ]
    out = [{"nomor": f"I.{i}", "judul": t, "isi": x} for i, (t, x) in enumerate(parts, 1)]
    out[5]["tabel_standar"] = _standar_teknis_rows(ctx)
    return out


def _tabel_teknis_lama(ctx: Ctx) -> dict:
    if ctx.jenis == "Barang":
        personil = [
            {"no": 1, "jabatan": "Penanggung Jawab Supply / Account Coordinator",
             "pengalaman": "[Minimal pengalaman pengadaan barang industri/migas sejenis]",
             "pendidikan": "[S1 Teknik / Manajemen]",
             "sertifikasi": "Surat Penunjukan Resmi Perusahaan"},
            {"no": 2, "jabatan": "QA/QC Specialist",
             "pengalaman": "[Minimal pengalaman inspeksi mutu dan pengujian barang (FAT/SAT)]",
             "pendidikan": "[D3 / S1 Teknik terkait]",
             "sertifikasi": "[Sertifikat Inspeksi Mutu / Kalibrasi terkait]"},
            {"no": 3, "jabatan": "Logistics & HSE Coordinator",
             "pengalaman": "[Minimal pengalaman koordinasi pengiriman, handling, dan K3 logistik]",
             "pendidikan": "[D3 / S1 terkait]",
             "sertifikasi": "[Sertifikat K3 / Keselamatan Transportasi & Handling]"},
        ]
        milestone = [
            {"no": 1, "tahapan": "Persiapan, Submittal Datasheet & Persetujuan Teknis",
             "durasi": "[Durasi Tahap 1]",
             "output": "Datasheet teknis, jadwal pengiriman, dan persetujuan Direksi Pekerjaan"},
            {"no": 2, "tahapan": "Pengadaan / Pabrikasi & Factory Acceptance Test (FAT)",
             "durasi": "[Durasi Tahap 2]",
             "output": "Barang siap kirim, sertifikat mutu pabrikan, dan laporan FAT"},
            {"no": 3, "tahapan": "Pengiriman, Inspeksi Kedatangan & Serah Terima di Lokasi",
             "durasi": "[Durasi Tahap 3]",
             "output": "Surat jalan, hasil pemeriksaan fisik/jumlah, dan Berita Acara Penerimaan"},
            {"no": 4, "tahapan": "Dokumentasi Akhir, Garansi & Penyelesaian Administrasi",
             "durasi": (f"Total {ctx.jangka_waktu_hari} hari kalender" if ctx.jangka_waktu_hari
                        else "[Total Jangka Waktu Pelaksanaan]"),
             "output": "Manual O&M, sertifikat garansi resmi, dan Berita Acara Serah Terima"},
        ]
        abl = [
            {"no": 1, "material": "[Unit Utama Barang / Peralatan]",
             "spesifikasi": "[Sesuai datasheet teknis, kapasitas, dan kondisi operasi pada Lampiran II]",
             "approved_brand": "[Sesuai Approved Brand List (ABL) / Pabrikan Resmi yang Disetujui]"},
            {"no": 2, "material": "[Komponen Pelengkap & Aksesori Pemasangan]",
             "spesifikasi": "[Baru, kompatibel penuh dengan unit utama, bersertifikat uji pabrikan]",
             "approved_brand": "[OEM atau Pabrikan Setara dengan Dukungan Resmi]"},
            {"no": 3, "material": "[Suku Cadang Awal (Spare Parts) & Consumables]",
             "spesifikasi": "[Sesuai rekomendasi pabrikan untuk masa operasi awal dan garansi]",
             "approved_brand": "[Original Equipment Manufacturer (OEM)]"},
        ]
    else:
        personil = [
            {"no": 1, "jabatan": "Project Manager / Penanggung Jawab Pekerjaan",
             "pengalaman": "[Minimal pengalaman memimpin pekerjaan sejenis]",
             "pendidikan": "[S1 Teknik terkait / sederajat]",
             "sertifikasi": "[Sertifikat Manajemen Proyek / SKA terkait]"},
            {"no": 2, "jabatan": "Site Engineer / QA-QC Engineer",
             "pengalaman": "[Minimal pengalaman pengendalian teknis, mutu, dan inspeksi lapangan]",
             "pendidikan": "[S1 Teknik terkait]",
             "sertifikasi": "[Sertifikat QA/QC / Keahlian Teknis Relevan]"},
            {"no": 3, "jabatan": "HSE Officer / Pengawas K3",
             "pengalaman": "[Minimal pengalaman pengawasan K3L di lingkungan migas/industri]",
             "pendidikan": "[D3 / S1 K3 atau Teknik]",
             "sertifikasi": "[Ahli K3 Umum Kemnaker / Sertifikat K3 Migas yang berlaku]"},
            {"no": 4, "jabatan": "Tenaga Teknis / Pelaksana Lapangan",
             "pengalaman": "[Minimal pengalaman teknis pelaksanaan pekerjaan sejenis]",
             "pendidikan": "[SMK / D3 Teknik terkait]",
             "sertifikasi": "[Sertifikat Kompetensi Teknis / Keterampilan Sesuai Bidang]"},
        ]
        milestone = [
            {"no": 1, "tahapan": "Persiapan, Perizinan Kerja (PTW) & Mobilisasi",
             "durasi": "[Durasi Tahap 1]",
             "output": "Rencana HSSE, metode kerja, JSA, serta kesiapan personel dan peralatan"},
            {"no": 2, "tahapan": "Pelaksanaan Pekerjaan Utama / Pengadaan & Instalasi",
             "durasi": "[Durasi Tahap 2]",
             "output": "Kemajuan fisik sesuai spesifikasi teknis serta laporan harian dan mingguan"},
            {"no": 3, "tahapan": "Pengujian, Inspeksi Akhir & Penyelesaian Punchlist",
             "durasi": "[Durasi Tahap 3]",
             "output": "Laporan hasil uji/inspeksi, verifikasi mutu, dan penutupan punchlist"},
            {"no": 4, "tahapan": "Demobilisasi, As-Built Drawing & Serah Terima Pertama (BAST I)",
             "durasi": (f"Total {ctx.jangka_waktu_hari} hari kalender" if ctx.jangka_waktu_hari
                        else "[Total Jangka Waktu Pelaksanaan]"),
             "output": "Area kerja bersih, dokumen akhir/as-built, dan BAST I"},
        ]
        abl = [
            {"no": 1, "material": "[Material / Komponen Utama Pekerjaan]",
             "spesifikasi": "[Sesuai spesifikasi teknis dan standar acuan pada Lampiran I & II]",
             "approved_brand": "[Sesuai Approved Brand List (ABL) Pertamina / Setara yang Disetujui]"},
            {"no": 2, "material": "[Material Pendukung & Consumable Teknis]",
             "spesifikasi": "[Baru, bersertifikat mutu pabrikan (mill/material certificate)]",
             "approved_brand": "[Pabrikan Bereputasi / Sesuai Persetujuan Direksi Pekerjaan]"},
            {"no": 3, "material": "[Peralatan Kerja & Alat Ukur Terkalibrasi]",
             "spesifikasi": "[Laik operasi dengan sertifikat kalibrasi/inspeksi yang masih berlaku]",
             "approved_brand": "[Sesuai Standar Keselamatan & Regulasi yang Berlaku]"},
        ]

    matriks_csms = [
        {
            "kualifikasi": "Kualifikasi Tinggi (High)",
            "low": "Boleh Mengikuti",
            "medium": "Boleh Mengikuti",
            "high": "Boleh Mengikuti [Wajib untuk Proyek Ini]" if ctx.csms == "Tinggi" else "Boleh Mengikuti",
        },
        {
            "kualifikasi": "Kualifikasi Sedang (Medium)",
            "low": "Boleh Mengikuti",
            "medium": "Boleh Mengikuti [Wajib untuk Proyek Ini]" if ctx.csms == "Sedang" else "Boleh Mengikuti",
            "high": "Tidak Boleh Mengikuti",
        },
        {
            "kualifikasi": "Kualifikasi Rendah (Low)",
            "low": "Boleh Mengikuti [Wajib untuk Proyek Ini]" if ctx.csms == "Rendah" else "Boleh Mengikuti",
            "medium": "Tidak Boleh Mengikuti",
            "high": "Tidak Boleh Mengikuti",
        },
    ]
    return {
        "personil_inti": personil,
        "milestone_jadwal": milestone,
        "spesifikasi_abl": abl,
        "matriks_csms": matriks_csms,
        "daftar_gambar": "[Diisi daftar gambar acuan / datasheet teknis proyek — terlampir terpisah.]",
    }


def _lampiran_iii_lama(ctx: Ctx) -> dict:
    o = ctx.objek
    if ctx.jenis == "Barang":
        rows = [
            ("I", f"Pengadaan Unit Utama Barang: {o}", "[Vol]", "[Unit]"),
            ("II", "Komponen Pelengkap, Aksesori, dan Suku Cadang Pendukung", "[Vol]", "[Set]"),
            ("III", "Pengujian Pabrik (FAT) dan Sertifikasi Mutu Pabrikan", "1", "Ls"),
            ("IV", "Pengemasan, Asuransi Pengangkutan, dan Pengiriman ke Lokasi Tujuan", "1", "Ls"),
            ("V", "Dokumentasi Teknis, Manual O&M, dan Garansi Purna Jual", "1", "Ls"),
        ]
    elif ctx.jenis == "Barang & Jasa":
        rows = [
            ("I", "Persiapan, Mobilisasi, Perizinan Kerja, dan Penerapan HSSE", "1", "Ls"),
            ("II", f"Pengadaan Barang / Material Utama: {o}", "[Vol]", "[Unit/Set]"),
            ("III", "Pengiriman, Handling, dan Asuransi Pengangkutan ke Lokasi", "1", "Ls"),
            ("IV", "Pekerjaan Pemasangan, Instalasi, dan Integrasi di Lokasi", "[Vol]", "[Sat]"),
            ("V", "Pengujian (FAT/SAT), Commissioning, dan Uji Terima", "1", "Ls"),
            ("VI", "Demobilisasi, Pelatihan, Dokumentasi Akhir, dan Garansi", "1", "Ls"),
        ]
    else:
        rows = [
            ("I", "Persiapan, Mobilisasi, Pengurusan Izin Kerja, dan Fasilitas Sementara", "1", "Ls"),
            ("II", "Penerapan Sistem Manajemen HSSE, APD, dan Pengawasan Keselamatan", "1", "Ls"),
            ("III", f"Pelaksanaan Pekerjaan Utama: {o}", "[Vol]", "[Sat]"),
            ("IV", "Pekerjaan Pendukung, Pengujian, dan Inspeksi Pengendalian Mutu", "[Vol]", "[Sat]"),
            ("V", "Pembersihan Lokasi, Demobilisasi, dan Penyusunan Dokumen Akhir (As-Built/Laporan)", "1", "Ls"),
        ]
    return {
        "judul_bagian": "STRUKTUR BILL OF QUANTITY (BoQ — TANPA HARGA)",
        "catatan": ("Struktur rincian item pekerjaan (Unpriced BoQ) sebagai acuan penyusunan penawaran harga penyedia. "
                    "Kolom harga dikosongkan pada dokumen RKS."),
        "items": [
            {"no": no, "uraian": uraian, "volume": vol, "satuan": sat,
             "material": "[Diisi Penawar]", "jasa": "[Diisi Penawar]"}
            for no, uraian, vol, sat in rows
        ],
    }


# ---- Isi bawaan format v2 per sub-jenis (kontrak-01 §5.4a) ----------------------------------------
_SUB_BARU = ("pemeliharaan", "konsultansi", "layanan_lokasi", "angkutan_sewa", "ti")


def _cabang(ctx: Ctx) -> tuple[str, Ctx]:
    """Pilih cabang isi bawaan. Kembalikan (nama cabang, ctx untuk cabang lama bila berlaku).

    "Barang & Jasa" -> cabang lama; sub_jenis baru -> cabang sub-jenis; konstruksi/barang -> cabang lama
    "Jasa"/"Barang" persis; sub_jenis kosong -> perilaku lama per `jenis`.
    """
    if ctx.jenis == "Barang & Jasa":
        return "lama", ctx
    if ctx.sub_jenis in _SUB_BARU:
        return ctx.sub_jenis, ctx
    if ctx.sub_jenis == "konstruksi":
        return "lama", replace(ctx, jenis="Jasa", sub_jenis=None)
    if ctx.sub_jenis == "barang":
        return "lama", replace(ctx, jenis="Barang", sub_jenis=None)
    return "lama", ctx


def _durasi_total(ctx: Ctx) -> str:
    return f"Total {ctx.jangka_waktu_hari} hari kalender" if ctx.jangka_waktu_hari else "[Total Jangka Waktu Pelaksanaan]"


def _personil(rows: list[tuple]) -> list[dict]:
    return [{"no": i, "jabatan": j, "pengalaman": p, "pendidikan": d, "sertifikasi": s}
            for i, (j, p, d, s) in enumerate(rows, 1)]


def _milestone(ctx: Ctx, rows: list[tuple]) -> list[dict]:
    out = []
    for i, (tahapan, output) in enumerate(rows, 1):
        durasi = _durasi_total(ctx) if i == len(rows) else f"[Durasi Tahap {i}]"
        out.append({"no": i, "tahapan": tahapan, "durasi": durasi, "output": output})
    return out


def _abl(rows: list[tuple]) -> list[dict]:
    return [{"no": i, "material": m, "spesifikasi": s, "approved_brand": b} for i, (m, s, b) in enumerate(rows, 1)]


def _tabel_teknis_sub(ctx: Ctx, sub: str) -> dict:
    if sub == "pemeliharaan":
        base = _tabel_teknis_lama(replace(ctx, jenis="Jasa", sub_jenis=None))
        base["milestone_jadwal"] = _milestone(ctx, [
            ("Persiapan, Izin Kerja & Mobilisasi",
             "Rencana HSSE, metode kerja, analisis risiko, izin kerja, serta kesiapan personel dan peralatan"),
            ("Pemeriksaan Kondisi Awal & Penetapan Lingkup Perbaikan",
             "Laporan kondisi awal, daftar temuan, dan lingkup perbaikan yang disetujui Direksi Pekerjaan"),
            ("Pelaksanaan Pemeliharaan/Perbaikan",
             "Kemajuan fisik sesuai lingkup yang disetujui serta laporan harian dan mingguan"),
            ("Pengujian, Uji Fungsi & Serah Terima",
             "Laporan hasil uji fungsi, dokumen akhir pekerjaan, dan Berita Acara Serah Terima"),
        ])
        return base
    if sub == "konsultansi":
        personil = _personil([
            ("Ketua Tim (Team Leader)", "[Minimal pengalaman memimpin pekerjaan konsultansi sejenis]",
             "[S1 / S2 bidang terkait]", "[Sertifikat keahlian sesuai bidang kajian]"),
            ("Tenaga Ahli Utama [bidang]", "[Minimal pengalaman di bidang keahlian yang dibutuhkan]",
             "[S1 / S2 bidang terkait]", "[Sertifikat keahlian utama / SKA terkait]"),
            ("Tenaga Ahli Pendukung", "[Minimal pengalaman mendukung kajian atau perencanaan sejenis]",
             "[S1 bidang terkait]", "[Sertifikat keahlian pendukung bila dipersyaratkan]"),
            ("Asisten/Surveyor", "[Minimal pengalaman pengumpulan data atau survei lapangan]",
             "[D3 / S1 terkait]", "[Sertifikat pelatihan survei atau pengolahan data bila ada]"),
        ])
        milestone = _milestone(ctx, [
            ("Laporan Pendahuluan & Persetujuan Metodologi",
             "Laporan pendahuluan, rencana kerja, dan persetujuan metodologi oleh Direksi Pekerjaan"),
            ("Pengumpulan Data/Survei", "Data primer dan sekunder yang telah dikumpulkan dan diverifikasi"),
            ("Analisis & Laporan Antara", "Hasil analisis awal dan laporan antara untuk dibahas bersama Pemberi Kerja"),
            ("Laporan Akhir & Presentasi", "Laporan akhir yang telah direvisi, bahan presentasi, dan Berita Acara Penyelesaian"),
        ])
        abl = _abl([
            ("[Perangkat Lunak/Alat Survei Pendukung]", "[Berlisensi atau terkalibrasi, sesuai kebutuhan kajian]",
             "[Sesuai ketentuan lisensi atau sertifikat kalibrasi yang berlaku]"),
            ("[Data & Literatur Acuan]", "[Sumber data resmi dan literatur yang dapat ditelusuri]",
             "[Sumber resmi atau yang disetujui Direksi Pekerjaan]"),
        ])
    elif sub == "layanan_lokasi":
        personil = _personil([
            ("Koordinator/Supervisor Layanan", "[Minimal pengalaman mengelola layanan sejenis di lokasi industri]",
             "[SMA / D3 / S1 terkait]", "[Sertifikat supervisor atau pelatihan layanan terkait]"),
            ("Petugas Layanan [jenis layanan]", "[Minimal pengalaman melaksanakan layanan sejenis]",
             "[SMA / SMK terkait]", "[Sertifikat pelatihan layanan sesuai bidang]"),
            ("Petugas Cadangan", "[Minimal pengalaman melaksanakan layanan sejenis]",
             "[SMA / SMK terkait]", "[Sertifikat pelatihan layanan sesuai bidang]"),
            ("Petugas HSE", "[Minimal pengalaman pengawasan K3 di lingkungan industri]",
             "[D3 / S1 K3 atau terkait]", "[Sertifikat K3 yang berlaku]"),
        ])
        milestone = _milestone(ctx, [
            ("Mobilisasi & Orientasi Lokasi", "Personel dan peralatan siap, induksi keselamatan, dan orientasi area kerja"),
            ("Layanan Berjalan", "Layanan terlaksana sesuai jadwal dan standar tingkat layanan, laporan harian"),
            ("Evaluasi Kinerja/SLA Berkala", "Laporan evaluasi kinerja berkala dan tindak lanjut atas temuan"),
            ("Demobilisasi & Serah Terima", "Area kerja dikembalikan, inventaris diserahkan, dan Berita Acara Serah Terima"),
        ])
        abl = _abl([
            ("[Peralatan Kerja Layanan]", "[Laik pakai, sesuai kebutuhan layanan, dan terawat]",
             "[Sesuai standar mutu layanan dan persetujuan Direksi Pekerjaan]"),
            ("[Bahan Habis Pakai]", "[Memenuhi standar mutu dan keamanan bahan, tersedia sesuai kebutuhan]",
             "[Merek atau produk setara yang disetujui Direksi Pekerjaan]"),
            ("[Seragam & APD]", "[Sesuai jenis layanan dan ketentuan keselamatan di lokasi]",
             "[Sesuai standar keselamatan dan regulasi yang berlaku]"),
        ])
    elif sub == "angkutan_sewa":
        personil = _personil([
            ("Koordinator Armada", "[Minimal pengalaman mengelola armada atau layanan angkutan sejenis]",
             "[D3 / S1 terkait]", "[Sertifikat manajemen armada atau keselamatan transportasi]"),
            ("Pengemudi/Operator", "[Minimal pengalaman mengoperasikan armada sejenis]",
             "[SMA / SMK terkait]", "[SIM atau sertifikat operator sesuai jenis armada]"),
            ("Mekanik", "[Minimal pengalaman perawatan armada sejenis]",
             "[SMK / D3 teknik terkait]", "[Sertifikat kompetensi mekanik bila dipersyaratkan]"),
        ])
        milestone = _milestone(ctx, [
            ("Penyerahan Armada & Inspeksi Kelaikan", "Armada diserahkan, hasil inspeksi kelaikan, dan dokumen armada lengkap"),
            ("Operasional Berjalan", "Armada beroperasi sesuai kebutuhan, laporan penggunaan dan catatan perjalanan"),
            ("Pemeliharaan Berkala & Evaluasi SLA", "Catatan perawatan berkala dan laporan evaluasi pemenuhan tingkat layanan"),
            ("Pengembalian Armada", "Armada dikembalikan dalam kondisi sesuai ketentuan dan Berita Acara Pengembalian"),
        ])
        abl = _abl([
            ("[Armada Utama (jenis kendaraan/alat)]", "[Sesuai jenis, kapasitas, dan usia maksimal pada Lampiran II]",
             "[Sesuai merek dan tipe yang disetujui Direksi Pekerjaan]"),
            ("[Armada Pengganti]", "[Setara atau lebih baik dari armada utama, tersedia dalam waktu yang ditetapkan]",
             "[Sesuai merek dan tipe yang disetujui Direksi Pekerjaan]"),
            ("[Perlengkapan Keselamatan Armada]", "[Lengkap dan laik sesuai ketentuan keselamatan yang berlaku]",
             "[Sesuai standar keselamatan dan regulasi yang berlaku]"),
        ])
    else:  # ti
        personil = _personil([
            ("Project Manager TI", "[Minimal pengalaman memimpin proyek TI sejenis]",
             "[S1 Teknik Informatika / Sistem Informasi / terkait]", "[Sertifikat manajemen proyek TI]"),
            ("System Analyst", "[Minimal pengalaman analisis kebutuhan dan perancangan sistem]",
             "[S1 Teknik Informatika / Sistem Informasi / terkait]", "[Sertifikat analisis bisnis atau arsitektur sistem]"),
            ("Developer/Engineer", "[Minimal pengalaman pengembangan atau konfigurasi sistem sejenis]",
             "[S1 / D3 bidang TI]", "[Sertifikat teknologi yang digunakan]"),
            ("QA/Tester", "[Minimal pengalaman pengujian perangkat lunak]",
             "[S1 / D3 bidang TI]", "[Sertifikat pengujian perangkat lunak bila ada]"),
            ("Helpdesk/Support", "[Minimal pengalaman dukungan pengguna dan penanganan insiden]",
             "[D3 / S1 bidang TI]", "[Sertifikat layanan TI bila ada]"),
        ])
        milestone = _milestone(ctx, [
            ("Analisis Kebutuhan & Desain", "Dokumen kebutuhan, rancangan sistem, dan persetujuan Direksi Pekerjaan"),
            ("Pengembangan/Konfigurasi", "Sistem terbangun atau terkonfigurasi, demo berkala, dan laporan kemajuan"),
            ("UAT & Migrasi Data", "Hasil UAT bersama pengguna, data termigrasi, dan perbaikan temuan"),
            ("Go-Live & Dukungan Purna", "Sistem beroperasi, dokumentasi dan pelatihan pengguna, serta Berita Acara Serah Terima"),
        ])
        abl = _abl([
            ("[Lisensi Perangkat Lunak]", "[Berlisensi resmi, sesuai kebutuhan sistem dan jumlah pengguna]",
             "[Sesuai produk dan versi yang disetujui Direksi Pekerjaan]"),
            ("[Perangkat Keras/Infrastruktur]", "[Sesuai kebutuhan kinerja dan ketersediaan sistem]",
             "[Sesuai merek dan tipe yang disetujui Direksi Pekerjaan]"),
            ("[Layanan Cloud/Hosting]", "[Memenuhi persyaratan keamanan data dan ketersediaan layanan]",
             "[Sesuai penyedia layanan yang disetujui Direksi Pekerjaan]"),
        ])
    base = _tabel_teknis_lama(replace(ctx, jenis="Jasa", sub_jenis=None))
    base["personil_inti"], base["milestone_jadwal"], base["spesifikasi_abl"] = personil, milestone, abl
    return base


def baseline_tabel_teknis(ctx: Ctx) -> dict:
    cabang, c = _cabang(ctx)
    return _tabel_teknis_lama(c) if cabang == "lama" else _tabel_teknis_sub(ctx, cabang)


_BOQ_SUB = {
    "konsultansi": [
        ("I", "Biaya Personil (Tenaga Ahli)", "[Vol]", "[OB]"),
        ("II", "Biaya Non-Personil", "[Vol]", "[Sat]"),
        ("III", "Survei/Pengumpulan Data", "[Vol]", "[Sat]"),
        ("IV", "Pelaporan & Presentasi", "1", "Ls"),
    ],
    "layanan_lokasi": [
        ("I", "Biaya Personil per Bulan", "[Vol]", "[OB]"),
        ("II", "Bahan Habis Pakai", "[Vol]", "[Sat]"),
        ("III", "Peralatan Kerja", "[Vol]", "[Sat]"),
        ("IV", "Seragam & APD", "[Vol]", "[Sat]"),
        ("V", "Biaya Manajemen", "1", "Ls"),
    ],
    "angkutan_sewa": [
        ("I", "Sewa Armada", "[Vol]", "[unit-bulan]"),
        ("II", "Pengemudi/Operator", "[Vol]", "[OB]"),
        ("III", "Pemeliharaan & Armada Pengganti", "1", "Ls"),
        ("IV", "Asuransi", "1", "Ls"),
    ],
    "ti": [
        ("I", "Analisis & Desain", "1", "Ls"),
        ("II", "Pengembangan/Konfigurasi", "[Vol]", "[Sat]"),
        ("III", "Lisensi & Infrastruktur", "[Vol]", "[Sat]"),
        ("IV", "Pelatihan Pengguna", "[Vol]", "[Sat]"),
        ("V", "Dukungan & Pemeliharaan", "[Vol]", "[Sat]"),
    ],
}


def baseline_lampiran_iii(ctx: Ctx) -> dict:
    cabang, c = _cabang(ctx)
    if cabang == "lama":
        return _lampiran_iii_lama(c)
    base = _lampiran_iii_lama(replace(ctx, jenis="Jasa", sub_jenis=None))
    if cabang == "pemeliharaan":
        rows = [
            ("I", "Persiapan, Mobilisasi, Izin Kerja, dan Penerapan HSSE", "1", "Ls"),
            ("II", "Pemeriksaan Kondisi Awal", "1", "Ls"),
            ("III", f"Pekerjaan Pemeliharaan/Perbaikan Utama: {ctx.objek}", "[Vol]", "[Sat]"),
            ("IV", "Penggantian Suku Cadang/Material", "[Vol]", "[Sat]"),
            ("V", "Pengujian & Dokumen Akhir", "1", "Ls"),
        ]
    else:
        rows = _BOQ_SUB[cabang]
    base["items"] = [{"no": no, "uraian": uraian, "volume": vol, "satuan": sat,
                      "material": "[Diisi Penawar]", "jasa": "[Diisi Penawar]"} for no, uraian, vol, sat in rows]
    return base


_STANDAR_SUB = {
    "konsultansi": [
        ("Pedoman Pengadaan & CSMS Pertamina", "Ketentuan Tata Kerja Pengadaan Barang/Jasa dan CSMS {E}"),
        ("ISO 9001:2015", "Quality Management Systems — Persyaratan Sistem Manajemen Mutu Pekerjaan Konsultansi"),
        ("Standar/Kode Etik Profesi [bidang]", "Standar Keahlian dan Kode Etik Profesi yang Berlaku pada Bidang Pekerjaan"),
        ("UU No. 27 Tahun 2022 (PDP)", "Pelindungan Data Pribadi dalam Pengumpulan dan Pengolahan Data Kajian"),
    ],
    "layanan_lokasi": [
        ("UU No. 1 Tahun 1970", "Keselamatan Kerja dan Peraturan Pelaksanaan K3 Nasional"),
        ("ISO 45001:2018", "Occupational Health and Safety Management Systems"),
        ("Regulasi Ketenagakerjaan yang Berlaku", "Ketentuan Hubungan Kerja, Upah, dan Jaminan Sosial Tenaga Kerja Penyedia"),
        ("Standar Higiene/Mutu Layanan [bidang]", "Standar Mutu dan Higiene yang Relevan dengan Jenis Layanan di Lokasi"),
        ("Pedoman CSMS Pertamina", "Contractor Safety Management System {E}"),
    ],
    "angkutan_sewa": [
        ("UU No. 22 Tahun 2009 (LLAJ)", "Lalu Lintas dan Angkutan Jalan serta Peraturan Pelaksanaannya"),
        ("ISO 39001", "Road Traffic Safety Management Systems — Sistem Manajemen Keselamatan Lalu Lintas Jalan"),
        ("ISO 45001:2018", "Occupational Health and Safety Management Systems"),
        ("Pedoman CSMS & Defensive Driving Pertamina", "Contractor Safety Management System dan Pelatihan Mengemudi Defensif {E}"),
    ],
    "ti": [
        ("ISO/IEC 27001", "Information Security Management Systems — Persyaratan Sistem Manajemen Keamanan Informasi"),
        ("ISO/IEC 25010", "Systems and Software Quality Models — Model Mutu Sistem dan Perangkat Lunak"),
        ("UU No. 27 Tahun 2022 (PDP)", "Pelindungan Data Pribadi dalam Pengelolaan Sistem dan Data Pengguna"),
        ("PP No. 71 Tahun 2019 (PSTE)", "Penyelenggaraan Sistem dan Transaksi Elektronik"),
    ],
}


def _standar_teknis_rows(ctx: Ctx) -> list[dict]:
    cabang, c = _cabang(ctx)
    if cabang == "pemeliharaan":
        return _standar_teknis_rows_lama(replace(ctx, jenis="Jasa", sub_jenis=None))
    if cabang == "lama":
        return _standar_teknis_rows_lama(c)
    return [{"no": i, "kode": kode, "judul": judul.replace("{E}", ENTITAS_PLACEHOLDER)}
            for i, (kode, judul) in enumerate(_STANDAR_SUB[cabang], 1)]


# ---- Lampiran II: katalog subbab ------------------------------------------------------------------
def _templates_lama(ctx: Ctx) -> dict:
    o = ctx.objek
    tinggi = ctx.csms == "Tinggi"
    hsse_open = (
        "Karena berisiko tinggi, setiap kegiatan berisiko wajib dilengkapi analisis keselamatan pekerjaan, izin kerja khusus, dan pengawasan HSSE penuh waktu.\n"
        if tinggi else "Penyedia wajib mengendalikan risiko sesuai tingkat tersebut melalui analisis risiko dan izin kerja.\n")
    return {
        "umum": ("Umum dan Lokasi Pekerjaan",
                 f"Bagian ini menguraikan batasan dan lingkup umum pekerjaan \"{o}\".\n"
                 "Penyedia bertanggung jawab atas seluruh tenaga kerja, material, peralatan, pengawasan, dan jasa pendukung yang diperlukan hingga pekerjaan selesai dan diterima.\n"
                 "Lokasi pekerjaan: [lokasi pekerjaan]. Penyedia wajib mematuhi aturan akses, jam kerja, dan batasan operasional pada lokasi tersebut.\n"
                 "Hal-hal yang tidak diuraikan secara rinci namun lazim diperlukan agar pekerjaan berfungsi sebagaimana mestinya tetap menjadi tanggung jawab Penyedia."),
        "persiapan": ("Persiapan dan Mobilisasi",
                      "Sebelum mulai kerja Penyedia wajib menyerahkan dokumen persiapan untuk persetujuan Direksi Pekerjaan:\n"
                      "- Rencana kerja, jadwal rinci, dan struktur organisasi pelaksana.\n"
                      "- Rencana HSSE, analisis risiko pekerjaan, dan izin kerja yang diperlukan.\n"
                      "- Daftar personel dan peralatan beserta bukti kompetensi dan kelaikan.\n"
                      "Mobilisasi personel, peralatan, dan material ke lokasi dilakukan setelah persetujuan dokumen persiapan, termasuk penyiapan fasilitas kerja sementara dan penataan area kerja."),
        "utama": ("Lingkup Pekerjaan Utama",
                  f"Pekerjaan utama mencakup seluruh kegiatan yang diperlukan untuk menyelesaikan \"{o}\", meliputi:\n"
                  "- Pemeriksaan kondisi awal dan pencatatan hasil sebelum pekerjaan dimulai.\n"
                  "- Pelaksanaan pekerjaan inti sesuai gambar kerja, spesifikasi teknis, dan metode yang disetujui.\n"
                  "- Perbaikan atau penyesuaian atas temuan yang ditemukan selama pelaksanaan, dengan persetujuan Direksi Pekerjaan.\n"
                  "- Pembersihan area kerja dan pemulihan kondisi lokasi setelah pekerjaan selesai.\n"
                  "Rincian volume dan item pekerjaan mengikuti Bill of Quantity: [rujukan BoQ]."),
        "material": ("Material dan Peralatan",
                     "Seluruh material yang dipasok Penyedia harus baru, sesuai spesifikasi, dan dilengkapi sertifikat pabrik atau bukti mutu yang sah.\n"
                     "Material yang tidak sesuai spesifikasi wajib diganti atas biaya Penyedia.\n"
                     "Peralatan harus laik operasi, memiliki sertifikat kalibrasi atau inspeksi yang masih berlaku, dan dioperasikan oleh personel bersertifikat.\n"
                     "Penyedia menyampaikan daftar material dan peralatan untuk disetujui sebelum digunakan."),
        "metode": ("Metode Pelaksanaan",
                   "Penyedia menyusun dan menyampaikan metode pelaksanaan tertulis untuk setiap kegiatan utama sebelum dikerjakan, mencakup urutan kerja, sumber daya, titik pemeriksaan, dan pengendalian risiko.\n"
                   "Pekerjaan hanya dimulai setelah metode disetujui Direksi Pekerjaan. Perubahan metode di lapangan wajib disetujui kembali secara tertulis.\n"
                   "Penyedia wajib menjaga kelangsungan operasi fasilitas yang berdekatan dan mengikuti prosedur isolasi serta izin kerja yang berlaku."),
        "mutu": ("Pengujian, Inspeksi, dan Pengendalian Mutu",
                 "Penyedia menerapkan rencana mutu dan inspeksi yang disetujui, mencakup pemeriksaan material masuk, pemeriksaan selama pekerjaan, dan pengujian akhir.\n"
                 "Hasil pengujian dan inspeksi dicatat dalam laporan yang ditandatangani dan diserahkan kepada Direksi Pekerjaan.\n"
                 "Direksi Pekerjaan berhak menyaksikan setiap pengujian. Pekerjaan yang tidak memenuhi kriteria penerimaan wajib diperbaiki atau diulang atas biaya Penyedia.\n"
                 "Metode dan kriteria penerimaan mengacu pada standar yang tercantum pada Lampiran I: [standar pengujian yang berlaku]."),
        "personel": ("Tenaga Kerja dan Pengawasan Pekerjaan",
                     "Penyedia menempatkan penanggung jawab lapangan, pengawas pelaksanaan, dan petugas HSSE yang kompeten selama pekerjaan berlangsung.\n"
                     "Seluruh tenaga kerja wajib memiliki sertifikat kompetensi yang relevan dan telah mengikuti induksi keselamatan di lokasi.\n"
                     "Pengawasan oleh Pemberi Kerja dilakukan oleh Pengawas Pekerjaan sebagaimana tercantum pada tabel ketentuan. Penyedia wajib memberikan akses dan data yang diperlukan untuk pengawasan.\n"
                     "Penggantian personel inti hanya dapat dilakukan dengan persetujuan tertulis Direksi Pekerjaan dan pengganti berkualifikasi setara atau lebih tinggi."),
        "hsse": ("Keselamatan, Kesehatan Kerja, dan Lingkungan (HSSE)",
                 f"Pekerjaan ini berkualifikasi CSMS {ctx.csms_text}. " + hsse_open +
                 "Penyedia wajib:\n- Menyediakan dan memastikan penggunaan alat pelindung diri sesuai jenis pekerjaan.\n"
                 "- Melaksanakan pertemuan keselamatan harian sebelum pekerjaan dimulai.\n"
                 "- Melaporkan setiap insiden dan nyaris celaka dalam batas waktu yang ditetapkan Pemberi Kerja.\n"
                 "- Mengelola limbah dan mencegah pencemaran sesuai ketentuan lingkungan.\n"
                 "Pemberi Kerja berhak menghentikan pekerjaan yang tidak memenuhi ketentuan HSSE tanpa kompensasi apa pun kepada Penyedia."),
        "jadwal": ("Jadwal dan Pelaporan",
                   f"Jangka waktu pelaksanaan: {_jangka(ctx)}\n"
                   "Penyedia menyampaikan jadwal rinci (kurva S) untuk persetujuan dan memperbaruinya bila terjadi perubahan yang disetujui.\n"
                   "Laporan yang wajib disampaikan:\n- Laporan harian kegiatan dan kondisi HSSE.\n- Laporan mingguan kemajuan terhadap jadwal.\n"
                   "- Laporan bulanan atau laporan akhir yang memuat dokumentasi foto dan hasil pengujian.\n"
                   "Keterlambatan dikenakan denda sesuai ketentuan kontrak."),
        "serah": ("Serah Terima dan Dokumen Akhir",
                  "Serah terima dilakukan setelah seluruh pekerjaan selesai, lulus pengujian, dan area kerja bersih.\n"
                  "Dokumen yang diserahkan Penyedia:\n- Gambar sesuai pelaksanaan (as-built) bila ada perubahan.\n"
                  "- Laporan hasil pengujian dan inspeksi serta sertifikat material.\n- Dokumentasi pekerjaan dan Berita Acara pemeriksaan.\n"
                  "- Manual dan catatan pemeliharaan untuk hasil pekerjaan yang memerlukannya.\n"
                  "Masa pemeliharaan dimulai sejak Berita Acara Serah Terima Pertama ditandatangani."),
        "spek": ("Spesifikasi Teknis Barang",
                 f"Barang yang disediakan untuk \"{o}\" harus memenuhi spesifikasi teknis berikut dan dinyatakan dalam lembar data (datasheet) pada penawaran:\n"
                 "- Jenis, tipe, kapasitas, dan material konstruksi: [spesifikasi teknis barang].\n"
                 "- Kondisi operasi dan lingkungan penggunaan: [kondisi operasi].\n"
                 "- Kuantitas yang dibutuhkan: [kuantitas dan satuan].\n"
                 "Barang yang ditawarkan harus baru, belum pernah digunakan, dan produksi terbaru."),
        "standar": ("Standar dan Jaminan Mutu",
                    "Barang wajib memenuhi standar nasional dan internasional yang relevan: [daftar standar]. "
                    "Penyedia melampirkan sertifikat mutu pabrikan dan hasil uji tipe.\n"
                    "Pemberi Kerja berhak memeriksa barang di pabrik atau gudang sebelum pengiriman (inspeksi pihak ketiga bila diperlukan)."),
        "kirim": ("Pengiriman dan Penerimaan",
                  "Penyedia bertanggung jawab atas pengemasan, pengangkutan, dan pengiriman barang hingga tempat tujuan: [tempat penyerahan barang].\n"
                  "Barang dikemas agar terlindung dari kerusakan selama pengangkutan dan diberi penandaan yang jelas.\n"
                  "Penerimaan dilakukan melalui pemeriksaan jumlah, kondisi, dan kelengkapan dokumen. Barang yang rusak atau tidak sesuai wajib diganti atas biaya Penyedia."),
        "uji": ("Pengujian dan Penerimaan Barang",
                "Pengujian penerimaan dilakukan di pabrik (FAT) dan/atau di lokasi (SAT) sesuai rencana pengujian yang disetujui.\n"
                "Hasil pengujian dicatat dan ditandatangani kedua pihak. Barang diterima secara resmi setelah memenuhi seluruh kriteria penerimaan dan Berita Acara Penerimaan ditandatangani."),
        "garansi": ("Garansi dan Layanan Purna Jual",
                    "Penyedia memberikan garansi atas cacat material dan kerja selama [masa garansi] sejak penerimaan.\n"
                    "Selama masa garansi Penyedia wajib memperbaiki atau mengganti barang yang cacat dalam waktu respons [waktu respons] atas biaya sendiri.\n"
                    "Penyedia menjamin ketersediaan suku cadang dan layanan purna jual selama [masa ketersediaan suku cadang]."),
        "dok": ("Dokumentasi dan Pelatihan",
                "Penyedia menyerahkan dokumentasi teknis: manual operasi dan pemeliharaan, gambar teknis, sertifikat, dan daftar suku cadang yang direkomendasikan.\n"
                "Bila diperlukan, Penyedia memberikan pelatihan operasi dan pemeliharaan kepada personel Pemberi Kerja: [jumlah peserta dan durasi pelatihan]."),
    }


_SUBBAB_KEYS = {
    "Jasa": ("umum", "persiapan", "utama", "material", "metode", "mutu", "personel", "hsse", "jadwal", "serah"),
    "Barang": ("umum", "spek", "standar", "kirim", "uji", "garansi", "dok", "hsse", "jadwal", "serah"),
    "Barang & Jasa": ("umum", "spek", "persiapan", "utama", "metode", "mutu", "personel", "hsse", "jadwal", "serah"),
}


def _templates_sub(ctx: Ctx) -> dict:
    """Template subbab Lampiran II untuk sub-jenis di luar konstruksi/barang (kontrak-01 §5.4)."""
    o = ctx.objek
    return {
        "kondisi_awal": ("Pemeriksaan Kondisi Awal",
                         f"Sebelum pekerjaan perbaikan atau pemeliharaan \"{o}\" dimulai, Penyedia bersama Direksi Pekerjaan melakukan inspeksi awal terhadap kondisi aset di lokasi.\n"
                         "Seluruh temuan dicatat dan didokumentasikan dengan foto, pengukuran, dan data pendukung lain yang relevan.\n"
                         "Penyedia menyusun laporan kondisi awal yang menjadi dasar penetapan lingkup pekerjaan dan disetujui Direksi Pekerjaan sebelum kegiatan utama dimulai.\n"
                         "Hasil inspeksi awal: [ringkasan kondisi awal yang diketahui]."),
        "metodologi": ("Pendekatan dan Metodologi",
                       f"Penyedia menguraikan pendekatan kerja untuk menyelesaikan \"{o}\", mencakup tahapan kegiatan, sumber data yang digunakan, dan cara analisis.\n"
                       "Tahapan utama pekerjaan: [tahapan pekerjaan konsultansi].\n"
                       "Data yang digunakan harus berasal dari sumber yang dapat ditelusuri dan disepakati dengan Pemberi Kerja.\n"
                       "Metodologi wajib disampaikan secara tertulis dan disetujui Direksi Pekerjaan sebelum pekerjaan lapangan atau analisis dimulai."),
        "tenaga_ahli": ("Tenaga Ahli",
                        "Penyedia menyediakan tenaga ahli sesuai kebutuhan pekerjaan dengan posisi: [daftar posisi tenaga ahli].\n"
                        "Setiap tenaga ahli wajib memenuhi kualifikasi pendidikan, sertifikasi, dan pengalaman minimal yang tercantum pada tabel personil inti.\n"
                        "Penggantian tenaga ahli tidak diperbolehkan tanpa persetujuan tertulis Direksi Pekerjaan, dan pengganti harus berkualifikasi setara atau lebih tinggi.\n"
                        "Penyedia wajib memastikan keterlibatan tenaga ahli sesuai penugasan dan jadwal yang disepakati."),
        "keluaran": ("Keluaran dan Laporan",
                     "Penyedia wajib menyerahkan laporan pendahuluan, laporan antara, dan laporan akhir sesuai jadwal pekerjaan.\n"
                     "Format laporan mengikuti ketentuan Direksi Pekerjaan, dengan jumlah salinan cetak dan digital sebanyak [jumlah].\n"
                     "Setiap laporan diserahkan untuk ditelaah, dan Penyedia wajib memperbaiki sesuai masukan Direksi Pekerjaan.\n"
                     "Mekanisme persetujuan: laporan dianggap diterima setelah mendapat persetujuan tertulis dari Direksi Pekerjaan."),
        "kerahasiaan": ("Kerahasiaan dan Kepemilikan Data",
                        "Seluruh data, informasi, dan hasil pekerjaan yang dihasilkan dalam kontrak ini merupakan milik Pemberi Kerja.\n"
                        "Penyedia dilarang mempublikasikan, mengungkapkan, atau menggunakan data tersebut untuk kepentingan lain tanpa persetujuan tertulis Pemberi Kerja.\n"
                        "Pada akhir kontrak Penyedia wajib mengembalikan seluruh data dan dokumen, serta menghapus salinan yang tidak diperlukan.\n"
                        "Kewajiban kerahasiaan berlaku selama [masa kerahasiaan] setelah kontrak berakhir."),
        "sla": ("Standar Tingkat Layanan (SLA)",
                f"Layanan \"{o}\" wajib memenuhi standar tingkat layanan (Service Level Agreement) yang ditetapkan Pemberi Kerja.\n"
                "Indikator layanan dan target yang harus dicapai: [indikator dan target].\n"
                "Waktu respons terhadap permintaan atau keluhan: [waktu respons].\n"
                "Pengukuran SLA dilakukan secara berkala berdasarkan catatan layanan dan hasil verifikasi Pengawas Pekerjaan."),
        "shift": ("Jadwal Kerja dan Shift",
                  "Penyedia melaksanakan layanan sesuai jam layanan yang ditetapkan, yaitu [jam layanan].\n"
                  "Pembagian shift dan penempatan personel disusun Penyedia dan disetujui Direksi Pekerjaan sebelum layanan dimulai.\n"
                  "Penyedia wajib menyiapkan personel cadangan agar layanan tetap berjalan penuh bila terjadi absensi, cuti, atau pergantian personel.\n"
                  "Seluruh personel wajib mematuhi aturan akses dan jam kerja di lokasi."),
        "peralatan_bahan": ("Peralatan dan Bahan Habis Pakai",
                            "Penyedia menyediakan seluruh peralatan kerja dan bahan habis pakai yang diperlukan, dengan daftar minimal: [daftar peralatan].\n"
                            "Peralatan harus laik pakai, terawat, dan aman digunakan. Bahan habis pakai harus memenuhi standar mutu dan keamanan yang berlaku.\n"
                            "Peralatan atau bahan yang rusak atau tidak memenuhi standar wajib diganti segera atas biaya Penyedia.\n"
                            "Daftar peralatan dan bahan disampaikan kepada Direksi Pekerjaan untuk disetujui sebelum layanan dimulai."),
        "kinerja": ("Evaluasi Kinerja dan Penalti Layanan",
                    "Pemberi Kerja mengevaluasi kinerja Penyedia secara berkala setiap [periode] berdasarkan indikator SLA.\n"
                    "Penilaian mencakup ketepatan layanan, kualitas hasil, kehadiran personel, dan kepatuhan HSSE.\n"
                    "Apabila target SLA tidak tercapai, Pemberi Kerja berhak melakukan potongan pembayaran sebesar [besaran] sesuai ketentuan kontrak.\n"
                    "Penyedia wajib menyampaikan rencana perbaikan atas hasil evaluasi yang belum memenuhi target."),
        "armada": ("Spesifikasi Armada",
                   f"Armada yang disediakan untuk \"{o}\" harus memenuhi spesifikasi berikut: jenis dan jumlah [jenis dan jumlah armada].\n"
                   "Usia armada tidak melebihi [usia maksimal] pada saat penyerahan.\n"
                   "Armada wajib dalam kondisi laik jalan atau laik operasi, dilengkapi dokumen kepemilikan, pajak, dan surat kelaikan yang masih berlaku.\n"
                   "Pemberi Kerja berhak memeriksa kondisi armada sebelum dan selama masa sewa."),
        "pemeliharaan_armada": ("Pemeliharaan Armada dan Penggantian",
                                "Penyedia bertanggung jawab atas perawatan berkala armada sesuai rekomendasi pabrikan agar selalu siap digunakan.\n"
                                "Bila armada tidak dapat digunakan karena perawatan atau kerusakan, Penyedia wajib menyediakan armada pengganti setara dalam waktu [waktu].\n"
                                "Penyedia menyimpan catatan perawatan setiap armada dan menyerahkannya kepada Direksi Pekerjaan bila diminta.\n"
                                "Seluruh biaya perawatan dan penggantian menjadi tanggung jawab Penyedia."),
        "asuransi": ("Asuransi dan Tanggung Jawab",
                     "Penyedia wajib mengasuransikan armada, muatan, dan tanggung gugat pihak ketiga selama masa kontrak dengan nilai pertanggungan [nilai pertanggungan].\n"
                     "Polis asuransi disampaikan kepada Direksi Pekerjaan sebelum armada digunakan.\n"
                     "Kerugian atau kerusakan akibat kelalaian Penyedia, personelnya, atau armadanya menjadi tanggung jawab Penyedia sepenuhnya.\n"
                     "Pemberi Kerja dibebaskan dari tuntutan pihak ketiga yang timbul akibat operasional armada."),
        "kebutuhan_fungsional": ("Kebutuhan Fungsional dan Nonfungsional",
                                 f"Sistem atau perangkat untuk \"{o}\" harus memenuhi kebutuhan fungsional berikut: [daftar kebutuhan].\n"
                                 "Penyedia mengidentifikasi kelompok pengguna beserta hak aksesnya bersama Pemberi Kerja.\n"
                                 "Kebutuhan nonfungsional mencakup kinerja, ketersediaan, kemudahan penggunaan, dan keandalan sistem.\n"
                                 "Perubahan kebutuhan hanya berlaku setelah disetujui tertulis oleh Direksi Pekerjaan."),
        "arsitektur": ("Arsitektur dan Lingkungan Teknis",
                       "Penyedia menyusun arsitektur sistem yang sesuai dengan lingkungan teknis Pemberi Kerja, yaitu [lingkungan server/cloud].\n"
                       "Integrasi dengan sistem lain yang terkait: [sistem terkait].\n"
                       "Teknologi yang digunakan harus mengikuti standar yang berlaku, didukung secara luas, dan dapat dipelihara oleh Pemberi Kerja.\n"
                       "Rancangan arsitektur disetujui Direksi Pekerjaan sebelum pengembangan dimulai."),
        "pengembangan": ("Metode Pengembangan",
                         "Penyedia melaksanakan pekerjaan melalui tahapan analisis, desain, pengembangan, dan pengujian sesuai jadwal yang disepakati.\n"
                         "Penyedia mendemonstrasikan hasil pekerjaan secara berkala kepada Pemberi Kerja, dengan frekuensi [frekuensi demo].\n"
                         "Setiap perubahan kebutuhan dikelola melalui prosedur manajemen perubahan tertulis dan dinilai dampaknya terhadap jadwal dan biaya.\n"
                         "Kode sumber dan dokumentasi pengembangan dikelola dengan pengendalian versi."),
        "uji_golive": ("Pengujian dan Go-Live",
                       "Penyedia melaksanakan pengujian penerimaan pengguna (UAT) bersama pengguna yang ditunjuk Pemberi Kerja.\n"
                       "Migrasi data mencakup [cakupan data] dan wajib diverifikasi kelengkapan serta keakuratannya.\n"
                       "Go-live hanya dilakukan setelah seluruh kriteria penerimaan terpenuhi dan disetujui Direksi Pekerjaan.\n"
                       "Serah terima ditandai dengan penandatanganan Berita Acara Serah Terima."),
        "dukungan": ("Dukungan dan Pemeliharaan Purna Implementasi",
                     "Penyedia memberikan dukungan teknis dan pemeliharaan setelah go-live selama [masa dukungan].\n"
                     "Insiden dilaporkan melalui kanal yang disepakati dan ditangani sesuai waktu respons yang ditetapkan dalam kontrak.\n"
                     "Perbaikan atas cacat atau bug yang ditemukan selama masa dukungan menjadi tanggung jawab Penyedia tanpa biaya tambahan.\n"
                     "Penyedia menyampaikan laporan dukungan secara berkala kepada Direksi Pekerjaan."),
        "keamanan_data": ("Keamanan Informasi dan Perlindungan Data",
                          "Penyedia wajib menerapkan kontrol akses berbasis peran, enkripsi data sesuai klasifikasinya, dan pencatatan aktivitas pengguna.\n"
                          "Uji keamanan dilakukan sebelum go-live dan temuan kerentanan wajib diperbaiki sebelum sistem digunakan.\n"
                          "Pengelolaan data pribadi harus mematuhi ketentuan pelindungan data pribadi yang berlaku: [ketentuan khusus data].\n"
                          "Insiden keamanan informasi dilaporkan segera kepada Pemberi Kerja."),
    }


_SUBBAB_KEYS_SUB = {
    "konstruksi": _SUBBAB_KEYS["Jasa"],
    "pemeliharaan": ("umum", "persiapan", "kondisi_awal", "utama", "material", "metode", "mutu", "hsse", "jadwal", "serah"),
    "konsultansi": ("umum", "metodologi", "tenaga_ahli", "keluaran", "jadwal", "kerahasiaan", "hsse", "serah"),
    "layanan_lokasi": ("umum", "sla", "personel", "shift", "peralatan_bahan", "hsse", "kinerja", "jadwal"),
    "angkutan_sewa": ("umum", "armada", "sla", "personel", "pemeliharaan_armada", "asuransi", "hsse", "jadwal"),
    "ti": ("umum", "kebutuhan_fungsional", "arsitektur", "pengembangan", "uji_golive", "dok", "dukungan",
           "keamanan_data", "jadwal", "serah"),
    "barang": _SUBBAB_KEYS["Barang"],
}


def subbab_plan(ctx: Ctx) -> list[dict]:
    """Rencana subbab Lampiran II: [{key, nomor, judul}]."""
    templates = _templates(ctx)
    if ctx.jenis != "Barang & Jasa" and ctx.sub_jenis in _SUBBAB_KEYS_SUB:
        keys = _SUBBAB_KEYS_SUB[ctx.sub_jenis]
    else:
        keys = _SUBBAB_KEYS.get(ctx.jenis, _SUBBAB_KEYS["Jasa"])
    return [{"key": k, "nomor": f"II.{i}", "judul": templates[k][0]} for i, k in enumerate(keys, 1)]


def _templates(ctx: Ctx) -> dict:
    return {**_templates_lama(ctx), **_templates_sub(ctx)}


def baseline_subbab(ctx: Ctx, key: str) -> str:
    return _templates(ctx)[key][1]


def normalize_text(text: str) -> str:
    """Satu baris per paragraf, tanpa baris kosong dan spasi tepi (bentuk yang sama dengan DOCX)."""
    return "\n".join(line.strip() for line in str(text).splitlines() if line.strip())


def lingkup_teks(subbab: list[dict]) -> str:
    lines: list[str] = []
    for s in subbab:
        lines.append(f"{s['nomor']} {s['judul']}")
        lines.extend(normalize_text(s["isi"]).splitlines())
    return "\n".join(lines)
