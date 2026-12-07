# Pembuatan RKS dan preview

Modul ini memilih PDF referensi dari `data/`, mengambil lapisan teks dan tabel bergarisnya, lalu membuat DOCX dengan sampul dinamis, heading Word, tabel editable, serta daftar isi otomatis. Isi file dipindahkan dari sumber tanpa panggilan generasi teks ke model; model opsional hanya memberi pendapat kedua untuk rekomendasi awal CSMS di sampul.

Jalankan antarmuka dari root proyek:

```powershell
uv run streamlit run streamlit_app.py
```

Pilih **Pembuatan RKS dan preview**, tulis pekerjaan, lalu klik **Buat DOCX dan preview**. Halaman ini tetap bisa digunakan ketika chatbot belum memiliki API key. Pada chat, permintaan membuat RKS diarahkan ke tool `create_rks_document`. Sumber dipilih otomatis berdasarkan peringkat; alternatif dan skor pilihan dicatat. `source_id` hanya diperlukan bila pengguna secara eksplisit menentukan sumber. Jika tidak ada RKS acuan yang sama persis, tidak ada dokumen yang dibuat: hasilnya berstatus `perlu_konfirmasi` dan penyusunan dilanjutkan dengan AI (lihat **Alur RKS di luar knowledge base** di bawah).

## Alur RKS di luar knowledge base

Pemilihan RKS acuan kini deterministik (tanpa LLM dan tanpa PGVector) dan menghasilkan satu dari tiga kelas:

| Kelas | Arti | Tindakan |
|---|---|---|
| `cocok_penuh` | Kode aset sama, atau jenis kegiatan dan objek sama | RKS acuan disalin apa adanya (`create_document`); manifest `label_sumber = "Disalin dari: <berkas>"` |
| `mirip_sebagian` | Hanya sebagian yang sama (jenis, objek, atau kelompok pekerjaan) | Tidak disalin; RKS disusun AI dan RKS KB hanya menjadi **contoh gaya/struktur** |
| `tidak_ada` | Tidak ada RKS yang relevan | RKS disusun AI tanpa contoh KB; pengguna disarankan mengunggah KAK/TOR |

Modul:

- `taxonomy.py` — satu-satunya daftar kata: jenis kegiatan, objek, sub-jenis, kata umum, pola kode aset, `normalize`, `profile_text`, `sub_jenis_dari_profil`.
- `kb_metadata.json` — profil tiap berkas KB (jenis, objek, sub-jenis, `teks_tersedia`, `dapat_disalin`, `lokasi`).
- `kb_match.py` — `match_kb(judul)` (tingkat 0–5, kelas, `sumber`, `kandidat`, `ditolak`, `alasan`), `source_profile`, dan `contoh_refs` (potongan contoh per bab dari satu berkas KB). `catalog.search_sources` sekarang hanya mengembalikan sumber `cocok_penuh`.
- `classify.py::classify_sub_jenis` dan `usulan.py::usulan_paket` — usulan jenis pengadaan, sub-jenis, kualifikasi CSMS, dan golongan usaha beserta alasannya.
- `structure.py` — kerangka subbab Lampiran II dan isi bawaan tabel format v2 (personil, milestone, ABL, BoQ, standar) per sub-jenis; entitas/lokasi bawaan berupa placeholder `[Entitas Pemberi Kerja]`/`[Lokasi Pekerjaan]`.
- `chapters.py` — prompt dua blok: KAK/TOR dan dokumen pendukung sebagai sumber fakta, lalu "CONTOH RKS LAIN" yang hanya acuan gaya.
- `leakage.py::guard_leakage` — setelah semua bab tersusun, kode aset, kapasitas, nama badan usaha, dan lokasi yang berasal dari contoh KB (dan tidak ada di judul/dokumen pendukung) diganti placeholder; tiap penggantian dicatat di `manifest["issues"]`.

Alur: `create_document` (chat/halaman RKS) memanggil `match_kb`. Selain `cocok_penuh`, hasilnya payload `perlu_konfirmasi` (`kb_match` + `usulan`) tanpa folder/artifact. Di chat, agen menampilkan usulan, meminta konfirmasi, lalu memanggil `prepare_rks_compose_link` yang memberi tautan `/generate-rks?judul=..&csms=..&golongan=..`. Halaman RKS mengisi form dari URL, memanggil `POST /api/rks/match` (debounce) untuk menampilkan status acuan KB, dan menawarkan **Salin RKS acuan** (kelas `cocok_penuh`) atau **Susun RKS**. `compose_rks` memakai `match_kb` untuk memilih contoh, menyusun 7 bab dengan kerangka sub-jenis, menjalankan penjaga kebocoran, lalu menulis `kb_match`, `label_sumber`, `sub_jenis`, dan `paket.sub_jenis` ke manifest. `label_sumber` hanya tampil di manifest dan UI; DOCX tetap bersih.

**Menambah berkas KB baru.** Letakkan berkas di `data/`, lalu tambahkan entri di `kb_metadata.json` dengan kunci nama berkas persis (termasuk spasi):

```json
"RKS-Nama Berkas Baru.pdf": {
  "judul": "Judul ringkas pekerjaan sebenarnya",
  "jenis": ["pembangunan"],
  "objek": ["tangki"],
  "sub_jenis": "konstruksi",
  "teks_tersedia": true,
  "dapat_disalin": true,
  "lokasi": ["Nama kota/unit yang khas proyek ini"]
}
```

Nilai `jenis`, `objek`, dan `sub_jenis` wajib memakai kunci yang ada di `taxonomy.py` (tambahkan sinonim di sana bila perlu, lalu jalankan `tests/test_rks_kb_golden.py`). Isi `teks_tersedia: false` untuk PDF hasil scan tanpa lapisan teks (tidak pernah dipilih), `dapat_disalin: false` untuk RKS yang terlalu spesifik untuk disalin (paling tinggi dipakai sebagai contoh), dan `lokasi` dengan nama tempat yang harus disaring penjaga kebocoran. Berkas yang belum terdaftar tetap diprofilkan otomatis dari nama berkas lalu isi teksnya, tetapi tanpa `lokasi` sehingga penjaga kebocoran hanya menyaring kode aset, kapasitas, dan nama badan usaha. Pemilihan dapat diperiksa dengan `python scripts/eval_rks_bias.py --mode pilih`.

## Pencarian sumber (bukti per bagian)

Bagian ini menjelaskan pencarian bukti per halaman (`/api/rks/search`, `retrieval.py`) dan jejak audit alur salin; pemilihan RKS acuan sendiri memakai `match_kb` di atas.

Nama PDF dan tiga halaman awal digunakan untuk shortlist kata kunci, kategori pekerjaan, serta kode aset persis. Ketika shortlist kosong, pencarian isi per halaman dapat menemukan dokumen dengan nama yang kurang informatif. Potongan bukti per bagian dicari dengan kata kunci lokal dan pencarian semantik melalui PGVector yang sudah digunakan proyek. Skor gabungan memakai bobot yang dapat dikonfigurasi; hasil disaring dengan ambang dan diurut ulang. Jika PGVector/model lokal tidak tersedia, kata kunci tetap bekerja dan `semantic_status` menyatakan keterbatasan. Setiap bukti menyimpan nama dokumen, halaman bila ada, skor, dan identitas sumber dalam `manifest.json`. Generator RKS saat ini tetap memindahkan isi satu PDF sumber secara setia; bukti per bagian adalah jejak audit, bukan izin untuk menambah fakta dari PDF lain.

| Variabel `.env` | Bawaan | Fungsi |
|---|---:|---|
| `RKS_SEARCH_TOP_K` | 5 | Maksimum hasil per pencarian |
| `RKS_SEARCH_SCORE_THRESHOLD` | 0.55 | Ambang skor 0–1 |
| `RKS_SEARCH_KEYWORD_WEIGHT` | 0.65 | Bobot kata kunci dalam hasil gabungan |
| `RKS_SEARCH_SEMANTIC_WEIGHT` | 0.35 | Bobot semantik dalam hasil gabungan |
| `RKS_SEARCH_SEMANTIC_ENABLED` | true | Coba PGVector lokal bila tersedia |
| `RKS_SEARCH_CHUNK_SIZE` | 1000 | Panjang potongan teks saat indeks dan pencarian lokal |
| `RKS_SEARCH_CHUNK_OVERLAP` | 150 | Tumpang tindih potongan |
| `RKS_SEARCH_MAX_SECTIONS` | 100 | Batas bagian yang dicari buktinya; jejak halaman asal tetap disimpan untuk semua heading |
| `RKS_CSMS_LLM_ENABLED` | true | Gunakan model yang dikonfigurasi sebagai pendapat kedua untuk rekomendasi awal CSMS bila API key tersedia |
| `RKS_CSMS_HIGH_SCORE` | 4 | Ambang indikator risiko tinggi untuk merekomendasikan HIGH |
| `RKS_CSMS_MIDDLE_HIGH_SCORE` | 2 | Ambang indikator tinggi yang cukup untuk merekomendasikan MIDDLE |
| `RKS_CSMS_MIDDLE_SCORE` | 2 | Ambang indikator risiko menengah untuk merekomendasikan MIDDLE |
| `RKS_CSMS_LOW_SCORE` | 1 | Ambang indikator risiko rendah untuk merekomendasikan LOW |

Skor adalah sinyal peringkat internal, bukan probabilitas bahwa isi dokumen benar. Tahun/versi diambil dari nama file jika ada; metadata yang tidak tersedia tidak ditebak. Indeks PGVector lama belum memiliki nomor halaman; jalankan ulang proses indeks untuk dokumen baru atau migrasikan indeks lama agar sitasi semantik memiliki halaman. Proses indeks baru memecah teks per halaman. Pencarian tidak menambahkan isi yang gagal diekstraksi, dan halaman ambigu tetap diberi tanda pemeriksaan.

CLI untuk memeriksa alur yang sama:

```powershell
uv run python -m tools.rks "buatkan rks overhaul tangki 041T314"
```

Hasil tiap permintaan berada di `output/rks/<artifact_id>/`: `RKS.docx`, `RKS.pdf` jika render berhasil, inventaris `extraction.json`, dan `manifest.json`. UUID baru digunakan untuk setiap pembuatan. Manifest menyimpan hash sumber serta hash DOCX dan PDF setelah finalisasi. Endpoint unduhan menolak file yang berubah setelah hash dibuat.

## Render dan daftar isi

- Pada Windows, mode `auto` mencoba Microsoft Word melalui `pywin32` dalam proses terpisah dengan jendela tersembunyi. Word memperbarui field dan daftar isi, menyimpan DOCX, memeriksa nomor halaman entri daftar isi terhadap bookmark tujuan, lalu membuat PDF dari file yang sama. Word perlu terpasang dan sesi pengguna Windows harus dapat mengakses COM.
- Untuk LibreOffice, sediakan `soffice` pada PATH atau isi `SOFFICE_PATH`. Adapter menyimpan ulang DOCX ke direktori tersendiri sebelum mengubahnya menjadi PDF. Nomor halaman daftar isi pada adapter ini diberi status perlu pemeriksaan karena belum diverifikasi melalui bookmark seperti adapter Word.
- `RKS_RENDERER=word` atau `RKS_RENDERER=libreoffice` dapat membatasi pilihan. Jika tidak ada renderer yang dapat digunakan, DOCX tetap tersedia sebagai draf perlu pemeriksaan dan antarmuka menyatakan preview belum tersedia.
- Container backend yang ada memerlukan volume `data/` untuk sumber PDF. Untuk preview dalam Linux/container, LibreOffice dan font template harus disediakan pada image saat tahap penyiapan deployment.

Preview antarmuka menampilkan halaman dari PDF hasil render, dengan pilihan halaman dan perbesaran. Pemilih halaman menjadi titik awal untuk preview kontinu yang dapat discroll ke bawah. Penggantian sumber menghapus hasil yang sedang ditampilkan. DOCX yang dibuka pada aplikasi/perangkat lain masih dapat bergeser karena perbedaan font dan mesin tata letak.

Pada chat, panel dokumen membuka tab **Pratinjau halaman** sebagai tab utama. RKS yang diambil lewat pencarian lama otomatis disiapkan menjadi DOCX dan preview dari sumber yang sama. Hasil yang hash sumber dan versi pipelinenya cocok dapat dipakai kembali; pergantian halaman tidak memicu pembuatan ulang. Tab **Teks sumber** menyimpan tampilan teks ekstraksi untuk pemeriksaan. Catatan pemeriksaan diringkas dalam panel tertutup agar halaman preview langsung terlihat.

## Kesetiaan isi dan batasan

Keluaran RKS memakai struktur Word editable: sampul disusun dari teks yang terbaca pada PDF terpilih, judul bab/subbab menjadi heading Word agar masuk daftar isi, dan tabel bergaris dipetakan menjadi tabel Word. Sampul formal dengan field risiko memakai bingkai halaman, kotak judul, kotak nama pekerjaan, logo, nama perusahaan, serta checkbox Word HIGH/MIDDLE/LOW yang dapat diubah pengguna. Rekomendasi awal CSMS memakai indikator risiko yang tertelusur dari permintaan dan teks RKS; model yang dikonfigurasi hanya menjadi pendapat kedua bila tersedia. Rekomendasi kosong bila bukti tidak cukup dan tetap wajib divalidasi pihak berwenang. Hubungan sel gabungan, logo, centang, diagram, dan gambar lain tetap perlu diperiksa pada PDF asli. Simbol kontrol yang tidak dapat dibaca ditulis `[simbol tidak terbaca]`; halaman tanpa lapisan teks memerlukan transkripsi manual. Hasil seperti ini berstatus **perlu pemeriksaan** dan harus dibandingkan dengan PDF sumber sebelum digunakan.

Status **lengkap** berarti pemeriksaan otomatis teks dan render lulus, bukan penilaian substansi atau persetujuan manusia. Deteksi heading dan hubungan kolom tabel bersifat heuristik; dokumen dengan tata letak kompleks tetap perlu ditinjau melalui preview. BOQ hanya mengikuti teks yang tersedia di sumber; sistem tidak membuat item atau nilai baru. BOQ terpisah tidak digabungkan otomatis tanpa hubungan sumber yang dapat dipastikan.

## API

| Endpoint | Kegunaan |
|---|---|
| `GET /api/rks/sources?query=...` | Cari sumber kelas `cocok_penuh` dan identitasnya |
| `POST /api/rks/match` | `{"judul": "..."}` → `{"kb_match": ..., "usulan": ...}`; status acuan KB dan usulan paket |
| `POST /api/rks/search` | Cari bukti per halaman; mendukung `query`, `source_id`, `document_type`, `year`, `version`, `section`, `top_k`, dan `score_threshold` |
| `POST /api/rks/generate` | Salin RKS acuan dengan `{ "query": "...", "source_id": "..." }`; `source_id` boleh kosong. Tanpa `source_id` dan tanpa acuan `cocok_penuh`, hasilnya payload `perlu_konfirmasi` tanpa dokumen |
| `GET /api/rks/<id>` | Status, sumber, dan catatan hasil |
| `GET /api/rks/<id>/document.docx` | DOCX final yang sesuai manifest |
| `GET /api/rks/<id>/preview.pdf` | PDF hasil render dari DOCX tersebut |

Pembuatan menggunakan endpoint sinkron; klien perlu menampilkan indikator proses dan memberikan waktu untuk render dokumen panjang. API mengikuti mekanisme akses layanan yang ada; autentikasi lintas pengguna belum ditambahkan oleh modul ini.

Pengujian regresi tanpa layanan model eksternal:

```powershell
uv run python -m unittest discover -s tests -v
```

## Penyusunan RKS per bab (Gelombang 3b)

Kode: `classify.py` (jenis pengadaan), `structure.py` (struktur + isi dasar tanpa LLM), `chapters.py` (LLM per bab dengan
cadangan isi dasar), `compose.py` (job penyusunan, `paket`, manifest), `revise.py` (revisi parsial), `render.py` (DOCX).
Endpoint lama (`/generate`, `/generate/jobs`, `/{id}`, `document.docx`, `preview.pdf`) tidak berubah.

| Endpoint | Fungsi |
|---|---|
| `POST /api/rks/compose/jobs` (multipart: `judul`, `kualifikasi_csms` Tinggi/Sedang/Rendah, `golongan_usaha` Kecil/Menengah/Besar, `use_kb` opsional, `files` banyak/opsional) | Mulai job susun RKS; 422 bila form tidak lengkap. Hasil job (`GET /api/jobs/{job_id}`) = manifest dengan `paket`, `content` (isi per bab), `bab_status` |
| `POST /api/rks/{artifact_id}/revise/jobs` (`{"instruksi": "ganti pengawas pekerjaannya menjadi X"}`) | Revisi parsial; hasil = manifest versi baru (artifact_id baru, `versi`, `parent_artifact_id`, `riwayat`, `bagian_diubah`). 409 untuk artifact lama tanpa `content`, 404 bila tidak ada |
| `POST /api/rks/classify` (`{"judul": "..."}`) | `{jenis, metode, alasan}` |

Versi: tiap revisi membuat artifact baru; artifact lama tetap utuh dan dapat diunduh. Target revisi: nomor eksplisit
(`II.3`), nama butir/subbab yang disebut lengkap, kata `kualifikasi`/`evaluasi`/`bobot`/`kbup`/`kbli`, atau pilihan LLM.
