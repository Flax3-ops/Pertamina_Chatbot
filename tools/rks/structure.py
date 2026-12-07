"""Struktur RKS generik dan isi dasar (tanpa LLM, tanpa KB).

Isi dasar ini menjamin setiap bab berisi teks substantif bahkan ketika LLM/KB tidak tersedia.
Nilai yang tidak diketahui (HPS, nomor RKS, nama pejabat, persentase, tanggal) selalu berupa
placeholder dalam kurung siku, tidak pernah angka atau nama karangan.
"""
from __future__ import annotations

from dataclasses import dataclass, field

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
        "unit_kerja": "REL. & PROJECT DEV.\n[REGIONAL / UNIT OPERASI]\nPT PERTAMINA PATRA NIAGA",
        "mata_anggaran": "[ABI RKAP / ABO — Tahun Anggaran]",
        "revisi": "00",
        "tanggal": "[Bulan Tahun]",
        "ppc_pr_no": "[No. PPC / PR]",
        "lokasi_ringkas": "[Lokasi Pekerjaan — Integrated Terminal / Fuel Terminal]",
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


def _standar_teknis_rows(ctx: Ctx) -> list[dict]:
    if ctx.jenis == "Barang":
        rows = [
            ("UU No. 1 Tahun 1970 & Regulasi TKDN", "Keselamatan Kerja serta Ketentuan Tingkat Komponen Dalam Negeri (TKDN) Nasional"),
            ("ISO 9001:2015", "Quality Management Systems — Persyaratan Sistem Manajemen Mutu Pabrikan/Pemasok"),
            ("ISO 45001:2018", "Occupational Health and Safety Management Systems dalam Pengiriman dan Handling Barang"),
            ("SNI Terkait", "Standar Nasional Indonesia untuk Mutu Material, Peralatan, dan Pengujian Kesesuaian"),
            ("API / ASME / ANSI / IEC", "Standar Internasional Desain, Manufaktur, dan Factory Acceptance Test (FAT) sesuai Jenis Barang"),
            ("Pedoman Pengadaan & CSMS Pertamina", "Ketentuan Tata Kerja Pengadaan Barang/Jasa dan CSMS PT Pertamina Patra Niaga"),
        ]
    elif ctx.jenis == "Barang & Jasa":
        rows = [
            ("UU No. 1 Tahun 1970", "Keselamatan Kerja dan Peraturan Pelaksanaan K3 Nasional"),
            ("ISO 9001:2015", "Quality Management Systems untuk Pengadaan Barang dan Jasa Pelaksanaan"),
            ("ISO 45001:2018", "Occupational Health and Safety Management Systems"),
            ("SNI & Ketentuan TKDN", "Standar Nasional Indonesia serta Ketentuan Tingkat Komponen Dalam Negeri yang Berlaku"),
            ("API / ASME / ANSI / IEC", "Standar Internasional Desain, Manufaktur, Instalasi, serta Pengujian FAT dan SAT"),
            ("Pedoman Pengadaan & CSMS Pertamina", "Tata Kerja Pengadaan Barang/Jasa dan Contractor Safety Management System PT Pertamina Patra Niaga"),
        ]
    else:
        rows = [
            ("UU No. 1 Tahun 1970", "Keselamatan Kerja dan Peraturan Pelaksanaan K3 Nasional"),
            ("ISO 45001:2018", "Occupational Health and Safety Management Systems"),
            ("ISO 9001:2015", "Quality Management Systems — Persyaratan Sistem Manajemen Mutu Pekerjaan"),
            ("SNI Terkait", "Standar Nasional Indonesia yang Relevan dengan Disiplin Pekerjaan pada Lingkup Kerja"),
            ("API / ASME / ANSI / IEC", "Standar Internasional Konstruksi, Inspeksi, dan Pengujian sesuai Karakteristik Pekerjaan"),
            ("Pedoman TKO/TKI & CSMS Pertamina", "Tata Kerja Organisasi HSSE dan Contractor Safety Management System PT Pertamina Patra Niaga"),
        ]
    return [{"no": i, "kode": kode, "judul": judul} for i, (kode, judul) in enumerate(rows, 1)]


def baseline_lampiran_i(ctx: Ctx) -> list[dict]:
    o = ctx.objek
    parts = [
        ("Penjelasan Umum",
         f"Pertamina Patra Niaga membutuhkan pelaksanaan pengadaan \"{o}\" guna menjaga keandalan operasional, "
         "keselamatan fasilitas, kepatuhan regulasi, dan kesinambungan layanan distribusi energi.\n"
         "Parameter umum paket pengadaan ini dirangkum sebagai berikut:\n"
         f"a. Nama Paket Pekerjaan: {o}\n"
         f"b. Jenis Pengadaan: {ctx.jenis}\n"
         f"c. Golongan Usaha Penyedia: Usaha {ctx.golongan}\n"
         f"d. Kualifikasi Risiko / CSMS: {ctx.csms_text}\n"
         "e. Lokasi Pekerjaan: [Lokasi Pekerjaan — Integrated Terminal / Fuel Terminal]\n"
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
         "Lokasi pelaksanaan atau penyerahan hasil pekerjaan berada di: [Lokasi Pekerjaan — Integrated Terminal / Fuel Terminal].\n"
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
         "Organisasi/Individu (TKO/TKI) HSSE PT Pertamina Patra Niaga.\n"
         "Apabila terdapat perbedaan ketentuan antar standar, standar dengan persyaratan keselamatan dan mutu yang lebih "
         "ketat berlaku setelah mendapat persetujuan tertulis dari Direksi Pekerjaan."),
        ("Definisi dan Singkatan",
         "Untuk keseragaman penafsiran dalam RKS ini ditetapkan definisi dan singkatan sebagai berikut:\n"
         "- Pemberi Kerja: PT Pertamina Patra Niaga sebagai pemilik dan pengguna hasil pekerjaan.\n"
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


def baseline_tabel_teknis(ctx: Ctx) -> dict:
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


def baseline_lampiran_iii(ctx: Ctx) -> dict:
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


# ---- Lampiran II: katalog subbab ------------------------------------------------------------------
def _templates(ctx: Ctx) -> dict:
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


def subbab_plan(ctx: Ctx) -> list[dict]:
    """Rencana subbab Lampiran II: [{key, nomor, judul}]."""
    templates = _templates(ctx)
    keys = _SUBBAB_KEYS.get(ctx.jenis, _SUBBAB_KEYS["Jasa"])
    return [{"key": k, "nomor": f"II.{i}", "judul": templates[k][0]} for i, k in enumerate(keys, 1)]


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
