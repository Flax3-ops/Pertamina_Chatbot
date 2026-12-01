# Spesifikasi Gelombang 3: Generate RKS (3b) dan Tender & Rancangan Kontrak (3c)

Disiapkan 1 Des 2026. Melengkapi `docs/RENCANA_PERBAIKAN_PERTASHOP.md` bagian 7. Kode langkah (B1, C5, …)
mengikuti dokumen alur klien (`flow-diagram-pertashop.md`).

- **Basis:** branch `perbaikan-pertashop` (sudah memuat ekstraksi field DP3 dan pola job di background, keduanya live).
- **3b** dikerjakan di worktree/branch `gel3-rks`; **3c** di `gel3-tender`. Keduanya paralel, lalu digabung ke
  `perbaikan-pertashop` (3d: sambungan B11 → C1a dan uji alur penuh).
- Acuan struktur dokumen dari DP3 klien ada **di luar repo**: `sample_klien/acuan_struktur_rks.md` (nomor halaman di
  dokumen klien). Dokumen ini hanya memuat struktur generik.

---

## 1. Kontrak data "paket pengadaan" (dipakai bersama 3b dan 3c)

Data dari Generate RKS harus terbawa ke Dokumen Tender tanpa diketik ulang.

**Perpindahan halaman:** tombol B11 di halaman RKS membuka `/generate-tender?rks=<artifact_id>`.

**Sumber data:** `GET /api/rks/{artifact_id}` (endpoint yang sudah ada) mengembalikan manifest artifact.
3b menambahkan objek `paket` ke manifest artifact baru:

```json
{
  "paket": {
    "paket_version": 1,
    "judul": "Pengadaan ...",
    "kualifikasi_csms": "Tinggi | Sedang | Rendah",
    "golongan_usaha": "Kecil | Menengah | Besar",
    "jenis_pengadaan": "Barang | Jasa | Barang & Jasa",
    "ruang_lingkup": {
      "judul_bagian": "LINGKUP PEKERJAAN",
      "subbab": [{"nomor": "II.1", "judul": "...", "isi": "teks lengkap subbab"}],
      "teks": "gabungan seluruh subbab, persis seperti di DOCX RKS"
    },
    "jangka_waktu_hari": 420,
    "sumber": "rks-generator"
  }
}
```

Aturan:
- `judul` dianggap pasti benar (sumber kebenaran untuk langkah berikutnya).
- `ruang_lingkup.teks` harus **sama persis** dengan bagian Lingkup Pekerjaan di DOCX RKS, karena 3c menyalinnya ke
  Lampiran B Rancangan Kontrak.
- Field yang tidak diketahui bernilai `null`, bukan dihilangkan.
- Artifact lama (tanpa `paket`) tetap harus bisa dipakai 3c: fallback baca DOCX RKS dengan ekstraktor yang ada
  (`extract_rks_info` / field DP3) dan tandai field yang tidak ditemukan.

3b **memproduksi** `paket`; 3c **mengonsumsi** `paket`. Selama 3b belum digabung, 3c mengujinya dengan fixture manifest.

---

## 2. Pembagian file (agar tidak bentrok)

| Area | Pemilik | Catatan |
|---|---|---|
| `tools/rks/**`, `api/rks.py`, `Frontend/.../RKSPage.jsx` | 3b | |
| `tools/tender/**`, bagian tender di `api/main.py`, `Frontend/.../TenderPage.jsx` | 3c | |
| `Frontend/.../services/api.js` | keduanya | **hanya menambah** fungsi di akhir file |
| `Frontend/.../App.jsx`, `api/jobs.py` | tidak diubah | pakai rute dan `runJob`/`JobStore` yang sudah ada |
| `tests/` | masing-masing file test baru | jangan ubah test milik area lain |

Proses yang lama (generate per bab, generate RK) **wajib** memakai pola job (`api/jobs.py`, `runJob` di frontend).

---

## 3. Gelombang 3b: Generate RKS (B1–B11)

**Struktur keluaran RKS** (generik, mengikuti acuan):
1. Cover: "RENCANA KERJA DAN SYARAT", judul pengadaan, nomor RKS (placeholder), KBUP & KBLI (diusulkan AI, ditandai perlu dicek).
2. Tabel ketentuan bernomor (±35 butir): jenis pengadaan, mekanisme pemilihan penyedia, jenis kontrak, jumlah pemenang,
   metode peringkat, evaluasi teknis, persyaratan risiko/CSMS, evaluasi TKDN, informasi HPS (placeholder bila tidak ada),
   tata cara pembayaran, jaminan, ketentuan HSSE, alamat, direksi pekerjaan, pejabat penandatangan, redaksional.
3. Persyaratan kualifikasi khusus (tabel kriteria + dokumen yang diperlukan).
4. Persyaratan evaluasi teknis (kriteria, parameter, bobot = 100).
5. Lampiran aspek teknis: I Penjelasan Proyek; II **Lingkup Pekerjaan** per subbab (II.1 … II.n).

**Langkah**
| Kode | Isi |
|---|---|
| B2 | Form 3 field wajib: judul, kualifikasi CSMS (Tinggi/Sedang/Rendah), golongan usaha (Kecil/Menengah/Besar) |
| B3 | Upload pendukung opsional, banyak file (RKS mirip, form evaluasi teknis). Isinya dipakai sebagai referensi |
| B4 | Jenis pengadaan (Barang/Jasa/Barang & Jasa) diklasifikasi dari judul; tidak ditanyakan |
| B5 | Next aktif hanya bila B2 lengkap |
| B6 | Job: susun **isi per bab** dengan LLM + referensi KB (bila ada) + dokumen pendukung; tetap layak tanpa referensi KB (tidak boleh jatuh ke template berisi heading saja). Progres per bab dilaporkan lewat `report_progress` |
| B7 | Preview (PDF via LibreOffice yang sudah ada, atau HTML ringkas per bab) |
| B9 | Revisi lewat chat: hanya bagian yang diminta yang berubah (mis. "ganti pengawas pekerjaan"); artifact baru atau versi baru dengan riwayat |
| B10 | Unduh DOCX |
| B11 | Tombol "Generate Dokumen Tender & Rancangan Kontrak" → `/generate-tender?rks=<artifact_id>`; manifest memuat `paket` |

**Kriteria selesai**
- Dengan hanya 3 field, setiap bab berisi teks (bukan heading saja), termasuk saat tidak ada referensi KB yang cocok.
- Jenis pengadaan benar tanpa ditanya (uji beberapa judul barang/jasa/gabungan).
- Revisi chat mengubah hanya bagian yang diminta dan preview ikut berubah.
- Manifest artifact memuat `paket` sesuai bagian 1; `ruang_lingkup.teks` sama persis dengan DOCX.

---

## 4. Gelombang 3c: Dokumen Tender & Rancangan Kontrak (C1–C9)

**Langkah**
| Kode | Isi |
|---|---|
| C1a/C2a | Bila URL memuat `?rks=<id>`: ambil `GET /api/rks/{id}`, isi bagian info (judul, CSMS, golongan usaha) dari `paket` |
| C1b/C2b | Tanpa `?rks`: user mengisi judul manual |
| C3 | Bagian **info** (judul, CSMS, golongan usaha; boleh bertambah) untuk divalidasi; **menggantikan** slot "File RKS" dan "File BOQ" |
| C4 | DP3 satu-satunya upload (banyak file, sekaligus atau satu per satu dengan tombol tambah); ZIP didukung |
| C5 | Ekstraksi lewat job (`/api/tender/extract-context/jobs`, sudah ada); bila datang dari RKS, kirim `rks_artifact_id` |
| C6 | Form DT terisi dari `field_status`/`field_sources` (sudah ada dari gelombang 2); field kosong ditandai "tidak ditemukan"; semua bisa dikoreksi |
| C7 | Rancangan Kontrak (lihat tabel di bawah), lewat job |
| C8 | Preview DT dan RK |
| C9 | Unduh **dua file terpisah**: Dokumen Tender (.docx) dan Rancangan Kontrak (.docx) |

**Isi Rancangan Kontrak**
| Bagian | Sumber | Catatan |
|---|---|---|
| Pokok-Pokok Kontrak | data DT + RKS | nomor kontrak, nama/alamat/wakil vendor, nilai, tanggal, tanda tangan **dikosongkan** (placeholder) |
| Lampiran A Syarat-syarat & Ketentuan Umum | teks standar | asumsi sementara (arti "OC/LC" menunggu klien) |
| **Lampiran B Lingkup Pekerjaan** | `paket.ruang_lingkup.teks` | **persis**, tanpa diringkas/diubah LLM; fallback ke Lingkup Pekerjaan hasil ekstraksi RKS/DP3 |
| Lampiran C Harga & Ketentuan Pembayaran | OE/BoQ (HPS dari gelombang 2) | harga kontrak dikosongkan; struktur item dari BoQ bila ada |
| Lampiran D Jangka Waktu & Jadwal | `jangka_waktu_hari`, MPL/MPA dari OE/NR | |
| Lampiran E HSSE | risiko CSMS | |
| Lampiran F Asuransi, G Lain-lain | teks standar | |

Gunakan renderer yang sudah ada (`tools/tender/docx.py::_render_bagian_b_rancangan_kontrak`,
`render_contract_to_docx_bytes`) dan lengkapi; saat ini RK hanya disimpan ke arsip kontrak, belum bisa diunduh.

**Kriteria selesai**
- Alur C1b → C9 (judul manual + DP3) berjalan tanpa mengetik ulang data yang ada di DP3.
- Dengan fixture manifest ber-`paket`, alur C1a → C9 mengisi info otomatis dan Lampiran B sama persis dengan
  `paket.ruang_lingkup.teks`.
- Dua file terunduh; field kosong ditandai, bukan diisi angka contoh.

---

## 5. Asumsi sementara (menunggu konfirmasi klien)

| Topik | Asumsi |
|---|---|
| Total HPS + K&R | angka pembulatan (angka sebelum pembulatan tetap tersedia) |
| Field DT wajib | semua field boleh kosong, ditandai "tidak ditemukan" |
| Arti OC/LC (Lampiran A) | syarat-syarat & ketentuan umum standar |
| Form evaluasi (B3) | di-upload sebagai file |
| DT & RK | dua file terpisah |

## 6. Aturan umum untuk pelaksana
- Jangan `git push`; commit hanya di branch masing-masing.
- Data klien (`sample_klien/`) hanya dibaca lokal; jangan masuk repo/test/commit. Fixture test sintetis.
- Jangan ubah konfigurasi/production; jangan kirim data klien ke production.
- Test: `python -m unittest discover -s tests -t .`; build frontend di salinan scratchpad (`node_modules` di repo rusak).

---

## 7. Endpoint 3c yang diimplementasikan (baru; endpoint lama tidak berubah)

| Endpoint | Fungsi |
|---|---|
| `GET /api/tender/rks-info/{artifact_id}` | Paket pengadaan dari artifact RKS: memakai `paket` di manifest; artifact lama dibaca dari DOCX RKS (`sumber: "fallback"`). Memuat `tidak_ditemukan` (field yang tidak diketahui) dan `ruang_lingkup.teks`. 404 bila artifact tidak ada. |
| `POST /api/tender/extract-context[/jobs]` | Form baru yang relevan: hanya `rks_artifact_id` (tanpa berkas RKS) mengisi judul, CSMS, golongan usaha, jangka waktu dari paket. Respons menambah `paket`, `lingkup_pekerjaan {teks, sumber}`, `mpa_hari`, `golongan_usaha`, `jangka_waktu_hari`. |
| `POST /api/tender/generate[/jobs]` | Field opsional baru: `golongan_usaha`, `jangka_waktu_hari`, `separate_contract` (true: Dokumen Tender tanpa Bagian B, dan tidak mengarsipkan RK; RK dibuat oleh endpoint di bawah). Respons menambah `preview_url`, `contract_separate`. |
| `POST /api/tender/contract[/jobs]` | Rancangan Kontrak sebagai DOCX terpisah (tanpa LLM). Body: lihat `ContractRequest` di `api/main.py` (`nama_pengadaan` wajib; `rks_artifact_id`, `lingkup_teks`/`lingkup_sumber`, HPS, `jangka_waktu_hari`, `mpa_hari`, `boq_items`, `tender_filename`, ...). Lampiran B = `paket.ruang_lingkup.teks` persis bila artifact membawa teks; bila tidak, `lingkup_teks` dari body (sumber ditandai di dokumen). Mengarsipkan ke `ContractArchive`; kegagalan arsip hanya menjadi `contract_archive_warning`. |
| `GET /api/tender/contract/download/{filename}` | Unduh RK (.docx); hanya berkas `Rancangan_Kontrak*`. |
| `GET /api/tender/preview/{filename}` | Pratinjau ringkas DOCX (DT atau RK) sebagai blok paragraf/tabel (JSON, bukan HTML). |
| `GET /api/tender/download/{filename}` | (lama) unduh Dokumen Tender. |
