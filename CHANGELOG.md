# Changelog — Pertamina Procurement AI & Knowledge Assistant (ITeC)

Seluruh perubahan penting pada proyek **Pertamina_Chatbot** (branch `perbaikan-pertashop`) dicatat pada berkas ini.

---

## [2026-12-08] — Rekap Harga & Lingkup B-II dari Dokumen Vendor (swarm t3, T-01)

**Referensi Branch:** `feat/t3-h` (basis `perbaikan-pertashop`; belum di-push dan belum di-deploy)

### Ditambahkan (`Added`)
- **Rekap Lampiran C dinamis:** [rekap.py](tools/amendment/rekap.py) menghitung subtotal, risiko, pembulatan, dan selisih terhadap Nilai Pekerjaan Baru dari baris yang diisi pengguna ([AmandemenRekap.jsx](Frontend/frontend/src/components/AmandemenRekap.jsx)).
- **Lingkup dari surat vendor:** [lingkup.py](tools/amendment/lingkup.py) mengisi `scope_items` dari surat kontraktor/BA; editor [AmandemenLingkup.jsx](Frontend/frontend/src/components/AmandemenLingkup.jsx) menampilkan jumlah butir per bagian dan total, serta tombol "Hapus semua di bagian ini" untuk memangkas.
- Nilai baru dari BA tahan terhadap noise OCR; mode `--docker` pada [eval_ekstraksi.py](scripts/eval_ekstraksi.py).

### Diubah (`Changed`)
- Angka rupiah dan daftar lingkup asli tidak lagi tertulis di kode (diganti angka sintetis/placeholder); banner "belum tervalidasi" dan `PERINGATAN_NILAI` dihapus, peringatan kini hanya selisih rekap.
- Test lama disesuaikan: nilai template, peringatan nilai, dan `test_halaman_scan_ditandai_tanpa_crash` (kondisional pada ketersediaan Tesseract).

### Verifikasi & Status
- Test backend OK; build frontend bersih; lint 18 masalah (baseline). Eval Kasus A dan B (Docker) dicatat di folder revisi.

---

## [2026-12-08] — OCR Tesseract Lokal, Unduhan Persisten (T-02), dan Pembersihan Nama Template IKN (swarm-02 tahap 2)

**Referensi Branch:** `feat/ekstraksi-03` (basis `bd998ae`; belum di-push dan belum di-deploy)

### Ditambahkan (`Added`)
- **OCR Lokal:** [tools/extract/ocr.py](tools/extract/ocr.py) menjalankan Tesseract lokal (tanpa layanan eksternal) untuk halaman PDF scan; [pages.py](tools/extract/pages.py) dan [engine.py](tools/extract/engine.py) memakainya hanya bila halaman tidak punya teks. Hasil OCR tetap melewati verifikasi kutipan. [Dockerfile.backend](Dockerfile.backend) memasang Tesseract (belum dibangun).
- **Unduhan Persisten (T-02):** [tools/generated_files.py](tools/generated_files.py) menyimpan hasil konversi agar tautan unduhan tetap valid setelah proses dimulai ulang; [api/main.py](api/main.py) diselaraskan.
- **Test:** `test_download_persisten.py`, `test_ocr_pipeline.py`, `test_ocr_tesseract_nyata.py` (dilewati bila Tesseract tidak terpasang).

### Diubah (`Changed`)
- **Pembersihan Template IKN:** nama template IKN tidak lagi bocor ke keluaran amandemen ([builder.py](tools/amendment/builder.py), [extractor.py](tools/amendment/extractor.py), [seed_sample.py](tools/amendment/seed_sample.py), [autofill.py](tools/amendment/autofill.py)); penandatangan memakai placeholder.
- Penanda `expectedFailure` pada test kontrak tahap ini dihapus setelah paket pemilik di-merge.

### Verifikasi & Status
- **Akurasi (tanpa LLM):** Tender 12/12 + 8/8; Amandemen 24/24 + 6/6.
- **Test:** seluruh test backend OK (2 skip: test Tesseract nyata); 0 expectedFailure, 0 unexpected success; build frontend bersih; lint 18 masalah (baseline).
- **Status:** Belum di-push dan belum di-deploy; menunggu konfirmasi pemilik.

---

## [2026-12-07] — Isi Otomatis Form Tender/Kontrak dan Amandemen dari Dokumen (swarm-02 tahap 1)

**Referensi Branch:** `feat/ekstraksi-02` (basis `b504886`; belum di-push dan belum di-deploy)

### Ditambahkan (`Added`)
- **Inti Ekstraktor:** Paket [tools/extract](tools/extract) (`pages`, `verify`, `llm`, `engine`, `schema`, `skor`) membaca PDF/DOCX/XLSX per halaman, memverifikasi setiap kutipan terhadap teks sumber, menggabungkan kandidat (dokumen bertanda tangan dan terbaru diutamakan), lalu mengisi celah dengan LLM yang kutipannya diverifikasi ulang. Pejabat/perwakilan tidak pernah diambil dari LLM. Unggahan ZIP diperiksa aman.
- **Tender/Kontrak:** [tools/tender/autofill.py](tools/tender/autofill.py) dan endpoint di [api/main.py](api/main.py) mengisi form dari paket dokumen (nama pengadaan, nilai, TKDN, jangka waktu, nomor tender, pejabat, dan lainnya) dengan status per field. [TenderPage.jsx](Frontend/frontend/src/pages/TenderPage.jsx) menampilkan badge status/sumber.
- **Amandemen:** [tools/amendment/autofill.py](tools/amendment/autofill.py), [waktu.py](tools/amendment/waktu.py) (rumus MPP/MPL/MPA/akhir kontrak), dan [api/amendment.py](api/amendment.py) mendeteksi jenis dan tingkat amandemen serta mengisi form dari Nota Dinas dan kontrak induk. [AmandemenPage.jsx](Frontend/frontend/src/pages/AmandemenPage.jsx) diperluas dengan badge, pengisian otomatis, dan jenis amandemen.
- **Builder Amandemen per Jenis:** [builder.py](tools/amendment/builder.py) menyusun lampiran sesuai jenis (waktu, nilai, lingkup). Rumusan Lampiran C pasal 7.9, pengantar Lampiran D, dan pengantar Lampiran G untuk jenis waktu diselaraskan dengan contoh klien. `jenis_amandemen` kosong dan template IKN tidak berubah. Amandemen bernilai diberi label draf T-01 (belum tervalidasi).
- **Skrip Evaluasi:** [eval_ekstraksi.py](scripts/eval_ekstraksi.py) mengukur akurasi terhadap kunci jawaban (keluaran di luar repo).

### Diperbaiki (`Fixed`)
- `tanggal_dokumen` mengutamakan label "Hari/Tanggal"/"Tanggal" di kepala dokumen, bukan tanggal rujukan di isi (memengaruhi urutan dokumen terbaru).
- Perbedaan tulisan saja pada teks (titik, koma, kapital, spasi; mis. "Sr." vs "Sr") tidak lagi dihitung konflik; nilai tampilan tidak diubah.

### Verifikasi & Status Proyek Saat Ini
- **Akurasi:** Tender Banjarmasin 12/12 field bersumber dan 8/8 tanpa sumber benar; Amandemen Palangkaraya 24/24 dan 6/6, baik tanpa maupun dengan LLM; 0 kutipan LLM gagal verifikasi; 0 pejabat dari LLM.
- **Test:** 394 test backend OK (0 skip, 0 expectedFailure, 0 unexpected success); build frontend bersih; lint 18 masalah (sama dengan baseline).
- **Batasan:** OCR untuk PDF scan ditunda; amandemen bernilai berlabel T-01; golongan usaha Banjarmasin masih "belum pasti".
- **Status:** Belum di-deploy; menunggu konfirmasi pemilik.

---

## [2026-12-07] — RKS di Luar Knowledge Base (Pencocokan KB Deterministik, Usul–Konfirmasi, Penjaga Kebocoran)

**Referensi Branch:** `feat/rks-non-kb` (swarm-01, basis `b6420b6`; belum di-merge ke `perbaikan-pertashop` dan belum di-deploy)

### Ditambahkan (`Added`)
- **Pencocokan KB Deterministik 3 Kelas:** Menambahkan [taxonomy.py](tools/rks/taxonomy.py) (satu-satunya daftar jenis kegiatan, objek, sub-jenis, kata umum, dan pola kode aset), [kb_metadata.json](tools/rks/kb_metadata.json) (profil 11 RKS KB beserta `teks_tersedia`, `dapat_disalin`, dan `lokasi`), serta [kb_match.py](tools/rks/kb_match.py) (`match_kb`, tingkat 0–5) yang menghasilkan kelas `cocok_penuh`, `mirip_sebagian`, atau `tidak_ada` tanpa LLM dan tanpa PGVector. PDF hasil scan tanpa lapisan teks tidak pernah dipilih dan dicatat di `ditolak`; RKS yang terlalu spesifik (COA) hanya dipakai sebagai contoh.
- **Salin vs Susun AI:** `create_document` di [service.py](tools/rks/service.py) hanya menyalin RKS acuan untuk kelas `cocok_penuh`; selain itu tidak membuat dokumen dan mengembalikan payload `perlu_konfirmasi` berisi `kb_match` dan `usulan` (jenis pengadaan, sub-jenis, kualifikasi CSMS, golongan usaha beserta alasan dari [usulan.py](tools/rks/usulan.py)). Langkah cadangan pencarian lintas kategori dan template umum tidak lagi dipakai pada alur ini.
- **KB Hanya Contoh Gaya:** [compose.py](tools/rks/compose.py) memakai `match_kb` untuk memilih satu contoh KB (`contoh_refs`) dan tidak lagi memanggil pencarian vektor. Prompt [chapters.py](tools/rks/chapters.py) dipisah menjadi dua blok (KAK/TOR & dokumen pendukung sebagai sumber fakta, lalu "CONTOH RKS LAIN" hanya acuan gaya) dengan aturan fakta proyek (5) dan `temperature` 0/0.2.
- **Penjaga Kebocoran Fakta:** [leakage.py](tools/rks/leakage.py) (`guard_leakage`) mengganti kode aset, kapasitas, nama badan usaha, dan lokasi yang berasal dari contoh KB (dan tidak ada di judul/dokumen pendukung) dengan placeholder, lalu mencatat tiap penggantian di `manifest["issues"]`.
- **Sub-Jenis Pekerjaan & Kerangka Lampiran II:** `classify_sub_jenis` di [classify.py](tools/rks/classify.py) (aturan → LLM → bawaan) dan peta subbab Lampiran II per sub-jenis (`konstruksi`, `pemeliharaan`, `konsultansi`, `layanan_lokasi`, `angkutan_sewa`, `ti`, `barang`) di [structure.py](tools/rks/structure.py), termasuk subbab baru seperti SLA, Tenaga Ahli, Spesifikasi Armada, dan Pengujian & Go-Live.
- **Isi Bawaan Tabel Format v2 per Sub-Jenis:** Personil inti, milestone, ABL, Unpriced BoQ, dan tabel standar kini mengikuti sub-jenis; cabang konsultansi/layanan/angkutan/TI bebas dari istilah konstruksi ("PTW", "Site Engineer", "API / ASME", dll.). Bentuk data dan guard harga `"[Diisi Penawar]"` tidak berubah.
- **Placeholder Entitas & Lokasi:** Teks bawaan yang mengunci "PT Pertamina Patra Niaga" dan "Integrated Terminal / Fuel Terminal" pada isi bawaan, sampul, dan footer DOCX ([render.py](tools/rks/render.py)) diganti `[Entitas Pemberi Kerja]`, `[Lokasi Pekerjaan]`, dan `[UNIT KERJA]`; tata letak format v2 tidak berubah.
- **Label Sumber di UI & Manifest (DOCX Bersih):** Manifest memuat `kb_match`, `label_sumber` (`Disalin dari: …` / `Disusun AI dengan contoh: …` / `Disusun AI tanpa acuan KB`), `sub_jenis`, `paket.sub_jenis`, dan `evidence` KB; label tidak ditulis ke DOCX dan ikut terbawa saat revisi ([revise.py](tools/rks/revise.py)).
- **Endpoint `POST /api/rks/match`:** Mengembalikan `{kb_match, usulan}` untuk satu judul ([api/rks.py](api/rks.py)).
- **Alur Chat Usul–Konfirmasi:** Tool baru `prepare_rks_compose_link` dan aturan agen di [agent.py](agent.py): hasil `perlu_konfirmasi` ditampilkan sebagai usulan yang dikonfirmasi pengguna, lalu agen memberi tautan ke halaman Penyusunan RKS dengan form terisi. [ChatMessage.jsx](Frontend/frontend/src/components/chat/ChatMessage.jsx) menampilkan kartu **"Buka Penyusunan RKS"** (navigasi internal, bukan unduhan); [chat.py](tools/rks/chat.py) dan [streamlit_view.py](tools/rks/streamlit_view.py) tidak menganggap usulan sebagai dokumen.
- **Halaman RKS:** [RKSPage.jsx](Frontend/frontend/src/pages/RKSPage.jsx) menampilkan status acuan KB per judul (debounce 600 ms), tombol **"Salin RKS acuan"** untuk kelas `cocok_penuh` (hasil salin tanpa panel revisi), badge `label_sumber` dan sub-jenis pada hasil susun, petunjuk unggah KAK/TOR, serta pengisian form dari URL (`?judul=&csms=&golongan=`) yang dibersihkan setelah dibaca. `ChapterPreview`/`SimpleTable` tidak diubah.
- **Skrip Evaluasi Bias:** [eval_rks_bias.py](scripts/eval_rks_bias.py) (`--mode pilih` dan `--mode isi`) untuk mengukur pemilihan KB dan kebocoran fakta.

### Diperbaiki (`Fixed`)
- **Pembersihan Default IKN di Amandemen:** Nilai khas proyek IKN (nama pejabat, PT PGAS Solution, nilai Rp 28,6 M, nomor SP3MK/notulen, MPP/MPL/MPA) tidak lagi menjadi nilai bawaan untuk kontrak lain di [extractor.py](tools/amendment/extractor.py), [builder.py](tools/amendment/builder.py), [api/amendment.py](api/amendment.py), dan [AmandemenPage.jsx](Frontend/frontend/src/pages/AmandemenPage.jsx); template `template_ikn` tetap identik.
- **Sisa Pencarian Vektor di Penyusunan RKS:** Stub `_kb_search` di [compose.py](tools/rks/compose.py) dihapus; [test_integrasi_rks_tender.py](tests/test_integrasi_rks_tender.py) kini mem-patch `match_kb` sehingga tidak bergantung pada isi folder `data/`.

### Verifikasi & Status Proyek Saat Ini
- **Evaluasi Pemilihan KB:** 20 judul uji (G1–G20) — perilaku lama **11/20** sesuai, perilaku baru **20/20** sesuai (`eval_rks_bias.py --mode pilih`).
- **QA Isi dengan LLM Sungguhan:** 6 RKS di luar KB disusun dengan LLM sungguhan dan lulus pemeriksaan kebocoran fakta serta istilah salah jenis (artefak QA disimpan di luar repo).
- **Unit Test & Build:** `259/259` unit test backend lulus (sebelumnya `165`), termasuk test terkunci jawaban benar pencocokan KB dan skema kontrak; `vite build` sukses.
- **Status:** Belum di-deploy; menunggu demo dan persetujuan pemilik proyek.

---

## [2026-12-07] — Peningkatan Format & Struktur RKS Standar Korporat (v2)

**Referensi Commit:** `a451f13` (branch `perbaikan-pertashop`)  
**Deployment Backend:** Azure Container Apps (`pertamina-backend`, digest `sha256:39fdb0fae84a158f54cefc60dc5ee8140fff57dfa6803e9db03b847276cadd1e`)  
**Deployment Frontend:** `https://pertamina-chatbot.vercel.app/` (`dpl_ERiTYnAnesM3cXXhAamekNmPXt2e`)

### Ditambahkan (`Added`)
- **Sampul *Title Block* Berlogo & Lembar Pengesahan:** Merombak halaman 1 dokumen RKS pada [render.py](tools/rks/render.py) dengan bingkai penuh berlogo Pertamina ([logo_pertamina.png](assets/logo_pertamina.png)), unit kerja, `MATA ANGGARAN`, `REV`, `DATE`, `NOMOR RKS`, `PPC / PR NO.`, blok persetujuan (`PREP'D`, `CHK'D`, `APP'D`, `CLIENT`), serta tabel revisi 8 kolom di bagian bawah tanpa footer pada halaman sampul (`different_first_page_header_footer = True`).
- **Running Header & Footer Halaman 2+:** Menambahkan header 2 kolom dengan garis bawah navy (`#1B365D`), judul pengadaan, badge revisi (`REV. XX`), logo Pertamina di kanan, serta footer `hal. X dari Y`.
- **`REVISION LOG` & `DAFTAR ISI` Standar Dokumen (Non-Tabel):** Menambahkan halaman 2 berisi tabel riwayat revisi (`REV. NUMBER`, `PAGE NUMBER`, `DESCRIPTION OF CHANGE`, `DATE OF ISSUE`) yang terisi otomatis dari `riwayat` revisi, serta Daftar Isi berformat paragraf standar (*dot leaders* `WD_TAB_LEADER.DOTS`) dengan bookmark `PAGEREF` dan `updateFields` agar nomor halaman ter-update otomatis baik di Microsoft Word maupun LibreOffice headless.
- **Pengayaan Lampiran I (8 Subbab `I.1`–`I.8` + Tabel Standar):** Memperluas [structure.py](tools/rks/structure.py) dan [chapters.py](tools/rks/chapters.py) dari 5 subbab menjadi 8 subbab baku (`Penjelasan Umum` beserta ringkasan parameter proyek, `Maksud dan Tujuan`, `Judul`, `Lokasi`, `Filosofi Operasi`, `Referensi dan Standar Teknis` lengkap dengan tabel `tabel_standar`, `Definisi`, dan `Ringkasan Lingkup`).
- **4 Tabel Teknis Lampiran II & Lampiran III Unpriced BoQ:** Menambahkan `CHAPTERS` ke-7 (`lampiran_iii`), generasi paralel `tabel_teknis` (`Tabel II.1 Personil Inti`, `Tabel II.2 Milestone Jadwal`, `Tabel II.3 Spesifikasi Material & ABL`, `Tabel II.4 Matriks Risiko CSMS`, dan `Slot Lampiran Daftar Gambar`) pada [compose.py](tools/rks/compose.py), serta `Lampiran III — Struktur Bill of Quantity (Tanpa Harga)` dengan *hard guard* kolom harga `"[Diisi Penawar]"`.

### Ditingkatkan (`Improved`) & Dijaga Kompatibilitasnya (`Compatibility`)
- **Styling Tabel Korporat & *Repeat Header Rows*:** Header tabel biru navy (`#1B365D`) dengan `w:tblHeader` (otomatis berulang saat tabel melintas halaman), `w:cantSplit`, zebra striping (`#F8FAFC`), highlight baris total (`#DCE7F5`), serta font `Arial`/`Liberation Sans` agar presisi di container Linux Azure.
- **Penjagaan Handoff RKS → Rancangan Kontrak:** Memperbarui `read_lingkup_from_docx()` di [render.py](tools/rks/render.py) agar berhenti sebelum `TABEL TEKNIS PENDUKUNG LINGKUP PEKERJAAN` dan `LAMPIRAN III`, menjaga teks `paket.ruang_lingkup.teks` serta Lampiran B Rancangan Kontrak tetap identik 100% tanpa kebocoran tabel teknis maupun BoQ.
- **Revisi Lewat Chat (`revise.py`):** Menambahkan dukungan target `tabel_teknis` dan `lampiran_iii` (BoQ) pada [revise.py](tools/rks/revise.py) dengan pencocokan batas kata aman untuk akronim (`abl`/`boq`), serta memperbarui `REV XX` dan `REVISION LOG` pada DOCX tanpa mengubah `content["cover"]`.
- **Preview Web *Backward-Compatible*:** Memperbarui `ChapterPreview` dan `SimpleTable` di [RKSPage.jsx](Frontend/frontend/src/pages/RKSPage.jsx) untuk menampilkan metadata sampul, `Total Bobot` evaluasi, tabel standar Lampiran I, `Tabel II.1`–`II.4`, dan accordion Lampiran III BoQ (tetap aman untuk arsip dokumen RKS versi lama).

### Verifikasi & Status Proyek Saat Ini
- **Unit Test & Build:** `165/165` unit test backend lulus (termasuk uji tambahan di [tests/test_rks_compose.py](tests/test_rks_compose.py)); `vite build` sukses dengan `0` error.
- **Live Production E2E QA (Azure + Vercel):** Seluruh skenario RKS **Ada di KB**, **Tidak Ada di KB** (`use_kb=false` & topik di luar KB), **Revisi Chat BoQ** (`v1` → `v2`), **Toggle Dark/Light Mode**, serta **Handoff RKS → Tender & Rancangan Kontrak** (`16.902` karakter identik) lulus tanpa error (`0` JS console errors, `0` HTTP `>= 400` dari `419` request `/api/*`).
- **Status Infrastruktur Saat Ini:** Layanan backend Azure Container Apps (`pertamina-backend`) **Running & Healthy** (`/api/health` → `200 OK`) dan frontend Vercel Production **READY**.

---

## [2026-12-07] — Integrasi Frontend Redesign (Tailwind CSS v4) & Rilis Production

**Referensi Commit:** `73e3ae7`, `31dc885`, `6b070cb` (merged dari `feat/frontend-redesign` ke `perbaikan-pertashop`)  
**Deployment Production:** `https://pertamina-chatbot.vercel.app/` (`dpl_EjThLqW8h1jbBoBe2deHkKbJnnKD`)

### Ditambahkan (`Added`)
- **Desain Baru `frontend-redesign` berbasis Tailwind CSS v4 (`tailwindcss` & `@tailwindcss/vite`):**
  - Menambahkan komponen pembungkus [Layout.jsx](Frontend/frontend/src/components/Layout.jsx) dengan struktur `h-dvh` & `min-h-0`, topbar mobile, dan tombol cepat *Quick Actions AI Helper*.
  - Menambahkan dukungan **Light Mode (default)** dan **Dark Mode** dengan switch di sidebar yang tersimpan persisten di `localStorage` (`itec-theme`).
  - Memperbarui tampilan seluruh 5 halaman utama (`ChatPage`, `RKSPage`, `TenderPage`, `AmandemenPage`, `KnowledgeBasePage`) beserta `Sidebar`, `JobStatus`, `ChatMessage`, `MessageList`, dan `ChatInput` dengan **100% Feature Parity** produksi (termasuk `runJob`/`resumeJob`, `sessionStorage`, `ToolCallCard`, `FileDownloadCard`, `ChapterPreview`, `DocxPreview` pagination/lompat bagian, `Dp3DropZone`, `field_status`, dan integrasi OAuth Google Drive).
- **Halaman 404 Eksplisit:** Rute tidak dikenal (`*`) di [App.jsx](Frontend/frontend/src/App.jsx) menampilkan halaman `"Halaman Tidak Ditemukan (404)"` dengan tombol kembali ke beranda (`/`).

### Diperbaiki (`Fixed`) & Ditingkatkan (`Improved`)
- **Responsivitas Desktop `1280×720` & Mobile `390×844` (`BUG-004`):** Kotak input chat dan teks disclaimer di `/` kini tampil utuh pada viewport `1280×720` tanpa terpotong; pada layar mobile `< 768px`, sidebar otomatis menjadi drawer overlay dengan 0 horizontal overflow.
- **Kontras Elemen, Shadow & Hover State Light Mode:** Meningkatkan kontras background canvas (`#e8eef6`), border (`rgba(15, 23, 42, 0.16–0.18)`), shadow kartu (`.surface-card`, `.surface-card-interactive`, `.composer-card`, `.elevation-sidebar`), serta state hover pada menu sidebar dan suggestion cards di [index.css](Frontend/frontend/src/index.css), [Layout.jsx](Frontend/frontend/src/components/Layout.jsx), dan [Sidebar.jsx](Frontend/frontend/src/components/sidebar/Sidebar.jsx).
- **Validasi Form Amandemen (`BUG-010`):** Tombol submit pada [AmandemenPage.jsx](Frontend/frontend/src/pages/AmandemenPage.jsx) kini otomatis `disabled` beserta pesan pengingat apabila salah satu field wajib bertanda `*` (termasuk `Nama Kontraktor *`) kosong atau tidak valid.

### Verifikasi & Pengujian
- **Build:** `vite build` (`Vite 8.3.8`) sukses tanpa error.
- **Pre-Production & Production Live Smoke QA:** 5/5 area E2E pada backend Azure live lulus (0 JS console error, 0 API error, Lighthouse Accessibility `97/100` & Best Practices `100/100`, dan 5/5 berkas `.docx` E2E tervalidasi dengan `python-docx`).

---

## [2026-12-06] — Perbaikan Bug QA Backend & Frontend (Wave 1–4)

**Referensi Commit:** `37dbfe6`  
**Deployment Backend:** Azure Container Apps (`pertamina-backend`, digest `sha256:5eae29ac32f0d025dd3bd0f751dbce0b8b57f8468b2fa76120797f557a824ae6`)

### Diperbaiki (`Fixed`)
- **`BUG-001` — Sanitasi Karakter Kontrol & NULL Byte XML (`\x00`):**
  - Menambahkan fungsi `sanitize_xml_text` pada [doc_text.py](tools/tender/doc_text.py) dan [text_extraction.py](tools/rks/text_extraction.py), serta *defense-in-depth* pada builder DOCX di [contract.py](tools/tender/contract.py) dan [docx.py](tools/tender/docx.py) agar teks PDF berkarakter NULL/kontrol tidak lagi menggagalkan pembuatan Rancangan Kontrak di `python-docx`.
- **`BUG-002` & `BUG-003` — Perbaikan Unduhan Dokumen & Tool Card di Chatbot:**
  - Menyamakan format penamaan file antara [archive.py](tools/amendment/archive.py) (`build_amendment_filename`), [tool.py](tools/amendment/tool.py), [streamlit_amendment_view.py](tools/amendment/streamlit_amendment_view.py), dan [amendment.py](api/amendment.py), serta menambahkan fallback pembacaan DOCX langsung dari PostgreSQL (`AmendmentArchive.get_by_filename`) di `/api/amendment/download/{filename}` dan `/api/download/{filename}` ([main.py](api/main.py)).
  - Memperketat prompt di [agent.py](agent.py) agar LLM wajib memanggil tool konversi sebelum menyertakan tautan unduhan.
  - Menambahkan guard di [ChatMessage.jsx](Frontend/frontend/src/components/chat/ChatMessage.jsx) & [ChatPage.jsx](Frontend/frontend/src/pages/ChatPage.jsx) agar `FileDownloadCard` tidak dirender saat tool berstatus `"gagal"`/`"error"`, mengarahkan unduhan amandemen ke `/api/amendment/download/`, dan membuka unduhan di tab baru (`target="_blank"`).
- **`BUG-005` — Ekspos Field Lingkup di Form Amandemen:**
  - Menambahkan input `Klausul Lingkup Pekerjaan Utama` (`lingkup_pekerjaan`) dan `Tambahan / Perubahan Lingkup Pekerjaan (Opsional)` (`tambahan_pekerjaan`) di [AmandemenPage.jsx](Frontend/frontend/src/pages/AmandemenPage.jsx), serta memperbaiki penanganan array kosong pada `dasar_dokumen`.
- **`BUG-011` — Perbaikan Ekstraktor Kontrak Arsip Non-IKN:**
  - Memperketat regex ekstraksi `contractor_name` di [extractor.py](tools/amendment/extractor.py) agar tidak menangkap baris risiko CSMS/placeholder, serta mengosongkan default `tambahan_pekerjaan` (Pompa PMK IKN) dan `contract_ref` IKN untuk kontrak arsip non-IKN.
- **`BUG-006`, `BUG-007`, `BUG-008`, `BUG-009` — Aksesibilitas, Tooltip & Navigasi:**
  - Memperbaiki kontras warna WCAG AA, navigasi keyboard (`Tab` + `:focus-visible`), label `htmlFor`/`id` di [KnowledgeBasePage.jsx](Frontend/frontend/src/pages/KnowledgeBasePage.jsx), tooltip mode collapsed & wrapping label menu panjang di `Sidebar`, serta rute 404.

### Pengujian Unit (`Added`)
- Menambahkan [tests/test_xml_sanitize.py](tests/test_xml_sanitize.py) (5 unit tests) dan [tests/test_amendment_bugfixes.py](tests/test_amendment_bugfixes.py) (5 unit tests).
- Total **163/163** unit test backend (`python -m unittest discover -s tests`) lulus.

### Catatan Tersisa (`Known Issues`)
- Pada alur Chatbot, unduhan hasil `convert_pdf_to_docx` via `/api/download/<filename>` masih dapat mengembalikan HTTP 404 jika file fisik di `./output/` belum tersedia/hilang antar-restart container (sedangkan unduhan RKS dan Amandemen via Chat sudah bekerja penuh).
