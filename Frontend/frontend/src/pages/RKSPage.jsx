import React, { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  FileText,
  CheckCircle2,
  Download,
  ExternalLink,
  Loader2,
  Paperclip,
  Send,
  X,
  ArrowRight,
  ChevronDown,
  RotateCcw,
  AlertTriangle,
} from 'lucide-react'
import {
  rksComposeService,
  rksService,
  jobService,
  resumeJob,
  isAbortError,
  getErrorMessage,
} from '../services/api'
import { JobProgress, JobError } from '../components/JobStatus'
import {
  useSessionState,
  useJobAbort,
  loadActiveJob,
  saveActiveJob,
  clearActiveJob,
  clearSessionPage,
} from '../hooks/useSessionState'

// Kunci sessionStorage halaman ini (lihat hooks/useSessionState.js).
const PAGE = 'rks'
const NO_FILES = []
const REVISE_JOB_LOST =
  'Server sempat dimulai ulang sehingga proses revisi terhenti. Silakan kirim ulang instruksi revisi.'

const CSMS_OPTIONS = ['Tinggi', 'Sedang', 'Rendah']
const GOLONGAN_OPTIONS = ['Kecil', 'Menengah', 'Besar']
const MIN_JUDUL = 8
const MATCH_DEBOUNCE_MS = 600
const MATCH_CACHE_MAX = 12
const NO_MATCH_CACHE = {}

// Teks tampilan baku (kontrak 01 §9).
const KELAS_LABEL = {
  cocok_penuh: 'Cocok dengan RKS acuan',
  mirip_sebagian: 'Mirip sebagian',
  tidak_ada: 'Belum ada acuan di knowledge base',
}
const SUB_JENIS_LABEL = {
  konstruksi: 'Konstruksi',
  pemeliharaan: 'Pemeliharaan/Perbaikan',
  konsultansi: 'Konsultansi/Kajian/Survei',
  layanan_lokasi: 'Layanan di Lokasi',
  angkutan_sewa: 'Angkutan/Sewa',
  ti: 'Teknologi Informasi',
  barang: 'Barang',
}
const BADGE_CLASS =
  'inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 font-semibold text-blue-700 dark:border-sky-500/30 dark:bg-sky-500/15 dark:text-sky-300'
const PREFILL_BANNER =
  'Form diisi dari percakapan chat. Periksa isinya, unggah KAK/TOR bila ada, lalu klik Susun.'

/** Hasil alur salin (service.create_document) tidak memiliki `content`/`paket`. */
const isCopyResult = (r) =>
  Boolean(r) &&
  (r.mode === 'sumber knowledge base' || String(r.label_sumber || '').startsWith('Disalin dari'))

const lines = (text) =>
  String(text || '')
    .split('\n')
    .filter((l) => l.trim())

/** Teks bab: baris diawali "- " ditampilkan sebagai butir, placeholder [..] disorot agar mudah dilengkapi. */
function Highlighted({ text }) {
  const parts = String(text ?? '').split(/(\[[^\]]+\])/g)
  return parts.map((p, i) =>
    /^\[[^\]]+\]$/.test(p) ? (
      <mark
        key={i}
        className="rounded bg-amber-200/75 px-1 py-0.5 text-amber-950 dark:bg-amber-400/25 dark:text-amber-200"
      >
        {p}
      </mark>
    ) : (
      <React.Fragment key={i}>{p}</React.Fragment>
    )
  )
}

function TextBlock({ text }) {
  return (
    <div className="space-y-1.5 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
      {lines(text).map((l, i) => (
        <p key={i} className={l.startsWith('- ') ? 'pl-4' : ''}>
          <Highlighted text={l} />
        </p>
      ))}
    </div>
  )
}

function SimpleTable({ headers, rows, totalLastRow = false }) {
  return (
    <div className="mt-2.5 overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-700/70">
      <table className="w-full text-left text-xs text-slate-600 dark:text-slate-300">
        <thead className="border-b border-slate-200 bg-slate-100/80 text-slate-800 dark:border-slate-700/70 dark:bg-slate-800/70 dark:text-slate-200">
          <tr>
            {headers.map((h) => (
              <th key={h} className="px-3 py-2 font-semibold">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-200/70 bg-white dark:divide-slate-700/60 dark:bg-slate-900/40">
          {rows.map((r, i) => {
            const isTotal = totalLastRow && i === rows.length - 1
            return (
              <tr
                key={i}
                className={
                  isTotal
                    ? 'bg-slate-100/90 font-semibold text-slate-900 dark:bg-slate-800/80 dark:text-slate-100'
                    : undefined
                }
              >
                {r.map((c, j) => (
                  <td key={j} className="px-3 py-2 align-top">
                    <Highlighted text={c ?? ''} />
                  </td>
                ))}
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Section({ title, children, open }) {
  return (
    <details
      open={open}
      className="group rounded-xl border border-slate-200 bg-slate-50/70 p-4 dark:border-slate-700/70 dark:bg-slate-900/50"
    >
      <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-semibold text-slate-900 dark:text-slate-100">
        <span>{title}</span>
        <ChevronDown className="h-4 w-4 shrink-0 text-slate-400 transition-transform group-open:rotate-180 dark:text-slate-500" />
      </summary>
      <div className="mt-3 space-y-2.5 text-sm text-slate-600 dark:text-slate-300">{children}</div>
    </details>
  )
}

/** B7: isi RKS per bab, dapat ditinjau tanpa LibreOffice/PDF. */
function ChapterPreview({ content }) {
  if (!content) {
    return (
      <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
        Isi per bab tidak tersedia untuk dokumen ini.
      </p>
    )
  }
  const cover = content.cover || {}
  const coverMeta = [
    { label: 'Unit Kerja', value: cover.unit_kerja },
    { label: 'Mata Anggaran', value: cover.mata_anggaran },
    { label: 'No. PPC / PR', value: cover.ppc_pr_no },
    { label: 'Tanggal', value: cover.tanggal },
    { label: 'Revisi', value: cover.revisi },
  ].filter((m) => m.value !== undefined && m.value !== null && String(m.value).trim() !== '')

  const evalItems = content.evaluasi || []
  const evalTotalBobot = evalItems.reduce((sum, x) => sum + (Number(x.bobot) || 0), 0)
  const evalRows = evalItems.map((x) => [
    String(x.no ?? ''),
    x.kriteria ?? '',
    x.parameter ?? '',
    x.dokumen ?? '',
    String(x.bobot ?? ''),
  ])
  if (evalRows.length > 0) {
    evalRows.push(['', 'Total Bobot', '', '', String(evalTotalBobot)])
  }

  const tabelTeknis = content.lampiran_ii?.tabel_teknis
  const hasTabelTeknis =
    Boolean(tabelTeknis) &&
    ((Array.isArray(tabelTeknis.personil_inti) && tabelTeknis.personil_inti.length > 0) ||
      (Array.isArray(tabelTeknis.milestone_jadwal) && tabelTeknis.milestone_jadwal.length > 0) ||
      (Array.isArray(tabelTeknis.spesifikasi_abl) && tabelTeknis.spesifikasi_abl.length > 0) ||
      (Array.isArray(tabelTeknis.matriks_csms) && tabelTeknis.matriks_csms.length > 0) ||
      Boolean(tabelTeknis.daftar_gambar))

  const boqItems = Array.isArray(content.lampiran_iii?.items) ? content.lampiran_iii.items : []

  return (
    <div className="mt-4 space-y-3">
      <Section title="1. Cover, KBUP, dan KBLI" open>
        <div className="space-y-1 text-sm text-slate-600 dark:text-slate-300">
          <p className="font-bold text-slate-900 dark:text-slate-100">RENCANA KERJA DAN SYARAT</p>
          {cover.judul && <p className="font-medium text-slate-800 dark:text-slate-200">{cover.judul}</p>}
          <p>
            <strong className="text-slate-900 dark:text-slate-100">Nomor RKS:</strong>{' '}
            <Highlighted text={cover.nomor_rks || ''} />
          </p>
        </div>
        {coverMeta.length > 0 && (
          <dl className="grid grid-cols-1 gap-2.5 rounded-lg border border-slate-200 bg-white/80 p-3 text-xs sm:grid-cols-2 dark:border-slate-700/70 dark:bg-slate-900/40">
            {coverMeta.map((m) => (
              <div key={m.label} className="space-y-0.5">
                <dt className="font-semibold text-slate-700 dark:text-slate-200">{m.label}</dt>
                <dd className="whitespace-pre-line text-slate-600 dark:text-slate-300">
                  <Highlighted text={m.value} />
                </dd>
              </div>
            ))}
          </dl>
        )}
        <SimpleTable
          headers={['KBUP', 'Deskripsi']}
          rows={(cover.kbup || []).map((x) => [x.kode, x.deskripsi])}
        />
        <SimpleTable
          headers={['KBLI', 'Deskripsi']}
          rows={(cover.kbli || []).map((x) => [x.kode, x.deskripsi])}
        />
        {cover.perlu_dicek && (
          <p className="text-xs text-amber-700 dark:text-amber-300">
            KBUP dan KBLI adalah usulan otomatis dan perlu dicek.
          </p>
        )}
      </Section>

      <Section title={`2. Tabel Ketentuan (${(content.ketentuan || []).length} butir)`}>
        <SimpleTable
          headers={['No', 'Ketentuan', 'Uraian']}
          rows={(content.ketentuan || []).map((x) => [String(x.no), x.label, x.isi])}
        />
      </Section>

      <Section title="3. Persyaratan Kualifikasi Khusus">
        <SimpleTable
          headers={['No', 'Kriteria', 'Persyaratan', 'Dokumen']}
          rows={(content.kualifikasi || []).map((x) => [
            String(x.no),
            x.kriteria,
            x.persyaratan,
            x.dokumen,
          ])}
        />
      </Section>

      <Section title="4. Persyaratan Evaluasi Teknis (bobot total 100)">
        <SimpleTable
          headers={['No', 'Kriteria', 'Parameter', 'Dokumen', 'Bobot']}
          rows={evalRows}
          totalLastRow={evalRows.length > 0}
        />
      </Section>

      <Section title="Lampiran I. Penjelasan Proyek">
        {(content.lampiran_i || []).map((s) => (
          <div key={s.nomor}>
            <h4 className="mt-2 mb-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
              {s.nomor} {s.judul}
            </h4>
            <TextBlock text={s.isi} />
            {Array.isArray(s.tabel_standar) && s.tabel_standar.length > 0 && (
              <SimpleTable
                headers={['No', 'Kode / Standar', 'Judul / Ruang Lingkup Acuan']}
                rows={s.tabel_standar.map((r, idx) => [
                  String(r.no ?? idx + 1),
                  r.kode ?? '',
                  r.judul ?? '',
                ])}
              />
            )}
          </div>
        ))}
      </Section>

      <Section title="Lampiran II. Lingkup Pekerjaan">
        {(content.lampiran_ii?.subbab || []).map((s) => (
          <div key={s.nomor}>
            <h4 className="mt-2 mb-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
              {s.nomor} {s.judul}
            </h4>
            <TextBlock text={s.isi} />
          </div>
        ))}
        {hasTabelTeknis && (
          <div className="mt-3 space-y-3 border-t border-slate-200 pt-3 dark:border-slate-700/70">
            {Array.isArray(tabelTeknis.personil_inti) && tabelTeknis.personil_inti.length > 0 && (
              <div>
                <h4 className="mt-2 mb-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
                  Tabel II.1 Kualifikasi Personil Inti Proyek
                </h4>
                <SimpleTable
                  headers={['No', 'Jabatan', 'Pengalaman', 'Pendidikan', 'Sertifikasi / Disiplin']}
                  rows={tabelTeknis.personil_inti.map((r, idx) => [
                    String(r.no ?? idx + 1),
                    r.jabatan ?? '',
                    r.pengalaman ?? '',
                    r.pendidikan ?? '',
                    r.sertifikasi ?? '',
                  ])}
                />
              </div>
            )}
            {Array.isArray(tabelTeknis.milestone_jadwal) &&
              tabelTeknis.milestone_jadwal.length > 0 && (
                <div>
                  <h4 className="mt-2 mb-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
                    Tabel II.2 Rencana Jangka Waktu &amp; Milestone
                  </h4>
                  <SimpleTable
                    headers={['No', 'Tahapan Pekerjaan', 'Durasi', 'Output / Deliverable']}
                    rows={tabelTeknis.milestone_jadwal.map((r, idx) => [
                      String(r.no ?? idx + 1),
                      r.tahapan ?? '',
                      r.durasi ?? '',
                      r.output ?? '',
                    ])}
                  />
                </div>
              )}
            {Array.isArray(tabelTeknis.spesifikasi_abl) &&
              tabelTeknis.spesifikasi_abl.length > 0 && (
                <div>
                  <h4 className="mt-2 mb-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
                    Tabel II.3 Spesifikasi Teknis Material &amp; Approved Brand List (ABL)
                  </h4>
                  <SimpleTable
                    headers={[
                      'No',
                      'Material / Produk',
                      'Spesifikasi Minimum',
                      'Approved Brand / Origin',
                    ]}
                    rows={tabelTeknis.spesifikasi_abl.map((r, idx) => [
                      String(r.no ?? idx + 1),
                      r.material ?? '',
                      r.spesifikasi ?? '',
                      r.approved_brand ?? '',
                    ])}
                  />
                </div>
              )}
            {Array.isArray(tabelTeknis.matriks_csms) && tabelTeknis.matriks_csms.length > 0 && (
              <div>
                <h4 className="mt-2 mb-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
                  Tabel II.4 Matriks Klasifikasi Risiko &amp; CSMS
                </h4>
                <SimpleTable
                  headers={['Kualifikasi CSMS', 'Risiko Rendah', 'Risiko Sedang', 'Risiko Tinggi']}
                  rows={tabelTeknis.matriks_csms.map((r) => [
                    r.kualifikasi ?? '',
                    r.low ?? '',
                    r.medium ?? '',
                    r.high ?? '',
                  ])}
                />
              </div>
            )}
            {tabelTeknis.daftar_gambar && (
              <div>
                <h4 className="mt-2 mb-1 text-sm font-semibold text-slate-800 dark:text-slate-100">
                  Daftar Gambar Teknis
                </h4>
                <TextBlock text={tabelTeknis.daftar_gambar} />
              </div>
            )}
          </div>
        )}
      </Section>

      {boqItems.length > 0 && (
        <Section title="Lampiran III. Struktur Bill of Quantity (BoQ — Tanpa Harga)">
          {content.lampiran_iii?.catatan && (
            <p className="text-xs italic text-slate-500 dark:text-slate-400">
              <Highlighted text={content.lampiran_iii.catatan} />
            </p>
          )}
          <SimpleTable
            headers={['No', 'Uraian Pekerjaan', 'Vol.', 'Sat.', 'Material (Rp)', 'Jasa (Rp)']}
            rows={boqItems.map((x, i) => [
              String(x.no ?? i + 1),
              x.uraian ?? '',
              String(x.volume ?? ''),
              String(x.satuan ?? ''),
              String(x.material ?? '[Diisi Penawar]'),
              String(x.jasa ?? '[Diisi Penawar]'),
            ])}
          />
        </Section>
      )}
    </div>
  )
}

/** Panel status acuan KB untuk judul yang sedang diisi (hasil POST /api/rks/match). */
function KbMatchPanel({ match, loading, failed, onCopy, copying, disabled }) {
  if (loading) {
    return (
      <p
        role="status"
        className="flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-500 dark:border-slate-700/70 dark:bg-slate-900/50 dark:text-slate-400"
      >
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        Memeriksa knowledge base…
      </p>
    )
  }
  if (failed) {
    return (
      <p
        role="status"
        className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-xs text-slate-500 dark:border-slate-700/70 dark:bg-slate-900/50 dark:text-slate-400"
      >
        Status acuan knowledge base belum dapat diperiksa. Anda tetap dapat menyusun RKS.
      </p>
    )
  }
  const kb = match?.kb_match
  if (!kb) return null
  const sumber = kb.sumber || {}
  const judulSumber = sumber.judul || sumber.filename || ''
  return (
    <div
      role="status"
      aria-live="polite"
      className="space-y-2 rounded-xl border border-blue-200 bg-blue-50/60 px-4 py-3 text-sm dark:border-sky-500/30 dark:bg-sky-500/10"
    >
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className={BADGE_CLASS}>{KELAS_LABEL[kb.kelas] || kb.kelas}</span>
      </div>
      {kb.kelas === 'cocok_penuh' && (
        <>
          <p className="text-slate-700 dark:text-slate-200">
            RKS acuan ditemukan: <strong>{judulSumber}</strong>
          </p>
          {kb.alasan && <p className="text-xs text-slate-500 dark:text-slate-400">{kb.alasan}</p>}
          <button
            type="button"
            onClick={onCopy}
            disabled={disabled}
            className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {copying ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
            {copying ? 'Menyalin RKS…' : 'Salin RKS acuan'}
          </button>
        </>
      )}
      {kb.kelas === 'mirip_sebagian' && (
        <>
          <p className="text-slate-700 dark:text-slate-200">
            Disusun AI dengan contoh: <strong>{judulSumber}</strong>
          </p>
          {kb.alasan && <p className="text-xs text-slate-500 dark:text-slate-400">{kb.alasan}</p>}
        </>
      )}
      {kb.kelas === 'tidak_ada' && (
        <p className="text-slate-700 dark:text-slate-200">
          Belum ada acuan di knowledge base. AI menyusun dari praktik umum pengadaan; unggah KAK/TOR
          agar isi lebih spesifik.
        </p>
      )}
    </div>
  )
}

/** Hasil alur salin: manifest tanpa `content`, jadi tanpa isi per bab dan tanpa panel revisi. */
function CopyResult({ result, stale, onTender, onCompose, onReset, disabled }) {
  const issues = result.issues || []
  const pdfOk = Boolean(result.preview?.available || result.preview_url)
  return (
    <div className="surface-card space-y-6 p-5 sm:p-6">
      <div className="flex flex-col items-center text-center">
        <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400 dark:ring-emerald-500/30">
          <CheckCircle2 className="h-6 w-6" />
        </div>
        <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">RKS Acuan Disalin</h2>
        <p className="mt-1 text-sm font-semibold text-blue-600 dark:text-sky-400">
          {result.request_query}
        </p>
        <div className="mt-2 flex flex-wrap items-center justify-center gap-2 text-xs text-slate-500 dark:text-slate-400">
          {result.label_sumber && <span className={BADGE_CLASS}>{result.label_sumber}</span>}
          {result.status && (
            <span>
              Status: <strong className="text-slate-700 dark:text-slate-200">{result.status}</strong>
            </span>
          )}
        </div>
      </div>

      {stale && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-left text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
          <p>RKS ini tidak tersedia lagi di server. Unduh DOCX yang sudah ada atau salin ulang.</p>
        </div>
      )}

      {result.message && (
        <p className="text-center text-sm text-slate-600 dark:text-slate-300">{result.message}</p>
      )}

      {issues.length > 0 && (
        <ul className="space-y-1 rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-left text-xs text-amber-800 list-disc pl-8 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
          {issues.map((i, k) => (
            <li key={k}>{i.message}</li>
          ))}
        </ul>
      )}

      <div className="flex flex-wrap items-center justify-center gap-2.5">
        <a
          href={rksService.downloadDocxUrl(result.artifact_id)}
          download={`RKS-${result.artifact_id.slice(0, 8)}.docx`}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700"
        >
          <Download className="h-4 w-4" />
          Unduh DOCX
        </a>
        <button
          type="button"
          disabled={stale}
          onClick={onTender}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-sm font-semibold text-blue-700 transition-colors hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-sky-500/30 dark:bg-sky-500/15 dark:text-sky-300 dark:hover:bg-sky-500/25"
        >
          Lanjut ke Tender
          <ArrowRight className="h-4 w-4" />
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={onCompose}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          Susun baru dengan AI
        </button>
        <button
          type="button"
          disabled={disabled}
          onClick={onReset}
          className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
        >
          <RotateCcw className="h-4 w-4" />
          Susun RKS Lain
        </button>
      </div>

      {pdfOk ? (
        <div className="space-y-3">
          <iframe
            title="Pratinjau RKS acuan"
            src={rksService.downloadPdfUrl(result.artifact_id)}
            className="h-[720px] w-full rounded-xl border border-slate-200 bg-white dark:border-slate-700"
          />
          <a
            href={rksService.downloadPdfUrl(result.artifact_id)}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
          >
            <ExternalLink className="h-4 w-4" />
            Buka PDF di tab baru
          </a>
        </div>
      ) : (
        <p className="rounded-xl border border-dashed border-slate-300 bg-slate-50 p-4 text-center text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-900/40 dark:text-slate-300">
          {result.preview?.message || 'Pratinjau PDF belum tersedia.'} Unduh DOCX untuk meninjau.
        </p>
      )}
    </div>
  )
}

export default function RKSPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const fileInput = useRef(null)
  const beginJob = useJobAbort()

  // Form dan hasil tersimpan di sessionStorage; loading/error/progres sengaja tidak.
  const [judul, setJudul] = useSessionState(PAGE, 'judul', '')
  const [csms, setCsms] = useSessionState(PAGE, 'csms', '')
  const [golongan, setGolongan] = useSessionState(PAGE, 'golongan', '')
  const [files, setFiles] = useState([]) // objek File tidak dapat diserialisasi: hanya di memori
  const [fileMeta, setFileMeta] = useSessionState(PAGE, 'fileMeta', NO_FILES) // [{name, size}] pengingat pilih ulang
  const [loading, setLoading] = useState(() => Boolean(loadActiveJob(PAGE)))
  const [error, setError] = useState(null)
  const [canRetry, setCanRetry] = useState(false)
  const [jobInfo, setJobInfo] = useState(null)
  const [result, setResult] = useSessionState(PAGE, 'result', null)
  const [tab, setTab] = useSessionState(PAGE, 'tab', 'bab')
  const [instruksi, setInstruksi] = useSessionState(PAGE, 'instruksi', '')
  const [lastAction, setLastAction] = useState('compose')
  const [stale, setStale] = useSessionState(PAGE, 'stale', false) // RKS hasil sudah tidak ada di server (revisi 404)
  const [matchCache, setMatchCache] = useSessionState(PAGE, 'matchCache', NO_MATCH_CACHE) // {judul: {kb_match, usulan}}
  const [matchFailed, setMatchFailed] = useState('') // judul yang gagal dicek (tanpa retry otomatis)
  const [fromChat, setFromChat] = useState(false)

  // B5: tombol lanjut aktif hanya bila 3 field wajib lengkap.
  const formComplete = useMemo(
    () =>
      judul.trim().length >= MIN_JUDUL &&
      CSMS_OPTIONS.includes(csms) &&
      GOLONGAN_OPTIONS.includes(golongan),
    [judul, csms, golongan]
  )

  // K§8.1: isi form dari URL (?judul=&csms=&golongan=) lalu bersihkan URL agar refresh tidak mengulang.
  useEffect(() => {
    const judulParam = searchParams.get('judul')
    if (judulParam === null) return
    const csmsParam = searchParams.get('csms')
    const golonganParam = searchParams.get('golongan')
    const next = new URLSearchParams(searchParams)
    ;['judul', 'csms', 'golongan'].forEach((k) => next.delete(k))
    // Ditunda satu microtask: setState tidak dipanggil sinkron di badan effect.
    queueMicrotask(() => {
      setJudul(judulParam.slice(0, 300))
      if (CSMS_OPTIONS.includes(csmsParam)) setCsms(csmsParam)
      if (GOLONGAN_OPTIONS.includes(golonganParam)) setGolongan(golonganParam)
      setResult(null)
      setStale(false)
      setError(null)
      setFromChat(true)
    })
    setSearchParams(next, { replace: true })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // K§8.1: status acuan KB, debounce 600 ms, hasil dicache per judul.
  const matchKey = judul.trim()
  const matchReady = matchKey.length >= MIN_JUDUL
  const matchData = matchReady ? matchCache[matchKey] : undefined
  const hasMatch = Boolean(matchData)
  useEffect(() => {
    if (!matchReady || hasMatch) return undefined
    let cancelled = false
    const timer = setTimeout(async () => {
      try {
        const data = await rksService.match(matchKey)
        if (cancelled) return
        setMatchCache((prev) => {
          const keys = Object.keys(prev).slice(-(MATCH_CACHE_MAX - 1))
          const kept = Object.fromEntries(keys.map((k) => [k, prev[k]]))
          return { ...kept, [matchKey]: data }
        })
      } catch {
        if (!cancelled) setMatchFailed(matchKey)
      }
    }, MATCH_DEBOUNCE_MS)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [matchKey, matchReady, hasMatch, setMatchCache])
  const matchLoading = matchReady && !hasMatch && matchFailed !== matchKey
  const matchFailedNow = matchReady && !hasMatch && matchFailed === matchKey
  const kelas = matchData?.kb_match?.kelas

  // fn menerima opts {signal, onProgress, onJobId}: startFn baru (compose/revise) atau resumeJob.
  // Job aktif dicatat di sessionStorage begitu id diterima, dihapus saat selesai/gagal/job hilang.
  // Bila komponen unmount (signal dibatalkan): polling berhenti, tanpa setState, job aktif dibiarkan.
  const run = async (action, fn) => {
    const ac = beginJob()
    const live = () => !ac.signal.aborted
    setError(null)
    setCanRetry(false)
    setJobInfo(null)
    setLoading(true)
    setLastAction(action)
    try {
      const data = await fn({
        signal: ac.signal,
        onProgress: (info) => {
          if (live()) setJobInfo(info)
        },
        onJobId: (id) => saveActiveJob(PAGE, { id, action }),
      })
      if (!live()) return null
      clearActiveJob(PAGE)
      if (data?.status === 'gagal') setError(data.message || 'Proses gagal.')
      else return data
    } catch (err) {
      if (isAbortError(err) || !live()) return null
      clearActiveJob(PAGE)
      setError(getErrorMessage(err, 'Terjadi kesalahan saat memproses RKS.'))
      if (err?.code === 'rks_missing') setStale(true)
      else setCanRetry(true)
    } finally {
      if (live()) {
        setLoading(false)
        setJobInfo(null)
      }
    }
    return null
  }

  const applyResult = (action, data) => {
    setResult(data)
    if (action === 'revise') setInstruksi('')
    else {
      setStale(false)
      setTab('bab')
    }
  }

  // Kembali ke halaman saat ada job berjalan: lanjutkan pantau, lalu terapkan hasil seperti alur normal.
  useEffect(() => {
    const job = loadActiveJob(PAGE)
    if (!job) return
    const action = ['revise', 'copy'].includes(job.action) ? job.action : 'compose'
    // Ditunda satu microtask: setState tidak dipanggil sinkron di badan effect.
    queueMicrotask(() =>
      run(action, (opts) =>
        resumeJob(job.id, {
          ...opts,
          startedAt: job.startedAt,
          ...(action === 'revise' ? { jobLostMessage: REVISE_JOB_LOST } : {}),
        })
      ).then((data) => {
        if (data) applyResult(action, data)
      })
    )
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const handleCompose = async (e) => {
    e?.preventDefault?.()
    if (!formComplete || loading) return
    setResult(null)
    setStale(false)
    const body = new FormData()
    body.append('judul', judul.trim())
    body.append('kualifikasi_csms', csms)
    body.append('golongan_usaha', golongan)
    body.append('use_kb', 'true')
    files.forEach((f) => body.append('files', f))
    const data = await run('compose', (opts) => rksComposeService.compose(body, opts))
    if (data) applyResult('compose', data)
  }

  // K§8.1: salin RKS acuan (tanpa AI) memakai sumber dari hasil match untuk judul ini.
  const handleCopy = async () => {
    const sourceId = matchData?.kb_match?.sumber?.source_id
    if (!sourceId || !matchReady || loading) return
    setResult(null)
    setStale(false)
    const data = await run('copy', (opts) =>
      jobService.generateRks({ query: matchKey, source_id: sourceId }, opts)
    )
    if (!data) return
    if (data.status === 'perlu_konfirmasi') setError(data.message || 'RKS acuan tidak dapat disalin.')
    else applyResult('copy', data)
  }

  const handleRevise = async (e) => {
    e?.preventDefault?.()
    if (!result || !instruksi.trim() || loading) return
    const data = await run('revise', (opts) =>
      rksComposeService.revise(result.artifact_id, instruksi.trim(), opts)
    )
    if (data) applyResult('revise', data)
  }

  const updateFiles = (next) => {
    setFiles(next)
    setFileMeta(next.length ? next.map((f) => ({ name: f.name, size: f.size })) : NO_FILES)
  }

  const addFiles = (list) => {
    const incoming = Array.from(list || [])
    updateFiles([
      ...files,
      ...incoming.filter((f) => !files.some((p) => p.name === f.name && p.size === f.size)),
    ])
    if (fileInput.current) fileInput.current.value = ''
  }

  // "Susun RKS Lain": bersihkan juga semua state tersimpan halaman ini.
  const resetAll = () => {
    clearSessionPage(PAGE)
    setResult(null)
    setInstruksi('')
    setError(null)
    setStale(false)
    setJudul('')
    setCsms('')
    setGolongan('')
    setMatchCache(NO_MATCH_CACHE)
    setFromChat(false)
    setTab('bab')
    setFiles([])
    setFileMeta(NO_FILES)
  }

  const needReselect = files.length === 0 && fileMeta.length > 0

  const paket = result?.paket
  const subJenis = result?.sub_jenis || paket?.sub_jenis || ''
  const history = result?.riwayat || []

  return (
    <div className="mx-auto w-full max-w-4xl px-4 pt-6 pb-20 sm:px-6 lg:pt-8">
      {/* Blue Hero Page Header */}
      <div className="hero-blue-banner relative mb-6 overflow-hidden rounded-2xl p-5 text-white sm:p-6">
        <div className="hero-grid-overlay pointer-events-none absolute inset-0 opacity-50" />
        <div className="relative z-10 flex items-start gap-3.5">
          <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/15 text-white ring-1 ring-white/25 backdrop-blur-xs">
            <FileText className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
              Generate Dokumen RKS
            </h1>
            <p className="mt-1 text-sm text-blue-100">
              Isi 3 data wajib, sistem menyusun RKS lengkap per bab (ketentuan, kualifikasi,
              evaluasi teknis, dan lampiran aspek teknis)
            </p>
          </div>
        </div>
      </div>

      <JobError
        message={error}
        onRetry={
          canRetry
            ? () =>
                lastAction === 'revise'
                  ? handleRevise()
                  : lastAction === 'copy'
                    ? handleCopy()
                    : handleCompose()
            : null
        }
        disabled={loading}
      />
      <JobProgress info={loading ? jobInfo : null} />

      {!result && (
        <form onSubmit={handleCompose} className="surface-card space-y-5 p-5 sm:p-6">
          {fromChat && (
            <p
              role="status"
              className="rounded-xl border border-blue-200 bg-blue-50/80 px-4 py-3 text-xs text-blue-800 dark:border-sky-500/30 dark:bg-sky-500/10 dark:text-sky-200"
            >
              {PREFILL_BANNER}
            </p>
          )}
          <div>
            <label
              htmlFor="rks-judul"
              className="mb-1.5 block text-sm font-semibold text-slate-700 dark:text-slate-200"
            >
              Judul Pengadaan <span className="text-rose-600 dark:text-rose-400">*</span>
            </label>
            <input
              id="rks-judul"
              name="judul"
              type="text"
              value={judul}
              onChange={(e) => setJudul(e.target.value)}
              placeholder="cth. Pengadaan Jasa Perbaikan Tangki Timbun Kapasitas 5.000 KL"
              maxLength={300}
              required
              className="input-field"
            />
            <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
              Jenis pengadaan (barang/jasa/gabungan) ditentukan otomatis dari judul.
            </p>
          </div>

          {matchReady && (
            <KbMatchPanel
              match={matchData}
              loading={matchLoading}
              failed={matchFailedNow}
              onCopy={handleCopy}
              copying={loading && lastAction === 'copy'}
              disabled={loading}
            />
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="rks-csms"
                className="mb-1.5 block text-sm font-semibold text-slate-700 dark:text-slate-200"
              >
                Kualifikasi CSMS <span className="text-rose-600 dark:text-rose-400">*</span>
              </label>
              <select
                id="rks-csms"
                name="kualifikasi_csms"
                value={csms}
                onChange={(e) => setCsms(e.target.value)}
                required
                className="input-field"
              >
                <option value="">Pilih kualifikasi CSMS</option>
                {CSMS_OPTIONS.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label
                htmlFor="rks-golongan"
                className="mb-1.5 block text-sm font-semibold text-slate-700 dark:text-slate-200"
              >
                Golongan Usaha <span className="text-rose-600 dark:text-rose-400">*</span>
              </label>
              <select
                id="rks-golongan"
                name="golongan_usaha"
                value={golongan}
                onChange={(e) => setGolongan(e.target.value)}
                required
                className="input-field"
              >
                <option value="">Pilih golongan usaha</option>
                {GOLONGAN_OPTIONS.map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label
              htmlFor="rks-files"
              className="mb-1.5 block text-sm font-semibold text-slate-700 dark:text-slate-200"
            >
              Dokumen Pendukung (Opsional)
            </label>
            <input
              ref={fileInput}
              id="rks-files"
              name="dokumen_pendukung"
              type="file"
              multiple
              accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.txt"
              onChange={(e) => addFiles(e.target.files)}
              className="hidden"
            />
            <button
              type="button"
              onClick={() => fileInput.current?.click()}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-700 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200 dark:hover:border-sky-500/50 dark:hover:bg-slate-800 dark:hover:text-white"
            >
              <Paperclip className="h-4 w-4 text-blue-600 dark:text-sky-400" />
              Tambah file
            </button>

            {files.length > 0 && (
              <ul className="mt-3 space-y-1.5">
                {files.map((f) => (
                  <li
                    key={`${f.name}-${f.size}`}
                    className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-medium text-slate-700 dark:border-slate-700 dark:bg-slate-900/60 dark:text-slate-200"
                  >
                    <span className="truncate">{f.name}</span>
                    <button
                      type="button"
                      aria-label={`Hapus ${f.name}`}
                      onClick={() => updateFiles(files.filter((x) => x !== f))}
                      className="rounded p-1 text-slate-400 hover:bg-rose-50 hover:text-rose-600 dark:hover:bg-rose-500/20 dark:hover:text-rose-300"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}

            {needReselect && (
              <p
                role="status"
                className="mt-2.5 rounded-lg border border-amber-200 bg-amber-50/80 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300"
              >
                Dokumen pendukung yang Anda pilih sebelumnya (
                {fileMeta.map((m) => m.name).join(', ')}) tidak tersimpan setelah pindah halaman.
                Pilih ulang file bila ingin dipakai sebagai referensi.
              </p>
            )}

            <p className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
              RKS mirip atau form evaluasi teknis dipakai sebagai referensi isi (PDF, DOCX, XLSX,
              CSV, TXT). Boleh lebih dari satu file.
            </p>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Untuk pekerjaan yang belum ada di knowledge base, unggah KAK/TOR agar isi RKS lebih
              spesifik.
            </p>
          </div>

          <div className="pt-2">
            <button
              type="submit"
              disabled={!formComplete || loading}
              className={`flex w-full items-center justify-center gap-2 rounded-xl px-5 py-3 text-sm font-semibold transition-all ${
                kelas === 'cocok_penuh'
                  ? 'border border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100 dark:border-sky-500/30 dark:bg-sky-500/15 dark:text-sky-300 dark:hover:bg-sky-500/25'
                  : 'bg-blue-600 text-white shadow-sm shadow-blue-600/20 hover:bg-blue-700'
              } disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 disabled:shadow-none disabled:ring-1 disabled:ring-slate-200 disabled:border-transparent dark:disabled:bg-slate-800 dark:disabled:text-slate-500 dark:disabled:ring-slate-700`}
            >
              {loading && lastAction === 'compose' ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Menyusun RKS…
                </>
              ) : (
                <>
                  {kelas === 'cocok_penuh' ? 'Susun baru dengan AI' : 'Susun RKS'}
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>

            {!formComplete && (
              <p className="mt-2 text-center text-xs text-slate-500 dark:text-slate-400">
                Lengkapi judul (minimal {MIN_JUDUL} karakter), kualifikasi CSMS, dan golongan usaha.
              </p>
            )}
          </div>
        </form>
      )}

      {result && result.artifact_id && isCopyResult(result) && (
        <CopyResult
          result={result}
          stale={stale}
          disabled={loading}
          onTender={() =>
            navigate(`/generate-tender?rks=${encodeURIComponent(result.artifact_id)}`)
          }
          onCompose={() => setResult(null)}
          onReset={resetAll}
        />
      )}

      {result && result.artifact_id && !isCopyResult(result) && (
        <div className="surface-card space-y-6 p-5 sm:p-6">
          <div className="flex flex-col items-center text-center">
            <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200 dark:bg-emerald-500/15 dark:text-emerald-400 dark:ring-emerald-500/30">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-slate-100">
              RKS Tersusun (versi {result.versi || 1})
            </h2>
            <p className="mt-1 text-sm font-semibold text-blue-600 dark:text-sky-400">
              {paket?.judul || result.request_query}
            </p>
            {paket && (
              <div className="mt-2 flex flex-wrap items-center justify-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                <span className="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 font-semibold text-blue-700 dark:border-sky-500/30 dark:bg-sky-500/15 dark:text-sky-300">
                  {paket.jenis_pengadaan} (otomatis dari judul)
                </span>
                <span>
                  CSMS:{' '}
                  <strong className="text-slate-700 dark:text-slate-200">
                    {paket.kualifikasi_csms}
                  </strong>
                </span>
                <span>·</span>
                <span>
                  Golongan usaha:{' '}
                  <strong className="text-slate-700 dark:text-slate-200">
                    {paket.golongan_usaha}
                  </strong>
                </span>
              </div>
            )}
            {(result.label_sumber || subJenis) && (
              <div className="mt-2 flex flex-wrap items-center justify-center gap-2 text-xs">
                {result.label_sumber && <span className={BADGE_CLASS}>{result.label_sumber}</span>}
                {subJenis && <span className={BADGE_CLASS}>{SUB_JENIS_LABEL[subJenis] || subJenis}</span>}
              </div>
            )}
          </div>

          {stale && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-left text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
              <p>
                RKS versi ini tidak tersedia lagi di server, sehingga tidak dapat direvisi atau
                dilanjutkan ke dokumen tender. Tampilan di bawah hanya salinan di browser ini; unduh
                DOCX yang sudah ada atau susun ulang.
              </p>
            </div>
          )}

          {result.message && (
            <p className="text-center text-sm text-slate-600 dark:text-slate-300">
              {result.message}
            </p>
          )}

          {(result.issues || []).length > 0 && (
            <ul className="space-y-1 rounded-xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-left text-xs text-amber-800 list-disc pl-8 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
              {result.issues.map((i, k) => (
                <li key={k}>{i.message}</li>
              ))}
            </ul>
          )}

          <div className="flex flex-wrap items-center justify-center gap-2.5">
            <a
              href={rksService.downloadDocxUrl(result.artifact_id)}
              download={`RKS-${result.artifact_id.slice(0, 8)}.docx`}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-blue-700"
            >
              <Download className="h-4 w-4" />
              Unduh DOCX
            </a>
            <button
              type="button"
              disabled={stale}
              onClick={() =>
                navigate(`/generate-tender?rks=${encodeURIComponent(result.artifact_id)}`)
              }
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-blue-200 bg-blue-50 px-4 py-2.5 text-sm font-semibold text-blue-700 transition-colors hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-sky-500/30 dark:bg-sky-500/15 dark:text-sky-300 dark:hover:bg-sky-500/25"
            >
              Generate Dokumen Tender &amp; Rancangan Kontrak
              <ArrowRight className="h-4 w-4" />
            </button>
            <button
              type="button"
              disabled={loading}
              onClick={resetAll}
              className="inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <RotateCcw className="h-4 w-4" />
              Susun RKS Lain
            </button>
          </div>

          <div>
            <div className="flex gap-1 border-b border-slate-200 dark:border-slate-700/70">
              {[
                { id: 'bab', label: 'Isi per bab' },
                { id: 'pdf', label: 'Pratinjau PDF' },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={[
                    'border-b-2 px-4 py-2.5 text-sm font-semibold transition-colors',
                    tab === t.id
                      ? 'border-blue-600 text-blue-600 dark:border-sky-400 dark:text-sky-400'
                      : 'border-transparent text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200',
                  ].join(' ')}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {tab === 'bab' && <ChapterPreview content={result.content} />}

            {tab === 'pdf' &&
              (result.preview?.available ? (
                <div className="mt-4 space-y-3">
                  <iframe
                    title="Pratinjau RKS"
                    src={rksService.downloadPdfUrl(result.artifact_id)}
                    className="h-[720px] w-full rounded-xl border border-slate-200 bg-white dark:border-slate-700"
                  />
                  <a
                    href={rksService.downloadPdfUrl(result.artifact_id)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                  >
                    <ExternalLink className="h-4 w-4" />
                    Buka PDF di tab baru
                  </a>
                </div>
              ) : (
                <div className="mt-4 rounded-xl border border-dashed border-slate-300 bg-slate-50 p-6 text-center text-sm text-slate-600 dark:border-slate-700 dark:bg-slate-900/40 dark:text-slate-300">
                  {result.preview?.message || 'Pratinjau PDF belum tersedia.'} Gunakan tab{' '}
                  <strong className="text-slate-900 dark:text-slate-100">Isi per bab</strong> untuk
                  meninjau.
                </div>
              ))}
          </div>

          <div className="border-t border-slate-200 pt-5 dark:border-slate-700/70">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Revisi lewat chat
            </h3>

            {history.length > 1 && (
              <ul className="mt-2 space-y-1 text-xs text-slate-600 dark:text-slate-300">
                {history.map((h) => (
                  <li key={h.artifact_id || h.versi}>
                    <span className="font-semibold text-blue-600 dark:text-sky-400">
                      Versi {h.versi}:
                    </span>{' '}
                    {h.instruksi ? `"${h.instruksi}"` : 'penyusunan awal'}
                    {h.bagian_diubah && h.instruksi
                      ? ` (bagian diubah: ${h.bagian_diubah.join(', ')})`
                      : ''}
                  </li>
                ))}
              </ul>
            )}

            {result.content && !stale ? (
              <form
                onSubmit={handleRevise}
                className="mt-3 flex flex-col gap-2.5 sm:flex-row sm:items-start"
              >
                <label htmlFor="rks-revisi" className="sr-only">
                  Instruksi revisi RKS
                </label>
                <textarea
                  id="rks-revisi"
                  name="instruksi_revisi"
                  rows={2}
                  value={instruksi}
                  onChange={(e) => setInstruksi(e.target.value)}
                  placeholder="cth. ganti pengawas pekerjaannya menjadi Kepala Terminal / perjelas subbab II.3 / tambah item di Lampiran III BoQ"
                  className="input-field flex-1"
                />
                <button
                  type="submit"
                  disabled={!instruksi.trim() || loading}
                  className="inline-flex shrink-0 items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 dark:disabled:bg-slate-800 dark:disabled:text-slate-500"
                >
                  {loading && lastAction === 'revise' ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Send className="h-4 w-4" />
                  )}
                  Kirim
                </button>
              </form>
            ) : (
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                {stale
                  ? 'Revisi tidak tersedia karena RKS ini sudah tidak ada di server.'
                  : 'Dokumen ini dibuat dengan alur lama dan tidak dapat direvisi per bab.'}
              </p>
            )}

            <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
              Hanya bagian yang Anda sebut (butir, bab, atau subbab) yang diubah; hasilnya disimpan
              sebagai versi baru.
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
