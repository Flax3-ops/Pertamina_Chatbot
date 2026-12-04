import React, { useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { FileText, CheckCircle, Download, ExternalLink, Loader2, Paperclip, Send, X, ArrowRight } from 'lucide-react'
import { rksComposeService, rksService, getErrorMessage } from '../services/api'
import { JobProgress, JobError } from '../components/JobStatus'
import './FormPage.css'

const CSMS_OPTIONS = ['Tinggi', 'Sedang', 'Rendah']
const GOLONGAN_OPTIONS = ['Kecil', 'Menengah', 'Besar']
const MIN_JUDUL = 8

const lines = (text) => String(text || '').split('\n').filter(l => l.trim())

/** Teks bab: baris diawali "- " ditampilkan sebagai butir, placeholder [..] disorot agar mudah dilengkapi. */
function Highlighted({ text }) {
  const parts = String(text).split(/(\[[^\]]+\])/g)
  return parts.map((p, i) => /^\[[^\]]+\]$/.test(p)
    ? <mark key={i} style={{ background: 'rgba(250,200,60,0.35)', color: 'inherit', padding: '0 2px', borderRadius: 3 }}>{p}</mark>
    : <React.Fragment key={i}>{p}</React.Fragment>)
}

function TextBlock({ text }) {
  return (
    <div>
      {lines(text).map((l, i) => (
        <p key={i} style={{ margin: '0 0 6px', paddingLeft: l.startsWith('- ') ? 16 : 0 }}><Highlighted text={l} /></p>
      ))}
    </div>
  )
}

function SimpleTable({ headers, rows }) {
  return (
    <div className="history-table-wrap">
      <table className="history-table">
        <thead><tr>{headers.map(h => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j}><Highlighted text={c} /></td>)}</tr>)}
        </tbody>
      </table>
    </div>
  )
}

function Section({ title, children, open }) {
  return (
    <details open={open} style={{ marginBottom: 10 }}>
      <summary style={{ cursor: 'pointer', fontWeight: 600, padding: '6px 0' }}>{title}</summary>
      <div style={{ padding: '6px 0 6px 4px' }}>{children}</div>
    </details>
  )
}

/** B7: isi RKS per bab, dapat ditinjau tanpa LibreOffice/PDF. */
function ChapterPreview({ content }) {
  if (!content) return <p className="field-hint">Isi per bab tidak tersedia untuk dokumen ini.</p>
  const cover = content.cover || {}
  return (
    <div>
      <Section title="1. Cover, KBUP, dan KBLI" open>
        <p><strong>RENCANA KERJA DAN SYARAT</strong><br />{cover.judul}<br />Nomor RKS: <Highlighted text={cover.nomor_rks || ''} /></p>
        <SimpleTable headers={['KBUP', 'Deskripsi']} rows={(cover.kbup || []).map(x => [x.kode, x.deskripsi])} />
        <SimpleTable headers={['KBLI', 'Deskripsi']} rows={(cover.kbli || []).map(x => [x.kode, x.deskripsi])} />
        {cover.perlu_dicek && <p className="field-hint">KBUP dan KBLI adalah usulan otomatis dan perlu dicek.</p>}
      </Section>
      <Section title={`2. Tabel Ketentuan (${(content.ketentuan || []).length} butir)`}>
        <SimpleTable headers={['No', 'Ketentuan', 'Uraian']} rows={(content.ketentuan || []).map(x => [String(x.no), x.label, x.isi])} />
      </Section>
      <Section title="3. Persyaratan Kualifikasi Khusus">
        <SimpleTable headers={['No', 'Kriteria', 'Persyaratan', 'Dokumen']}
          rows={(content.kualifikasi || []).map(x => [String(x.no), x.kriteria, x.persyaratan, x.dokumen])} />
      </Section>
      <Section title="4. Persyaratan Evaluasi Teknis (bobot total 100)">
        <SimpleTable headers={['No', 'Kriteria', 'Parameter', 'Dokumen', 'Bobot']}
          rows={(content.evaluasi || []).map(x => [String(x.no), x.kriteria, x.parameter, x.dokumen, String(x.bobot)])} />
      </Section>
      <Section title="Lampiran I. Penjelasan Proyek">
        {(content.lampiran_i || []).map(s => (
          <div key={s.nomor}><h4 style={{ margin: '8px 0 4px' }}>{s.nomor} {s.judul}</h4><TextBlock text={s.isi} /></div>
        ))}
      </Section>
      <Section title="Lampiran II. Lingkup Pekerjaan">
        {(content.lampiran_ii?.subbab || []).map(s => (
          <div key={s.nomor}><h4 style={{ margin: '8px 0 4px' }}>{s.nomor} {s.judul}</h4><TextBlock text={s.isi} /></div>
        ))}
      </Section>
    </div>
  )
}

export default function RKSPage() {
  const navigate = useNavigate()
  const fileInput = useRef(null)
  const [judul, setJudul] = useState('')
  const [csms, setCsms] = useState('')
  const [golongan, setGolongan] = useState('')
  const [files, setFiles] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [canRetry, setCanRetry] = useState(false)
  const [jobInfo, setJobInfo] = useState(null)
  const [result, setResult] = useState(null)
  const [tab, setTab] = useState('bab')
  const [instruksi, setInstruksi] = useState('')
  const [lastAction, setLastAction] = useState('compose')
  const [stale, setStale] = useState(false) // RKS hasil sudah tidak ada di server (revisi 404)

  // B5: tombol lanjut aktif hanya bila 3 field wajib lengkap.
  const formComplete = useMemo(
    () => judul.trim().length >= MIN_JUDUL && CSMS_OPTIONS.includes(csms) && GOLONGAN_OPTIONS.includes(golongan),
    [judul, csms, golongan])

  const run = async (action, fn) => {
    setError(null); setCanRetry(false); setJobInfo(null); setLoading(true); setLastAction(action)
    try {
      const data = await fn()
      if (data?.status === 'gagal') setError(data.message || 'Proses gagal.')
      else return data
    } catch (err) {
      setError(getErrorMessage(err, 'Terjadi kesalahan saat memproses RKS.'))
      if (err?.code === 'rks_missing') setStale(true)
      else setCanRetry(true)
    } finally {
      setLoading(false); setJobInfo(null)
    }
    return null
  }

  const handleCompose = async (e) => {
    e?.preventDefault?.()
    if (!formComplete || loading) return
    setResult(null); setStale(false)
    const body = new FormData()
    body.append('judul', judul.trim())
    body.append('kualifikasi_csms', csms)
    body.append('golongan_usaha', golongan)
    files.forEach(f => body.append('files', f))
    const data = await run('compose', () => rksComposeService.compose(body, { onProgress: setJobInfo }))
    if (data) { setResult(data); setStale(false); setTab('bab') }
  }

  const handleRevise = async (e) => {
    e?.preventDefault?.()
    if (!result || !instruksi.trim() || loading) return
    const data = await run('revise', () => rksComposeService.revise(result.artifact_id, instruksi.trim(), { onProgress: setJobInfo }))
    if (data) { setResult(data); setInstruksi('') }
  }

  const addFiles = (list) => {
    const incoming = Array.from(list || [])
    setFiles(prev => [...prev, ...incoming.filter(f => !prev.some(p => p.name === f.name && p.size === f.size))])
    if (fileInput.current) fileInput.current.value = ''
  }

  const paket = result?.paket
  const history = result?.riwayat || []

  return (
    <div className="form-page">
      <div className="form-page-header">
        <div className="page-icon-wrap"><FileText size={22} /></div>
        <div>
          <h1 className="form-page-title">Generate Dokumen RKS</h1>
          <p className="form-page-subtitle">
            Isi 3 data wajib, sistem menyusun RKS lengkap per bab (ketentuan, kualifikasi, evaluasi teknis, dan lampiran aspek teknis)
          </p>
        </div>
      </div>

      <JobError message={error}
        onRetry={canRetry ? () => (lastAction === 'revise' ? handleRevise() : handleCompose()) : null}
        disabled={loading} />
      <JobProgress info={loading ? jobInfo : null} />

      {!result && (
        <form className="form-card" onSubmit={handleCompose}>
          <div className="field-group">
            <label className="field-label">Judul Pengadaan *</label>
            <input className="field-input" value={judul} onChange={e => setJudul(e.target.value)}
              placeholder="cth. Pengadaan Jasa Perbaikan Tangki Timbun Kapasitas 5.000 KL" maxLength={300} />
            <span className="field-hint">Jenis pengadaan (barang/jasa/gabungan) ditentukan otomatis dari judul.</span>
          </div>

          <div className="form-grid">
            <div className="field-group">
              <label className="field-label">Kualifikasi CSMS *</label>
              <select className="field-input" value={csms} onChange={e => setCsms(e.target.value)}>
                <option value="">Pilih kualifikasi CSMS</option>
                {CSMS_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
              </select>
            </div>
            <div className="field-group">
              <label className="field-label">Golongan Usaha *</label>
              <select className="field-input" value={golongan} onChange={e => setGolongan(e.target.value)}>
                <option value="">Pilih golongan usaha</option>
                {GOLONGAN_OPTIONS.map(o => <option key={o} value={o}>{o}</option>)}
              </select>
            </div>
          </div>

          <div className="field-group">
            <label className="field-label">Dokumen Pendukung (Opsional)</label>
            <input ref={fileInput} type="file" multiple style={{ display: 'none' }}
              accept=".pdf,.doc,.docx,.xls,.xlsx,.csv,.txt" onChange={e => addFiles(e.target.files)} />
            <button type="button" className="secondary-btn" onClick={() => fileInput.current?.click()}
              style={{ display: 'inline-flex', alignItems: 'center', gap: 6, width: 'fit-content' }}>
              <Paperclip size={14} /> Tambah file
            </button>
            {files.length > 0 && (
              <ul style={{ listStyle: 'none', padding: 0, margin: '8px 0 0' }}>
                {files.map(f => (
                  <li key={f.name + f.size} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '2px 0' }}>
                    <span style={{ flex: 1 }}>{f.name}</span>
                    <button type="button" aria-label={`Hapus ${f.name}`} className="secondary-btn"
                      style={{ padding: '2px 6px' }} onClick={() => setFiles(files.filter(x => x !== f))}>
                      <X size={12} />
                    </button>
                  </li>
                ))}
              </ul>
            )}
            <span className="field-hint">
              RKS mirip atau form evaluasi teknis dipakai sebagai referensi isi (PDF, DOCX, XLSX, CSV, TXT). Boleh lebih dari satu file.
            </span>
          </div>

          <button type="submit" className="primary-btn" disabled={!formComplete || loading}>
            {loading
              ? <><Loader2 size={15} className="spin" /> Menyusun RKS…</>
              : <>Susun RKS <ArrowRight size={15} /></>}
          </button>
          {!formComplete && (
            <span className="field-hint">Lengkapi judul (minimal {MIN_JUDUL} karakter), kualifikasi CSMS, dan golongan usaha.</span>
          )}
        </form>
      )}

      {result && result.artifact_id && (
        <div className="form-card">
          <div className="result-icon"><CheckCircle size={36} /></div>
          <h2 className="result-title">RKS Tersusun (versi {result.versi || 1})</h2>
          <p className="result-filename">{paket?.judul || result.request_query}</p>
          {paket && (
            <p className="result-message">
              Jenis pengadaan: <strong>{paket.jenis_pengadaan}</strong> (otomatis dari judul) · CSMS: {paket.kualifikasi_csms} · Golongan usaha: {paket.golongan_usaha}
            </p>
          )}
          {stale && (
            <p className="result-warning" style={{ textAlign: 'left' }}>
              RKS versi ini tidak tersedia lagi di server, sehingga tidak dapat direvisi atau dilanjutkan ke dokumen tender.
              Tampilan di bawah hanya salinan di browser ini; unduh DOCX yang sudah ada atau susun ulang.
            </p>
          )}
          {result.message && <p className="result-message">{result.message}</p>}
          {(result.issues || []).length > 0 && (
            <ul className="result-warning" style={{ textAlign: 'left' }}>
              {result.issues.map((i, k) => <li key={k}>{i.message}</li>)}
            </ul>
          )}

          <div className="result-actions">
            <a href={rksService.downloadDocxUrl(result.artifact_id)}
               download={`RKS-${result.artifact_id.slice(0, 8)}.docx`} className="primary-btn">
              <Download size={15} /> Unduh DOCX
            </a>
            <button type="button" className="primary-btn" disabled={stale}
              onClick={() => navigate(`/generate-tender?rks=${encodeURIComponent(result.artifact_id)}`)}>
              Generate Dokumen Tender &amp; Rancangan Kontrak <ArrowRight size={15} />
            </button>
            <button type="button" className="secondary-btn" disabled={loading}
              onClick={() => { setResult(null); setInstruksi(''); setError(null); setStale(false) }}>
              Susun RKS Lain
            </button>
          </div>

          <div className="tabs-header" style={{ marginTop: 18 }}>
            <button type="button" className={`tab-btn ${tab === 'bab' ? 'active' : ''}`} onClick={() => setTab('bab')}>Isi per bab</button>
            <button type="button" className={`tab-btn ${tab === 'pdf' ? 'active' : ''}`} onClick={() => setTab('pdf')}>Pratinjau PDF</button>
          </div>
          {tab === 'bab' && <ChapterPreview content={result.content} />}
          {tab === 'pdf' && (result.preview?.available
            ? (
              <div>
                <iframe title="Pratinjau RKS" src={rksService.downloadPdfUrl(result.artifact_id)}
                  style={{ width: '100%', height: 720, border: '1px solid rgba(128,128,128,0.35)', borderRadius: 8 }} />
                <a href={rksService.downloadPdfUrl(result.artifact_id)} target="_blank" rel="noreferrer" className="secondary-btn">
                  <ExternalLink size={15} /> Buka PDF di tab baru
                </a>
              </div>)
            : <p className="field-hint">{result.preview?.message || 'Pratinjau PDF belum tersedia.'} Gunakan tab Isi per bab untuk meninjau.</p>)}

          <h3 className="form-section-title" style={{ marginTop: 20 }}>Revisi lewat chat</h3>
          {history.length > 1 && (
            <ul style={{ margin: '0 0 10px', paddingLeft: 18 }}>
              {history.map(h => (
                <li key={h.artifact_id}>
                  Versi {h.versi}: {h.instruksi ? `"${h.instruksi}"` : 'penyusunan awal'}
                  {h.bagian_diubah && h.instruksi ? ` (bagian diubah: ${h.bagian_diubah.join(', ')})` : ''}
                </li>
              ))}
            </ul>
          )}
          {result.content && !stale ? (
            <form onSubmit={handleRevise} style={{ display: 'flex', gap: 8, alignItems: 'flex-start' }}>
              <textarea className="field-input field-textarea" rows={2} style={{ flex: 1 }} value={instruksi}
                onChange={e => setInstruksi(e.target.value)}
                placeholder={'cth. ganti pengawas pekerjaannya menjadi Kepala Terminal / perjelas subbab II.3'} />
              <button type="submit" className="primary-btn" disabled={!instruksi.trim() || loading}>
                {loading && lastAction === 'revise' ? <Loader2 size={15} className="spin" /> : <Send size={15} />} Kirim
              </button>
            </form>
          ) : <p className="field-hint">{stale ? 'Revisi tidak tersedia karena RKS ini sudah tidak ada di server.' : 'Dokumen ini dibuat dengan alur lama dan tidak dapat direvisi per bab.'}</p>}
          <span className="field-hint">Hanya bagian yang Anda sebut (butir, bab, atau subbab) yang diubah; hasilnya disimpan sebagai versi baru.</span>
        </div>
      )}
    </div>
  )
}
