# Log Kegiatan — Jumat, 4 Desember 2026

Proyek: Pertamina Chatbot (perbaikan Pertashop, feedback klien 27 Nov 2026).
Rujukan: `docs/RENCANA_PERBAIKAN_PERTASHOP.md`, `docs/GELOMBANG3_SPEC.md`, `docs/DEPLOYMENT_TRACKER.md`.

Status per 11.04 WIB. Legenda: ✅ selesai · ⏳ berjalan/menunggu · ⬜ belum dimulai.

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

## 2. Antrian hari ini

### 🔴 Prioritas utama
| # | Pekerjaan | Oleh | Status |
|---|---|---|---|
| 1 | Push rilis gelombang 3 | Kamu | ✅ |
| 2 | Deploy backend `e4328f0` ke Azure + deploy ulang frontend ke Vercel | Claude | ⏳ berikutnya |
| 3 | Uji alur penuh di production: susun RKS (±5 menit) → revisi chat → Tender → upload DP3 asli → unduh DT & Rancangan Kontrak | Claude | ⬜ setelah #2 |
| 4 | Cek status OAuth consent screen Google Cloud project `pertamina-chatbot-514520` (bila *Testing*, token `kb.pertashop` kedaluwarsa ±8 Des) | Rekan pemilik project | ⏳ pesan sudah disiapkan, belum ada kabar |

### 🟡 Penting
| # | Pekerjaan | Oleh | Status |
|---|---|---|---|
| 5 | Workflow jam kerja tiap jam + koreksi diri (tahan jadwal GitHub molor) | Claude (commit lokal, push oleh Kamu) | ⬜ menunggu persetujuan |
| 6 | Verifikasi run jadwal 18.00 WIB (OIDC berhasil, replica kembali 0) | Claude (pemantau; sesi harus terbuka) | ⬜ |
| 7 | Ganti password `kb.pertashop@gmail.com` (keamanan, opsional) | Kamu | ⬜ |

### 🟢 Setelah rilis / menunggu pihak lain
| # | Pekerjaan | Oleh | Catatan |
|---|---|---|---|
| 8 | Minta ke klien: teks resmi Lampiran A, E, F, G; arti OC/LC; HPS pembulatan atau tidak; field DT wajib; versi tanpa proteksi dokumen Word ber-DRM | Kamu → klien | Saat ini diisi draf/asumsi |
| 9 | Fase 5 ke production (upload KB dari aplikasi, tampilan 4 folder) — syarat: login admin | Claude | Kode di `fase-5-kb` |
| 10 | Fase 4 Amandemen (upload kontrak, amandemen sebelumnya, PAKN) | Claude / sub agent | Menunggu penjelasan PAKN dan MPL/MPA |
| 11 | Beres-beres: token HF lama, data `[UJI OTOMATIS]` di arsip kontrak, `node_modules` di git, worktree sisa, test lama `test_rks_chat` | Campuran | Tidak mendesak |

## 3. Isi rilis gelombang 3 (`e4328f0`)
- **3b Generate RKS:** form 3 field, jenis pengadaan otomatis, susun 6 bab per job, isi dasar tanpa LLM/KB, revisi parsial lewat chat (versi), tombol ke Tender.
- **3c Tender & Rancangan Kontrak:** bagian info menggantikan slot RKS/BoQ, DP3 satu-satunya upload, form DT dari `field_status`, Rancangan Kontrak (Pokok Kontrak + Lampiran A–G, Lampiran B persis lingkup RKS), unduh dua file.
- **Dokumen terenkripsi:** DOCX ber-IRM/DRM dilewati dengan alasan yang benar.
- **Verifikasi sebelum rilis:** test integrasi RKS → Tender lolos; 127 test lolos (kecuali error lama `test_rks_chat`); build frontend sukses; tidak ada data klien di commit.

## 4. Kondisi production saat ini (sebelum deploy #2)
- Backend Azure: image `1d8cd7e` (rilis 1 Des), min replica 0 (cold start masih ada).
- Frontend Vercel: versi 1 Des.
- Google Drive: akun `kb.pertashop@gmail.com`, folder "Knowledge Base Pertashop" (`1yuv-Mfcs2lC7LX1SUXuGEcQ3mrcmxvs7`).

## 5. Catatan
- Push hanya dilakukan oleh Kamu; Claude berhenti di commit lokal.
- Data klien (`sample_klien/`) tetap di luar repo.
