# Rencana Perbaikan Pertashop (feedback klien 27 Nov 2026)

Dokumen ini menerjemahkan feedback klien (`flow-diagram-pertashop.md`, meeting review 27 Nov 2026)
menjadi rencana kerja teknis. Kode langkah (A1, B2, C5, ...) mengikuti dokumen alur klien.

- **Status:** rencana, belum dieksekusi (disimpan 30 Nov 2026).
- **Branch kerja:** `perbaikan-pertashop` di fork `Flax3-ops/Pertamina_Chatbot`. Digabung ke `deploy-azure`
  per fase setelah diuji, karena push ke `deploy-azure` langsung memicu build image production.
- **Production saat ini:** frontend Vercel `https://pertamina-chatbot.vercel.app`, backend Azure Container Apps
  (lihat `docs/DEPLOYMENT_TRACKER.md`).

---

## 1. Keputusan yang sudah diambil

| Topik | Keputusan |
|---|---|
| Repo & branch | Fork `Flax3-ops/Pertamina_Chatbot`, branch fitur `perbaikan-pertashop`, digabung ke `deploy-azure` per fase |
| Aplikasi yang dipakai klien saat meeting | React di Vercel (backend Azure). Reproduksi bug dilakukan di sini |
| Cold start backend | Hitung biaya minimal 1 replica terhadap kredit Azure for Students ($100) dulu, baru diputuskan |
| Mulai eksekusi | Belum. Rencana disimpan dulu |
| File contoh dari klien | DP3 contoh dan contoh RKS Word **sudah tersedia** |
| Acuan "generator RKS versi lama" | **Tampilan Streamlit** (`tools/rks/streamlit_view.py`) |
| Folder Drive Knowledge Base | Nathanael **setuju** folder `Master_data_RKS` dirapikan menjadi 4 subfolder bank data |
| Daftar kualifikasi CSMS & golongan usaha | Sudah diketahui tim, tinggal dimasukkan sebagai pilihan form |

---

## 2. Feedback klien vs kondisi kode saat ini

| Modul | Permintaan klien | Kondisi di kode | Besar pekerjaan |
|---|---|---|---|
| **C5** Network error (P0) | Tidak error saat AI membaca DP3 | Frontend memutus request setelah 180 dtk (`Frontend/frontend/src/services/api.js`), ingress Azure ±240 dtk, cold start 1–3 menit. Ekstraksi DP3 (`tools/tender/extractor.py::extract_dp3_info`) memanggil LLM dan memotong tiap file ke 6.000 karakter | Sedang |
| **B** Generate RKS | Form 3 field wajib → AI → preview → revisi lewat chat → lanjut ke C | `RKSPage.jsx` hanya 1 textarea. `tools/rks/service.py::create_document` menyalin struktur RKS paling mirip dari `data/`; jika tidak ada yang cocok jatuh ke `_general_template` yang hanya berisi heading + placeholder (inilah keluhan "hanya sub-heading" dan "mode non-KB bermasalah") | Besar |
| **C** Tender & Rancangan Kontrak | Bagian info tervalidasi, DP3 satu-satunya upload, form DT terisi otomatis, Lampiran B = ruang lingkup RKS | Upload DP3 sudah ada (PDF/DOCX/XLSX/ZIP). Slot "File RKS" & "File BOQ" masih ada. Form DT masih manual. Bug: generate tender HTTP 500 bila HPS kosong (`tools/tender/generator.py:47-48`) | Besar |
| **D** Amandemen | Cukup upload kontrak + amandemen sebelumnya + PAKN; nomor tanpa batas; hanya lampiran yang berubah | Tidak ada endpoint upload; kontrak diambil dari arsip. Dropdown dibatasi sampai Amendemen IV (`AmandemenPage.jsx`). `tools/amendment/builder.py` selalu me-render Lampiran B, C, D, G | Besar (builder bisa dipakai ulang) |
| **A** Knowledge Base | Upload file ke Drive, 4 folder bank data, klasifikasi otomatis | Folder Drive datar (39 file, tanpa subfolder). Token OAuth hanya `drive.readonly`. Akun `mahsanulfurqon8@gmail.com` sudah punya hak edit di folder | Sedang |

---

## 3. Temuan teknis yang menentukan urutan kerja

1. **Pola job di background untuk proses AI yang lama.** Request mengembalikan `job_id`, frontend memeriksa status
   secara berkala dan menampilkan progres, lalu mengambil hasil. Ini menyelesaikan C5 dan dipakai ulang oleh B6, C5, C7, D3, D7.
   Batas 180/240 detik tidak lagi berpengaruh, dan kegagalan bisa ditampilkan dengan jelas serta dicoba ulang.
2. **Cold start.** Backend scale-to-zero. Opsi minimal 1 replica perlu dihitung biayanya terhadap kredit $100.
3. **Izin tulis Google Drive.** Upload KB butuh scope lebih luas dari `drive.readonly` (mis. `drive.file` atau `drive`),
   artinya login OAuth ulang dan update secret `GDRIVE_TOKEN_JSON` di Azure. Status consent screen Google Cloud
   perlu *In production* agar refresh token tidak kedaluwarsa 7 hari.
4. **PDF hasil scan.** 6 dokumen KB saat ini tidak ter-index karena tidak punya lapisan teks; DP3 klien kemungkinan
   juga berisi scan. Tanpa OCR, AI tidak bisa membaca file seperti ini.
5. **Konsistensi data multi-tahap.** Data dari B (judul, CSMS, golongan usaha, artifact RKS) harus terbawa ke C
   tanpa diketik ulang. Perlu satu "paket pengadaan" yang menyimpan state lintas halaman.

---

## 4. Rencana per fase

Setiap fase: kerja di `perbaikan-pertashop` → commit lokal → push oleh pemilik repo → gabung ke `deploy-azure`
→ GitHub Actions build → `scripts/deploy_azure.py --image ...` → uji dengan "Kriteria selesai" dokumen klien.

| Fase | Langkah klien | Isi pekerjaan | Kriteria selesai |
|---|---|---|---|
| **0. Reproduksi** | C5 | Jalankan DP3 contoh klien di production (Vercel → Azure); catat ukuran file, durasi, dan titik putus | Network error terulang dan penyebabnya terukur |
| **1. Fondasi** | C5, semua | Pola job di background + progres di frontend; perbaikan bug HPS kosong memakai `tools/tender/placeholders.py`; hitung & putuskan cold start | DP3 contoh selesai diproses tanpa network error; tender bisa dibuat walau HPS kosong (tampil placeholder, bukan angka contoh) |
| **2. Generate RKS** | B1–B11 | Form 3 field wajib (judul, CSMS, golongan usaha) dengan pilihan dari tim; upload pendukung opsional; klasifikasi jenis pengadaan dari judul; penyusunan isi per bab oleh AI (juga tanpa referensi KB), mengacu alur Streamlit dan contoh RKS Word klien; preview; revisi parsial lewat chat; tombol lanjut ke C | Dengan 3 field saja, setiap bab berisi teks; jenis pengadaan benar tanpa ditanya; revisi chat mengubah preview; tombol B11 membuka C dengan data terisi |
| **3. Tender & RK** | C1–C9 | Bagian info (judul/CSMS/golongan usaha) menggantikan slot RKS & BOQ; DP3 sebagai satu-satunya upload; form DT terisi otomatis dengan penanda "tidak ditemukan"; Rancangan Kontrak: Lampiran B persis ruang lingkup RKS, Lampiran C & D dari OE, nomor/pemenang/harga/TTD dikosongkan; preview | Alur B11 → C9 dan C1b → C9 berjalan tanpa mengetik ulang; Lampiran B sama persis dengan RKS |
| **4. Amandemen** | D1–D8 | Endpoint upload kontrak, amandemen sebelumnya, dan PAKN; ekstraksi header; nomor amandemen otomatis tanpa batas; saran lampiran per perubahan PAKN + persetujuan satu per satu; builder hanya me-render PPJ + lampiran yang berubah | Header terisi benar dari 3 jenis upload; amandemen ke-5+ bisa dibuat; hanya lampiran yang berubah ter-generate |
| **5. Knowledge Base** | A1–A5 | Scope Drive tulis; buat 4 subfolder di `Master_data_RKS` dan pindahkan 39 file; upload dari tombol + per folder dan upload umum dengan klasifikasi AI; tampilan daftar per folder; sync membaca subfolder | Upload muncul di subfolder Drive yang benar; tampilan menunjukkan jumlah & daftar dokumen per folder |
| **6. Penyempurnaan** | A3, A5, B9 | OCR untuk PDF scan; filter referensi per fungsi; evaluasi KB adaptif | Sesuai keputusan setelah fase 1–5 |

Fase 3 dan 4 bisa dikerjakan paralel setelah fase 1 selesai. Fase 3 bergantung pada fase 2 (data RKS terbawa).

---

## 5. Pertanyaan yang masih terbuka

**Perlu dikonfirmasi ke klien**
- Kepanjangan dan isi PAKN.
- Arti OC/LC sebagai sumber Lampiran A Rancangan Kontrak.
- Pemetaan pasti MPL → Lampiran D dan MPA → Lampiran E; apakah Lampiran G selalu ikut berubah.
- Field Dokumen Tender mana yang wajib dan mana yang boleh kosong.
- DT dan RK diunduh sebagai dua file terpisah atau satu paket.
- Form evaluasi di B3: di-upload sebagai file atau diisi sebagai form.
- Apakah hasil generate (RKS, DT, RK, amandemen) otomatis disimpan kembali ke Knowledge Base.
- KB adaptif dari percakapan chatbot: perlu atau tidak.
- Data "fungsi" untuk filter KB diambil dari mana.

**Perlu disiapkan tim**
- Daftar pilihan kualifikasi CSMS dan golongan usaha (sudah diketahui, perlu ditulis dalam format yang bisa dipakai form).
- Lokasi penyimpanan file DP3 contoh dan contoh RKS Word untuk pengujian (jangan di-commit bila berisi data internal).
- Biaya cold start: hasil hitungan untuk keputusan minimal replica.

---

## 6. Status pengerjaan (1 Des 2026)

### Fase 0: hasil reproduksi network error
| Uji | File | MB | Durasi | HTTP | Catatan |
|---|---|---|---|---|---|
| DP3 asli, 21 file sekaligus (mulai dari replica 0) | 21 | 29,9 | 51,5 dtk | 200 | 17 diproses, 4 dilewati |
| DP3 asli dalam 1 ZIP | 1 | 17,1 | 6,0 dtk | 200 | 17 diproses, 4 dilewati, ringkasan lebih pendek |
| DP3 asli, folder "DP3 After Pratender" | 14 | 20,4 | 43,2 dtk | 200 | 13 diproses, 1 dilewati |
| DP3 tiruan S/M/L/ZIP (sub agent) | 2–6 | 0,6–73 | 33–80 dtk | 200 | PDF scan dilewati; cold start 80 dtk |

- **Network error tidak terulang** dari jaringan kami, termasuk saat cold start. Semua uji jauh di bawah batas 180/240 dtk.
- Log production 27 Nov: **tidak ada satu pun request tender** yang tercatat, sementara request kecil lain (chat, amandemen) dari sesi yang sama tercatat sukses. Artinya request upload klien tidak pernah sampai ke backend.
- Dugaan kerja: upload diblokir/terputus di **jaringan klien** (proxy/firewall/DLP kantor), atau cold start + upload lambat. Belum terbukti; perlu uji dari jaringan klien.
- Temuan kualitas data DP3 asli (penting untuk C6):
  - Field kunci **tidak terekstrak**: `nama_pengadaan` kosong, `resiko_csms` dan `prime_cost` null, walau OE dan BoQ (.xlsx) ada.
  - 2 PDF ABL PPN **terkunci password**.
  - "4. Lampiran RKS Aspek Teknis ....docx" sebenarnya **Word 97-2003 (.doc)** berekstensi .docx; bisa dikonversi LibreOffice.
  - `.csv` tidak didukung. File "[Fully Signed]" kemungkinan hasil scan.
  - Jalur ZIP menghasilkan ringkasan lebih pendek dari upload per file (perlu dicek).

### Gelombang 1
| Pekerjaan | Status | Commit / branch |
|---|---|---|
| Bug generate tender saat HPS kosong | Selesai, 3 test baru lolos | `1effa49` di `perbaikan-pertashop` |
| Biaya cold start | Dipilih opsi B (jam kerja). Aturan cron Azure ditolak (environment *express*), diganti workflow GitHub Actions terjadwal dengan login OIDC; identitas `pertamina-backend-scheduler` (role Contributor hanya di Container App) | `79798a7` di `perbaikan-pertashop` |
| Fase 5: Knowledge Base (sub agent) | Kode selesai, 39 test lolos, `npm run build` sukses. Belum dipakai di production | `27a8954` di `fase-5-kb` |

### Risiko yang perlu diputuskan sebelum fase 5 ke production
- Scope OAuth `drive` (penuh) pada akun pribadi `mahsanulfurqon8@gmail.com` memberi backend akses baca/tulis ke **seluruh** Drive akun itu. Disarankan akun Google khusus KB.
- Endpoint `/api/gdrive/*`, termasuk `/upload` yang baru, **tanpa autentikasi**: siapa pun yang tahu URL backend bisa menulis ke Drive dan Supabase.
- Klasifikasi heuristik lemah (23 dari 39 file perlu konfirmasi; beberapa RKS terklasifikasi DT & RK). Jalankan dry-run dengan LLM sebelum `--apply`.
- `Frontend/frontend/node_modules` ter-track git dan rusak (vite gagal jalan di worktree).

### Gelombang 2: ekstraksi field DP3 (selesai, 1 Des 2026)
- Branch `gel2-dp3`, commit `0fa19ab`. Belum digabung ke `perbaikan-pertashop`.
- Dari DP3 asli (diuji lokal): nama pengadaan, CSMS, Prime Cost (dari OE), Total HPS + K&R (pembulatan),
  TKDN, metode pemenuhan, jenis kontrak, jangka waktu, dan 657 item BoQ terisi; golongan usaha ditandai "tidak ditemukan".
- Respons `extract-context` menambah `field_status`/`field_sources`; halaman Tender menampilkan sumber atau "tidak ditemukan".
- Belum teruji di production: konversi `.doc` berekstensi `.docx` lewat LibreOffice.
- Perlu konfirmasi klien: Total HPS + K&R memakai angka pembulatan atau sebelum pembulatan.

### Status restrukturisasi folder KB
- Excel tinjauan: `sample_klien\review_klasifikasi_kb.xlsx` (di luar repo). Keputusan: usulan AI dengan confidence ≥ 0,6 dianggap lulus
  (`--min-confidence 0.6`, commit `e916efe` di `fase-5-kb`). Dry-run: 38 dari 39 file punya folder tujuan.
- **Ditunda**: `--apply` dijalankan bersamaan dengan login admin, sebelum fase 5 masuk production. Prasyarat: folder dibagikan ke
  `kb.pertashop@gmail.com` (Editor), akun jadi test user OAuth, login OAuth akun KB.

---

## 7. Rencana gelombang 3 (disiapkan 1 Des 2026, belum dieksekusi)

**Basis branch:** `perbaikan-pertashop` setelah `gel2-dp3` digabung (fase 3 memakai hasil ekstraksi DP3). `fase-5-kb` tidak ikut.

| Urutan | Pekerjaan | Pelaksana | Worktree/branch |
|---|---|---|---|
| 3a | Pola job di background: endpoint mengembalikan `job_id`, status/progres, hasil; dipakai ekstraksi DP3, generate RKS, generate tender/RK | Sesi utama (Opus) | `gel3-jobs` |
| 3b | Fase 2: Generate RKS (B1–B11) | Sub agent Sonnet 5.5 | `gel3-rks` (setelah 3a) |
| 3c | Fase 3: Tender & RK tanpa sambungan dari RKS (C2b–C9) | Sub agent Sonnet 5.5 | `gel3-tender` (setelah 3a) |
| 3d | Sambungan B11 → C1a dan uji alur penuh | Sesi utama | integrasi di `perbaikan-pertashop` |

**Keputusan untuk gelombang 3**
| Topik | Keputusan |
|---|---|
| Acuan struktur bab RKS | "RKS RK Docgen" dan "Lampiran RKS Aspek Teknis" dari DP3 klien (`sample_klien\dp3`, dibaca lokal, tidak di-commit). Disesuaikan bila contoh RKS Word datang |
| Pilihan form RKS (B2) | CSMS: Tinggi / Sedang / Rendah. Golongan usaha: Kecil / Menengah / Besar |
| Unduhan DT & RK (C9) | Dua file terpisah (asumsi sementara, menunggu konfirmasi klien) |

**Ruang lingkup 3b (Generate RKS)**
- Form 3 field wajib (judul, CSMS, golongan usaha); Next aktif hanya bila lengkap. Upload pendukung opsional (banyak file).
- Jenis pengadaan (Barang / Jasa / Barang & Jasa) diklasifikasi dari judul, tidak ditanyakan.
- Penyusunan isi **per bab** oleh AI (dengan referensi KB bila ada, tetap layak tanpa referensi), mengikuti struktur bab acuan; berjalan sebagai job.
- Preview, revisi lewat chat yang hanya mengubah bagian yang diminta, unduh DOCX, tombol "Generate Dokumen Tender & Rancangan Kontrak" membawa data ke C.

**Ruang lingkup 3c (Tender & RK)**
- Bagian info (judul, CSMS, golongan usaha) menggantikan slot "File RKS" dan "File BOQ"; jalur C1b: judul manual.
- DP3 satu-satunya upload; form DT terisi dari `field_status` gelombang 2, field kosong ditandai, semua bisa dikoreksi.
- Rancangan Kontrak: Lampiran B = ruang lingkup RKS persis; Lampiran C & D dari OE (termasuk MPL/jumlah hari); jangka waktu dari RKS;
  nomor, pemenang, harga, tanda tangan dikosongkan. Preview dan unduh dua file.

**Masih menunggu klien (tidak menghambat mulai, dicatat sebagai asumsi)**: field DT wajib, arti OC/LC (Lampiran A),
Total HPS pembulatan vs tidak, format form evaluasi (B3).

---

## 8. Rilis production 1 Des 2026 (gelombang 1–3a)

- Image `ghcr.io/flax3-ops/pertamina-backend:1d8cd7e…` (branch `deploy-azure`), frontend Vercel di-deploy ulang dari kode yang sama.
- Isi: ekstraksi field DP3, perbaikan HPS kosong, pola job di background (`/api/jobs`, halaman Tender & RKS memakai job + progres + Coba lagi), workflow jadwal jam kerja.
- **Koneksi Drive production dipindah ke `kb.pertashop@gmail.com`**: `GDRIVE_FOLDER_ID` = `1yuv-Mfcs2lC7LX1SUXuGEcQ3mrcmxvs7`
  ("Knowledge Base Pertashop", berisi 4 subfolder bank data; 39 file disalin dari folder Nathanael, md5 cocok, folder lama tidak diubah).
  Folder lama untuk rollback: `1hUq-OOpHKnvhqowwQcLgB3A6QrNKwK9E`.
- Token akun KB memuat scope `drive` **dan** `drive.readonly`. Token hanya `drive` ditolak kode production (refresh `invalid_scope`), sehingga dibuat ulang.
- Sync dari folder baru: 39 file terbaca, 0 dokumen baru, 6 PDF scan gagal; Supabase 33 dokumen aktif, tanpa duplikat.

| Uji DP3 asli di production (jalur job) | Hasil |
|---|---|
| Submit 21 file | 2,3 dtk, langsung `job_id` |
| Selesai | 47,5 dtk, progres terbaca |
| Field form DT | 8 dari 9 terisi; golongan usaha "tidak ditemukan" |
| Ringkasan DP3 | dibuat LLM (4.098 karakter) |

**Tindak lanjut**
- Konversi `.doc` berekstensi `.docx` lewat LibreOffice gagal di container ("LibreOffice tidak menghasilkan berkas DOCX"). Isi tetap terbaca dari versi PDF.
- Jadwal jam kerja belum aktif sampai default branch fork diganti ke `deploy-azure`.
- Fase 5 (upload KB + login admin) belum di-deploy.

---

## 9. Gelombang 3 selesai (1 Des 2026, belum dirilis)

| Bagian | Branch / commit | Hasil |
|---|---|---|
| 3b Generate RKS (B1–B11) | `gel3-rks` `a0c37da` | Form 3 field, jenis pengadaan otomatis, susun 6 bab per job (Lampiran II subbab paralel), isi dasar tanpa LLM/KB (tidak ada bab heading saja), revisi parsial lewat chat dengan versi, tombol ke Tender. Uji LLM nyata ±5 menit |
| 3c Tender & RK (C1–C9) | `gel3-tender` `de7179f` | Bagian info menggantikan slot RKS/BoQ, DP3 satu-satunya upload, form DT dari `field_status`, Rancangan Kontrak deterministik (Pokok Kontrak + Lampiran A–G, Lampiran B persis), unduh dua file |
| #5 dokumen terenkripsi | `fix-doc-convert` `03476b5` | Penyebab: file klien DOCX terproteksi IRM/DRM (bukan .doc lama); kini dilewati dengan alasan yang benar |
| 3d integrasi | `perbaikan-pertashop` `3de9016` | Konflik `services/api.js` diselesaikan; test integrasi nyata 3b→3c lolos (Lampiran B = lingkup RKS); 127 test lolos kecuali error lama; build frontend sukses |

**Catatan untuk rilis / klien**
- Teks standar Lampiran A, E, F, G di Rancangan Kontrak adalah draf generik ("draf sementara"), menunggu teks resmi / arti OC/LC dari klien.
- Lingkup dari DP3 (bila tidak datang dari RKS) masih bisa memuat sisa kepala/kaki halaman PDF; sumbernya ditandai.
- Preview PDF RKS hanya teruji di container (LibreOffice); UI punya tab "Isi per bab" sebagai cadangan.
- Streamlit belum diadaptasi ke alur RKS baru; alur RKS lama tetap ada di backend.
