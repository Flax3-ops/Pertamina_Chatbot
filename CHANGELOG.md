# Changelog — Pertamina Procurement AI & Knowledge Assistant (ITeC)

Seluruh perubahan penting pada proyek **Pertamina_Chatbot** (branch `perbaikan-pertashop`) dicatat pada berkas ini.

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
