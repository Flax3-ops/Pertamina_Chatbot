import React, { useState } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  Plus,
  FileText,
  ClipboardList,
  FilePen,
  Database,
  MessageSquare,
  ChevronLeft,
  ChevronRight,
  Trash2,
  Pencil,
  Loader2,
  AlertCircle,
  X,
  Sun,
  Moon,
} from 'lucide-react'
import logoPertamina from '../../assets/logo_pertamina.png'

const NAV_ITEMS = [
  {
    to: '/generate-rks',
    label: 'Generate RKS',
    icon: FileText,
  },
  {
    to: '/generate-tender',
    label: 'Generate Tender & Rancangan Kontrak',
    icon: ClipboardList,
  },
  {
    to: '/generate-amandemen',
    label: 'Generate Amandemen',
    icon: FilePen,
  },
  {
    to: '/knowledge-base',
    label: 'Knowledge Base',
    icon: Database,
  },
]

const GROUP_ORDER = ['Hari Ini', 'Kemarin', '7 Hari Terakhir']

export default function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  darkMode,
  onToggleDarkMode,
  threads = [],
  activeThreadId,
  onSelectThread,
  onNewChat,
  onDeleteThread,
  onRenameThread,
  loading = false,
  error = null,
}) {
  const navigate = useNavigate()
  const location = useLocation()
  const [renamingId, setRenamingId] = useState(null)
  const [renameValue, setRenameValue] = useState('')

  const hasGroups = threads.some((t) => t.group && GROUP_ORDER.includes(t.group))
  const groupedThreads = hasGroups
    ? [
        ...GROUP_ORDER.map((group) => ({
          group,
          items: threads.filter((t) => t.group === group),
        })).filter((g) => g.items.length > 0),
        ...(threads.some((t) => !t.group || !GROUP_ORDER.includes(t.group))
          ? [
              {
                group: 'Lainnya',
                items: threads.filter((t) => !t.group || !GROUP_ORDER.includes(t.group)),
              },
            ]
          : []),
      ]
    : threads.length > 0
      ? [{ group: null, items: threads }]
      : []

  const handleNewChatClick = () => {
    onNewChat()
    navigate('/')
    onCloseMobile?.()
  }

  const handleThreadClick = (id) => {
    if (renamingId === id) return
    onSelectThread(id)
    navigate('/')
    onCloseMobile?.()
  }

  const startRename = (thread, e) => {
    e.stopPropagation()
    setRenamingId(thread.id)
    setRenameValue(thread.title)
  }

  const submitRename = (id) => {
    const trimmed = renameValue.trim()
    if (trimmed && onRenameThread) {
      onRenameThread(id, trimmed)
    }
    setRenamingId(null)
  }

  const renderThreadItem = (thread) => {
    const isActive = location.pathname === '/' && activeThreadId === thread.id
    const isRenaming = renamingId === thread.id

    return (
      <li key={thread.id} className="group relative flex items-center">
        <div
          role="button"
          tabIndex={0}
          aria-label={thread.title}
          title={thread.title}
          onClick={() => handleThreadClick(thread.id)}
          onKeyDown={(e) => {
            if (isRenaming) return
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault()
              handleThreadClick(thread.id)
            }
          }}
          className={[
            'flex w-full min-w-0 cursor-pointer items-center gap-2.5 rounded-xl py-2 pr-14 pl-2.5 text-left text-[13px] transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500',
            isActive
              ? 'bg-blue-50 font-semibold text-blue-700 ring-1 ring-blue-200/80 dark:bg-slate-800 dark:text-white dark:ring-slate-700'
              : 'text-slate-700 hover:bg-slate-200/80 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-slate-800/75 dark:hover:text-white',
          ].join(' ')}
        >
          <MessageSquare
            className={`h-3.5 w-3.5 shrink-0 ${
              isActive ? 'text-blue-600 dark:text-sky-400' : 'text-slate-500 dark:text-slate-400'
            }`}
          />
          {isRenaming ? (
            <input
              type="text"
              value={renameValue}
              onChange={(e) => setRenameValue(e.target.value)}
              onBlur={() => submitRename(thread.id)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  submitRename(thread.id)
                } else if (e.key === 'Escape') {
                  e.preventDefault()
                  setRenamingId(null)
                }
              }}
              autoFocus
              onClick={(e) => e.stopPropagation()}
              aria-label="Ubah judul percakapan"
              className="min-w-0 flex-1 rounded-md border border-blue-500 bg-white px-1.5 py-0.5 text-[13px] font-medium text-slate-900 focus:outline-none dark:bg-slate-900 dark:text-white"
            />
          ) : (
            <span className="min-w-0 flex-1 truncate">{thread.title}</span>
          )}
        </div>

        {!isRenaming && (
          <div className="absolute right-1.5 flex items-center gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100">
            <button
              type="button"
              onClick={(e) => startRename(thread, e)}
              aria-label={`Ubah nama percakapan ${thread.title}`}
              title="Rename"
              className="inline-flex h-6 w-6 items-center justify-center rounded-md text-slate-500 transition-colors hover:bg-slate-200/70 hover:text-slate-900 focus:opacity-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:text-slate-400 dark:hover:bg-slate-700 dark:hover:text-white"
            >
              <Pencil className="h-3 w-3" />
            </button>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation()
                onDeleteThread?.(thread.id)
              }}
              aria-label={`Hapus percakapan ${thread.title}`}
              title="Hapus percakapan"
              className="inline-flex h-6 w-6 items-center justify-center rounded-md text-slate-500 transition-colors hover:bg-rose-50 hover:text-rose-600 focus:opacity-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-rose-500 dark:text-slate-400 dark:hover:bg-rose-500/20 dark:hover:text-rose-300"
            >
              <Trash2 className="h-3 w-3" />
            </button>
          </div>
        )}
      </li>
    )
  }

  return (
    <>
      {/* Mobile Backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/45 backdrop-blur-xs dark:bg-slate-950/70 lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label="Navigasi utama"
        className={[
          'elevation-sidebar fixed inset-y-0 left-0 z-50 flex flex-col border-r border-slate-200/70 bg-white transition-all duration-200 ease-out dark:border-slate-800/90 dark:bg-[#0c1a33] lg:static lg:z-20',
          collapsed ? 'lg:w-[76px]' : 'lg:w-[276px]',
          mobileOpen
            ? 'w-[280px] translate-x-0 shadow-2xl'
            : 'w-[280px] -translate-x-full lg:translate-x-0',
        ].join(' ')}
      >
        {/* Subtle Pertamina Tri-color Top Accent */}
        <div className="flex h-1 w-full shrink-0">
          <div className="h-full flex-1 bg-[#E31E24]" />
          <div className="h-full flex-1 bg-[#6CC24A]" />
          <div className="h-full flex-1 bg-[#006CB7]" />
        </div>

        {/* Brand Header */}
        <div
          className={[
            'flex shrink-0 items-center border-b border-slate-100 dark:border-slate-800/80',
            collapsed
              ? 'h-16 justify-between gap-2 px-4 lg:h-auto lg:flex-col lg:justify-center lg:gap-2 lg:px-2 lg:py-3'
              : 'h-16 justify-between gap-2 px-4',
          ].join(' ')}
        >
          <div
            role="button"
            tabIndex={0}
            aria-label="Beranda ITeC"
            onClick={handleNewChatClick}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                handleNewChatClick()
              }
            }}
            className="flex min-w-0 cursor-pointer items-center gap-2 rounded-lg text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
            title="ITeC — Asisten Pengadaan Pertamina"
            data-tooltip={collapsed ? 'ITeC — Asisten Pengadaan Pertamina' : undefined}
          >
            {collapsed ? (
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-slate-50 p-1.5 ring-1 ring-slate-200/80 dark:bg-white/95 dark:ring-white/20">
                <img
                  src={logoPertamina}
                  alt="Pertamina"
                  className="h-full w-full object-contain object-left"
                />
              </div>
            ) : (
              <>
                <div className="flex shrink-0 items-center dark:rounded-lg dark:bg-white/95 dark:px-1.5 dark:py-0.5">
                  <img
                    src={logoPertamina}
                    alt="Pertamina"
                    className="h-6 w-auto shrink-0 object-contain"
                  />
                </div>
                <div className="min-w-0 border-l border-slate-200 pl-2 dark:border-slate-700">
                  <div className="truncate text-sm font-bold tracking-tight text-slate-900 dark:text-white">
                    ITeC<span className="font-semibold text-blue-600 dark:text-sky-400">AI</span>
                  </div>
                  <div className="truncate text-[10px] font-medium text-slate-500 dark:text-slate-400">
                    Procurement
                  </div>
                </div>
              </>
            )}
          </div>

          {/* Desktop Collapse Button */}
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Buka sidebar' : 'Tutup sidebar'}
            title={collapsed ? 'Buka sidebar' : 'Tutup sidebar'}
            className="hidden h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100 lg:inline-flex"
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>

          {/* Mobile Close Button */}
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Tutup menu navigasi"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-500 hover:bg-slate-100 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100 lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* New Chat CTA */}
        <div className="shrink-0 p-3.5">
          <button
            type="button"
            onClick={handleNewChatClick}
            title="Percakapan Baru"
            aria-label="Percakapan Baru"
            data-tooltip={collapsed ? 'Percakapan Baru' : undefined}
            className={[
              'flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-3.5 py-2.5 text-sm font-semibold text-white shadow-sm shadow-blue-600/25 transition-all hover:bg-blue-700 active:scale-[0.99] focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-[#0c1a33]',
              collapsed ? 'lg:px-0' : '',
            ].join(' ')}
          >
            <Plus className="h-4 w-4 shrink-0" />
            <span className={collapsed ? 'lg:hidden' : 'truncate'}>Percakapan Baru</span>
          </button>
        </div>

        {/* Scrollable Nav + History */}
        <div className="flex-1 overflow-y-auto px-3 pb-3">
          {/* Menu Group */}
          <div className="mb-6">
            {!collapsed && (
              <div className="mb-2 px-2.5 text-[11px] font-semibold tracking-wider text-slate-500 uppercase dark:text-slate-400">
                Menu
              </div>
            )}
            <nav className="space-y-1" aria-label="Menu dokumen">
              {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={onCloseMobile}
                  title={label}
                  aria-label={label}
                  data-tooltip={collapsed ? label : undefined}
                  className={({ isActive }) =>
                    [
                      'group flex items-center gap-3 rounded-xl px-2.5 py-2.5 text-sm font-medium transition-colors',
                      collapsed ? 'lg:justify-center lg:px-0' : '',
                      isActive
                        ? 'bg-blue-50 font-semibold text-blue-700 ring-1 ring-blue-200/80 dark:bg-blue-500/15 dark:text-sky-300 dark:ring-blue-500/30'
                        : 'text-slate-700 hover:bg-slate-200/80 hover:text-blue-700 dark:text-slate-300 dark:hover:bg-slate-800/75 dark:hover:text-white',
                    ].join(' ')
                  }
                >
                  {({ isActive }) => (
                    <>
                      <Icon
                        className={`h-4 w-4 shrink-0 transition-colors ${
                          isActive
                            ? 'text-blue-600 dark:text-sky-300'
                            : 'text-slate-500 group-hover:text-blue-600 dark:text-slate-400 dark:group-hover:text-slate-200'
                        }`}
                      />
                      <span className={collapsed ? 'lg:hidden' : 'min-w-0 flex-1 truncate'}>
                        {label}
                      </span>
                    </>
                  )}
                </NavLink>
              ))}
            </nav>
          </div>

          {/* Conversation History */}
          {!collapsed && (
            <div>
              <div className="mb-2 px-2.5 text-[11px] font-semibold tracking-wider text-slate-500 uppercase dark:text-slate-400">
                Riwayat Percakapan
              </div>

              {error && (
                <div
                  role="alert"
                  className="mb-2 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-2.5 py-2 text-xs text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
                >
                  <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              {loading && !threads.length && (
                <div className="flex items-center gap-2 px-2.5 py-2 text-xs text-slate-500 dark:text-slate-400">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Memuat…</span>
                </div>
              )}

              {!loading && groupedThreads.length === 0 && !error ? (
                <p className="px-2.5 py-2 text-xs text-slate-500 dark:text-slate-400">
                  Belum ada riwayat percakapan.
                </p>
              ) : (
                <div className="space-y-4">
                  {groupedThreads.map(({ group, items }) => (
                    <div key={group || 'all'}>
                      {group && (
                        <div className="mb-1 px-2.5 text-[11px] font-medium text-slate-500 dark:text-slate-400">
                          {group}
                        </div>
                      )}
                      <ul className="space-y-0.5">{items.map(renderThreadItem)}</ul>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Bottom Footer: Theme Slider Switch + Account Card */}
        <div className="shrink-0 space-y-2.5 border-t border-slate-100 p-3 dark:border-slate-800/80">
          {collapsed ? (
            <div className="flex justify-center">
              <button
                type="button"
                role="switch"
                aria-checked={darkMode}
                aria-label={darkMode ? 'Beralih ke mode terang' : 'Beralih ke mode gelap'}
                title={
                  darkMode
                    ? 'Mode Gelap Aktif (Klik untuk Terang)'
                    : 'Mode Terang Aktif (Klik untuk Gelap)'
                }
                data-tooltip={darkMode ? 'Mode Gelap' : 'Mode Terang'}
                onClick={onToggleDarkMode}
                className="flex h-9 w-9 items-center justify-center rounded-xl border border-slate-200/90 bg-slate-50 text-slate-600 transition-colors hover:border-blue-300 hover:bg-blue-50 hover:text-blue-600 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 dark:border-slate-700 dark:bg-slate-800/80 dark:text-amber-300 dark:hover:border-sky-500/50 dark:hover:bg-slate-800"
              >
                {darkMode ? <Moon className="h-4 w-4" /> : <Sun className="h-4 w-4" />}
              </button>
            </div>
          ) : (
            <div className="flex items-center justify-between rounded-xl border border-slate-200/80 bg-slate-50/80 px-3 py-2 dark:border-slate-800 dark:bg-slate-900/60">
              <div className="flex items-center gap-2">
                {darkMode ? (
                  <Moon className="h-4 w-4 text-sky-400" />
                ) : (
                  <Sun className="h-4 w-4 text-amber-500" />
                )}
                <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                  {darkMode ? 'Mode Gelap' : 'Mode Terang'}
                </span>
              </div>

              <button
                type="button"
                role="switch"
                aria-checked={darkMode}
                aria-label="Ganti mode terang atau gelap"
                onClick={onToggleDarkMode}
                className={[
                  'relative inline-flex h-6 w-11 shrink-0 cursor-pointer items-center rounded-full p-0.5 transition-colors duration-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-[#0c1a33]',
                  darkMode ? 'bg-blue-600' : 'bg-slate-300',
                ].join(' ')}
              >
                <span
                  className={[
                    'pointer-events-none flex h-5 w-5 items-center justify-center rounded-full bg-white shadow-sm transition-transform duration-200',
                    darkMode ? 'translate-x-5' : 'translate-x-0',
                  ].join(' ')}
                >
                  {darkMode ? (
                    <Moon className="h-3 w-3 text-blue-600" />
                  ) : (
                    <Sun className="h-3 w-3 text-amber-500" />
                  )}
                </span>
              </button>
            </div>
          )}

          {/* Account Card */}
          {collapsed ? (
            <div
              className="mx-auto flex h-9 w-9 items-center justify-center rounded-full bg-blue-50 text-xs font-bold text-blue-700 ring-1 ring-blue-200 dark:bg-blue-500/20 dark:text-sky-300 dark:ring-blue-500/40"
              title="Pertamina Patra Niaga — Admin Procurement"
              data-tooltip="Pertamina Patra Niaga — Admin Procurement"
            >
              PN
            </div>
          ) : (
            <div className="flex items-center gap-2.5 rounded-xl px-2 py-1.5 transition-colors hover:bg-slate-50 dark:hover:bg-slate-800/60">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-blue-600 to-blue-700 text-xs font-bold text-white shadow-xs">
                PN
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-semibold text-slate-900 dark:text-slate-100">
                  Pertamina Patra Niaga
                </div>
                <div className="truncate text-[10px] font-semibold tracking-wider text-slate-500 uppercase dark:text-slate-400">
                  Admin Procurement
                </div>
              </div>
              <ChevronRight className="h-4 w-4 shrink-0 text-blue-600 dark:text-sky-400" />
            </div>
          )}
        </div>
      </aside>
    </>
  )
}
