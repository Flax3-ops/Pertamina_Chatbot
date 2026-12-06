import React, { useState, useEffect, useCallback, useMemo } from 'react'
import {
  Database,
  RefreshCw,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  Save,
  Search,
  FileText,
  Clock,
  Layers,
  Unlink,
  Link2,
  Loader2,
} from 'lucide-react'
import { gdriveService } from '../services/api'

export default function KnowledgeBasePage() {
  const [status, setStatus] = useState(null)
  const [filesData, setFilesData] = useState(null)
  const [folderInput, setFolderInput] = useState('')
  const [loading, setLoading] = useState(true)
  const [savingConfig, setSavingConfig] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [connecting, setConnecting] = useState(false)
  const [showTokenInput, setShowTokenInput] = useState(false)
  const [tokenJsonInput, setTokenJsonInput] = useState('')
  const [savingToken, setSavingToken] = useState(false)
  const [syncResult, setSyncResult] = useState(null)
  const [errorMsg, setErrorMsg] = useState(null)
  const [successMsg, setSuccessMsg] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [formatFilter, setFormatFilter] = useState('ALL')

  const loadData = useCallback(async () => {
    setLoading(true)
    setErrorMsg(null)
    try {
      const [st, fl] = await Promise.all([
        gdriveService.getStatus(),
        gdriveService.getFiles(),
      ])
      setStatus(st)
      setFolderInput(st.folder_id || '')
      setFilesData(fl)
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || err.message || 'Gagal memuat status Google Drive')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleSaveConfig = async (e) => {
    e.preventDefault()
    if (!folderInput.trim()) return
    setSavingConfig(true)
    setErrorMsg(null)
    setSuccessMsg(null)
    try {
      const res = await gdriveService.saveConfig({ folder_id: folderInput.trim() })
      setSuccessMsg(res.message || 'Folder ID berhasil disimpan.')
      setStatus((prev) => ({ ...prev, folder_id: res.folder_id }))
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || 'Gagal menyimpan konfigurasi folder.')
    } finally {
      setSavingConfig(false)
    }
  }

  const handleRunSync = async () => {
    if (!status?.is_authenticated) {
      setErrorMsg(
        'Akun Google Drive belum terhubung atau token kadaluarsa. Silakan klik tombol "Hubungkan Akun Google" terlebih dahulu.'
      )
      return
    }
    setSyncing(true)
    setErrorMsg(null)
    setSuccessMsg(null)
    setSyncResult(null)
    try {
      const res = await gdriveService.sync({ folder_id: folderInput.trim() || undefined })
      setSyncResult(res)
      setSuccessMsg(res.message || 'Sinkronisasi berhasil!')
      await loadData()
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || err.message || 'Sinkronisasi gagal.')
    } finally {
      setSyncing(false)
    }
  }

  const handleConnect = async () => {
    setConnecting(true)
    setErrorMsg(null)
    setSuccessMsg(null)
    try {
      const res = await gdriveService.connect()
      setSuccessMsg(res.message || 'Akun Google Drive berhasil terhubung!')
      await loadData()
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || err.message || 'Gagal menghubungkan akun Google.')
    } finally {
      setConnecting(false)
    }
  }

  const handleSaveToken = async () => {
    if (!tokenJsonInput.trim()) return
    setSavingToken(true)
    setErrorMsg(null)
    setSuccessMsg(null)
    try {
      const res = await gdriveService.saveToken({ token_json: tokenJsonInput.trim() })
      setSuccessMsg(res.message || 'Token berhasil disimpan!')
      setTokenJsonInput('')
      setShowTokenInput(false)
      await loadData()
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || err.message || 'Gagal menyimpan token.')
    } finally {
      setSavingToken(false)
    }
  }

  const handleDisconnect = async () => {
    if (!window.confirm('Apakah Anda yakin ingin memutuskan integrasi akun Google Drive ini?')) return
    try {
      await gdriveService.disconnect()
      await loadData()
    } catch (err) {
      setErrorMsg(err.response?.data?.detail || 'Gagal memutuskan akun.')
    }
  }

  const activeDocuments = filesData?.active_documents || []
  const filteredDocs = useMemo(() => {
    const query = searchQuery.toLowerCase()
    return activeDocuments.filter((doc) => {
      const matchQuery =
        doc.title?.toLowerCase().includes(query) ||
        doc.file_format?.toLowerCase().includes(query)
      const isPdf =
        doc.file_format?.toLowerCase() === 'pdf' || doc.title?.toLowerCase().endsWith('.pdf')
      const docFmt = (doc.file_format || (isPdf ? 'PDF' : 'DOCX')).toUpperCase()
      const matchFormat = formatFilter === 'ALL' || docFmt === formatFilter
      return matchQuery && matchFormat
    })
  }, [activeDocuments, searchQuery, formatFilter])

  const gdriveFolderUrl = status?.folder_id
    ? `https://drive.google.com/drive/folders/${status.folder_id}`
    : null

  const driveAkun = status?.email || 'akun Google yang terhubung'
  const driveHint = `Folder milik ${driveAkun}. Siapa pun yang punya link dapat melihat isinya (hanya baca). Untuk menambah atau mengubah dokumen di Drive, login sebagai ${driveAkun}.`

  return (
    <div className="mx-auto w-full max-w-5xl px-4 pt-6 pb-20 sm:px-6 lg:pt-8">
      {/* Blue Hero Page Header */}
      <div className="hero-blue-banner relative mb-6 overflow-hidden rounded-2xl p-5 text-white sm:p-6">
        <div className="hero-grid-overlay pointer-events-none absolute inset-0 opacity-50" />
        <div className="relative z-10 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3.5">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/15 text-white ring-1 ring-white/25 backdrop-blur-xs">
              <Database className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-white sm:text-2xl">
                Knowledge Base &amp; Google Drive
              </h1>
              <p className="mt-1 text-sm text-blue-100">
                Sinkronkan dokumen acuan RKS dan pengadaan dari Google Drive ke database vektor
                PostgreSQL.
              </p>
            </div>
          </div>

          {status?.is_authenticated && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#5ea368] px-3.5 py-1.5 text-xs font-bold tracking-wide text-white uppercase shadow-xs">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Google Drive Terhubung
            </span>
          )}
        </div>
      </div>

      {/* Alerts */}
      {errorMsg && (
        <div
          role="alert"
          className="mb-4 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/15 dark:text-rose-300"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{errorMsg}</span>
        </div>
      )}

      {successMsg && (
        <div
          role="status"
          className="mb-4 flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{successMsg}</span>
        </div>
      )}

      {/* Connection & Sync Card */}
      <div className="surface-card mb-6 space-y-5 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">
              Status Koneksi Google Drive
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Autentikasi OAuth 2.0 dengan izin baca (read-only) untuk mengunduh dokumen acuan.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            {status?.is_authenticated ? (
              <>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Terhubung: {status.email || 'Akun Google'}
                </span>
                <button
                  type="button"
                  onClick={handleDisconnect}
                  title="Putuskan akun Google"
                  className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 transition-colors hover:bg-rose-100 dark:border-rose-500/30 dark:bg-rose-500/15 dark:text-rose-300 dark:hover:bg-rose-500/25"
                >
                  <Unlink className="h-3.5 w-3.5" />
                  Putuskan
                </button>
              </>
            ) : (
              <>
                <span className="inline-flex items-center gap-1.5 rounded-full border border-rose-200 bg-rose-50 px-3 py-1 text-xs font-semibold text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/15 dark:text-rose-300">
                  <AlertCircle className="h-3.5 w-3.5" />
                  Belum Terhubung
                </span>
                <button
                  type="button"
                  onClick={handleConnect}
                  disabled={connecting}
                  title="Buka browser untuk otorisasi akun Google Drive"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {connecting ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      Menghubungkan…
                    </>
                  ) : (
                    <>
                      <Link2 className="h-3.5 w-3.5" />
                      Hubungkan Akun Google
                    </>
                  )}
                </button>
              </>
            )}
          </div>
        </div>

        {/* Notice when disconnected / expired */}
        {!status?.is_authenticated && (
          <div className="flex flex-col gap-1.5 rounded-xl border border-rose-200 bg-rose-50/70 p-4 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300">
            <div className="flex items-center gap-1.5 font-semibold">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>
                {status?.error
                  ? 'Sesi Google Telah Kadaluarsa / Akses Dicabut'
                  : 'Otorisasi Google Drive Diperlukan'}
              </span>
            </div>
            <span className="text-slate-600 dark:text-slate-300">
              {status?.error ||
                'Aplikasi membutuhkan izin akses baca untuk folder Google Drive Anda agar dapat menyinkronkan dokumen ke Knowledge Base.'}
            </span>
            <span className="text-[11.5px] text-slate-500 dark:text-slate-400">
              👉 Klik tombol <strong>&ldquo;Hubungkan Akun Google&rdquo;</strong> di atas. Browser
              Anda akan terbuka otomatis untuk konfirmasi akun Google dan menyetujui izin akses
              Google Drive.
            </span>

            {/* Manual token paste toggle */}
            <div className="mt-1.5 border-t border-rose-200/80 pt-2 dark:border-rose-500/20">
              <button
                type="button"
                onClick={() => setShowTokenInput((prev) => !prev)}
                className="cursor-pointer text-[11.5px] font-medium text-blue-600 underline hover:text-blue-700 dark:text-sky-400 dark:hover:text-sky-300"
              >
                {showTokenInput
                  ? '▲ Sembunyikan Opsi Tempel Token Manual'
                  : '▼ Opsi Lanjutan: Tempelkan token.json manual (Untuk server tanpa GUI)'}
              </button>
              {showTokenInput && (
                <div className="mt-2.5 flex flex-col gap-2">
                  <textarea
                    rows={4}
                    placeholder='Tempelkan isi file token.json di sini ({"token": "ya29...", "refresh_token": "...", ...})'
                    value={tokenJsonInput}
                    onChange={(e) => setTokenJsonInput(e.target.value)}
                    className="input-field font-mono text-[11px]"
                  />
                  <div>
                    <button
                      type="button"
                      onClick={handleSaveToken}
                      disabled={savingToken || !tokenJsonInput.trim()}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-blue-200 bg-blue-50 px-3.5 py-1.5 text-xs font-semibold text-blue-700 transition-colors hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-blue-500/40 dark:bg-blue-500/15 dark:text-sky-200 dark:hover:bg-blue-500/25"
                    >
                      {savingToken ? (
                        <>
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          Menyimpan…
                        </>
                      ) : (
                        <>
                          <Save className="h-3.5 w-3.5" />
                          Simpan Token
                        </>
                      )}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* Folder ID Form */}
        <form onSubmit={handleSaveConfig} className="space-y-2">
          <label
            htmlFor="kb-folder-id"
            className="block text-xs font-semibold text-slate-700 dark:text-slate-200"
          >
            Google Drive Folder ID atau URL Folder
          </label>
          <div className="flex flex-col gap-2.5 sm:flex-row">
            <input
              id="kb-folder-id"
              name="folder_id"
              type="text"
              value={folderInput}
              onChange={(e) => setFolderInput(e.target.value)}
              placeholder="Contoh: 1pnz9oBwHcE_mdU0PQnl7j4NoO0LFt8bd"
              className="input-field flex-1"
            />
            <div className="flex shrink-0 items-center gap-2">
              <button
                type="submit"
                disabled={savingConfig || !folderInput.trim()}
                className="inline-flex h-10 items-center justify-center gap-1.5 rounded-xl border border-blue-200 bg-blue-50 px-4 text-sm font-semibold text-blue-700 transition-colors hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-50 dark:border-blue-500/40 dark:bg-blue-500/15 dark:text-sky-200 dark:hover:bg-blue-500/25"
              >
                {savingConfig ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Save className="h-4 w-4" />
                )}
                Simpan ID
              </button>

              {gdriveFolderUrl && (
                <a
                  href={gdriveFolderUrl}
                  target="_blank"
                  rel="noreferrer"
                  title={driveHint}
                  className="inline-flex h-10 items-center justify-center gap-1.5 rounded-xl border border-slate-200 bg-white px-4 text-sm font-semibold text-slate-700 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
                >
                  <ExternalLink className="h-4 w-4 text-slate-500 dark:text-slate-300" />
                  Buka Drive
                </a>
              )}
            </div>
          </div>
          {gdriveFolderUrl && (
            <p className="text-xs text-slate-500 dark:text-slate-400">{driveHint}</p>
          )}
        </form>

        {/* Sync Stats Bar */}
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-slate-50/80 px-4 py-3.5 dark:border-slate-800 dark:bg-slate-900/60">
          <div className="flex flex-wrap items-center gap-x-8 gap-y-2">
            <div>
              <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-slate-400 uppercase">
                <Clock className="h-3.5 w-3.5 text-blue-600 dark:text-sky-400" />
                Terakhir Sinkron
              </div>
              <div className="mt-0.5 text-sm font-bold text-slate-900 dark:text-white">
                {status?.last_sync || 'Belum pernah'}
              </div>
            </div>
            <div>
              <div className="flex items-center gap-1.5 text-[11px] font-semibold tracking-wide text-slate-400 uppercase">
                <Layers className="h-3.5 w-3.5 text-blue-600 dark:text-sky-400" />
                Total di Database
              </div>
              <div className="mt-0.5 text-sm font-bold text-slate-900 dark:text-white">
                {filesData?.total_active_in_db || 0} Dokumen
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={handleRunSync}
            disabled={syncing || !status?.is_authenticated || !folderInput.trim()}
            className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-xs shadow-blue-600/20 transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-400 dark:disabled:bg-slate-800 dark:disabled:text-slate-500"
          >
            <RefreshCw className={`h-4 w-4 ${syncing ? 'animate-spin' : ''}`} />
            {syncing ? 'Menyinkronkan Dokumen...' : 'Sinkronkan Sekarang'}
          </button>
        </div>

        {/* Sync Summary Metrics */}
        {syncResult && (
          <div className="space-y-2.5">
            <div className="text-xs font-bold tracking-wide text-blue-600 uppercase dark:text-sky-400">
              Hasil Sinkronisasi Terakhir
            </div>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              {[
                {
                  label: 'Baru Diunduh',
                  value: syncResult.downloaded?.length || 0,
                  color: 'text-emerald-600 dark:text-emerald-400',
                },
                {
                  label: 'Diperbarui',
                  value: syncResult.updated?.length || 0,
                  color: 'text-blue-600 dark:text-sky-400',
                },
                {
                  label: 'Dihapus',
                  value: syncResult.deleted?.length || 0,
                  color: 'text-rose-600 dark:text-rose-400',
                },
                {
                  label: 'Tidak Berubah',
                  value: syncResult.skipped?.length || 0,
                  color: 'text-slate-600 dark:text-slate-300',
                },
              ].map((m) => (
                <div
                  key={m.label}
                  className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-center dark:border-slate-800 dark:bg-slate-900/60"
                >
                  <div className="text-[11px] font-semibold tracking-wide text-slate-400 uppercase">
                    {m.label}
                  </div>
                  <div className={`mt-1 text-xl font-bold ${m.color}`}>{m.value}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Active Documents Table Card */}
      <div className="surface-card p-5 sm:p-6">
        <div className="mb-4 flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">
              Dokumen Knowledge Base Aktif ({filteredDocs.length})
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Dokumen yang tersedia untuk referensi chatbot dan pembuatan dokumen tender otomatis.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-[220px] flex-1 sm:w-72 sm:flex-none">
              <Search className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-slate-400" />
              <input
                id="kb-search"
                name="kb_search"
                type="text"
                aria-label="Cari nama dokumen"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Cari nama dokumen..."
                className="input-field py-2 pl-9"
              />
            </div>

            <div className="flex rounded-xl border border-slate-200 bg-slate-50 p-0.5 dark:border-slate-700 dark:bg-slate-900/80">
              {['ALL', 'PDF', 'DOCX'].map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => setFormatFilter(fmt)}
                  className={[
                    'rounded-lg px-2.5 py-1.5 text-xs font-semibold transition-colors',
                    formatFilter === fmt
                      ? 'bg-blue-600 text-white shadow-2xs'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white',
                  ].join(' ')}
                >
                  {fmt === 'ALL' ? 'Semua' : fmt}
                </button>
              ))}
            </div>

            <button
              type="button"
              onClick={loadData}
              aria-label="Segarkan daftar dokumen"
              title="Segarkan daftar dokumen"
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-slate-200 bg-white text-slate-600 transition-colors hover:bg-slate-50 hover:text-blue-600 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700 dark:hover:text-white"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
          <table className="w-full min-w-[600px] border-collapse text-left text-sm">
            <thead className="bg-slate-50 text-xs font-bold tracking-wide text-slate-500 uppercase dark:bg-slate-900/80 dark:text-slate-300">
              <tr className="border-b border-slate-200 dark:border-slate-800">
                <th className="px-4 py-3">Judul Dokumen</th>
                <th className="w-28 px-4 py-3 whitespace-nowrap">Format</th>
                <th className="w-48 px-4 py-3 whitespace-nowrap">Waktu Pengindeksan</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 bg-white dark:divide-slate-800/80 dark:bg-transparent">
              {filteredDocs.length === 0 ? (
                <tr>
                  <td
                    colSpan={3}
                    className="px-4 py-8 text-center text-sm text-slate-500 dark:text-slate-400"
                  >
                    {searchQuery
                      ? `Tidak ada dokumen yang cocok dengan pencarian "${searchQuery}".`
                      : 'Belum ada dokumen yang terindeks di knowledge base.'}
                  </td>
                </tr>
              ) : (
                filteredDocs.map((doc) => {
                  const isPdf =
                    doc.file_format?.toLowerCase() === 'pdf' ||
                    doc.title?.toLowerCase().endsWith('.pdf')
                  return (
                    <tr
                      key={doc.id}
                      className="transition-colors hover:bg-blue-50/40 dark:hover:bg-slate-800/50"
                    >
                      <td className="px-4 py-3.5">
                        <div className="flex items-center gap-2.5">
                          <FileText
                            className={`h-4 w-4 shrink-0 ${
                              isPdf
                                ? 'text-rose-500 dark:text-rose-400'
                                : 'text-blue-600 dark:text-sky-400'
                            }`}
                          />
                          <span className="font-medium text-slate-800 dark:text-slate-100">
                            {doc.title}
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <span
                          className={[
                            'inline-flex rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1',
                            isPdf
                              ? 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-500/15 dark:text-rose-300 dark:ring-rose-500/30'
                              : 'bg-blue-50 text-blue-700 ring-blue-200 dark:bg-blue-500/15 dark:text-sky-300 dark:ring-blue-500/30',
                          ].join(' ')}
                        >
                          {doc.file_format || (isPdf ? 'PDF' : 'DOCX')}
                        </span>
                      </td>
                      <td className="px-4 py-3.5 text-xs whitespace-nowrap text-slate-500 dark:text-slate-400">
                        {doc.indexed_at
                          ? new Date(doc.indexed_at).toLocaleString('id-ID', {
                              dateStyle: 'medium',
                              timeStyle: 'short',
                            })
                          : '-'}
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
