import React from 'react'
import { Menu, Plus, Sparkles } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import Sidebar from './sidebar/Sidebar'
import logoPertamina from '../assets/logo_pertamina.png'

export default function Layout({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onOpenMobile,
  onCloseMobile,
  darkMode,
  onToggleDarkMode,
  threads,
  activeThreadId,
  onSelectThread,
  onNewChat,
  onDeleteThread,
  onRenameThread,
  loading,
  error,
  children,
}) {
  const navigate = useNavigate()
  const location = useLocation()
  const isChatPage = location.pathname === '/'

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-[#e8eef6] text-slate-800 transition-colors duration-200 dark:bg-[#081224] dark:text-slate-100">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={onToggleCollapse}
        mobileOpen={mobileOpen}
        onCloseMobile={onCloseMobile}
        darkMode={darkMode}
        onToggleDarkMode={onToggleDarkMode}
        threads={threads}
        activeThreadId={activeThreadId}
        onSelectThread={onSelectThread}
        onNewChat={onNewChat}
        onDeleteThread={onDeleteThread}
        onRenameThread={onRenameThread}
        loading={loading}
        error={error}
      />

      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        {/* Mobile Top Bar (hidden on desktop) */}
        <header className="elevation-topbar relative z-10 flex h-14 shrink-0 items-center justify-between border-b border-slate-200/70 bg-white px-3 dark:border-slate-800/90 dark:bg-[#0c1a33] lg:hidden">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={onOpenMobile}
              aria-label="Buka menu navigasi"
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 dark:hover:text-white"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2">
              <div className="flex items-center dark:rounded-md dark:bg-white/95 dark:px-1.5 dark:py-0.5">
                <img
                  src={logoPertamina}
                  alt="Pertamina"
                  className="h-5 w-auto object-contain"
                />
              </div>
              <span className="text-sm font-bold text-slate-900 dark:text-white">
                ITeC<span className="text-blue-600 dark:text-sky-400">AI</span>
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => {
              onNewChat()
              navigate('/')
            }}
            aria-label="Percakapan Baru"
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-2.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-700"
          >
            <Plus className="h-3.5 w-3.5" />
            Baru
          </button>
        </header>

        {/* Main Scroll Container */}
        <main className="relative flex min-h-0 flex-1 flex-col overflow-y-auto">
          {children}
        </main>

        {/* Floating AI Helper Pill (on form/KB pages) */}
        {!isChatPage && (
          <button
            type="button"
            onClick={() => {
              onNewChat()
              navigate('/')
            }}
            className="fixed right-5 bottom-5 z-30 flex items-center gap-2.5 rounded-full bg-gradient-to-r from-blue-600 to-blue-500 py-2 pr-4 pl-2.5 text-left text-white shadow-[0_12px_28px_-4px_rgba(37,99,235,0.45),0_4px_10px_-2px_rgba(15,23,42,0.12)] ring-2 ring-white transition-all hover:-translate-y-0.5 hover:from-blue-700 hover:to-blue-600 hover:shadow-[0_16px_34px_-4px_rgba(37,99,235,0.52)] focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-400 dark:ring-slate-800"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white text-blue-600 shadow-xs">
              <Sparkles className="h-4 w-4" />
            </span>
            <span className="leading-tight">
              <span className="block text-xs font-semibold">Quick Actions</span>
              <span className="block text-[10px] font-medium tracking-wide text-blue-100 uppercase">
                AI Helper
              </span>
            </span>
          </button>
        )}
      </div>
    </div>
  )
}
