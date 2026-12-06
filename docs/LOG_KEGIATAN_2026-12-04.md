# Log Kegiatan — Jumat, 4 Desember 2026

Proyek: Pertamina Chatbot (perbaikan Pertashop, feedback klien 27 Nov 2026).
Rujukan: `docs/RENCANA_PERBAIKAN_PERTASHOP.md`, `docs/GELOMBANG3_SPEC.md`, `docs/DEPLOYMENT_TRACKER.md`.

Status diperbarui setelah uji production gelombang 3 (siang). Legenda: ✅ selesai · ⏳ berjalan/menunggu · ⬜ belum dimulai.

---

## 1. Sudah dikerjakan hari ini

| Waktu (WIB) | Kegiatan | Oleh | Hasil |
|---|---|---|---|
| Pagi | Cek kondisi setelah sesi terputus | Claude | Gelombang 3 belum di-push; workflow "Backend jam kerja" gagal 4 kali (2–4 Des) |
| Pagi | Diagnosis kegagalan workflow jam kerja | Claude | Login Azure (OIDC) ditolak: GitHub kini memakai format subject baru `repo:Flax3-ops@348611750/Pertamina_Chatbot@1469125069:ref:refs/heads/<branch>` |
| Pagi | ✅ Tambah federated credential format baru di identitas `pertamina-backend-scheduler` (branch `deploy-azure` dan `main`); format lama tetap disimpan | Claude | Tidak perlu push. Belum teruji oleh run sungguhan |
| Pagi | Analisis jadwal GitHub | Claude | Jadwal molor 45 menit–11 jam, satu run (Kamis 08.00) terlewat. Usul: workflow tiap jam yang mengoreksi diri |
| ±10.55 | ✅ Push rilis gelombang 3 (`deploy-azure` `e4328f0`, `perbaikan-pertashop` `bd7c831`) | Kamu | Sampai di fork |
| 10.59 | ✅ Build image `e4328f0` di GitHub Actions | otomatis | Sukses |
| Siang | ✅ Deploy gelombang 3 (backend + frontend) dan uji production 3A/3B | Claude | Lulus (bagian 6) |
| Siang | ✅ Konfirmasi OAuth consent screen *In production* | Rekan pemilik project | — |
| Siang | ✅ Login ulang `kb.pertashop` (token pasca-publikasi), secret Azure diperbarui, revisi baru | Kamu + Claude | Drive production terhubung |
| Sore | ✅ #5 workflow jam kerja tiap jam + perbaikan T1–T3 (sub agent paralel, dilanjutkan setelah sesi terputus); `prof.out` yang ikut ter-commit dihapus; digabung ke `perbaikan-pertashop` dan `deploy-azure` `aac6df8`; 139 test lolos kecuali error lama | Claude | ✅ |
| ±15.15 | ✅ Push `deploy-azure` `aac6df8` dan `perbaikan-pertashop` `8df7acc` | Kamu | Sampai di fork |
| ±15.20 | ✅ Build image `aac6df8` dan deploy backend ke Azure (frontend tidak berubah, tidak di-deploy ulang) | otomatis + Claude | Health OK, Drive `kb.pertashop` terhubung |
| 15.57 | ✅ Uji workflow "Backend jam kerja" (dijalankan manual, mode `auto`, run #5) | Kamu + Claude | **Lulus pertama kali**: login OIDC berhasil, status dihitung 1 (Jumat 15.57 WIB), minReplicas diubah 0 → 1, image tetap `aac6df8` |
| Sore | ✅ T4 pratinjau per halaman + lompat per bagian; digabung ke `perbaikan-pertashop` `fede1b9` dan `deploy-azure` `4e3e5dd`; 143 test lolos kecuali error lama; build + lint frontend bersih | Claude | ✅ |
| ±16.15 | ✅ Push, build `4e3e5dd`, deploy backend (Azure, revisi Healthy) + frontend (Vercel); uji T4 di production | Kamu + Claude | Lulus (bagian 8) |
| Sore | ✅ #11 beres-beres (bagian 9) | Claude | ✅ |
| Sore | Diagnosis "Dokumen RKS tidak ditemukan" saat revisi (laporan rekan) | Claude | Artifact RKS hanya di disk container, hilang tiap restart/scale-to-zero (bagian 10) |
| Sore | ✅ Opsi A (arsip RKS di Supabase) + B (pesan error jelas) — sub agent, diperiksa sesi utama; `deploy-azure` `7c0f7e3` | Claude | ✅ live (`7c0f7e3`), terbukti: container diganti → RKS pulih dan bisa direvisi |

## 2. Antrian hari ini

### 🔴 Prioritas utama
| # | Pekerjaan | Oleh | Status |
|---|---|---|---|
| 1 | Push rilis gelombang 3 | Kamu | ✅ |
| 2 | Deploy backend `e4328f0` ke Azure + deploy ulang frontend ke Vercel | Claude | ✅ live, Drive tetap `kb.pertashop` |
| 3 | Uji alur penuh di production (3A sub agent: RKS → Tender; 3B sesi utama: Tender + DP3 asli) | Claude | ✅ lulus, lihat bagian 6 |
| 4 | Status OAuth consent screen Google Cloud project `pertamina-chatbot-514520` | Rekan pemilik project + Claude | ✅ sudah *In production* (dikonfirmasi rekan); token `kb.pertashop` dibuat ulang setelah publikasi dan dipasang di Azure — tidak lagi kedaluwarsa 7 hari |

### 🟡 Penting
| # | Pekerjaan | Oleh | Status |
|---|---|---|---|
| 5 | Workflow jam kerja tiap jam + koreksi diri (tahan jadwal GitHub molor) | Claude (sub agent) | ✅ aktif di `deploy-azure` `aac6df8` (cron `17 * * * *`, update hanya bila berbeda, `azure/login@v3`); run manual #5 lulus (OIDC OK, 0 → 1). Akun `gh` Claude (Flax9) hanya punya akses baca ke fork, jadi pemicu manual harus dari akunmu |
| 6 | Verifikasi run terjadwal pertama yang menurunkan replica ke 0 (run 18.17 WIB) | Claude (cek di Actions/Azure) | ⬜ |
| 7 | Ganti password `kb.pertashop@gmail.com` (keamanan, opsional) | Kamu | ⬜ |

### 🟢 Setelah rilis / menunggu pihak lain
| # | Pekerjaan | Oleh | Catatan |
|---|---|---|---|
| 8 | Minta ke klien: teks resmi Lampiran A, E, F, G; arti OC/LC; HPS pembulatan atau tidak; field DT wajib; versi tanpa proteksi dokumen Word ber-DRM | Kamu → klien | Saat ini diisi draf/asumsi |
| 9 | Fase 5 ke production (upload KB dari aplikasi, tampilan 4 folder) — syarat: login admin | Claude | Kode di `fase-5-kb` |
| 10 | Fase 4 Amandemen (upload kontrak, amandemen sebelumnya, PAKN) | Claude / sub agent | Menunggu penjelasan PAKN dan MPL/MPA |
| 11 | Beres-beres: token HF lama, data `[UJI OTOMATIS]` di arsip kontrak, `node_modules` di git, worktree sisa, test lama `test_rks_chat` | Campuran | ✅ kecuali token HF (Kamu: cabut di huggingface.co) — lihat bagian 9 |

## 3. Isi rilis gelombang 3 (`e4328f0`)
- **3b Generate RKS:** form 3 field, jenis pengadaan otomatis, susun 6 bab per job, isi dasar tanpa LLM/KB, revisi parsial lewat chat (versi), tombol ke Tender.
- **3c Tender & Rancangan Kontrak:** bagian info menggantikan slot RKS/BoQ, DP3 satu-satunya upload, form DT dari `field_status`, Rancangan Kontrak (Pokok Kontrak + Lampiran A–G, Lampiran B persis lingkup RKS), unduh dua file.
- **Dokumen terenkripsi:** DOCX ber-IRM/DRM dilewati dengan alasan yang benar.
- **Verifikasi sebelum rilis:** test integrasi RKS → Tender lolos; 127 test lolos (kecuali error lama `test_rks_chat`); build frontend sukses; tidak ada data klien di commit.

## 4. Kondisi production sebelum deploy #2 (pagi)
- Backend Azure: image `1d8cd7e` (rilis 1 Des), min replica 0 (cold start masih ada).
- Frontend Vercel: versi 1 Des.
- Google Drive: akun `kb.pertashop@gmail.com`, folder "Knowledge Base Pertashop" (`1yuv-Mfcs2lC7LX1SUXuGEcQ3mrcmxvs7`).

## 5. Catatan
- Push hanya dilakukan oleh Kamu; Claude berhenti di commit lokal.
- Data klien (`sample_klien/`) tetap di luar repo.

## 6. Hasil uji production gelombang 3 (image `e4328f0`)

### 3A — Alur RKS → Tender (sub agent, data sintetis)
| Langkah | Hasil | Durasi |
|---|---|---|
| Klasifikasi jenis pengadaan (barang / jasa / gabungan) | ✅ benar semua | 0,3 dtk |
| Susun RKS (6 bab, semua dari LLM, tidak ada bab kosong) | ✅ | 344 dtk (Lampiran II 107 dtk) |
| Validasi form (kosong / CSMS tidak valid) | ✅ 422 dengan pesan jelas | – |
| Unduh DOCX & preview PDF (LibreOffice container) | ✅ | <1 dtk |
| Revisi "ganti pengawas" → hanya butir 33 berubah | ✅ | 4 dtk |
| Revisi "perjelas subbab II.3" → hanya II.3 berubah | ✅ | 31 dtk |
| `rks-info` dari paket v3 | ✅ sumber "paket", data sesuai | – |
| Rancangan Kontrak dari paket: **Lampiran B = lingkup RKS v3 persis** (18.722 karakter, dicek ulang sesi utama) | ✅ | 4 dtk |
| Pratinjau RK, halaman `/generate-rks` dan `/generate-tender?rks=` | ✅ | – |

### 3B — Tender jalur judul manual + DP3 asli (sesi utama)
| Langkah | Hasil | Durasi |
|---|---|---|
| Upload 21 berkas DP3 + ekstraksi | ✅ 8 field terisi; golongan usaha "tidak ditemukan"; lingkup 82.875 karakter; 4 berkas dilewati dengan alasan benar (DRM, password, data pribadi) | 51 dtk |
| Generate Dokumen Tender (tanpa Bagian B) | ✅ | 61 dtk |
| Rancangan Kontrak (Lampiran B dari Lampiran RKS Aspek Teknis; MPA ditandai belum diisi) | ✅ | 229 dtk |
| Unduh DT & RK, pratinjau | ✅ DOCX valid 76 KB & 97 KB | <3 dtk |

### Temuan
| # | Temuan | Dampak | Usul |
|---|---|---|---|
| T1 ✅ | Instruksi revisi tidak bermakna ("bagus ya") tetap menulis ulang 3 bagian; "asdf qwerty" ditolak dengan pesan salah (tentang butir Judul terkunci) | Sedang: versi baru tanpa dasar, pesan membingungkan | Tolak instruksi yang tidak bisa dipetakan sebelum memanggil LLM |
| T2 ✅ | Rancangan Kontrak dari DP3 butuh ±4 menit walau tanpa LLM (lingkup 82 ribu karakter + 657 item BoQ; backend dipakai paralel) | Rendah–sedang | Profiling render DOCX |
| T3 ✅ | Nama file RK terpotong 50 karakter ("…Kapasitas 5.docx") | Kosmetik | Potong di batas kata / hilangkan titik |
| T4 ✅ | Pratinjau RK dari DP3 terpotong di 3.000 blok | Rendah (ada penanda) | Pertimbangkan pratinjau per lampiran |

### Data uji yang ditambahkan di production (untuk dibersihkan nanti)
- RKS: `df86062f659d4949982539dbc0a26b9b` (v1), `371e2944716e46adbd1c7239f22b2c0a` (v2), `008d814c11bb4cb9ad71053ab5f1ff5e` (v3), `70e0814e16d040f7a734f0c41ffc07c6` (cabang "bagus ya") — di folder `output/` container (hilang saat restart).
- Arsip kontrak Supabase: `3fd34a907f5c404ba01ddcfd052a2694` (uji 3A), `27f401cd4e1e45fa828fbf4265eb2114` (uji 3B, judul proyek klien), `0c29008577164c48b18bb93aec55df1f` (uji T4, "[UJI OTOMATIS] Pratinjau T4").

## 7. Perbaikan sore (live di production, image `aac6df8`)
| Item | Penyebab | Perbaikan | Bukti |
|---|---|---|---|
| #5 Jadwal jam kerja | GitHub schedule molor/terlewat | Workflow tiap jam (menit 17), status dihitung dari jam WIB, update hanya bila berbeda, `concurrency`, `azure/login@v3` (Node 24) | Test kasus batas WIB lolos; YAML valid |
| T1 Revisi tak bermakna | Pemilih LLM dipaksa memilih target | Saringan obrolan/teks acak sebelum LLM; LLM boleh menjawab "tidak ada"; pesan terkunci hanya untuk butir terkunci | Test "bagus ya", "terima kasih", "asdf qwerty", "ok" ditolak tanpa artifact baru |
| T2 RK lambat | `table.cell()` python-docx kuadratik terhadap jumlah baris BoQ | Akses sel langsung lewat XML, isi identik | 650 item BoQ: 222 dtk → 1,4 dtk (lokal, data sintetis) |
| T3 Nama file terpotong | Potong 50 karakter sembarang, titik/koma jadi `_` | `tools/tender/filenames.py`: potong di batas kata ≤ 80, "5.000" → "5000" | Test nama panjang/tanda baca/kosong, path traversal tetap ditolak |

## 8. T4 — pratinjau dokumen panjang (live, image `4e3e5dd`)
| Item | Isi |
|---|---|
| Penyebab | Pratinjau berhenti di blok ke-3.000. Pada RK sintetis 3.939 blok, Lampiran C (BoQ) baru mulai di blok 3.847, sehingga Lampiran C–G tidak pernah terlihat |
| Backend | `GET /api/tender/preview/{file}?offset=&max_blocks=` → `next_offset` dan `sections` (Pokok Kontrak, Lampiran, BAB, BAGIAN + indeks blok); tabel dibaca lewat XML langsung |
| Frontend | Tombol lompat per bagian di atas pratinjau, tombol "Muat berikutnya" (1.500 blok per halaman), respons usang diabaikan |
| Bukti | `tests/test_docx_preview.py`: 8 bagian RK terdeteksi, Lampiran C bisa dibuka beserta tabel BoQ 657 item, gabungan semua halaman = seluruh dokumen; di DT lokal terdeteksi BAB I, BAB II, Lampiran 1A–8, Lampiran Kontrak I–II |
| Uji production | RK sintetis 3.940 blok + 657 item BoQ: dibuat dalam **4 dtk** (T2 terkonfirmasi; sebelumnya ±229 dtk); halaman 1 = 0,6 dtk; 8 bagian terdeteksi; lompat ke Lampiran C = 0,7 dtk dan tabel BoQ 658 baris tampil; bundle Vercel memuat tombol baru; CORS OK |
| Belum | Cek visual di browser oleh Kamu |

## 9. Beres-beres (#11)
| Item | Hasil |
|---|---|
| Arsip kontrak uji di Supabase | ✅ 4 entri dihapus (`08425a16…` "[UJI OTOMATIS] Pengadaan Jasa Overhaul Tangki" 25 Nov, `27f401cd…`, `3fd34a90…`, `0c290085…`); DOCX-nya dicadangkan sementara di scratchpad. Tersisa 1 entri `9aa02993…` "Pembangunan Tangki Timbun Kapasitas 10.000 KL di IT Banjarmasin" (25 Nov) — tidak tercatat sebagai data uji, **dibiarkan** |
| Artifact RKS uji di container | ✅ sudah hilang sendiri (restart saat deploy); keempat ID 404 |
| Worktree sisa | ✅ 7 worktree + branch lokal yang sudah tergabung dihapus (`fix-doc-convert`, `fix-jadwal`, `fix-temuan`, `gel2-dp3`, `gel3-jobs`, `gel3-rks`, `gel3-tender`). Disimpan: `fase-5-kb` (menunggu rilis), `integrasi-be` (ada perubahan belum di-commit dan commit belum tergabung) |
| `node_modules` di git | ✅ 3.733 file dikeluarkan dari git (file di disk tetap), aturan abaikan `node_modules/` dan `node_modules.bak*/` di root |
| Test lama `test_rks_chat` | ✅ penyebab: viewer Streamlit tersembunyi secara default sejak `dfea41f`; test kini membuka viewer dulu. **Seluruh 143 test lolos** |
| Token HF lama | ⬜ Kamu: cabut token di huggingface.co → Settings → Access Tokens (pernah ditempel di chat; tidak dipakai production). Setelah itu baris `HF_TOKEN` di `.env` boleh dihapus |
| Catatan | `Frontend/frontend/node_modules.bak_local/` (±160 MB, dibuat 19 Nov, tidak di-track) — boleh dihapus manual bila tidak dipakai |

## 10. RKS hilang setelah restart — diagnosis dan perbaikan (siap rilis di `deploy-azure` `7c0f7e3`)
| Item | Isi |
|---|---|
| Gejala | Revisi RKS (dan kadang generate) gagal: "Dokumen RKS tidak ditemukan." sementara hasil masih tampil di browser |
| Penyebab | Artifact RKS hanya di `output/rks/` disk container (tanpa volume). Disk kosong setiap container diganti: scale-to-zero ±5 menit sepi (min replica 0), deploy/ubah setting, workflow jam kerja 2x sehari. Job di memori juga hilang bila restart di tengah proses |
| A — arsip Supabase | `tools/rks/archive.py`: tabel `rks_artifacts` (1 baris/artifact, folder sebagai ZIP + metadata), disimpan setelah manifest ditulis (compose, revisi, alur lama), dipulihkan otomatis di `get_document` bila folder lokal hilang (atomik, nama file divalidasi, sha256 tetap dicek). Gagal DB → tetap jalan lokal |
| B — pesan jelas | Job hilang: "Server sempat dimulai ulang sehingga proses terhenti…"; revisi 404: hasil ditandai tidak tersedia, tombol revisi/Tender dinonaktifkan; halaman Tender menjelaskan RKS tidak tersedia |
| Pemeriksaan sesi utama | Test lama ternyata sempat membuat tabel kosong di Supabase dari `.env` lokal → `tests/__init__.py` kini mengosongkan `DATABASE_URL`; tabel kosong dihapus dan terbukti tidak muncul lagi setelah 153 test. Uji nyata ke Supabase (artifact sintetis): simpan, daftar, pulih, sha256 OK, baris uji dihapus. Pemulihan bersamaan tidak menghapus folder yang sedang dibaca |
| Catatan | Artifact lama yang sudah hilang tidak bisa dipulihkan. Tidak ada pembersihan otomatis tabel (±0,5–1 MB per versi) — pantau ukuran Supabase. Job tetap di memori (restart di tengah proses tetap menghentikan job, tapi kini dijelaskan) |

## 11. Lanjutan (4–6 Des)
| Item | Hasil |
|---|---|
| Uji production arsip RKS | Susun v1 (255 dtk) → revisi v2 → container diganti (`az containerapp update`, karena *express* tidak mendukung `revision restart`) → daftar, detail, DOCX, PDF, rks-info pulih; revisi v3 berhasil. 4 baris uji dihapus dari `rks_artifacts`. Variabel penanda `UJI_RESTART` tertinggal di setting Azure (tidak berbahaya) |
| "Tidak bisa buka Drive kb.pertashop" | Penyebab: folder tidak dibagikan ke siapa pun. Sesuai keputusan Kamu: **siapa saja yang punya link — hanya lihat** (turun ke 4 subfolder dan isinya). Petunjuk di bawah tombol "Buka Drive" (sub agent) |
| "Pindah tab tidak tersimpan" | Penyebab: state hanya di memori halaman. Sub agent: `useSessionState` (sessionStorage) untuk RKS, Tender, Amandemen; job aktif dicatat dan **dilanjutkan pantau** saat kembali (RKS, Tender); file lampiran perlu dipilih ulang; Amandemen bukan job sehingga hanya hasilnya diselamatkan. "Susun RKS Lain" kini juga mengosongkan form. Build OK, lint tanpa error baru |
| Rilis | `deploy-azure` berisi petunjuk Drive + penyimpanan state — hanya frontend |

## 12. Penjadwal backend pindah ke Azure Logic Apps (6 Des)
| Item | Isi |
|---|---|
| Temuan | GitHub hanya menjalankan workflow tiap jam ±1x per 6 jam (repo sepi). Jumat 18.17 terlewat, backend baru mati Sabtu 00.05 |
| Keputusan Kamu | Opsi A (Logic Apps); Sen–Jum **06.50–19.00 WIB**; libur nasional diabaikan; lembur pakai *Run workflow* mode `on`; tanpa notifikasi; GitHub jadi cadangan dengan jam sama |
| Dikerjakan (sub agent, diperiksa sesi utama) | Provider `Microsoft.Logic` didaftarkan; Logic App `pertamina-backend-nyala` (06.50) dan `pertamina-backend-mati` (19.00) di `indonesiacentral`, zona `SE Asia Standard Time`, managed identity + Contributor hanya untuk `pertamina-backend`; hanya PATCH `properties.template` (secret tidak pernah dikirim). Definisi di `deploy/logicapp/` |
| Uji (Minggu) | mati → tanpa perubahan; nyala → 0→1; mati → 1→0. Konfigurasi (image, env, 6 nama secret, ingress, scale lain) identik dengan cadangan; Drive tetap terhubung. Akhir: min 0 |
| Pantau | Run otomatis pertama Senin 7 Des 06.50 dan 19.00 WIB |
