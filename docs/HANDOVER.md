# Handover — Pertamina Chatbot (per 6 Desember 2026)

Dokumen ini untuk agent yang melanjutkan pengembangan. Baca seluruhnya sebelum mengubah apa pun.
Rujukan detail: `docs/LOG_KEGIATAN_2026-12-04.md` (log harian 4–6 Des, paling mutakhir),
`docs/DEPLOYMENT_TRACKER.md` (infrastruktur), `docs/RENCANA_PERBAIKAN_PERTASHOP.md` (rencana fase dari feedback klien),
`docs/GELOMBANG3_SPEC.md` (spesifikasi RKS → Tender → Rancangan Kontrak), `deploy/logicapp/README.md` (penjadwal).

---

## 1. Aturan kerja dari pengguna (WAJIB)

| Aturan | Rincian |
|---|---|
| **Jangan push** | Agent hanya boleh commit lokal. Pengguna yang `git push` sendiri, lalu memberi tahu ("sudah push"). Akun `gh` di mesin ini (Flax9) hanya punya akses baca ke fork. |
| Bahasa | Jawab dalam Bahasa Indonesia. Komentar kode dan pesan commit juga Bahasa Indonesia. |
| Keputusan | Pengguna suka ditanya lewat **card pilihan** (AskUserQuestion), opsi rekomendasi di urutan pertama. |
| "Diagnosis dulu" | Bila pengguna/rekannya bilang "diagnosis dulu, jangan dieksekusi", hanya baca & analisis, lalu laporkan. |
| Sub agent | Bila diminta "kerjakan di sub agent", pakai sub agent (biasanya model Sonnet) di **worktree terpisah**, lalu sesi utama WAJIB memeriksa ulang hasilnya (test, diff, keamanan, data klien) sebelum merge. |
| Log harian | Catat kegiatan di `docs/LOG_KEGIATAN_<tanggal>.md` (format tabel; lihat file 4 Des). |
| Pesan commit | Diakhiri baris `Co-Authored-By: ...` sesuai instruksi atribusi sistem yang berlaku. |
| Data klien | Dokumen klien ada di LUAR repo (`..\sample_klien\`). Jangan pernah commit data klien, `.env`, `credentials.json`, token, atau file di `data/`, `output/`. |
| Secret | Jangan menampilkan nilai secret. Jangan memakai password akun yang pernah ditempel pengguna di chat; login OAuth selalu diklik pengguna sendiri. |
| Data uji di production | Beri label `[UJI OTOMATIS]`, catat ID-nya di log, hapus setelah selesai. |

## 2. Gambaran sistem

Aplikasi pembantu pengadaan Pertamina (Pertashop): menyusun **RKS**, **Dokumen Tender (DT)**, **Rancangan Kontrak (RK)**, **Amandemen**, chat RAG atas knowledge base.

```
Browser ─► Frontend React/Vite (Vercel) ─► Backend FastAPI (Azure Container Apps)
                                              ├─ Supabase Postgres + pgvector (KB, arsip kontrak, arsip RKS)
                                              ├─ Google Drive kb.pertashop@gmail.com (sumber KB)
                                              └─ OpenRouter (LLM), Tavily, LangSmith
```

| Komponen | Lokasi |
|---|---|
| Backend | `api/main.py` (tender, kontrak, pratinjau), `api/rks.py`, `api/gdrive.py`, `api/amendment.py`, `api/chat.py`, `api/jobs.py` (JobStore in-memory, 2 worker, TTL 2 jam) |
| Logika | `tools/rks/` (compose per bab, revise, render, archive), `tools/tender/` (dp3_fields, contract, docx, docx_preview, filenames, paket), `tools/amendment/`, `rag/` |
| Frontend | `Frontend/frontend/src/` — pages `RKSPage`, `TenderPage`, `AmandemenPage`, `KnowledgeBasePage`, `ChatPage`; `services/api.js` (`runJob`, `resumeJob`); `hooks/useSessionState.js` |
| Streamlit lama | `streamlit_app.py` (tidak dipakai production, masih punya test) |

URL production: frontend `https://pertamina-chatbot.vercel.app`, backend `https://pertamina-backend.grayriver-e4c2bf23.indonesiacentral.azurecontainerapps.io` (`/api/health`, `/api/gdrive/status`).

## 3. Git dan branch

| Item | Nilai |
|---|---|
| Remote `fork` | `Flax3-ops/Pertamina_Chatbot` — tempat push & build (default branch `deploy-azure`) |
| Remote `origin` | `Menoob000/Pertamina_Chatbot` (repo asal) |
| `perbaikan-pertashop` | Branch kerja utama. Semua fitur digabung ke sini dulu. |
| `deploy-azure` | Branch rilis. Push ke sini memicu build image backend. Digabung dari `perbaikan-pertashop` hanya setelah teruji. |
| Worktree | `.worktrees/<nama>` per pekerjaan. Tersisa: `fase-5-kb` (menunggu rilis), `integrasi-be` (ada perubahan belum di-commit milik orang lain — jangan dihapus). |

Pola rilis yang dipakai: kerjakan di worktree → merge `--no-ff` ke `perbaikan-pertashop` → merge ke `deploy-azure` lewat worktree sementara (`git worktree add .worktrees/tmp-deploy deploy-azure`) → pastikan `git diff deploy-azure perbaikan-pertashop` kosong untuk kode → minta pengguna push.

Posisi terakhir (sudah di-push): `deploy-azure` = `ae311c1`, `perbaikan-pertashop` = `b617d27`.

## 4. Test dan build

- Backend: `.venv/Scripts/python.exe -m unittest discover -s tests -t .` → **153 test, semua lolos**. `tests/__init__.py` mengosongkan `DATABASE_URL` agar test tidak menyentuh Supabase production (`.env` lokal menunjuk ke Supabase asli).
- Python: pakai `.venv/Scripts/python.exe` (python di PATH adalah stub WindowsApps).
- Frontend: `node_modules` lokal tidak andal. Salin `Frontend/frontend` (tanpa `node_modules`, `node_modules.bak_local`, `dist`) ke folder sementara, lalu `npm ci && npm run build && npx eslint <file>`. Lint: `AmandemenPage.jsx` punya 4 error lama (bukan regresi).
- Konsol Windows cp1252: hindari karakter non-ASCII (mis. `→`) di `print` skrip, atau set `PYTHONIOENCODING=utf-8`.

## 5. Deploy

**Backend** (setelah pengguna push `deploy-azure` dan build GitHub Actions sukses):
```
gh run list -R Flax3-ops/Pertamina_Chatbot -w "Build backend image" -L 1
.venv/Scripts/python.exe scripts/deploy_azure.py --image ghcr.io/flax3-ops/pertamina-backend:<SHA-lengkap> --cors https://pertamina-chatbot.vercel.app
```
- Selalu beri `--image` (tanpa itu skrip membuat ACR berbayar).
- Build dilewati bila perubahan hanya `Frontend/**`, `docs/**`, `*.md`.
- Azure CLI dipanggil lewat `"/c/Program Files/Microsoft SDKs/Azure/CLI2/python.exe" -IBm azure.cli ...` dan `MSYS_NO_PATHCONV=1` untuk argumen `/subscriptions/...` di Git Bash.
- Perintah `az` kadang timeout saat menunggu hasil padahal update berhasil — selalu cek ulang `az containerapp show` (image, provisioningState) dan `/api/health`.
- Environment *express*: tidak ada `revision restart`, log stream (400), metrik, maupun Container Apps Jobs. Untuk memaksa container baru: ubah env (`--set-env-vars`).

**Frontend**: dari `Frontend/frontend`, `npx vercel deploy --prod --yes`. Verifikasi dengan mengambil bundle `assets/*.js` dari URL production dan mencari teks baru.

## 6. Infrastruktur dan konfigurasi penting

| Item | Nilai / catatan |
|---|---|
| Azure | Langganan Azure for Students milik pengguna (akun pengguna = Owner). Policy region: hanya centralindia, indonesiacentral, indiasouthcentral, eastasia, japanwest. RG `pertamina-chatbot-rg`, env `pertamina-env` (express), app `pertamina-backend` (1 vCPU/2 GiB, max 1, single revision, tanpa volume). |
| Secret Azure (nama saja) | database-url, gdrive-credentials-json, gdrive-token-json, langsmith-api-key, openrouter-api-key, tavily-api-key. Env non-secret termasuk `GDRIVE_FOLDER_ID`, `CORS_ORIGINS`, `EMBEDDING_MODEL`, `GDRIVE_TOKEN_UPDATED`, `UJI_RESTART` (penanda uji, tidak berbahaya). |
| Penjadwal backend | **Utama: Azure Logic Apps** `pertamina-backend-nyala` (Sen–Jum 06.50 WIB → min replica 1) dan `pertamina-backend-mati` (Sen–Jum 19.00 WIB → 0), zona `SE Asia Standard Time`, managed identity + Contributor hanya untuk `pertamina-backend`, hanya PATCH `properties.template`. Definisi: `deploy/logicapp/`. **Cadangan**: workflow GitHub `.github/workflows/backend-jam-kerja.yml` (cron `17 * * * *`, logika di `scripts/jadwal_backend.py`, jam sama; GitHub sering menunda ±6 jam). Lembur: pengguna klik *Run workflow* mode `on`. Hari libur nasional diabaikan. |
| OIDC GitHub → Azure | Identitas `pertamina-backend-scheduler` (appId `702d6bff-c68d-4d20-9234-b3ea1032d60f`), federated credential format lama dan baru (`repo:Flax3-ops@348611750/Pertamina_Chatbot@1469125069:ref:refs/heads/<branch>`). |
| Google Drive | Akun KB `kb.pertashop@gmail.com`, folder "Knowledge Base Pertashop" `1yuv-Mfcs2lC7LX1SUXuGEcQ3mrcmxvs7` (4 subfolder Bank Data RKS/Kontrak/Amandemen/DT & RK). Akses: **siapa saja yang punya link = pelihat** (keputusan pengguna 4 Des). Token di luar repo: `..\secrets\token_kb.json`, wajib scope `drive` **dan** `drive.readonly`. OAuth consent project `pertamina-chatbot-514520` sudah *In production*. Folder lama `1hUq-OOpHKnvhqowwQcLgB3A6QrNKwK9E` = cadangan. |
| Supabase | `DATABASE_URL` di `.env`. Tabel penting: `contract_drafts` (arsip RK; 1 baris tersisa `9aa02993…` belum diputuskan asli/uji), `rks_artifacts` (arsip RKS sebagai ZIP; dibuat otomatis; tanpa retensi — pantau ukuran), tabel pgvector KB (dedup sha256). |
| Vercel | Project `pertamina-chatbot` (deploy via CLI dari mesin ini). |

## 7. Fitur dan keputusan desain yang sudah berlaku

- **RKS (gelombang 3b)**: form 3 field (judul, CSMS, golongan usaha), jenis pengadaan otomatis, susun 6 bab per job (±4–6 menit), revisi parsial lewat chat → versi baru; instruksi tidak bermakna ditolak sebelum LLM (T1).
- **Tender & RK (3c)**: DP3 satu-satunya upload, ekstraksi field dengan `field_status`, DOCX ber-DRM/IRM dilewati dengan alasan; Rancangan Kontrak deterministik (`tools/tender/contract.py`), **Lampiran B = persis `paket.ruang_lingkup.teks` RKS**; render tabel cepat (akses XML langsung, T2); nama file dipotong rapi ≤80 karakter (T3).
- **Pratinjau DOCX (T4)**: `GET /api/tender/preview/{file}?offset=&max_blocks=` → `next_offset` + `sections` (Pokok Kontrak, Lampiran, BAB, BAGIAN); frontend tombol lompat per bagian + "Muat berikutnya".
- **Arsip RKS di Supabase**: disk container hanya cache; `tools/rks/archive.py` menyimpan setelah manifest ditulis dan memulihkan di `service.get_document` bila folder hilang. Terbukti di production (container diganti → RKS pulih dan bisa direvisi).
- **Pesan error jelas**: job hilang (`code: 'job_lost'`), RKS hilang (`code: 'rks_missing'` → hasil ditandai tidak tersedia).
- **State tersimpan saat pindah menu**: `useSessionState` (sessionStorage, kunci `pertamina:v1:<halaman>:<nama>`) di RKS, Tender, Amandemen; job aktif dilanjutkan pantau (`resumeJob`) di RKS & Tender; file lampiran harus dipilih ulang; "Susun RKS Lain" juga mengosongkan form.
- **KB page**: petunjuk akses di bawah tombol "Buka Drive".

## 8. Pekerjaan yang belum selesai

**Perlu tindakan/keputusan pengguna**
1. Cek run otomatis Logic Apps pertama: **Senin 7 Des 06.50 dan 19.00 WIB** (run history Logic App / `az rest` ke `.../workflows/<nama>/runs?api-version=2016-06-01`).
2. Uji browser oleh rekan pengguna untuk fitur state tersimpan & petunjuk Drive (baru diverifikasi lewat build/bundle).
3. Pengguna mencabut token Hugging Face lama (pernah ditempel di chat), lalu baris `HF_TOKEN` di `.env` boleh dihapus.
4. Arsip kontrak `9aa02993…` ("Pembangunan Tangki Timbun Kapasitas 10.000 KL di IT Banjarmasin", 25 Nov): asli atau uji?

**Opsional / kecil**: ganti password `kb.pertashop` (bila token dicabut → login ulang Drive & perbarui secret `gdrive-token-json` + env `GDRIVE_TOKEN_UPDATED`); hapus env `UJI_RESTART`; hapus `Frontend/frontend/node_modules.bak_local` (±160 MB, tidak di-track); 4 error lint lama AmandemenPage.

**Menunggu pihak lain**
- Klien: teks resmi Lampiran A, E, F, G; arti OC/LC; HPS dibulatkan atau tidak; field DT wajib; versi dokumen Word tanpa DRM.
- **Fase 5** (upload KB dari aplikasi, tampilan 4 folder; kode di worktree `fase-5-kb`) — syarat: login admin untuk endpoint tulis KB (`/api/gdrive/upload`, sync, config, token, disconnect) sebelum ke production.
- **Fase 4 Amandemen** (upload kontrak, amandemen sebelumnya, PAKN) — menunggu penjelasan PAKN dan MPL/MPA.

## 9. Keterbatasan yang diketahui

- Job tetap in-memory: restart di tengah proses (termasuk restart terjadwal 06.50/19.00 dan deploy) menghentikan job; frontend menjelaskannya.
- Amandemen bukan job (POST sinkron 180 dtk) → tidak bisa dilanjutkan pantau setelah pindah menu (hasil tetap disimpan bila datang).
- Bila pengguna pindah menu sebelum server mengembalikan `job_id`, proses tidak bisa dilanjutkan pantau.
- `rks_artifacts` tanpa pembersihan otomatis.
- Tidak ada log/metrik Azure di environment express — diagnosis hanya lewat konfigurasi, reproduksi, dan respons API.
- Cold start backend ±1–3 menit setiap container baru.

## 10. Lokasi di luar repo

| Path | Isi |
|---|---|
| `..\sample_klien\` | DP3 asli klien (21 berkas), `acuan_struktur_rks.md`, review klasifikasi KB — **data klien, jangan dikomit/diunggah** |
| `..\secrets\token_kb.json` | Token OAuth `kb.pertashop` |
| Scratchpad sesi sebelumnya | Cadangan konfigurasi Container App 6 Des dan DOCX arsip uji yang dihapus (sementara, bisa hilang) |
